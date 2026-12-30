"""Describe the stored registration of one pipeline: its declarative definition."""

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from mlops_workflows.artifacts.reference_types import ReferenceType
from mlops_workflows.pipeline.graph import (
    find_cycle,
    find_duplicates,
    find_unknown_dependencies,
)
from mlops_workflows.pipelines.component_specs import ComponentSpec

EVENT_SENSOR_DATA = "event.sensor_data"
"""The source name of the artifact that comes with the event."""

MAX_STEPS = 20
"""The most steps a definition may have.

The limit keeps the graph checks (recursive) far from Python's recursion
limit on input from the API, and bounds how many components, and models,
one execution creates at once. It does not guarantee that every
combination of components fits in the execution worker's memory.
"""

# A single path-safe name without dots: it becomes part of output file
# names, and the dot separates a step from its output in a source.
StepName = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")]

# Either the event's artifact or "<step_name>.<output_name>".
Source = Annotated[
    str,
    Field(pattern=r"^(event\.sensor_data|[A-Za-z0-9][A-Za-z0-9_-]*\.[A-Za-z0-9_]+)$"),
]


class StepDefinition(BaseModel):
    """Declare one step: its component, configuration and inputs.

    ``inputs`` lists the sources the component reads, in the order of its
    ports. The step depends on every step whose output it reads; the
    optional ``depends_on`` adds steps that must finish first without
    passing data.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    step_name: StepName
    component: ComponentSpec
    inputs: tuple[Source, ...] = ()
    depends_on: tuple[StepName, ...] = ()

    @model_validator(mode="after")
    def _check_dependencies(self) -> Self:
        """Reject a step that depends on itself or repeats a dependency."""
        if self.step_name in self.depends_on:
            raise ValueError(f"Step '{self.step_name}' depends on itself.")
        if len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError(
                f"Step '{self.step_name}' lists a dependency more than once."
            )
        return self

    @property
    def dependencies(self) -> tuple[str, ...]:
        """Return the steps whose outputs it reads, then ``depends_on``."""
        producers = (
            source.split(".", 1)[0]
            for source in self.inputs
            if source != EVENT_SENSOR_DATA
        )
        return tuple(dict.fromkeys((*producers, *self.depends_on)))


class PipelineRecord(BaseModel):
    """Keep a pipeline's declarative definition and whether it is active.

    The definition says which components run, with which configuration and
    how their inputs and outputs connect; no code is written per pipeline.
    It is validated without creating any component (no model is loaded):

    - Pydantic checks each component's ``type`` and configuration;
    - the validator below checks the rules that depend on the whole set of
      steps: unique names, existing sources, input types against each
      component's ports, known dependencies, no cycles, and a single
      expected type for the event's artifact, which some step must read.

    Steps may be declared in any order, from 1 to ``MAX_STEPS`` of them.
    ``active = False`` stops new executions while keeping the history.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    pipeline_id: str = Field(pattern=r"\S")
    steps: tuple[StepDefinition, ...] = Field(min_length=1, max_length=MAX_STEPS)
    active: bool = True

    @model_validator(mode="after")
    def _check_definition(self) -> Self:
        """Reject inconsistent definitions, first failure only."""
        duplicated = find_duplicates(step.step_name for step in self.steps)
        if duplicated:
            raise ValueError(f"Duplicated step names: {', '.join(duplicated)}.")

        outputs = self._output_types()
        for step in self.steps:
            self._check_inputs(step, outputs)

        dependencies = {step.step_name: step.dependencies for step in self.steps}
        unknown = find_unknown_dependencies(dependencies)
        if unknown:
            raise ValueError(
                f"Dependencies outside the pipeline: {', '.join(unknown)}."
            )

        cycle = find_cycle(dependencies)
        if cycle:
            raise ValueError(f"Circular dependency: {' -> '.join(cycle)}.")

        self._sensor_data_types()
        return self

    def _output_types(self) -> dict[str, ReferenceType]:
        """Map every ``<step>.<output>`` source to its reference type."""
        return {
            f"{step.step_name}.{slot.name}": slot.type
            for step in self.steps
            for slot in step.component.outputs
        }

    def _check_inputs(
        self, step: StepDefinition, outputs: dict[str, ReferenceType]
    ) -> None:
        """Require known sources whose types match the component's ports.

        A step reading its own output is left to the cycle check.
        """
        expected = step.component.inputs

        if len(step.inputs) != len(expected):
            raise ValueError(
                f"Step '{step.step_name}' gives {len(step.inputs)} inputs, but "
                f"its component '{step.component.type}' expects {list(expected)}."
            )

        for position, (source, wanted) in enumerate(
            zip(step.inputs, expected, strict=True)
        ):
            if source == EVENT_SENSOR_DATA:
                continue
            if source not in outputs:
                raise ValueError(
                    f"Step '{step.step_name}' reads '{source}', which no step writes."
                )
            if outputs[source] != wanted:
                raise ValueError(
                    f"Step '{step.step_name}' input {position} must be "
                    f"'{wanted}', but '{source}' is '{outputs[source]}'."
                )

    def _sensor_data_types(self) -> set[ReferenceType]:
        """Return the types expected for the event's artifact (exactly one)."""
        types = {
            wanted
            for step in self.steps
            for source, wanted in zip(step.inputs, step.component.inputs, strict=True)
            if source == EVENT_SENSOR_DATA
        }
        # Unreachable with today's components (each one reads something, so
        # every chain starts at the event); kept so ``sensor_data_type``
        # stays defined if a component without inputs is added.
        if not types:
            raise ValueError(f"No step reads '{EVENT_SENSOR_DATA}'.")
        if len(types) > 1:
            raise ValueError(
                f"Steps expect different types for '{EVENT_SENSOR_DATA}': "
                f"{sorted(types)}."
            )
        return types

    @property
    def sensor_data_type(self) -> ReferenceType:
        """Return the reference type the event's artifact must have."""
        (sensor_type,) = self._sensor_data_types()
        return sensor_type

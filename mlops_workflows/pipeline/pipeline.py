"""Define a pipeline and validate the structure of its steps."""

from collections import Counter
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, InstanceOf, model_validator

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.pipeline.step import Step


class Pipeline(BaseModel):
    """Group the steps of a workflow, their dependencies and data flow.

    Every step has the same structure: none is special. A step that no
    other step depends on is a terminal step; a pipeline may have one or
    several, and they need no explicit marking. Steps may be declared in
    any order, not only in topological order.

    ``inputs`` declares the artifacts that come from outside the pipeline,
    such as the sensor image of an event. Every artifact a step reads must be
    one of them or an output of a step it depends on, directly or not.

    The structure is validated on creation: an invalid pipeline cannot be
    built. Pydantic validates the field types, the blank identifier and the
    empty ``steps``; ``InstanceOf`` accepts only instances, never dicts, so
    the steps and inputs are kept as given. The validator below covers the
    rules that depend on the whole set of steps.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    pipeline_id: str = Field(pattern=r"\S")
    inputs: tuple[InstanceOf[ArtifactReference], ...] = ()
    steps: tuple[InstanceOf[Step], ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_structure(self) -> Self:
        """Reject inconsistent pipeline structures, first failure only."""
        self._reject_duplicate_names()
        self._reject_unknown_dependencies()
        self._reject_cycles()
        self._reject_invalid_data_flow()
        return self

    def _dependencies(self) -> dict[str, tuple[str, ...]]:
        return {step.step_name: step.depends_on for step in self.steps}

    def _reject_duplicate_names(self) -> None:
        counts = Counter(step.step_name for step in self.steps)
        duplicated = [name for name, count in counts.items() if count > 1]

        if duplicated:
            raise ValueError(f"Duplicated step names: {', '.join(duplicated)}.")

    def _reject_unknown_dependencies(self) -> None:
        names = {step.step_name for step in self.steps}
        unknown = [
            f"{step.step_name} -> {dependency}"
            for step in self.steps
            for dependency in step.depends_on
            if dependency not in names
        ]

        if unknown:
            raise ValueError(
                f"Dependencies outside the pipeline: {', '.join(unknown)}."
            )

    def _reject_cycles(self) -> None:
        dependencies = self._dependencies()
        completed: set[str] = set()

        def find_cycle(name: str, path: list[str]) -> list[str] | None:
            if name in path:
                return [*path[path.index(name) :], name]
            if name in completed:
                return None

            for dependency in dependencies[name]:
                cycle = find_cycle(dependency, [*path, name])
                if cycle:
                    return cycle

            completed.add(name)
            return None

        for name in dependencies:
            cycle = find_cycle(name, [])
            if cycle:
                raise ValueError(f"Circular dependency: {' -> '.join(cycle)}.")

    def _ancestors(self, name: str) -> set[str]:
        """Return every step that ``name`` depends on, directly or not."""
        dependencies = self._dependencies()
        found: set[str] = set()
        pending = list(dependencies[name])

        while pending:
            current = pending.pop()
            if current not in found:
                found.add(current)
                pending.extend(dependencies[current])

        return found

    def _reject_invalid_data_flow(self) -> None:
        """Check where every artifact comes from, matching by location.

        Locations are compared as written: two spellings of the same path
        (``a.json`` and ``./a.json``) count as different artifacts.
        """
        inputs: dict[str, ArtifactReference] = {}
        for reference in self.inputs:
            if inputs.setdefault(reference.location, reference) != reference:
                raise ValueError(
                    f"Pipeline inputs disagree about '{reference.location}'."
                )

        producers: dict[str, tuple[str, ArtifactReference]] = {}
        for step in self.steps:
            for reference in step.output_artifacts:
                if reference.location in inputs:
                    raise ValueError(
                        f"Step '{step.step_name}' writes over the pipeline input "
                        f"'{reference.location}'."
                    )
                if reference.location in producers:
                    raise ValueError(
                        f"Steps '{producers[reference.location][0]}' and "
                        f"'{step.step_name}' write to the same location "
                        f"'{reference.location}'."
                    )
                producers[reference.location] = (step.step_name, reference)

        for step in self.steps:
            for reference in step.input_artifacts:
                self._check_input(step, reference, inputs, producers)

    def _check_input(
        self,
        step: Step,
        reference: ArtifactReference,
        inputs: dict[str, ArtifactReference],
        producers: dict[str, tuple[str, ArtifactReference]],
    ) -> None:
        """Require an input to be a pipeline input or an upstream output."""
        location = reference.location

        if location in producers:
            producer, produced = producers[location]
            if produced != reference:
                raise ValueError(
                    f"Step '{step.step_name}' reads {reference!r}, but step "
                    f"'{producer}' writes {produced!r} to that location."
                )
            if producer not in self._ancestors(step.step_name):
                raise ValueError(
                    f"Step '{step.step_name}' reads '{location}' from step "
                    f"'{producer}' without depending on it."
                )
            return

        if location in inputs:
            if inputs[location] != reference:
                raise ValueError(
                    f"Step '{step.step_name}' reads {reference!r}, but the "
                    f"pipeline input at that location is {inputs[location]!r}."
                )
            return

        raise ValueError(
            f"Step '{step.step_name}' reads '{location}', which is neither a "
            "pipeline input nor written by any step."
        )

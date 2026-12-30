"""Define a processing step of a pipeline."""

from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    InstanceOf,
    ValidationError,
    model_validator,
)

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.components.interface import Component


class Step(BaseModel):
    """Represent the use of a component inside a pipeline and run it.

    ``step_name`` identifies the step within its pipeline. ``depends_on``
    holds the identifiers of the steps that must complete before this one
    starts. The structure is immutable because the same definition is
    shared by every execution of the pipeline; the component it holds is not
    frozen. ``execute`` runs the component without changing the step.

    The component is the single source of the outputs: ``output_artifacts``
    reads ``component.output_artifacts``. The inputs are checked on creation
    against ``component.input_types`` (count, order and type), so a wrong
    wiring is refused before anything runs.

    Pydantic validates the field types and rejects blank names. Artifacts
    must be instances: ``InstanceOf`` keeps strict mode from building an
    abstract ``ArtifactReference`` out of a dict. The validator below covers
    the rules that depend on several fields.
    """

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
        arbitrary_types_allowed=True,
    )

    step_name: str = Field(pattern=r"\S")
    component: Component
    depends_on: tuple[str, ...] = ()
    input_artifacts: tuple[InstanceOf[ArtifactReference], ...] = ()

    @model_validator(mode="after")
    def _check_step(self) -> Self:
        """Reject bad dependencies and inputs the component does not expect."""
        if self.step_name in self.depends_on:
            raise ValueError(f"Step '{self.step_name}' depends on itself.")

        if len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError(
                f"Step '{self.step_name}' lists a dependency more than once."
            )

        try:
            self.component.validate_inputs(self.input_artifacts)
        except ValidationError as error:
            expected = [
                input_type.__name__ for input_type in self.component.input_types
            ]
            raise ValueError(
                f"Step '{self.step_name}' inputs do not match its component, "
                f"which expects {expected}: {error}"
            ) from error

        return self

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        """Return the references the component writes, in order."""
        return tuple(self.component.output_artifacts)

    def execute(self) -> list[ArtifactReference]:
        """Run the component and check its outputs against its declaration.

        The inputs go to ``prepare`` as a list, in declaration order;
        ``prepare`` materializes them and ``execute`` dematerializes the
        outputs, as the component contract defines. The references returned
        by the component must equal ``output_artifacts``: same type, name and
        location, in the same order. The check runs after the component has
        written its outputs, so a component that breaks its own declaration
        is reported only once the files already exist.
        """
        references = self.component.execute(
            self.component.prepare(list(self.input_artifacts))
        )

        if tuple(references) != self.output_artifacts:
            raise ValueError(
                f"Step '{self.step_name}' expected outputs "
                f"{list(self.output_artifacts)!r} but the component returned "
                f"{list(references)!r}."
            )

        return references

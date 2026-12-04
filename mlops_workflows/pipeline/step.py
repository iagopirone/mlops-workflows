"""Define a processing step of a pipeline."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, InstanceOf, model_validator

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.components.interface import Component


class Step(BaseModel):
    """Represent the use of a component inside a pipeline and run it.

    ``step_name`` identifies the step within its pipeline. ``depends_on``
    holds the identifiers of the steps that must complete before this one
    starts. The structure is immutable because the same definition is
    shared by every execution of the pipeline; the component and artifact
    references it holds are not frozen. ``execute`` runs the component
    without changing the step.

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
    output_artifacts: tuple[InstanceOf[ArtifactReference], ...] = ()

    @model_validator(mode="after")
    def _check_dependencies(self) -> Self:
        """Reject a self-dependency and a dependency listed twice."""
        if self.step_name in self.depends_on:
            raise ValueError(f"Step '{self.step_name}' depends on itself.")

        if len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError(
                f"Step '{self.step_name}' lists a dependency more than once."
            )

        return self

    def execute(self) -> list[ArtifactReference]:
        """Run the component and check its outputs against the step.

        The inputs go to ``prepare`` as a list, in declaration order;
        ``prepare`` materializes them and ``execute`` dematerializes the
        outputs, as the component contract defines. The references returned
        by the component must equal ``output_artifacts``: same type, name and
        location, in the same order. The check runs after the component has
        written its outputs, so a mismatch is reported only once the files
        already exist.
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

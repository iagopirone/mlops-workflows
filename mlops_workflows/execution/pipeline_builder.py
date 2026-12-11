"""Build the concrete pipeline of one execution from a reusable definition."""

from abc import ABC, abstractmethod

from pydantic import ConfigDict, InstanceOf, validate_call

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.execution.execution import Execution
from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step


class PipelineBuilder(ABC):
    """Define a pipeline once and build it again for every execution.

    A builder is the reusable definition: it keeps the expensive, shared
    dependencies (a loaded model, for instance) injected in its constructor,
    and ``build`` creates new output references and components inside the
    execution's own directory. The event's ``sensor_data`` is always a
    pipeline input, next to the optional ``fixed_inputs`` (a prompt file, for
    instance); the ``Pipeline`` then checks that every step reads only those
    inputs or upstream outputs.
    """

    @property
    @abstractmethod
    def pipeline_id(self) -> str:
        """Return the identifier this builder answers to."""
        raise NotImplementedError

    @property
    def fixed_inputs(self) -> tuple[ArtifactReference, ...]:
        """Return the external inputs shared by every execution (none)."""
        return ()

    @abstractmethod
    def create_steps(self, execution: Execution) -> tuple[Step, ...]:
        """Create the steps of one execution, writing under its directory."""
        raise NotImplementedError

    @validate_call(config=ConfigDict(strict=True))
    def build(self, execution: InstanceOf[Execution]) -> Pipeline:
        """Return the validated pipeline of one execution.

        Raises ``ValueError`` when the event asks for another pipeline and
        ``pydantic.ValidationError`` when the steps do not form a valid
        pipeline with the event's sensor data as input.
        """
        if execution.event.pipeline_id != self.pipeline_id:
            raise ValueError(
                f"Builder '{self.pipeline_id}' cannot build pipeline "
                f"'{execution.event.pipeline_id}'."
            )

        return Pipeline(
            pipeline_id=self.pipeline_id,
            inputs=(execution.event.sensor_data, *self.fixed_inputs),
            steps=self.create_steps(execution),
        )

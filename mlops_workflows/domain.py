"""Define data structures and contracts for pipeline execution."""

from abc import ABC, abstractmethod

from mlops_workflows.event.event import Event
from mlops_workflows.execution.pipeline_builder import PipelineBuilder
from mlops_workflows.pipeline.pipeline import Pipeline


class PipelineRepository(ABC):
    """Define how pipeline definitions are retrieved.

    The repository returns the reusable definition (a ``PipelineBuilder``),
    not a ``Pipeline``: a pipeline holds the components and output paths of
    one execution, built from the definition for each event.
    """

    @abstractmethod
    def get_by_id(self, pipeline_id: str) -> PipelineBuilder:
        """Find a pipeline definition by its identifier."""
        raise NotImplementedError


class PipelineSelector:
    def execute(self, event: Event) -> Pipeline:
        """Find a pipeline, run its workflow, and return the pipeline."""
        raise NotImplementedError

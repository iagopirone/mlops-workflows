"""Define data structures and contracts for pipeline execution."""

from abc import ABC, abstractmethod

from mlops_workflows.event.event import Event
from mlops_workflows.pipeline.pipeline import Pipeline


class PipelineRepository(ABC):
    """Define how pipelines are retrieved."""

    @abstractmethod
    def get_by_id(self, pipeline_id: str) -> Pipeline:
        """Find a pipeline by its identifier."""
        raise NotImplementedError


class PipelineSelector:
    def execute(self, event: Event) -> Pipeline:
        """Find a pipeline, run its workflow, and return the pipeline."""
        raise NotImplementedError

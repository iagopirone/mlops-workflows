"""Define data structures and contracts for pipeline execution."""

from abc import ABC, abstractmethod

from pydantic import BaseModel, ConfigDict, Field

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.pipeline.pipeline import Pipeline


class Event(BaseModel):
    """Represent a request that starts processing."""

    model_config = ConfigDict(strict=True, extra="forbid")

    pipeline_id: str = Field(min_length=1)
    sensor_data: ArtifactReference
    shop_id: str = Field(min_length=1)
    sensor_id: str = Field(min_length=1)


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

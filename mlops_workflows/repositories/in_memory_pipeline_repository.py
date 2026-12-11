"""Find pipeline definitions in a fixed set given at startup."""

from pydantic import ConfigDict, InstanceOf, validate_call

from mlops_workflows.domain import PipelineNotFoundError, PipelineRepository
from mlops_workflows.execution.pipeline_builder import PipelineBuilder


class InMemoryPipelineRepository(PipelineRepository):
    """Answer with one of the builders given to the constructor.

    This is the local stand-in for the pipeline collection of the database:
    the builders are created once, at startup, with their dependencies.
    """

    @validate_call(config=ConfigDict(strict=True))
    def __init__(self, builders: tuple[InstanceOf[PipelineBuilder], ...]):
        self._builders: dict[str, PipelineBuilder] = {}
        for builder in builders:
            if builder.pipeline_id in self._builders:
                raise ValueError(f"Duplicate pipeline id: {builder.pipeline_id}")
            self._builders[builder.pipeline_id] = builder

    def get_by_id(self, pipeline_id: str) -> PipelineBuilder:
        """Return the builder; raise ``PipelineNotFoundError`` if missing."""
        try:
            return self._builders[pipeline_id]
        except KeyError:
            raise PipelineNotFoundError(f"Pipeline not found: {pipeline_id}") from None

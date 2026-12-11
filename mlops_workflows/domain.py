"""Define data structures and contracts for pipeline execution."""

from abc import ABC, abstractmethod

from mlops_workflows.execution.pipeline_builder import PipelineBuilder


class PipelineNotFoundError(LookupError):
    """Signal that no pipeline has the requested identifier."""


class PipelineRepository(ABC):
    """Define how pipeline definitions are retrieved.

    The repository returns the reusable definition (a ``PipelineBuilder``),
    not a ``Pipeline``: a pipeline holds the components and output paths of
    one execution, built from the definition for each event.
    """

    @abstractmethod
    def get_by_id(self, pipeline_id: str) -> PipelineBuilder:
        """Find a pipeline definition by its identifier.

        Raises ``PipelineNotFoundError`` when the identifier is unknown.
        """
        raise NotImplementedError

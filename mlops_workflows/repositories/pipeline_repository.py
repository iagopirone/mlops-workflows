"""Define how pipeline registrations are stored, whatever the storage."""

from abc import ABC, abstractmethod

from mlops_workflows.repositories.pipeline_record import PipelineRecord


class PipelineNotFoundError(LookupError):
    """Signal that no pipeline has the requested identifier."""


class PipelineRepository(ABC):
    """Store, list and update pipeline registrations.

    The API is the only user of a real storage; the workers reach it
    through the API. Pipelines are never removed: deactivating one is an
    ``update`` with ``active = False``.
    """

    @abstractmethod
    def create(self, record: PipelineRecord) -> None:
        """Store a new record; raise ``FileExistsError`` if the id exists."""
        raise NotImplementedError

    @abstractmethod
    def get(self, pipeline_id: str) -> PipelineRecord:
        """Return a record; raise ``PipelineNotFoundError`` if missing."""
        raise NotImplementedError

    @abstractmethod
    def list(self) -> tuple[PipelineRecord, ...]:
        """Return every record, active or not."""
        raise NotImplementedError

    @abstractmethod
    def update(self, record: PipelineRecord) -> None:
        """Replace a record; raise ``PipelineNotFoundError`` if missing."""
        raise NotImplementedError

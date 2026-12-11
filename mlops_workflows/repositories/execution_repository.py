"""Define how execution records are stored, whatever the storage."""

from abc import ABC, abstractmethod

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.repositories.execution_record import ExecutionRecord


class ExecutionNotFoundError(LookupError):
    """Signal that no execution has the requested identifier."""


class ExecutionRepository(ABC):
    """Store and update execution records.

    The worker and the API depend on this interface only, never on a
    database. ``try_start`` is the single point that decides which delivery
    of a message runs an execution: it must change ``queued`` to ``running``
    in one step and return ``True`` to one caller only.
    """

    @abstractmethod
    def create(self, record: ExecutionRecord) -> None:
        """Store a new record; raise ``FileExistsError`` if the id exists."""
        raise NotImplementedError

    @abstractmethod
    def get(self, execution_id: str) -> ExecutionRecord:
        """Return a record; raise ``ExecutionNotFoundError`` if missing."""
        raise NotImplementedError

    @abstractmethod
    def try_start(self, execution_id: str) -> bool:
        """Move a queued execution to running and say whether this call did.

        Returns ``False`` when the execution is no longer queued (another
        delivery already started it). Raises ``ExecutionNotFoundError`` when
        the identifier is unknown.
        """
        raise NotImplementedError

    @abstractmethod
    def mark_succeeded(
        self, execution_id: str, outputs: tuple[ArtifactReference, ...]
    ) -> None:
        """Record the end of a running execution and its outputs."""
        raise NotImplementedError

    @abstractmethod
    def mark_failed(self, execution_id: str, error: str) -> None:
        """Record that a running execution failed, with the error message."""
        raise NotImplementedError

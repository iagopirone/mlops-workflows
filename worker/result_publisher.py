"""Define how the result of an execution is announced."""

from abc import ABC, abstractmethod

from mlops_workflows.repositories.execution_record import ExecutionRecord


class ResultPublisher(ABC):
    """Publish the final record of an execution (succeeded or failed)."""

    @abstractmethod
    def publish(self, record: ExecutionRecord) -> None:
        """Announce the record; raise if it could not be published."""
        raise NotImplementedError

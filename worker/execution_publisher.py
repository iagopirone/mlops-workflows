"""Define how a prepared execution is handed to the execution worker."""

from abc import ABC, abstractmethod


class ExecutionPublisher(ABC):
    """Publish the ``execution_id`` of a stored, queued execution."""

    @abstractmethod
    def publish(self, execution_id: str) -> None:
        """Publish the request; raise if the broker did not confirm it."""
        raise NotImplementedError

"""Turn an event into a stored execution request, without knowing the transport."""

import logging
from collections.abc import Callable
from uuid import uuid4

from pydantic import ValidationError

from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.repositories.execution_record import ExecutionRecord, utc_now
from mlops_workflows.repositories.execution_repository import ExecutionRepository
from mlops_workflows.repositories.pipeline_repository import PipelineNotFoundError
from worker.api_client import HttpPipelineRepository
from worker.execution_publisher import ExecutionPublisher
from worker.outcome import Outcome

logger = logging.getLogger(__name__)


def new_execution_id() -> str:
    """Return a new identifier, valid as one path segment."""
    return uuid4().hex


class PreparationHandler:
    """Prepare one event: find its pipeline, store the request, publish it.

    1. Read the event (a ``SerializedEvent`` as JSON).
    2. Find the pipeline registration by ``pipeline_id``; refuse unknown,
       inactive or invalid ones (the API answers 422 for a stored
       registration that no longer validates).
    3. Store a ``queued`` ``ExecutionRecord`` with the event and a copy of
       the whole pipeline definition. The record refuses a copy whose
       ``pipeline_id`` differs from the event's or that cannot read the
       event's artifact type; such an event is dead-lettered.
    4. Publish its ``execution_id`` to the execution queue.

    Nothing has run, so a temporary failure (API unreachable, server
    error) is worth a ``RETRY``. Known
    limitation: if storing succeeds and publishing fails, the record is
    marked as failed when possible and the retry creates a new one; if the
    process dies between the two steps, the record stays ``queued``.
    """

    def __init__(
        self,
        pipelines: HttpPipelineRepository,
        executions: ExecutionRepository,
        publisher: ExecutionPublisher,
        new_id: Callable[[], str] = new_execution_id,
    ):
        self.pipelines = pipelines
        self.executions = executions
        self.publisher = publisher
        self.new_id = new_id

    def handle(self, body: bytes) -> Outcome:
        """Prepare the event in ``body`` and say how to settle the message."""
        try:
            event = SerializedEvent.model_validate_json(body)
        except ValidationError:
            logger.error("Invalid event; dead-lettering it")
            return Outcome.DEAD_LETTER

        try:
            pipeline = self.pipelines.get(event.pipeline_id)
        except PipelineNotFoundError:
            logger.error("Unknown pipeline %r; dead-lettering", event.pipeline_id)
            return Outcome.DEAD_LETTER
        except ValueError:
            # The API answered 422 (a stored registration that is no longer
            # valid, such as an old format) or sent an invalid record: a new
            # delivery would get the same answer.
            logger.exception("Invalid pipeline %r; dead-lettering", event.pipeline_id)
            return Outcome.DEAD_LETTER
        except Exception:
            logger.exception("Could not read pipeline %r; retrying", event.pipeline_id)
            return Outcome.RETRY
        if not pipeline.active:
            logger.error("Inactive pipeline %r; dead-lettering", event.pipeline_id)
            return Outcome.DEAD_LETTER

        try:
            record = ExecutionRecord(
                execution_id=self.new_id(),
                event=event,
                pipeline=pipeline,
                created_at=utc_now(),
            )
        except ValidationError:
            logger.exception(
                "Pipeline %r does not match the event; dead-lettering",
                event.pipeline_id,
            )
            return Outcome.DEAD_LETTER
        try:
            self.executions.create(record)
        except ValueError:
            logger.exception("Execution request refused by the API")
            return Outcome.DEAD_LETTER
        except Exception:
            logger.exception("Could not store the execution request; will retry")
            return Outcome.RETRY

        try:
            self.publisher.publish(record.execution_id)
        except Exception as error:
            logger.exception("Could not publish %s; will retry", record.execution_id)
            self._fail_unpublished(record.execution_id, error)
            return Outcome.RETRY
        logger.info("Execution %s queued", record.execution_id)
        return Outcome.ACK

    def _fail_unpublished(self, execution_id: str, error: Exception) -> None:
        """Mark a request that never reached the queue, as far as possible."""
        try:
            self.executions.mark_failed(
                execution_id, f"Not published: {type(error).__name__}: {error}"
            )
        except Exception:
            logger.exception("Execution %s stays queued, unpublished", execution_id)

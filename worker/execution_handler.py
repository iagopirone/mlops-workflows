"""Run the execution named by one message, without knowing the transport."""

import logging
from pathlib import Path

from pydantic import ConfigDict, InstanceOf, ValidationError, validate_call

from mlops_workflows.execution.execution import Execution
from mlops_workflows.execution.execution_message import ExecutionMessage
from mlops_workflows.repositories.execution_repository import (
    ExecutionNotFoundError,
    ExecutionRepository,
)
from mlops_workflows.workflow_runner.workflow_runner import WorkflowRunner
from worker.outcome import Outcome
from worker.pipeline_factory import BuilderFactory, create_builder

logger = logging.getLogger(__name__)


class ExecutionHandler:
    """Turn an ``execution_id`` into a finished execution and an ``Outcome``.

    The boundary between retrying and dead-lettering is ``try_start``:

    - before it returns ``True``, nothing has run, so a temporary failure
      (API unavailable, for instance) is worth a ``RETRY``; an unknown or
      malformed identifier is a ``DEAD_LETTER``;
    - ``False`` means another delivery already took the execution: ``ACK``;
    - after it returns ``True``, a new delivery would find the execution
      running and drop it, so any failure marks the execution as failed and
      ends in ``DEAD_LETTER``.

    The execution keeps the message's identifier: the record and the output
    directory use the same ``execution_id``. The pipeline is built from the
    configuration copied into the record when the execution was requested.
    The result is the record itself; nothing else is published.
    """

    @validate_call(config=ConfigDict(strict=True, arbitrary_types_allowed=True))
    def __init__(
        self,
        executions: InstanceOf[ExecutionRepository],
        output_root: InstanceOf[Path],
        builder_factory: BuilderFactory = create_builder,
        runner: InstanceOf[WorkflowRunner] | None = None,
    ):
        self.executions = executions
        self.output_root = output_root
        self.builder_factory = builder_factory
        self.runner = runner or WorkflowRunner()

    def handle_message(self, body: bytes) -> Outcome:
        """Read an ``ExecutionMessage`` and handle it; dead-letter bad bodies."""
        try:
            execution_id = ExecutionMessage.model_validate_json(body).execution_id
        except ValidationError:
            logger.error("Invalid execution message; dead-lettering it")
            return Outcome.DEAD_LETTER
        return self.handle(execution_id)

    def handle(self, execution_id: str) -> Outcome:
        """Run the execution once and say how to settle the message."""
        try:
            started = self.executions.try_start(execution_id)
        except (ExecutionNotFoundError, ValueError):
            logger.exception("Unknown or invalid execution id: %r", execution_id)
            return Outcome.DEAD_LETTER
        except Exception:
            logger.exception("Could not start execution %s; will retry", execution_id)
            return Outcome.RETRY
        if not started:
            logger.info("Execution %s already started; skipping", execution_id)
            return Outcome.ACK

        try:
            outputs = self._run(execution_id)
        except Exception as error:
            logger.exception("Execution %s failed", execution_id)
            self._record_failure(execution_id, error)
            return Outcome.DEAD_LETTER

        try:
            self.executions.mark_succeeded(execution_id, outputs)
        except Exception:
            logger.exception("Execution %s ran, but was not recorded", execution_id)
            return Outcome.DEAD_LETTER
        return Outcome.ACK

    def _run(self, execution_id: str) -> tuple:
        """Build and run the pipeline; return the references it wrote."""
        record = self.executions.get(execution_id)
        event = record.event.to_event()
        builder = self.builder_factory(event.pipeline_id, record.pipeline_config)
        execution = Execution.start(event, self.output_root, execution_id=execution_id)
        pipeline = builder.build(execution)
        self.runner.run(pipeline)
        return tuple(
            reference for step in pipeline.steps for reference in step.output_artifacts
        )

    def _record_failure(self, execution_id: str, error: Exception) -> None:
        """Mark the execution as failed, as far as possible.

        If this also fails, the message still goes to the dead-letter queue
        and the execution may stay ``running``: a known open issue.
        """
        try:
            self.executions.mark_failed(
                execution_id, f"{type(error).__name__}: {error}"
            )
        except Exception:
            logger.exception("Could not record the failure of %s", execution_id)

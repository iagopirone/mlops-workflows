"""Describe the stored state of one execution."""

from datetime import datetime
from enum import StrEnum
from typing import Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, model_validator

from mlops_workflows.artifacts.reference_serialization import SerializedReference
from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.execution.execution import PathSegment
from mlops_workflows.repositories.pipeline_record import PipelineRecord


class ExecutionStatus(StrEnum):
    """List the states an execution goes through."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ExecutionRecord(BaseModel):
    """Keep what was asked, with which configuration, and how it ended.

    ``execution_id`` is the same identifier used by the queue message, the
    stored record and the output directory. ``pipeline`` is a copy of the
    whole pipeline registration taken when the execution was requested, so
    a later change to the pipeline does not rewrite the history of this one,
    and the execution worker builds the pipeline from it alone.

    The copy must be the event's pipeline and accept the event's artifact:
    same ``pipeline_id`` and the reference type the definition reads.

    The record is immutable: repositories store a new copy on each change.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    execution_id: PathSegment
    event: SerializedEvent
    pipeline: PipelineRecord
    status: ExecutionStatus = ExecutionStatus.QUEUED
    created_at: AwareDatetime
    started_at: AwareDatetime | None = None
    finished_at: AwareDatetime | None = None
    outputs: tuple[SerializedReference, ...] = ()
    error: str | None = None

    @model_validator(mode="after")
    def _check_pipeline_matches_event(self) -> Self:
        """Reject a copy of another pipeline or one that cannot read the event."""
        if self.event.pipeline_id != self.pipeline.pipeline_id:
            raise ValueError(
                f"The event asks for pipeline '{self.event.pipeline_id}', but "
                f"the copied definition is '{self.pipeline.pipeline_id}'."
            )
        if self.event.sensor_data.type != self.pipeline.sensor_data_type:
            raise ValueError(
                f"Pipeline '{self.pipeline.pipeline_id}' reads a "
                f"'{self.pipeline.sensor_data_type}' artifact, but the event "
                f"carries '{self.event.sensor_data.type}'."
            )
        return self


def utc_now() -> datetime:
    """Return the current time with its time zone."""
    return datetime.now().astimezone()

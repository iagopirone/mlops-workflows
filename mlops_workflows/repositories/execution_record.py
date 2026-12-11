"""Describe the stored state of one execution."""

from datetime import datetime
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue

from mlops_workflows.artifacts.reference_serialization import SerializedReference
from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.execution.execution import PathSegment


class ExecutionStatus(StrEnum):
    """List the states an execution goes through."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ExecutionRecord(BaseModel):
    """Keep what was asked, with which configuration, and how it ended.

    ``execution_id`` is the same identifier used by the queue message, the
    stored record and the output directory. ``pipeline_config`` is a copy of
    the pipeline configuration taken when the execution was requested, so a
    later change to the pipeline does not rewrite the history of this one.

    The record is immutable: repositories store a new copy on each change.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    execution_id: PathSegment
    event: SerializedEvent
    pipeline_config: dict[str, JsonValue] = Field(default_factory=dict)
    status: ExecutionStatus = ExecutionStatus.QUEUED
    created_at: AwareDatetime
    started_at: AwareDatetime | None = None
    finished_at: AwareDatetime | None = None
    outputs: tuple[SerializedReference, ...] = ()
    error: str | None = None


def utc_now() -> datetime:
    """Return the current time with its time zone."""
    return datetime.now().astimezone()

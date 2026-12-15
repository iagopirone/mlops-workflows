"""Describe the status changes the API accepts for an execution.

The API and its HTTP client share these models, so both sides agree on the
body of ``PATCH /executions/{execution_id}``. Each change maps to one
``ExecutionRepository`` method; the repository keeps the transition rules.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from mlops_workflows.artifacts.reference_serialization import SerializedReference

_CONFIG = ConfigDict(strict=True, extra="forbid", frozen=True)


class StartExecution(BaseModel):
    """Ask for ``queued`` → ``running`` (``try_start``)."""

    model_config = _CONFIG

    status: Literal["running"] = "running"


class SucceedExecution(BaseModel):
    """Ask for ``running`` → ``succeeded``, with the outputs written."""

    model_config = _CONFIG

    status: Literal["succeeded"] = "succeeded"
    outputs: tuple[SerializedReference, ...]


class FailExecution(BaseModel):
    """Ask for ``queued`` or ``running`` → ``failed``, with the error."""

    model_config = _CONFIG

    status: Literal["failed"] = "failed"
    error: str


ExecutionUpdate = Annotated[
    StartExecution | SucceedExecution | FailExecution,
    Field(discriminator="status"),
]

EXECUTION_UPDATE = TypeAdapter(ExecutionUpdate)
"""Validate an update body as JSON and pick its model by ``status``."""

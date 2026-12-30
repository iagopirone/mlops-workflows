"""Define the queue message that asks for one execution."""

from pydantic import BaseModel, ConfigDict

from mlops_workflows.execution.execution import PathSegment


class ExecutionMessage(BaseModel):
    """Carry only the ``execution_id`` of a stored execution.

    The stored record is the single source of the event and of the pipeline
    configuration; the message only says which record to run. Pydantic
    refuses unknown fields and identifiers that are not one path segment.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    execution_id: PathSegment

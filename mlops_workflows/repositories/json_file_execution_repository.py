"""Store execution records as JSON files in a local directory."""

import os
from pathlib import Path

from pydantic import ConfigDict, InstanceOf, TypeAdapter, validate_call

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.artifacts.reference_serialization import SerializedReference
from mlops_workflows.execution.execution import PathSegment
from mlops_workflows.repositories.execution_record import (
    ExecutionRecord,
    ExecutionStatus,
    utc_now,
)
from mlops_workflows.repositories.execution_repository import (
    ExecutionNotFoundError,
    ExecutionRepository,
)

_ID = TypeAdapter(PathSegment)


class JsonFileExecutionRepository(ExecutionRepository):
    """Keep one ``<execution_id>.json`` file per execution.

    This is the local stand-in for the database. ``try_start`` creates a
    ``<execution_id>.started`` marker with ``O_CREAT | O_EXCL``, which the
    operating system creates for one caller only; the record update that
    follows is not atomic with it. The guarantee therefore holds for one
    worker at a time, not for several workers sharing the directory.
    Records are replaced through a temporary file and ``os.replace``, so a
    reader never sees half a file.
    """

    @validate_call(config=ConfigDict(strict=True, arbitrary_types_allowed=True))
    def __init__(self, directory: InstanceOf[Path]):
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)

    def create(self, record: ExecutionRecord) -> None:
        """Store a new record; raise ``FileExistsError`` if the id exists."""
        with self._record_path(record.execution_id).open("x", encoding="utf-8") as file:
            file.write(record.model_dump_json(indent=2))

    def get(self, execution_id: str) -> ExecutionRecord:
        """Return a record; raise ``ExecutionNotFoundError`` if missing."""
        path = self._record_path(execution_id)
        if not path.is_file():
            raise ExecutionNotFoundError(f"Execution not found: {execution_id}")
        return ExecutionRecord.model_validate_json(path.read_text(encoding="utf-8"))

    def try_start(self, execution_id: str) -> bool:
        """Move a queued execution to running, once."""
        record = self.get(execution_id)
        try:
            os.close(
                os.open(
                    self.directory / f"{execution_id}.started",
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                )
            )
        except FileExistsError:
            return False
        if record.status is not ExecutionStatus.QUEUED:
            return False
        self._replace(
            record.model_copy(
                update={"status": ExecutionStatus.RUNNING, "started_at": utc_now()}
            )
        )
        return True

    @validate_call(config=ConfigDict(strict=True))
    def mark_succeeded(
        self,
        execution_id: str,
        outputs: tuple[InstanceOf[ArtifactReference], ...],
    ) -> None:
        """Record the end of a running execution and its outputs."""
        record = self._in_status(execution_id, (ExecutionStatus.RUNNING,))
        self._replace(
            record.model_copy(
                update={
                    "status": ExecutionStatus.SUCCEEDED,
                    "finished_at": utc_now(),
                    "outputs": tuple(
                        SerializedReference.from_reference(output) for output in outputs
                    ),
                }
            )
        )

    @validate_call(config=ConfigDict(strict=True))
    def mark_failed(self, execution_id: str, error: str) -> None:
        """Record that a queued or running execution failed, with the error."""
        record = self._in_status(
            execution_id, (ExecutionStatus.QUEUED, ExecutionStatus.RUNNING)
        )
        self._replace(
            record.model_copy(
                update={
                    "status": ExecutionStatus.FAILED,
                    "finished_at": utc_now(),
                    "error": error,
                }
            )
        )

    def _in_status(
        self, execution_id: str, allowed: tuple[ExecutionStatus, ...]
    ) -> ExecutionRecord:
        """Return the record, refusing executions in another status."""
        record = self.get(execution_id)
        if record.status not in allowed:
            expected = " or ".join(allowed)
            raise ValueError(
                f"Execution {execution_id} is {record.status}, not {expected}."
            )
        return record

    def _record_path(self, execution_id: str) -> Path:
        """Return the record file, refusing ids that are not one file name."""
        return self.directory / f"{_ID.validate_python(execution_id)}.json"

    def _replace(self, record: ExecutionRecord) -> None:
        """Write the record through a temporary file and swap it in."""
        path = self._record_path(record.execution_id)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(record.model_dump_json(indent=2), encoding="utf-8")
        os.replace(temporary, path)

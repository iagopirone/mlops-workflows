"""Store execution records in MongoDB (the ``executions`` collection).

Status changes are conditional updates: the filter names the statuses the
change is allowed from, and MongoDB applies it atomically. ``try_start`` is
therefore safe with several execution workers.
"""

import json

from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from api.common import from_document, to_document
from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.artifacts.reference_serialization import SerializedReference
from mlops_workflows.repositories.execution_record import (
    ExecutionRecord,
    ExecutionStatus,
    utc_now,
)
from mlops_workflows.repositories.execution_repository import (
    ExecutionNotFoundError,
    ExecutionRepository,
)


class MongoExecutionRepository(ExecutionRepository):
    """Keep one document per execution in the ``executions`` collection."""

    def __init__(self, collection: Collection):
        self.collection = collection

    def create(self, record: ExecutionRecord) -> None:
        try:
            self.collection.insert_one(to_document(record, record.execution_id))
        except DuplicateKeyError:
            raise FileExistsError(
                f"Execution already exists: {record.execution_id}"
            ) from None

    def get(self, execution_id: str) -> ExecutionRecord:
        document = self.collection.find_one({"_id": execution_id})
        if document is None:
            raise ExecutionNotFoundError(f"Execution not found: {execution_id}")
        return from_document(ExecutionRecord, document)

    def try_start(self, execution_id: str) -> bool:
        """Move a queued execution to running in one atomic update."""
        result = self.collection.update_one(
            {"_id": execution_id, "status": ExecutionStatus.QUEUED.value},
            {
                "$set": {
                    "status": ExecutionStatus.RUNNING.value,
                    "started_at": utc_now().isoformat(),
                }
            },
        )
        if result.modified_count == 1:
            return True
        self.get(execution_id)  # Raises ExecutionNotFoundError if missing.
        return False

    def mark_succeeded(
        self, execution_id: str, outputs: tuple[ArtifactReference, ...]
    ) -> None:
        self._finish(
            execution_id,
            (ExecutionStatus.RUNNING,),
            {
                "status": ExecutionStatus.SUCCEEDED.value,
                "outputs": [
                    json.loads(
                        SerializedReference.from_reference(output).model_dump_json()
                    )
                    for output in outputs
                ],
            },
        )

    def mark_failed(self, execution_id: str, error: str) -> None:
        self._finish(
            execution_id,
            (ExecutionStatus.QUEUED, ExecutionStatus.RUNNING),
            {"status": ExecutionStatus.FAILED.value, "error": error},
        )

    def _finish(
        self,
        execution_id: str,
        allowed: tuple[ExecutionStatus, ...],
        changes: dict,
    ) -> None:
        """Apply the changes only if the execution is in an allowed status."""
        result = self.collection.update_one(
            {"_id": execution_id, "status": {"$in": [s.value for s in allowed]}},
            {"$set": {**changes, "finished_at": utc_now().isoformat()}},
        )
        if result.matched_count == 0:
            record = self.get(execution_id)
            expected = " or ".join(allowed)
            raise ValueError(
                f"Execution {execution_id} is {record.status}, not {expected}."
            )

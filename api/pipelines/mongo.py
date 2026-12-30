"""Store pipeline registrations in MongoDB (the ``pipelines`` collection)."""

from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from api.common import from_document, to_document
from mlops_workflows.repositories.pipeline_record import PipelineRecord
from mlops_workflows.repositories.pipeline_repository import (
    PipelineNotFoundError,
    PipelineRepository,
)


class MongoPipelineRepository(PipelineRepository):
    """Keep one document per pipeline in the ``pipelines`` collection."""

    def __init__(self, collection: Collection):
        self.collection = collection

    def create(self, record: PipelineRecord) -> None:
        try:
            self.collection.insert_one(to_document(record, record.pipeline_id))
        except DuplicateKeyError:
            raise FileExistsError(
                f"Pipeline already exists: {record.pipeline_id}"
            ) from None

    def get(self, pipeline_id: str) -> PipelineRecord:
        document = self.collection.find_one({"_id": pipeline_id})
        if document is None:
            raise PipelineNotFoundError(f"Pipeline not found: {pipeline_id}")
        return from_document(PipelineRecord, document)

    def list(self) -> tuple[PipelineRecord, ...]:
        return tuple(
            from_document(PipelineRecord, document)
            for document in self.collection.find().sort("_id")
        )

    def update(self, record: PipelineRecord) -> None:
        result = self.collection.replace_one(
            {"_id": record.pipeline_id}, to_document(record, record.pipeline_id)
        )
        if result.matched_count == 0:
            raise PipelineNotFoundError(f"Pipeline not found: {record.pipeline_id}")

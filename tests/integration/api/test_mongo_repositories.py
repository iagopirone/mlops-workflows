"""Store pipelines and executions in a real MongoDB (skipped by default).

Needs a running MongoDB and its URL in ``MONGODB_URL``; only the presence of
the variable is checked here. Each test uses its own database, dropped at
the end.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import uuid4

import pytest

pymongo = pytest.importorskip("pymongo")

from api.common import to_document
from api.executions.mongo import MongoExecutionRepository
from api.pipelines.mongo import MongoPipelineRepository
from mlops_workflows.artifacts.detection.detection_reference import (
    DetectionReference,
)
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.repositories.execution_record import (
    ExecutionRecord,
    ExecutionStatus,
)
from mlops_workflows.repositories.execution_repository import ExecutionNotFoundError
from mlops_workflows.repositories.pipeline_record import PipelineRecord
from mlops_workflows.repositories.pipeline_repository import PipelineNotFoundError

pytestmark = [
    pytest.mark.real_mongo,
    pytest.mark.skipif(
        "MONGODB_URL" not in os.environ, reason="MONGODB_URL is not set"
    ),
]


@pytest.fixture
def database():
    client = pymongo.MongoClient(os.environ["MONGODB_URL"])
    name = f"test_mlops_{uuid4().hex[:8]}"
    try:
        yield client[name]
    finally:
        client.drop_database(name)
        client.close()


def detection_only(pipeline_id: str = "blood-cells") -> PipelineRecord:
    return PipelineRecord.model_validate_json(
        f'{{"pipeline_id": "{pipeline_id}", "steps": [{{"step_name": "detect", '
        '"component": {"type": "yolo_object_detection", '
        '"model_path": "/models/best.onnx", "class_names": ["RBC", "WBC"]}, '
        '"inputs": ["event.sensor_data"]}]}'
    )


def make_record(execution_id: str = "exec01") -> ExecutionRecord:
    event = Event(
        pipeline_id="blood-cells",
        sensor_data=ImageReference(name="image", location="/data/in.png"),
        shop_id="shop01",
        sensor_id="cam01",
    )
    return ExecutionRecord(
        execution_id=execution_id,
        event=SerializedEvent.from_event(event),
        pipeline=detection_only(),
        created_at=datetime(2026, 12, 14, 9, 0, tzinfo=UTC),
    )


def test_pipelines_are_created_listed_and_updated(database):
    repository = MongoPipelineRepository(database["pipelines"])
    record = detection_only()
    inactive = record.model_copy(update={"active": False})

    repository.create(record)
    repository.update(inactive)

    assert repository.list() == (inactive,)
    with pytest.raises(FileExistsError):
        repository.create(record)
    with pytest.raises(PipelineNotFoundError):
        repository.get("people")
    with pytest.raises(PipelineNotFoundError):
        repository.update(detection_only("people"))


def test_an_execution_is_read_back_exactly(database):
    repository = MongoExecutionRepository(database["executions"])

    repository.create(make_record())

    assert repository.get("exec01") == make_record()
    with pytest.raises(FileExistsError):
        repository.create(make_record())
    with pytest.raises(ExecutionNotFoundError):
        repository.get("missing")


def test_concurrent_starts_let_only_one_caller_run(database):
    """Make ``try_start`` safe for several execution workers."""
    repository = MongoExecutionRepository(database["executions"])
    repository.create(make_record())

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: repository.try_start("exec01"), range(8)))

    assert results.count(True) == 1
    assert repository.get("exec01").status is ExecutionStatus.RUNNING
    with pytest.raises(ExecutionNotFoundError):
        repository.try_start("missing")


def test_transitions_keep_outputs_and_refuse_invalid_changes(database):
    repository = MongoExecutionRepository(database["executions"])
    repository.create(make_record())
    detections = DetectionReference(name="detections", location="/out/d.json")

    with pytest.raises(ValueError, match="not running"):
        repository.mark_succeeded("exec01", (detections,))
    repository.try_start("exec01")
    repository.mark_succeeded("exec01", (detections,))

    record = repository.get("exec01")
    assert record.status is ExecutionStatus.SUCCEEDED
    assert record.finished_at is not None
    assert [output.to_reference() for output in record.outputs] == [detections]
    with pytest.raises(ValueError, match="not queued or running"):
        repository.mark_failed("exec01", "late")


def api_client(app):
    from fastapi.testclient import TestClient

    return TestClient(app)


def test_an_old_pipeline_document_is_refused_until_replaced_by_put(database):
    """Documents of the format before ADR 025 (``config``) are not migrated:
    reading them is a 422, and a ``PUT`` with a definition recovers them."""
    pytest.importorskip("fastapi")
    from api.pipelines.app import create_pipeline_app

    collection = database["pipelines"]
    collection.insert_one(
        {
            "_id": "blood-cells",
            "pipeline_id": "blood-cells",
            "config": {"model_path": "/models/best.onnx"},
            "active": True,
        }
    )
    client = api_client(create_pipeline_app(MongoPipelineRepository(collection)))
    record = detection_only()

    assert client.get("/pipelines/blood-cells").status_code == 422
    assert client.get("/pipelines").status_code == 422
    response = client.put(
        "/pipelines/blood-cells",
        content=record.model_dump_json(),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 200
    stored = client.get("/pipelines/blood-cells")
    assert PipelineRecord.model_validate_json(stored.content) == record
    assert client.get("/pipelines").status_code == 200


def test_an_old_execution_document_is_never_started(database):
    """An execution stored with ``pipeline_config`` is refused (422) before
    any write: it stays ``queued`` instead of ``running`` forever."""
    pytest.importorskip("fastapi")
    from api.executions.app import create_execution_app

    collection = database["executions"]
    document = to_document(make_record(), "exec01")
    document["pipeline_config"] = document.pop("pipeline")
    collection.insert_one(document)
    client = api_client(create_execution_app(MongoExecutionRepository(collection)))

    assert client.get("/executions/exec01").status_code == 422
    for body in (
        '{"status": "running"}',
        '{"status": "failed", "error": "old format"}',
    ):
        response = client.patch(
            "/executions/exec01",
            content=body,
            headers={"content-type": "application/json"},
        )
        assert response.status_code == 422

    assert collection.find_one({"_id": "exec01"})["status"] == "queued"


def test_a_queued_execution_can_fail(database):
    repository = MongoExecutionRepository(database["executions"])
    repository.create(make_record())

    repository.mark_failed("exec01", "Not published")

    record = repository.get("exec01")
    assert (record.status, record.error) == (ExecutionStatus.FAILED, "Not published")

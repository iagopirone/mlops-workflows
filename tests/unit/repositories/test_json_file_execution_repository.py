"""Keep execution records as local JSON files."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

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
from mlops_workflows.repositories.execution_repository import (
    ExecutionNotFoundError,
)
from mlops_workflows.repositories.json_file_execution_repository import (
    JsonFileExecutionRepository,
)
from mlops_workflows.repositories.pipeline_record import PipelineRecord

CREATED = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)


PIPELINE = PipelineRecord.model_validate_json(
    '{"pipeline_id": "blood-cells", "steps": [{"step_name": "detect", '
    '"component": {"type": "yolo_object_detection", '
    '"model_path": "/models/best.onnx"}, "inputs": ["event.sensor_data"]}]}'
)


def make_record(execution_id: str = "exec01") -> ExecutionRecord:
    event = Event(
        pipeline_id="blood-cells",
        sensor_data=ImageReference(name="image", location="/data/in.png"),
        shop_id="shop01",
        sensor_id="sensor01",
    )
    return ExecutionRecord(
        execution_id=execution_id,
        event=SerializedEvent.from_event(event),
        pipeline=PIPELINE,
        created_at=CREATED,
    )


@pytest.fixture
def repository(tmp_path) -> JsonFileExecutionRepository:
    return JsonFileExecutionRepository(tmp_path / "executions")


def test_create_then_get_returns_the_same_record(repository):
    """Read back the record exactly as it was stored."""
    record = make_record()

    repository.create(record)

    assert repository.get("exec01") == record


def test_create_refuses_an_existing_id(repository):
    """Never overwrite another execution's record."""
    repository.create(make_record())

    with pytest.raises(FileExistsError):
        repository.create(make_record())


def test_get_refuses_an_unknown_id(repository):
    """Signal a missing execution with its own error."""
    with pytest.raises(ExecutionNotFoundError):
        repository.get("missing")


@pytest.mark.parametrize("bad_id", ["../escape", "a/b", ".", ""])
def test_refuses_ids_that_are_not_one_file_name(repository, bad_id):
    """Keep every record inside the repository directory."""
    with pytest.raises(ValidationError):
        repository.get(bad_id)


def test_try_start_succeeds_only_once(repository):
    """Let a single delivery of the same message run the execution."""
    repository.create(make_record())

    first = repository.try_start("exec01")
    second = repository.try_start("exec01")

    assert (first, second) == (True, False)
    record = repository.get("exec01")
    assert record.status is ExecutionStatus.RUNNING
    assert record.started_at is not None


def test_try_start_refuses_an_unknown_id(repository):
    """Signal an unknown execution instead of starting nothing."""
    with pytest.raises(ExecutionNotFoundError):
        repository.try_start("missing")


def test_try_start_refuses_a_record_that_is_not_queued(repository):
    """Start only executions still waiting in the queue."""
    record = make_record().model_copy(update={"status": ExecutionStatus.FAILED})
    repository.create(record)

    assert repository.try_start("exec01") is False


def test_mark_succeeded_keeps_the_outputs_and_their_classes(repository):
    """Store the outputs so they can be rebuilt with their own class."""
    repository.create(make_record())
    repository.try_start("exec01")
    detections = DetectionReference(name="detections", location="/out/d.json")

    repository.mark_succeeded("exec01", (detections,))

    record = repository.get("exec01")
    assert record.status is ExecutionStatus.SUCCEEDED
    assert record.finished_at is not None
    assert [output.to_reference() for output in record.outputs] == [detections]


def test_mark_failed_keeps_the_error(repository):
    """Store why the execution failed."""
    repository.create(make_record())
    repository.try_start("exec01")

    repository.mark_failed("exec01", "RuntimeError: boom")

    record = repository.get("exec01")
    assert record.status is ExecutionStatus.FAILED
    assert record.error == "RuntimeError: boom"


def test_success_requires_a_running_execution(repository):
    """Refuse to finish an execution that never started."""
    repository.create(make_record())

    with pytest.raises(ValueError, match="not running"):
        repository.mark_succeeded("exec01", ())


def test_a_queued_execution_can_fail(repository):
    """Let the preparation worker fail a request it could not publish."""
    repository.create(make_record())

    repository.mark_failed("exec01", "not published")

    assert repository.get("exec01").status is ExecutionStatus.FAILED


def test_a_finished_execution_cannot_fail(repository):
    """Never rewrite the end of an execution."""
    repository.create(make_record())
    repository.mark_failed("exec01", "boom")

    with pytest.raises(ValueError, match="not queued or running"):
        repository.mark_failed("exec01", "again")


def test_the_pipeline_definition_copy_is_kept(repository):
    """Keep the definition copied when the execution was requested."""
    repository.create(make_record())
    repository.try_start("exec01")
    repository.mark_failed("exec01", "boom")

    assert repository.get("exec01").pipeline == PIPELINE


def test_record_requires_a_time_zone():
    """Refuse naive timestamps, which are ambiguous once stored."""
    with pytest.raises(ValidationError) as caught:
        make_record().model_validate(
            {**make_record().model_dump(), "created_at": datetime(2026, 12, 11)}
        )

    assert [error["loc"] for error in caught.value.errors()] == [("created_at",)]

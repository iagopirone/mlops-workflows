"""Run stored executions through the handler, without RabbitMQ.

The blood-cell pipeline runs for real with a fake detector, local JSON
records and a recording publisher, so each test checks the ``Outcome``, the
stored record and what was published.
"""

from datetime import UTC, datetime

import numpy as np
import pytest

from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.image.image_content import ImageContent
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.components.object_detection.object_detector import (
    ObjectDetector,
)
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.pipelines.blood_cells import BloodCellsPipelineBuilder
from mlops_workflows.repositories.execution_record import (
    ExecutionRecord,
    ExecutionStatus,
)
from mlops_workflows.repositories.in_memory_pipeline_repository import (
    InMemoryPipelineRepository,
)
from mlops_workflows.repositories.json_file_execution_repository import (
    JsonFileExecutionRepository,
)
from worker.execution_handler import ExecutionHandler
from worker.outcome import Outcome
from worker.result_publisher import ResultPublisher


class FakeDetector(ObjectDetector):
    """Return two cells and count how many times it ran."""

    def __init__(self, error: Exception | None = None):
        self.calls = 0
        self.error = error

    def detect(self, image: np.ndarray) -> list[Detection]:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return [
            Detection(cls="RBC", conf=0.9, box=[2.0, 2.0, 20.0, 20.0]),
            Detection(cls="WBC", conf=0.8, box=[30.0, 5.0, 60.0, 30.0]),
        ]


class RecordingPublisher(ResultPublisher):
    def __init__(self, error: Exception | None = None):
        self.published: list[ExecutionRecord] = []
        self.error = error

    def publish(self, record: ExecutionRecord) -> None:
        if self.error is not None:
            raise self.error
        self.published.append(record)


class UnavailableRepository(JsonFileExecutionRepository):
    """Fail like a storage that cannot be reached."""

    def try_start(self, execution_id: str) -> bool:
        raise ConnectionError("storage unavailable")


class FailureNotRecordedRepository(JsonFileExecutionRepository):
    """Fail when recording a failure."""

    def mark_failed(self, execution_id: str, error: str) -> None:
        raise ConnectionError("storage unavailable")


def save_image(directory) -> ImageReference:
    image = np.zeros((64, 64, 3), dtype=np.uint8)
    image[10:50, 10:50] = (40, 80, 160)
    reference = ImageReference(name="image", location=str(directory / "in.png"))
    ImageContent(data=image).dematerialize(reference)
    return reference


@pytest.fixture
def setup(tmp_path):
    """Return a factory of (handler, repository, publisher, detector)."""

    def make(
        repository_class=JsonFileExecutionRepository,
        detector=None,
        publisher=None,
        pipeline_id="blood-cells",
    ):
        detector = detector or FakeDetector()
        publisher = publisher or RecordingPublisher()
        repository = repository_class(tmp_path / "executions")
        event = Event(
            pipeline_id=pipeline_id,
            sensor_data=save_image(tmp_path),
            shop_id="shop01",
            sensor_id="sensor01",
        )
        repository.create(
            ExecutionRecord(
                execution_id="exec01",
                event=SerializedEvent.from_event(event),
                created_at=datetime(2026, 12, 11, tzinfo=UTC),
            )
        )
        handler = ExecutionHandler(
            InMemoryPipelineRepository((BloodCellsPipelineBuilder(detector),)),
            repository,
            publisher,
            tmp_path / "outputs",
        )
        return handler, repository, publisher, detector

    return make


def test_success_is_recorded_published_and_acked(setup, tmp_path):
    """Run the pipeline under the message's id and publish the result."""
    handler, repository, publisher, _ = setup()

    outcome = handler.handle("exec01")

    assert outcome is Outcome.ACK
    record = repository.get("exec01")
    assert record.status is ExecutionStatus.SUCCEEDED
    directory = tmp_path / "outputs" / "shop01" / "sensor01" / "exec01"
    assert sorted(path.name for path in directory.iterdir()) == [
        "annotated.png",
        "counts.json",
        "detections.json",
    ]
    assert {output.location for output in record.outputs} == {
        str(directory / name)
        for name in ("detections.json", "annotated.png", "counts.json")
    }
    assert [published.execution_id for published in publisher.published] == ["exec01"]
    assert publisher.published[0].status is ExecutionStatus.SUCCEEDED


def test_a_repeated_delivery_is_acked_without_running_again(setup):
    """Run the pipeline once when the same message arrives twice."""
    handler, _, publisher, detector = setup()

    outcomes = (handler.handle("exec01"), handler.handle("exec01"))

    assert outcomes == (Outcome.ACK, Outcome.ACK)
    assert detector.calls == 1
    assert len(publisher.published) == 1


@pytest.mark.parametrize("execution_id", ["missing", "../escape"])
def test_unknown_or_invalid_ids_are_dead_lettered(setup, execution_id):
    """Do not retry a message that names no stored execution."""
    handler, _, publisher, detector = setup()

    assert handler.handle(execution_id) is Outcome.DEAD_LETTER
    assert detector.calls == 0
    assert publisher.published == []


def test_storage_unavailable_before_start_is_retried(setup):
    """Retry when nothing has run yet."""
    handler, _, publisher, detector = setup(repository_class=UnavailableRepository)

    assert handler.handle("exec01") is Outcome.RETRY
    assert detector.calls == 0
    assert publisher.published == []


def test_a_pipeline_failure_is_recorded_published_and_dead_lettered(setup):
    """Mark the execution as failed instead of retrying it."""
    handler, repository, publisher, _ = setup(
        detector=FakeDetector(error=RuntimeError("model crashed"))
    )

    assert handler.handle("exec01") is Outcome.DEAD_LETTER
    record = repository.get("exec01")
    assert record.status is ExecutionStatus.FAILED
    assert "StepExecutionError" in record.error
    assert [published.status for published in publisher.published] == [
        ExecutionStatus.FAILED
    ]


def test_an_unknown_pipeline_is_recorded_as_a_failure(setup):
    """Fail the execution when its pipeline is not available."""
    handler, repository, _, _ = setup(pipeline_id="people")

    assert handler.handle("exec01") is Outcome.DEAD_LETTER
    record = repository.get("exec01")
    assert record.status is ExecutionStatus.FAILED
    assert "PipelineNotFoundError" in record.error


def test_a_publish_failure_after_success_is_dead_lettered(setup):
    """Keep the success recorded and send the message for inspection."""
    handler, repository, _, _ = setup(
        publisher=RecordingPublisher(error=ConnectionError("broker down"))
    )

    assert handler.handle("exec01") is Outcome.DEAD_LETTER
    assert repository.get("exec01").status is ExecutionStatus.SUCCEEDED


def test_a_failure_that_cannot_be_recorded_stays_running(setup):
    """Document the open issue: the execution is left as running."""
    handler, repository, _, _ = setup(
        repository_class=FailureNotRecordedRepository,
        detector=FakeDetector(error=RuntimeError("model crashed")),
    )

    assert handler.handle("exec01") is Outcome.DEAD_LETTER
    assert repository.get("exec01").status is ExecutionStatus.RUNNING

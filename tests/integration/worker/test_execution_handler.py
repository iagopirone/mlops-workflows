"""Run stored executions through the handler, without RabbitMQ.

The blood-cell pipeline runs for real with a fake detector and local JSON
records. The pipeline is built from the definition copied into each record,
so each test checks the ``Outcome`` and the stored record.
"""

from datetime import UTC, datetime
from functools import partial
from types import SimpleNamespace

import numpy as np
import pytest

from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.image.image_content import ImageContent
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.components.object_detection.object_detection_component import (
    ObjectDetectionComponent,
)
from mlops_workflows.components.object_detection.object_detector import (
    ObjectDetector,
)
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.repositories.execution_record import (
    ExecutionRecord,
    ExecutionStatus,
)
from mlops_workflows.repositories.json_file_execution_repository import (
    JsonFileExecutionRepository,
)
from worker.api_client import HttpExecutionRepository
from worker.execution_handler import ExecutionHandler
from worker.outcome import Outcome
from worker.pipeline_factory import FACTORIES, build_pipeline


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


class UnavailableRepository(JsonFileExecutionRepository):
    """Fail like a storage that cannot be reached."""

    def try_start(self, execution_id: str) -> bool:
        raise ConnectionError("storage unavailable")


class FailureNotRecordedRepository(JsonFileExecutionRepository):
    """Fail when recording a failure."""

    def mark_failed(self, execution_id: str, error: str) -> None:
        raise ConnectionError("storage unavailable")


class SuccessNotRecordedRepository(JsonFileExecutionRepository):
    """Fail when recording a success."""

    def mark_succeeded(self, execution_id, outputs) -> None:
        raise ConnectionError("storage unavailable")


def save_image(directory) -> ImageReference:
    image = np.zeros((64, 64, 3), dtype=np.uint8)
    image[10:50, 10:50] = (40, 80, 160)
    reference = ImageReference(name="image", location=str(directory / "in.png"))
    ImageContent(data=image).dematerialize(reference)
    return reference


@pytest.fixture
def setup(tmp_path, make_pipeline_record):
    """Return a factory of (handler, repository, detector, detector specs seen).

    The real ``build_pipeline`` and factories run; only the detection
    factory is replaced, to inject the fake detector and record the spec.
    """

    def make(
        repository_class=JsonFileExecutionRepository,
        detector=None,
        without=None,
    ):
        detector = detector or FakeDetector()
        specs: list = []

        def detection(spec, outputs):
            specs.append(spec)
            return ObjectDetectionComponent(detector, *outputs)

        factories = {**FACTORIES, "yolo_object_detection": detection}
        factories.pop(without, None)

        repository = repository_class(tmp_path / "executions")
        event = Event(
            pipeline_id="blood-cells",
            sensor_data=save_image(tmp_path),
            shop_id="shop01",
            sensor_id="sensor01",
        )
        repository.create(
            ExecutionRecord(
                execution_id="exec01",
                event=SerializedEvent.from_event(event),
                pipeline=make_pipeline_record(detector={"confidence_threshold": 0.4}),
                created_at=datetime(2026, 12, 11, tzinfo=UTC),
            )
        )
        handler = ExecutionHandler(
            repository,
            tmp_path / "outputs",
            partial(build_pipeline, factories=factories),
        )
        return handler, repository, detector, specs

    return make


def test_success_is_recorded_and_acked(setup, tmp_path):
    """Run the pipeline under the message's id and record its outputs."""
    handler, repository, _, _ = setup()

    outcome = handler.handle("exec01")

    assert outcome is Outcome.ACK
    record = repository.get("exec01")
    assert record.status is ExecutionStatus.SUCCEEDED
    directory = tmp_path / "outputs" / "shop01" / "sensor01" / "exec01"
    names = ["detect.detections.json", "visualize.annotated.png", "count.counts.json"]
    assert sorted(path.name for path in directory.iterdir()) == sorted(names)
    assert [output.location for output in record.outputs] == [
        str(directory / name) for name in names
    ]
    assert [output.name for output in record.outputs] == [
        "detect.detections",
        "visualize.annotated_image",
        "count.class_counts",
    ]


def test_the_pipeline_uses_the_definition_copied_into_the_record(setup):
    """Build from the record's copy, not from the current registration."""
    handler, repository, _, specs = setup()

    handler.handle("exec01")

    assert [spec.confidence_threshold for spec in specs] == [0.4]
    assert specs == [repository.get("exec01").pipeline.steps[0].component]


def test_a_repeated_delivery_is_acked_without_running_again(setup):
    """Run the pipeline once when the same message arrives twice."""
    handler, _, detector, _ = setup()

    outcomes = (handler.handle("exec01"), handler.handle("exec01"))

    assert outcomes == (Outcome.ACK, Outcome.ACK)
    assert detector.calls == 1


@pytest.mark.parametrize("execution_id", ["missing", "../escape"])
def test_unknown_or_invalid_ids_are_dead_lettered(setup, execution_id):
    """Do not retry a message that names no stored execution."""
    handler, _, detector, _ = setup()

    assert handler.handle(execution_id) is Outcome.DEAD_LETTER
    assert detector.calls == 0


def test_an_unreadable_execution_is_dead_lettered_without_starting(
    unreadable_execution_api, tmp_path
):
    """Regression: an execution stored before ADR 025 stayed ``running``.

    The API moved it to ``running`` and then failed to read it back, so the
    worker could neither run it nor record the failure. Now nothing is
    written, and the message goes to the dead-letter queue.
    """
    repository, client = unreadable_execution_api
    handler = ExecutionHandler(HttpExecutionRepository(client), tmp_path / "out")

    assert handler.handle("exec01") is Outcome.DEAD_LETTER
    assert repository.status is ExecutionStatus.QUEUED
    assert "try_start" not in repository.calls


def test_storage_unavailable_before_start_is_retried(setup):
    """Retry when nothing has run yet."""
    handler, _, detector, _ = setup(repository_class=UnavailableRepository)

    assert handler.handle("exec01") is Outcome.RETRY
    assert detector.calls == 0


def test_a_pipeline_failure_is_recorded_and_dead_lettered(setup):
    """Mark the execution as failed instead of retrying it."""
    handler, repository, _, _ = setup(
        detector=FakeDetector(error=RuntimeError("model crashed"))
    )

    assert handler.handle("exec01") is Outcome.DEAD_LETTER
    record = repository.get("exec01")
    assert record.status is ExecutionStatus.FAILED
    assert "StepExecutionError" in record.error


def test_a_component_without_factory_is_recorded_as_a_failure(setup):
    """Fail the execution when the worker cannot create one of its components."""
    handler, repository, _, _ = setup(without="class_counting")

    assert handler.handle("exec01") is Outcome.DEAD_LETTER
    record = repository.get("exec01")
    assert record.status is ExecutionStatus.FAILED
    assert "No factory for component type: class_counting" in record.error


def test_class_names_out_of_metadata_order_fail_the_execution(
    tmp_path, monkeypatch, make_pipeline_record
):
    """Record a failed execution, not swapped labels (ADR 023).

    Uses the real factories and detector; only the ONNX session is
    simulated, with the class names of the blood-cell model. The execution
    directory is created before the pipeline is built, so it stays, empty.
    """
    session = SimpleNamespace(
        get_inputs=lambda: [SimpleNamespace(name="images", shape=[1, 3, 640, 640])],
        get_modelmeta=lambda: SimpleNamespace(
            custom_metadata_map={"names": "{0: 'RBC', 1: 'WBC', 2: 'Platelets'}"}
        ),
    )
    monkeypatch.setattr(
        "mlops_workflows.components.object_detection.detectors.yolo_detector.ort.InferenceSession",
        lambda *args, **kwargs: session,
    )
    model_path = tmp_path / "best.onnx"
    model_path.write_bytes(b"fake model")
    repository = JsonFileExecutionRepository(tmp_path / "executions")
    event = Event(
        pipeline_id="blood-cells",
        sensor_data=save_image(tmp_path),
        shop_id="shop01",
        sensor_id="sensor01",
    )
    repository.create(
        ExecutionRecord(
            execution_id="exec01",
            event=SerializedEvent.from_event(event),
            pipeline=make_pipeline_record(
                detector={
                    "model_path": str(model_path),
                    "class_names": ["Platelets", "RBC", "WBC"],
                }
            ),
            created_at=datetime(2026, 12, 15, tzinfo=UTC),
        )
    )
    handler = ExecutionHandler(repository, tmp_path / "outputs")

    assert handler.handle("exec01") is Outcome.DEAD_LETTER
    record = repository.get("exec01")
    assert record.status is ExecutionStatus.FAILED
    assert record.error.startswith("ValueError: class_names")
    assert "do not match the model metadata" in record.error
    assert "['RBC', 'WBC', 'Platelets']" in record.error
    directory = tmp_path / "outputs" / "shop01" / "sensor01" / "exec01"
    assert list(directory.iterdir()) == []


def test_a_success_that_cannot_be_recorded_is_dead_lettered(setup):
    """Send the message for inspection; the outputs stay on disk."""
    handler, repository, _, _ = setup(repository_class=SuccessNotRecordedRepository)

    assert handler.handle("exec01") is Outcome.DEAD_LETTER
    assert repository.get("exec01").status is ExecutionStatus.RUNNING


def test_a_failure_that_cannot_be_recorded_stays_running(setup):
    """Document the open issue: the execution is left as running."""
    handler, repository, _, _ = setup(
        repository_class=FailureNotRecordedRepository,
        detector=FakeDetector(error=RuntimeError("model crashed")),
    )

    assert handler.handle("exec01") is Outcome.DEAD_LETTER
    assert repository.get("exec01").status is ExecutionStatus.RUNNING


def test_handle_message_reads_the_execution_id(setup):
    handler, repository, _, _ = setup()

    assert handler.handle_message(b'{"execution_id": "exec01"}') is Outcome.ACK
    assert repository.get("exec01").status is ExecutionStatus.SUCCEEDED


@pytest.mark.parametrize(
    "body",
    [
        b"exec01",
        b"\xff\xfe",
        b'{"execution_id": "../x"}',
        b'{"execution_id": "exec01", "event": {}}',
    ],
)
def test_handle_message_dead_letters_invalid_bodies(setup, body):
    """Never retry a message that cannot be read."""
    handler, _, detector, _ = setup()

    assert handler.handle_message(body) is Outcome.DEAD_LETTER
    assert detector.calls == 0

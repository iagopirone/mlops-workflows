"""Prepare events through the API, without RabbitMQ.

Each test checks the ``Outcome``, the stored record and what was published.
"""

import pytest

pytest.importorskip("httpx")

from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.repositories.execution_record import ExecutionStatus
from mlops_workflows.repositories.execution_repository import ExecutionNotFoundError
from mlops_workflows.repositories.pipeline_record import PipelineRecord
from worker.api_client import HttpExecutionRepository, HttpPipelineRepository
from worker.execution_publisher import ExecutionPublisher
from worker.outcome import Outcome
from worker.preparation_handler import PreparationHandler

CONFIG = {"detector": {"model_path": "/models/best.onnx"}}


class RecordingPublisher(ExecutionPublisher):
    def __init__(self, error: Exception | None = None):
        self.published: list[str] = []
        self.error = error

    def publish(self, execution_id: str) -> None:
        if self.error is not None:
            raise self.error
        self.published.append(execution_id)


class UnavailablePipelines:
    def get(self, pipeline_id):
        raise ConnectionError("API unavailable")


def event_body(pipeline_id: str = "blood-cells") -> bytes:
    event = Event(
        pipeline_id=pipeline_id,
        sensor_data=ImageReference(name="image", location="/data/in.png"),
        shop_id="shop01",
        sensor_id="cam01",
    )
    return SerializedEvent.from_event(event).model_dump_json().encode()


@pytest.fixture
def prepare(local_apis):
    """Return a factory of (handler, publisher) wired to both local APIs."""
    local_apis.pipelines.create(
        PipelineRecord(pipeline_id="blood-cells", config=CONFIG)
    )

    def make(publisher=None, pipelines=None):
        publisher = publisher or RecordingPublisher()
        handler = PreparationHandler(
            pipelines or HttpPipelineRepository(local_apis.pipeline_client),
            HttpExecutionRepository(local_apis.execution_client),
            publisher,
            new_id=lambda: "exec01",
        )
        return handler, publisher

    return make


def test_an_event_becomes_a_queued_and_published_execution(prepare, local_apis):
    """Store the event with a copy of the configuration, then publish its id."""
    handler, publisher = prepare()

    assert handler.handle(event_body()) is Outcome.ACK
    record = local_apis.executions.get("exec01")
    assert record.status is ExecutionStatus.QUEUED
    assert record.pipeline_config == CONFIG
    assert record.event.pipeline_id == "blood-cells"
    assert publisher.published == ["exec01"]


def test_the_configuration_is_a_copy(prepare, local_apis):
    """A later change to the registration does not reach a queued execution."""
    handler, _ = prepare()
    handler.handle(event_body())

    local_apis.pipelines.update(
        PipelineRecord(pipeline_id="blood-cells", config={"changed": True})
    )

    assert local_apis.executions.get("exec01").pipeline_config == CONFIG


@pytest.mark.parametrize("body", [b"not json", b"{}", b'{"pipeline_id": "x"}'])
def test_an_invalid_event_is_dead_lettered(prepare, local_apis, body):
    handler, publisher = prepare()

    assert handler.handle(body) is Outcome.DEAD_LETTER
    assert publisher.published == []


def test_an_unknown_pipeline_is_dead_lettered(prepare, local_apis):
    handler, publisher = prepare()

    assert handler.handle(event_body("people")) is Outcome.DEAD_LETTER
    with pytest.raises(ExecutionNotFoundError):
        local_apis.executions.get("exec01")
    assert publisher.published == []


def test_an_inactive_pipeline_is_dead_lettered(prepare, local_apis):
    """Stop new executions of a deactivated pipeline."""
    local_apis.pipeline_client.delete("/pipelines/blood-cells")
    handler, publisher = prepare()

    assert handler.handle(event_body()) is Outcome.DEAD_LETTER
    assert publisher.published == []


def test_an_unavailable_api_is_retried(prepare):
    """Retry when nothing was stored yet."""
    handler, publisher = prepare(pipelines=UnavailablePipelines())

    assert handler.handle(event_body()) is Outcome.RETRY
    assert publisher.published == []


def test_a_publish_failure_fails_the_record_and_retries(prepare, local_apis):
    """Leave no queued record behind when the request was not published."""
    handler, _ = prepare(publisher=RecordingPublisher(ConnectionError("broker")))

    assert handler.handle(event_body()) is Outcome.RETRY
    record = local_apis.executions.get("exec01")
    assert record.status is ExecutionStatus.FAILED
    assert "Not published" in record.error

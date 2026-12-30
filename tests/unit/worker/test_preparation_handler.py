"""Prepare events through the API, without RabbitMQ.

Each test checks the ``Outcome``, the stored record and what was published.
"""

import json

import pytest

httpx = pytest.importorskip("httpx")

from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.text.text_reference import TextReference
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.repositories.execution_record import ExecutionStatus
from mlops_workflows.repositories.execution_repository import ExecutionNotFoundError
from mlops_workflows.repositories.pipeline_record import PipelineRecord
from worker.api_client import HttpExecutionRepository, HttpPipelineRepository
from worker.execution_publisher import ExecutionPublisher
from worker.outcome import Outcome
from worker.preparation_handler import PreparationHandler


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


class FixedPipelines:
    """Answer every id with the same record, as a misbehaving API could."""

    def __init__(self, record):
        self.record = record

    def get(self, pipeline_id):
        return self.record


def event_body(pipeline_id: str = "blood-cells", sensor_data=None) -> bytes:
    event = Event(
        pipeline_id=pipeline_id,
        sensor_data=sensor_data
        or ImageReference(name="image", location="/data/in.png"),
        shop_id="shop01",
        sensor_id="cam01",
    )
    return SerializedEvent.from_event(event).model_dump_json().encode()


@pytest.fixture
def prepare(local_apis, make_pipeline_record):
    """Return a factory of (handler, publisher) wired to both local APIs."""
    local_apis.pipelines.create(make_pipeline_record())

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


def test_an_event_becomes_a_queued_and_published_execution(
    prepare, local_apis, make_pipeline_record
):
    """Store the event with a copy of the definition, then publish its id."""
    handler, publisher = prepare()

    assert handler.handle(event_body()) is Outcome.ACK
    record = local_apis.executions.get("exec01")
    assert record.status is ExecutionStatus.QUEUED
    assert record.pipeline == make_pipeline_record()
    assert record.event.pipeline_id == record.pipeline.pipeline_id == "blood-cells"
    assert publisher.published == ["exec01"]


def test_the_definition_is_a_copy(prepare, local_apis, make_pipeline_record):
    """A later change to the registration does not reach a queued execution."""
    handler, _ = prepare()
    handler.handle(event_body())
    original = make_pipeline_record()
    body = json.loads(original.model_dump_json())
    body["steps"] = body["steps"][:1]  # detection only
    changed = PipelineRecord.model_validate_json(json.dumps(body))

    local_apis.pipelines.update(changed)

    assert local_apis.executions.get("exec01").pipeline == original


def test_a_definition_of_another_pipeline_is_dead_lettered(
    prepare, local_apis, make_pipeline_record
):
    """The copy must be the event's pipeline, whatever the API answered."""
    other = make_pipeline_record(pipeline_id="people")
    handler, publisher = prepare(pipelines=FixedPipelines(other))

    assert handler.handle(event_body()) is Outcome.DEAD_LETTER
    with pytest.raises(ExecutionNotFoundError):
        local_apis.executions.get("exec01")
    assert publisher.published == []


def test_an_event_the_pipeline_cannot_read_is_dead_lettered(prepare, local_apis):
    """The blood-cell pipeline reads an image; a text artifact is refused early."""
    handler, publisher = prepare()
    text = TextReference(name="prompt", location="/data/prompt.txt")

    assert handler.handle(event_body(sensor_data=text)) is Outcome.DEAD_LETTER
    with pytest.raises(ExecutionNotFoundError):
        local_apis.executions.get("exec01")
    assert publisher.published == []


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


def pipeline_api_answering(
    status_code: int, content: bytes = b""
) -> HttpPipelineRepository:
    """Return a pipeline repository whose API always answers ``status_code``."""
    return HttpPipelineRepository(
        httpx.Client(
            base_url="http://pipeline-api",
            transport=httpx.MockTransport(
                lambda request: httpx.Response(status_code, content=content)
            ),
        )
    )


def test_an_invalid_stored_pipeline_is_dead_lettered(prepare, local_apis):
    """The API answers 422 for a registration that no longer validates (an
    old format, for instance): a new delivery would get the same answer."""
    handler, publisher = prepare(pipelines=pipeline_api_answering(422))

    assert handler.handle(event_body()) is Outcome.DEAD_LETTER
    assert publisher.published == []
    with pytest.raises(ExecutionNotFoundError):
        local_apis.executions.get("exec01")


def test_an_invalid_pipeline_answer_is_dead_lettered(prepare):
    """A 200 whose body is not a valid registration is not worth retrying."""
    handler, publisher = prepare(
        pipelines=pipeline_api_answering(200, b'{"pipeline_id": "blood-cells"}')
    )

    assert handler.handle(event_body()) is Outcome.DEAD_LETTER
    assert publisher.published == []


@pytest.mark.parametrize("status_code", [500, 502, 503])
def test_a_server_error_reading_the_pipeline_is_retried(prepare, status_code):
    """Transient failures of the Pipeline API keep the ``RETRY``."""
    handler, publisher = prepare(pipelines=pipeline_api_answering(status_code))

    assert handler.handle(event_body()) is Outcome.RETRY
    assert publisher.published == []


def test_a_publish_failure_fails_the_record_and_retries(prepare, local_apis):
    """Leave no queued record behind when the request was not published."""
    handler, _ = prepare(publisher=RecordingPublisher(ConnectionError("broker")))

    assert handler.handle(event_body()) is Outcome.RETRY
    record = local_apis.executions.get("exec01")
    assert record.status is ExecutionStatus.FAILED
    assert "Not published" in record.error

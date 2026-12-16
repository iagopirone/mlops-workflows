"""Map API answers back to the repository contract the handlers rely on."""

from datetime import UTC, datetime

import pytest

httpx = pytest.importorskip("httpx")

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
from worker.api_client import HttpExecutionRepository, HttpPipelineRepository


def make_record() -> ExecutionRecord:
    event = Event(
        pipeline_id="blood-cells",
        sensor_data=ImageReference(name="image", location="/data/in.png"),
        shop_id="shop01",
        sensor_id="cam01",
    )
    return ExecutionRecord(
        execution_id="exec01",
        event=SerializedEvent.from_event(event),
        created_at=datetime(2026, 12, 14, tzinfo=UTC),
    )


def answering(status_code: int) -> httpx.Client:
    """Return a client whose every request gets the same status."""
    return httpx.Client(
        base_url="http://api",
        transport=httpx.MockTransport(lambda request: httpx.Response(status_code)),
    )


def test_records_round_trip_through_the_api(local_apis):
    """Create, start, finish and read a record over HTTP."""
    repository = HttpExecutionRepository(local_apis.execution_client)
    detections = DetectionReference(name="detections", location="/out/d.json")

    repository.create(make_record())
    started = (repository.try_start("exec01"), repository.try_start("exec01"))
    repository.mark_succeeded("exec01", (detections,))

    assert started == (True, False)
    record = repository.get("exec01")
    assert record.status is ExecutionStatus.SUCCEEDED
    assert [output.to_reference() for output in record.outputs] == [detections]


def test_a_repeated_create_raises_file_exists(local_apis):
    """Keep the error the contract names for a repeated id."""
    repository = HttpExecutionRepository(local_apis.execution_client)
    repository.create(make_record())

    with pytest.raises(FileExistsError):
        repository.create(make_record())


def test_unknown_executions_raise_not_found(local_apis):
    repository = HttpExecutionRepository(local_apis.execution_client)

    with pytest.raises(ExecutionNotFoundError):
        repository.get("missing")
    with pytest.raises(ExecutionNotFoundError):
        repository.try_start("missing")


def test_an_invalid_transition_raises_value_error(local_apis):
    """Finishing an execution that never started is refused."""
    repository = HttpExecutionRepository(local_apis.execution_client)
    repository.create(make_record())

    with pytest.raises(ValueError):
        repository.mark_succeeded("exec01", ())


def test_a_queued_execution_can_be_failed(local_apis):
    repository = HttpExecutionRepository(local_apis.execution_client)
    repository.create(make_record())

    repository.mark_failed("exec01", "Not published")

    assert repository.get("exec01").status is ExecutionStatus.FAILED


def test_pipelines_are_read_and_missing_ones_raise_not_found(local_apis):
    record = PipelineRecord(pipeline_id="blood-cells", config={"a": 1})
    local_apis.pipelines.create(record)
    pipelines = HttpPipelineRepository(local_apis.pipeline_client)

    assert pipelines.get("blood-cells") == record
    with pytest.raises(PipelineNotFoundError):
        pipelines.get("people")


def test_each_repository_needs_its_own_service(local_apis):
    """A repository wired to the other API gets 404, not a record (ADR 024)."""
    local_apis.pipelines.create(
        PipelineRecord(pipeline_id="blood-cells", config={"a": 1})
    )

    with pytest.raises(PipelineNotFoundError):
        HttpPipelineRepository(local_apis.execution_client).get("blood-cells")
    with pytest.raises(ExecutionNotFoundError):
        HttpExecutionRepository(local_apis.pipeline_client).get("exec01")


@pytest.mark.parametrize("status_code", [500, 503])
def test_server_errors_are_not_contract_errors(status_code):
    """Let 5xx surface as an HTTP error, which the handlers retry."""
    repository = HttpExecutionRepository(answering(status_code))

    with pytest.raises(httpx.HTTPStatusError):
        repository.try_start("exec01")


def test_an_unreachable_api_is_a_transport_error():
    """Let connection errors surface as they are, to be retried."""

    def refuse(request):
        raise httpx.ConnectError("refused", request=request)

    client = httpx.Client(base_url="http://api", transport=httpx.MockTransport(refuse))

    with pytest.raises(httpx.TransportError):
        HttpPipelineRepository(client).get("blood-cells")

"""Map API answers back to the repository contract the handlers rely on."""

import pytest

httpx = pytest.importorskip("httpx")

from mlops_workflows.artifacts.detection.detection_reference import (
    DetectionReference,
)
from mlops_workflows.repositories.execution_record import ExecutionStatus
from mlops_workflows.repositories.execution_repository import ExecutionNotFoundError
from mlops_workflows.repositories.pipeline_repository import PipelineNotFoundError
from worker.api_client import HttpExecutionRepository, HttpPipelineRepository


@pytest.fixture
def make_record(make_execution_record):
    """Build a queued blood-cell execution (shared builder, ``tests/conftest.py``)."""
    return make_execution_record


def answering(status_code: int) -> httpx.Client:
    """Return a client whose every request gets the same status."""
    return httpx.Client(
        base_url="http://api",
        transport=httpx.MockTransport(lambda request: httpx.Response(status_code)),
    )


def test_records_round_trip_through_the_api(local_apis, make_record):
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


def test_a_repeated_create_raises_file_exists(local_apis, make_record):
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


def test_an_invalid_transition_raises_value_error(local_apis, make_record):
    """Finishing an execution that never started is refused."""
    repository = HttpExecutionRepository(local_apis.execution_client)
    repository.create(make_record())

    with pytest.raises(ValueError):
        repository.mark_succeeded("exec01", ())


def test_a_queued_execution_can_be_failed(local_apis, make_record):
    repository = HttpExecutionRepository(local_apis.execution_client)
    repository.create(make_record())

    repository.mark_failed("exec01", "Not published")

    assert repository.get("exec01").status is ExecutionStatus.FAILED


def test_pipelines_are_read_and_missing_ones_raise_not_found(
    local_apis, make_pipeline_record
):
    record = make_pipeline_record()
    local_apis.pipelines.create(record)
    pipelines = HttpPipelineRepository(local_apis.pipeline_client)

    assert pipelines.get("blood-cells") == record
    with pytest.raises(PipelineNotFoundError):
        pipelines.get("people")


def test_each_repository_needs_its_own_service(local_apis, make_pipeline_record):
    """A repository wired to the other API gets 404, not a record (ADR 024)."""
    local_apis.pipelines.create(make_pipeline_record())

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

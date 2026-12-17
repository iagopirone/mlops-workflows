"""Exercise the Execution API in process, over JSON-file executions."""

import inspect
import json

import pytest

pytest.importorskip("fastapi")

from api.executions.app import create_execution_app
from mlops_workflows.repositories.execution_record import (
    ExecutionRecord,
    ExecutionStatus,
)


def post(client, url: str, model):
    return client.post(
        url,
        content=model.model_dump_json(),
        headers={"content-type": "application/json"},
    )


def patch(client, url: str, body: str):
    return client.patch(url, content=body, headers={"content-type": "application/json"})


@pytest.fixture
def client(local_apis):
    """The Execution API's client."""
    return local_apis.execution_client


@pytest.fixture
def execution(make_execution_record):
    """Build a queued blood-cell execution (shared builder, ``tests/conftest.py``)."""
    return make_execution_record


def test_a_strict_record_survives_the_round_trip(execution, client):
    """Keep dates and enums intact through JSON, despite strict models."""
    response = post(client, "/executions", execution())

    assert response.status_code == 201
    read = client.get("/executions/exec01")
    assert ExecutionRecord.model_validate_json(read.content) == execution()


def test_a_new_execution_must_be_queued(execution, client):
    record = execution(status=ExecutionStatus.RUNNING)

    assert post(client, "/executions", record).status_code == 409


def test_a_repeated_execution_id_is_a_conflict(execution, client):
    post(client, "/executions", execution())

    assert post(client, "/executions", execution()).status_code == 409


def test_start_succeeds_once_then_conflicts(execution, client):
    """Expose ``try_start``: one caller starts the execution."""
    post(client, "/executions", execution())

    first = patch(client, "/executions/exec01", '{"status": "running"}')
    second = patch(client, "/executions/exec01", '{"status": "running"}')

    assert (first.status_code, second.status_code) == (200, 409)
    assert first.json()["status"] == "running"


def test_success_keeps_the_outputs(execution, client, local_apis):
    post(client, "/executions", execution())
    patch(client, "/executions/exec01", '{"status": "running"}')
    body = (
        '{"status": "succeeded", "outputs": [{"type": "detection", '
        '"name": "detections", "location": "/out/d.json"}]}'
    )

    response = patch(client, "/executions/exec01", body)

    assert response.status_code == 200
    record = local_apis.executions.get("exec01")
    assert record.status is ExecutionStatus.SUCCEEDED
    assert [output.location for output in record.outputs] == ["/out/d.json"]


def test_failure_keeps_the_error(execution, client, local_apis):
    post(client, "/executions", execution())

    response = patch(
        client,
        "/executions/exec01",
        '{"status": "failed", "error": "Not published"}',
    )

    assert response.status_code == 200
    assert local_apis.executions.get("exec01").error == "Not published"


def test_an_invalid_transition_is_a_conflict(execution, client):
    """Refuse to finish an execution that never started."""
    post(client, "/executions", execution())
    body = '{"status": "succeeded", "outputs": []}'

    assert patch(client, "/executions/exec01", body).status_code == 409


@pytest.mark.parametrize(
    "body", ['{"status": "queued"}', '{"status": "failed"}', '{"status": "x"}']
)
def test_an_unknown_update_is_unprocessable(execution, client, body):
    post(client, "/executions", execution())

    assert patch(client, "/executions/exec01", body).status_code == 422


def test_an_unknown_execution_is_not_found(client):
    assert client.get("/executions/missing").status_code == 404
    response = patch(client, "/executions/missing", '{"status": "running"}')
    assert response.status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        '{"status": "running"}',
        '{"status": "succeeded", "outputs": []}',
        '{"status": "failed", "error": "x"}',
    ],
)
def test_an_unreadable_execution_is_not_changed(unreadable_execution_api, body):
    """A record stored in an old format is refused before any write.

    Otherwise the status would change and only the answer would fail: an
    execution started this way stayed ``running`` forever (17/12/2026).
    """
    repository, client = unreadable_execution_api

    response = patch(client, "/executions/exec01", body)

    assert response.status_code == 422
    assert repository.calls == ["get"]
    assert repository.status is ExecutionStatus.QUEUED


def test_the_execution_api_does_not_serve_pipelines(client, local_apis):
    """Pipeline registrations belong to the Pipeline API (ADR 024)."""
    app = create_execution_app(local_apis.executions)
    paths = {route.path for route in app.routes}

    assert not any(path.startswith("/pipelines") for path in paths)
    assert client.get("/pipelines/blood-cells").status_code == 404


def test_a_copy_of_another_pipeline_is_unprocessable(execution, client):
    """The copied definition must be the event's pipeline."""
    body = execution().model_dump(mode="json")
    body["pipeline"]["pipeline_id"] = "people"

    response = client.post(
        "/executions",
        content=json.dumps(body),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422
    assert "copied definition is 'people'" in response.text


def test_the_execution_api_depends_only_on_the_execution_repository():
    """It is created from the execution repository alone: it reads no
    pipeline registrations (the copy inside each record is enough)."""
    assert list(inspect.signature(create_execution_app).parameters) == ["executions"]

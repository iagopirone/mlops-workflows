"""Exercise the CRUD API in process, over local repositories."""

from datetime import UTC, datetime

import pytest

from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.repositories.execution_record import (
    ExecutionRecord,
    ExecutionStatus,
)
from mlops_workflows.repositories.pipeline_record import PipelineRecord

CONFIG = {
    "detector": {"model_path": "/models/best.onnx", "class_names": ["RBC"]},
    "counted_classes": ["RBC"],
}


def pipeline(**changes) -> PipelineRecord:
    return PipelineRecord(
        **{"pipeline_id": "blood-cells", "config": CONFIG, "active": True, **changes}
    )


def execution(**changes) -> ExecutionRecord:
    event = Event(
        pipeline_id="blood-cells",
        sensor_data=ImageReference(name="image", location="/data/in.png"),
        shop_id="shop01",
        sensor_id="cam01",
    )
    values = {
        "execution_id": "exec01",
        "event": SerializedEvent.from_event(event),
        "pipeline_config": CONFIG,
        "created_at": datetime(2026, 12, 14, 9, 0, tzinfo=UTC),
    }
    return ExecutionRecord(**{**values, **changes})


def post(client, url: str, model):
    return client.post(
        url,
        content=model.model_dump_json(),
        headers={"content-type": "application/json"},
    )


def patch(client, url: str, body: str):
    return client.patch(url, content=body, headers={"content-type": "application/json"})


# Pipelines -----------------------------------------------------------------


def test_a_registered_pipeline_can_be_read_back(local_api):
    """Create a registration and read it by id and in the list."""
    response = post(local_api.client, "/pipelines", pipeline())

    assert response.status_code == 201
    one = local_api.client.get("/pipelines/blood-cells")
    assert PipelineRecord.model_validate_json(one.content) == pipeline()
    assert local_api.client.get("/pipelines").json() == [pipeline().model_dump()]


def test_a_pipeline_without_code_is_refused(local_api):
    """Refuse an id that no builder can run."""
    response = post(local_api.client, "/pipelines", pipeline(pipeline_id="people"))

    assert response.status_code == 409
    assert "No pipeline builder" in response.text


def test_invalid_parameters_are_refused(local_api):
    """Validate the parameters with the pipeline's own settings model."""
    response = post(
        local_api.client, "/pipelines", pipeline(config={"detector": {}, "x": 1})
    )

    assert response.status_code == 422
    assert local_api.pipelines.records == {}


def test_a_repeated_registration_is_a_conflict(local_api):
    post(local_api.client, "/pipelines", pipeline())

    assert post(local_api.client, "/pipelines", pipeline()).status_code == 409


def test_update_replaces_the_parameters(local_api):
    """Replace the registration, keeping the id in the URL and the body equal."""
    post(local_api.client, "/pipelines", pipeline())
    changed = pipeline(config={**CONFIG, "counted_classes": None})

    response = local_api.client.put(
        "/pipelines/blood-cells",
        content=changed.model_dump_json(),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 200
    assert local_api.pipelines.get("blood-cells") == changed


def test_update_refuses_a_different_id_in_the_body(local_api):
    post(local_api.client, "/pipelines", pipeline())

    response = local_api.client.put(
        "/pipelines/other",
        content=pipeline().model_dump_json(),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 409


def test_delete_only_deactivates(local_api):
    """Keep the registration and its history; stop new executions."""
    post(local_api.client, "/pipelines", pipeline())

    response = local_api.client.delete("/pipelines/blood-cells")

    assert response.status_code == 200
    assert local_api.pipelines.get("blood-cells").active is False


def test_an_unknown_pipeline_is_not_found(local_api):
    assert local_api.client.get("/pipelines/people").status_code == 404
    assert local_api.client.delete("/pipelines/people").status_code == 404


def test_a_malformed_body_is_unprocessable(local_api):
    response = local_api.client.post(
        "/pipelines", content=b"{", headers={"content-type": "application/json"}
    )

    assert response.status_code == 422


# Executions ----------------------------------------------------------------


def test_a_strict_record_survives_the_round_trip(local_api):
    """Keep dates and enums intact through JSON, despite strict models."""
    response = post(local_api.client, "/executions", execution())

    assert response.status_code == 201
    read = local_api.client.get("/executions/exec01")
    assert ExecutionRecord.model_validate_json(read.content) == execution()


def test_a_new_execution_must_be_queued(local_api):
    record = execution(status=ExecutionStatus.RUNNING)

    assert post(local_api.client, "/executions", record).status_code == 409


def test_a_repeated_execution_id_is_a_conflict(local_api):
    post(local_api.client, "/executions", execution())

    assert post(local_api.client, "/executions", execution()).status_code == 409


def test_start_succeeds_once_then_conflicts(local_api):
    """Expose ``try_start``: one caller starts the execution."""
    post(local_api.client, "/executions", execution())

    first = patch(local_api.client, "/executions/exec01", '{"status": "running"}')
    second = patch(local_api.client, "/executions/exec01", '{"status": "running"}')

    assert (first.status_code, second.status_code) == (200, 409)
    assert first.json()["status"] == "running"


def test_success_keeps_the_outputs(local_api):
    post(local_api.client, "/executions", execution())
    patch(local_api.client, "/executions/exec01", '{"status": "running"}')
    body = (
        '{"status": "succeeded", "outputs": [{"type": "detection", '
        '"name": "detections", "location": "/out/d.json"}]}'
    )

    response = patch(local_api.client, "/executions/exec01", body)

    assert response.status_code == 200
    record = local_api.executions.get("exec01")
    assert record.status is ExecutionStatus.SUCCEEDED
    assert [output.location for output in record.outputs] == ["/out/d.json"]


def test_failure_keeps_the_error(local_api):
    post(local_api.client, "/executions", execution())

    response = patch(
        local_api.client,
        "/executions/exec01",
        '{"status": "failed", "error": "Not published"}',
    )

    assert response.status_code == 200
    assert local_api.executions.get("exec01").error == "Not published"


def test_an_invalid_transition_is_a_conflict(local_api):
    """Refuse to finish an execution that never started."""
    post(local_api.client, "/executions", execution())
    body = '{"status": "succeeded", "outputs": []}'

    assert patch(local_api.client, "/executions/exec01", body).status_code == 409


@pytest.mark.parametrize(
    "body", ['{"status": "queued"}', '{"status": "failed"}', '{"status": "x"}']
)
def test_an_unknown_update_is_unprocessable(local_api, body):
    post(local_api.client, "/executions", execution())

    assert patch(local_api.client, "/executions/exec01", body).status_code == 422


def test_an_unknown_execution_is_not_found(local_api):
    assert local_api.client.get("/executions/missing").status_code == 404
    response = patch(local_api.client, "/executions/missing", '{"status": "running"}')
    assert response.status_code == 404

"""Exercise the Pipeline API in process, over an in-memory repository."""

import pytest

pytest.importorskip("fastapi")

from api.pipelines.app import create_pipeline_app
from mlops_workflows.repositories.pipeline_record import PipelineRecord

CONFIG = {
    "detector": {"model_path": "/models/best.onnx", "class_names": ["RBC"]},
    "counted_classes": ["RBC"],
}


def pipeline(**changes) -> PipelineRecord:
    return PipelineRecord(
        **{"pipeline_id": "blood-cells", "config": CONFIG, "active": True, **changes}
    )


def post(client, url: str, model):
    return client.post(
        url,
        content=model.model_dump_json(),
        headers={"content-type": "application/json"},
    )


def test_a_registered_pipeline_can_be_read_back(local_apis):
    """Create a registration and read it by id and in the list."""
    client = local_apis.pipeline_client
    response = post(client, "/pipelines", pipeline())

    assert response.status_code == 201
    one = client.get("/pipelines/blood-cells")
    assert PipelineRecord.model_validate_json(one.content) == pipeline()
    assert client.get("/pipelines").json() == [pipeline().model_dump()]


def test_a_pipeline_without_code_is_refused(local_apis):
    """Refuse an id that no builder can run."""
    response = post(
        local_apis.pipeline_client, "/pipelines", pipeline(pipeline_id="people")
    )

    assert response.status_code == 409
    assert "No pipeline builder" in response.text


def test_invalid_parameters_are_refused(local_apis):
    """Validate the parameters with the pipeline's own settings model."""
    response = post(
        local_apis.pipeline_client,
        "/pipelines",
        pipeline(config={"detector": {}, "x": 1}),
    )

    assert response.status_code == 422
    assert local_apis.pipelines.records == {}


def test_a_repeated_registration_is_a_conflict(local_apis):
    post(local_apis.pipeline_client, "/pipelines", pipeline())

    response = post(local_apis.pipeline_client, "/pipelines", pipeline())
    assert response.status_code == 409


def test_update_replaces_the_parameters(local_apis):
    """Replace the registration, keeping the id in the URL and the body equal."""
    post(local_apis.pipeline_client, "/pipelines", pipeline())
    changed = pipeline(config={**CONFIG, "counted_classes": None})

    response = local_apis.pipeline_client.put(
        "/pipelines/blood-cells",
        content=changed.model_dump_json(),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 200
    assert local_apis.pipelines.get("blood-cells") == changed


def test_update_refuses_a_different_id_in_the_body(local_apis):
    post(local_apis.pipeline_client, "/pipelines", pipeline())

    response = local_apis.pipeline_client.put(
        "/pipelines/other",
        content=pipeline().model_dump_json(),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 409


def test_delete_only_deactivates(local_apis):
    """Keep the registration and its history; stop new executions."""
    post(local_apis.pipeline_client, "/pipelines", pipeline())

    response = local_apis.pipeline_client.delete("/pipelines/blood-cells")

    assert response.status_code == 200
    assert local_apis.pipelines.get("blood-cells").active is False


def test_an_unknown_pipeline_is_not_found(local_apis):
    assert local_apis.pipeline_client.get("/pipelines/people").status_code == 404
    assert local_apis.pipeline_client.delete("/pipelines/people").status_code == 404


def test_a_malformed_body_is_unprocessable(local_apis):
    response = local_apis.pipeline_client.post(
        "/pipelines", content=b"{", headers={"content-type": "application/json"}
    )

    assert response.status_code == 422


def test_the_pipeline_api_does_not_serve_executions(local_apis):
    """Executions belong to the Execution API (ADR 024)."""
    paths = {route.path for route in create_pipeline_app(local_apis.pipelines).routes}

    assert not any(path.startswith("/executions") for path in paths)
    assert local_apis.pipeline_client.get("/executions/exec01").status_code == 404

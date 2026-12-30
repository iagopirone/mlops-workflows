"""Exercise the Pipeline API in process, over an in-memory repository."""

import json
import subprocess
import sys

import pytest

pytest.importorskip("fastapi")

from api.pipelines.app import create_pipeline_app
from mlops_workflows.repositories.pipeline_record import PipelineRecord


def post(client, url: str, body: dict):
    return client.post(
        url, content=json.dumps(body), headers={"content-type": "application/json"}
    )


def put(client, url: str, body: dict):
    return client.put(
        url, content=json.dumps(body), headers={"content-type": "application/json"}
    )


def body_of(record: PipelineRecord) -> dict:
    return json.loads(record.model_dump_json())


def test_a_registered_pipeline_can_be_read_back(local_apis, make_pipeline_record):
    """Create a registration and read it by id and in the list."""
    client = local_apis.pipeline_client
    record = make_pipeline_record()

    response = post(client, "/pipelines", body_of(record))

    assert response.status_code == 201
    one = client.get("/pipelines/blood-cells")
    assert PipelineRecord.model_validate_json(one.content) == record
    assert client.get("/pipelines").json() == [body_of(record)]


def test_the_stored_definition_keeps_the_defaults(local_apis, make_pipeline_record):
    """Store the configuration as validated, defaults included, so the copy
    taken by an execution does not depend on later code defaults."""
    post(local_apis.pipeline_client, "/pipelines", body_of(make_pipeline_record()))

    stored = local_apis.pipeline_client.get("/pipelines/blood-cells").json()
    detect = stored["steps"][0]["component"]
    assert detect["confidence_threshold"] == 0.25
    assert detect["iou_threshold"] == 0.5


def test_any_pipeline_id_can_reuse_the_same_components(
    local_apis, make_pipeline_record
):
    """Two registrations, same components, different detector settings."""
    client = local_apis.pipeline_client
    strict = body_of(make_pipeline_record(pipeline_id="blood-cells-strict"))
    strict["steps"][0]["component"]["confidence_threshold"] = 0.5

    assert (
        post(client, "/pipelines", body_of(make_pipeline_record())).status_code == 201
    )
    assert post(client, "/pipelines", strict).status_code == 201
    assert [record["pipeline_id"] for record in client.get("/pipelines").json()] == [
        "blood-cells",
        "blood-cells-strict",
    ]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda steps: steps[0]["component"].update(type="sam"), "sam"),
        (
            lambda steps: steps[0]["component"].update(confidence_treshold=0.5),
            "confidence_treshold",
        ),
        (
            lambda steps: steps[2].update(inputs=["visualize.annotated_image"]),
            "must be 'detection'",
        ),
        (lambda steps: steps[2].update(inputs=["detect.boxes"]), "no step writes"),
        (lambda steps: steps[1].update(inputs=["event.sensor_data"]), "expects"),
        (lambda steps: steps[0].update(depends_on=["count"]), "Circular dependency"),
        (lambda steps: steps[2].update(step_name="visualize"), "Duplicated"),
    ],
    ids=[
        "unknown-type",
        "misspelled-setting",
        "wrong-input-type",
        "unknown-source",
        "wrong-input-count",
        "cycle",
        "duplicate-name",
    ],
)
def test_an_invalid_definition_is_refused(
    local_apis, make_pipeline_record, change, message
):
    """Validate the whole definition before storing anything."""
    body = body_of(make_pipeline_record())
    change(body["steps"])

    response = post(local_apis.pipeline_client, "/pipelines", body)

    assert response.status_code == 422
    assert message in response.text
    assert local_apis.pipelines.records == {}


@pytest.mark.parametrize("steps", [21, 1200])
def test_an_oversized_definition_is_unprocessable(
    local_apis, make_pipeline_record, steps
):
    """Too many steps is a 422, never a server error (1200 steps declared
    from last to first used to exhaust the recursion of the cycle check)."""
    body = body_of(make_pipeline_record())
    detect = body["steps"][0]
    chain = [
        {
            "step_name": f"s{index}",
            "component": {"type": "class_counting", "classes": None},
            "inputs": ["detect.detections"],
            "depends_on": [f"s{index - 1}" if index > 1 else "detect"],
        }
        for index in range(1, steps)
    ]
    body["steps"] = [*reversed(chain), detect]

    response = post(local_apis.pipeline_client, "/pipelines", body)

    assert response.status_code == 422
    assert "at most 20 items" in response.text
    assert local_apis.pipelines.records == {}


def test_a_repeated_registration_is_a_conflict(local_apis, make_pipeline_record):
    post(local_apis.pipeline_client, "/pipelines", body_of(make_pipeline_record()))

    response = post(
        local_apis.pipeline_client, "/pipelines", body_of(make_pipeline_record())
    )
    assert response.status_code == 409


def test_update_replaces_the_definition(local_apis, make_pipeline_record):
    """Replace the registration, keeping the id in the URL and the body equal."""
    post(local_apis.pipeline_client, "/pipelines", body_of(make_pipeline_record()))
    changed = body_of(make_pipeline_record())
    changed["steps"][2]["component"]["classes"] = None

    response = put(local_apis.pipeline_client, "/pipelines/blood-cells", changed)

    assert response.status_code == 200
    stored = local_apis.pipelines.get("blood-cells")
    assert stored == PipelineRecord.model_validate_json(json.dumps(changed))


def test_update_validates_the_complete_resulting_definition(
    local_apis, make_pipeline_record
):
    """An update that breaks the wiring is refused and changes nothing."""
    original = make_pipeline_record()
    post(local_apis.pipeline_client, "/pipelines", body_of(original))
    broken = body_of(original)
    del broken["steps"][0]  # visualize and count now read a missing step

    response = put(local_apis.pipeline_client, "/pipelines/blood-cells", broken)

    assert response.status_code == 422
    assert local_apis.pipelines.get("blood-cells") == original


def test_update_refuses_a_different_id_in_the_body(local_apis, make_pipeline_record):
    post(local_apis.pipeline_client, "/pipelines", body_of(make_pipeline_record()))

    response = put(
        local_apis.pipeline_client, "/pipelines/other", body_of(make_pipeline_record())
    )

    assert response.status_code == 409


def test_delete_only_deactivates(local_apis, make_pipeline_record):
    """Keep the registration and its history; stop new executions."""
    post(local_apis.pipeline_client, "/pipelines", body_of(make_pipeline_record()))

    response = local_apis.pipeline_client.delete("/pipelines/blood-cells")

    assert response.status_code == 200
    stored = local_apis.pipelines.get("blood-cells")
    assert stored == make_pipeline_record(active=False)


def test_delete_validates_the_resulting_record(local_apis, make_pipeline_record):
    """The deactivated record is validated again, not copied unchecked: a
    stored record that is no longer valid is refused and left untouched."""
    valid = make_pipeline_record()
    stale = PipelineRecord.model_construct(
        pipeline_id="blood-cells", steps=valid.steps[1:], active=True
    )
    local_apis.pipelines.records["blood-cells"] = stale

    response = local_apis.pipeline_client.delete("/pipelines/blood-cells")

    assert response.status_code == 422
    assert local_apis.pipelines.records["blood-cells"] is stale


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


def test_the_pipeline_api_imports_no_vision_or_inference_library():
    """Validating definitions needs neither OpenCV nor ONNX Runtime: a fresh
    process that imports the app has loaded neither."""
    code = (
        "import sys, api.pipelines.app; "
        "print(sorted({'cv2', 'onnxruntime', 'numpy'} & set(sys.modules)))"
    )

    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )

    assert result.stdout.strip() == "[]"

"""Run registration -> event -> execution -> ``build_pipeline`` -> runner.

Every pipeline here is only data: it is registered through the Pipeline
API, read back and built by the generic ``build_pipeline``, with no Python
code per pipeline. The pipelines combine the same three component types in
different ways, including one type used by several steps. Only the
detector is fake: its factory filters the fixed detections by the
configured confidence threshold, so a configuration difference shows in
the results. No model is loaded.
"""

import json
from functools import partial

import pytest

pytest.importorskip("fastapi")

from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.components.object_detection.object_detection_component import (
    ObjectDetectionComponent,
)
from mlops_workflows.event.event import Event
from mlops_workflows.execution.execution import Execution
from mlops_workflows.repositories.pipeline_record import PipelineRecord
from mlops_workflows.workflow_runner.workflow_runner import WorkflowRunner
from worker.pipeline_factory import FACTORIES, build_pipeline

SENSOR = "event.sensor_data"


def detect(name: str = "detect", threshold: float = 0.25) -> dict:
    return {
        "step_name": name,
        "component": {
            "type": "yolo_object_detection",
            "model_path": "/models/best.onnx",
            "confidence_threshold": threshold,
        },
        "inputs": [SENSOR],
    }


def visualize(source: str = "detect") -> dict:
    return {
        "step_name": "visualize",
        "component": {"type": "detection_visualization"},
        "inputs": [SENSOR, f"{source}.detections"],
    }


def count(name: str = "count", source: str = "detect", classes=None) -> dict:
    return {
        "step_name": name,
        "component": {"type": "class_counting", "classes": classes},
        "inputs": [f"{source}.detections"],
    }


DEFINITIONS = {
    "detection-only": [detect()],
    "detection-and-count": [detect(), count()],
    "blood-cells": [detect(), visualize(), count()],
    "two-counts": [
        detect(),
        count("count_all"),
        count("count_rbc", classes=["RBC"]),
    ],
    "two-detectors": [
        detect("detect_loose", 0.25),
        detect("detect_strict", 0.5),
        count("count_loose", "detect_loose"),
        count("count_strict", "detect_strict"),
    ],
}


@pytest.fixture
def factory(fake_detector_class):
    """Build pipelines with the real factories and a fake, thresholded detector."""

    def detection(spec, outputs):
        base = fake_detector_class().detections
        kept = [
            item
            for item in base
            if item.conf is None or item.conf > spec.confidence_threshold
        ]
        return ObjectDetectionComponent(fake_detector_class(kept), *outputs)

    return partial(
        build_pipeline,
        factories={**FACTORIES, "yolo_object_detection": detection},
    )


def register(local_apis, pipeline_id: str, steps: list[dict]) -> PipelineRecord:
    """Register through the Pipeline API and read the stored definition back."""
    client = local_apis.pipeline_client
    response = client.post(
        "/pipelines",
        content=json.dumps({"pipeline_id": pipeline_id, "steps": steps}),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 201, response.text
    return PipelineRecord.model_validate_json(
        client.get(f"/pipelines/{pipeline_id}").content
    )


def run(factory, definition, image: ImageReference, root, sensor="sensor01"):
    event = Event(
        pipeline_id=definition.pipeline_id,
        sensor_data=image,
        shop_id="shop01",
        sensor_id=sensor,
    )
    execution = Execution.start(event, root / "outputs")
    pipeline = factory(definition, execution)
    WorkflowRunner().run(pipeline)
    return execution, pipeline


def read(execution: Execution, file_name: str):
    return json.loads((execution.output_path / file_name).read_text("utf-8"))


@pytest.mark.parametrize(
    ("pipeline_id", "files"),
    [
        ("detection-only", ["detect.detections.json"]),
        (
            "detection-and-count",
            ["count.counts.json", "detect.detections.json"],
        ),
        (
            "blood-cells",
            [
                "count.counts.json",
                "detect.detections.json",
                "visualize.annotated.png",
            ],
        ),
        (
            "two-counts",
            [
                "count_all.counts.json",
                "count_rbc.counts.json",
                "detect.detections.json",
            ],
        ),
        (
            "two-detectors",
            [
                "count_loose.counts.json",
                "count_strict.counts.json",
                "detect_loose.detections.json",
                "detect_strict.detections.json",
            ],
        ),
    ],
)
def test_each_registered_combination_runs_without_pipeline_code(
    local_apis, factory, tmp_path, save_image, pipeline_id, files
):
    """Register, build and run each combination; every step writes its file."""
    definition = register(local_apis, pipeline_id, DEFINITIONS[pipeline_id])

    execution, pipeline = run(factory, definition, save_image(tmp_path), tmp_path)

    assert sorted(path.name for path in execution.output_path.iterdir()) == files
    assert [step.step_name for step in pipeline.steps] == [
        step["step_name"] for step in DEFINITIONS[pipeline_id]
    ]


def test_dependencies_come_from_the_connections(
    local_apis, factory, tmp_path, save_image
):
    """Each step depends on the steps whose outputs it reads."""
    definition = register(local_apis, "blood-cells", DEFINITIONS["blood-cells"])

    _, pipeline = run(factory, definition, save_image(tmp_path), tmp_path)

    assert {step.step_name: step.depends_on for step in pipeline.steps} == {
        "detect": (),
        "visualize": ("detect",),
        "count": ("detect",),
    }


def test_one_component_type_in_two_steps_keeps_each_configuration(
    local_apis, factory, tmp_path, save_image
):
    """Two counting steps over the same detections, with different classes."""
    definition = register(local_apis, "two-counts", DEFINITIONS["two-counts"])

    execution, _ = run(factory, definition, save_image(tmp_path), tmp_path)

    every_class = read(execution, "count_all.counts.json")
    only_rbc = read(execution, "count_rbc.counts.json")
    assert every_class["counts"] == {"RBC": 2, "WBC": 1, "Bacteria": 1}
    assert only_rbc["counts"] == {"RBC": 2}
    assert only_rbc["detection_count"] == 4


def test_two_detection_steps_apply_their_own_thresholds(
    local_apis, factory, tmp_path, save_image
):
    """Same component type, same input, different configuration."""
    definition = register(local_apis, "two-detectors", DEFINITIONS["two-detectors"])

    execution, _ = run(factory, definition, save_image(tmp_path), tmp_path)

    loose = read(execution, "detect_loose.detections.json")
    strict = read(execution, "detect_strict.detections.json")
    assert (len(loose), len(strict)) == (4, 3)
    assert read(execution, "count_strict.counts.json")["detection_count"] == 3


def test_two_pipelines_with_the_same_components_differ_only_in_configuration(
    local_apis, factory, tmp_path, save_image
):
    """The leader's example: same steps, other detector settings, other id."""
    default = register(local_apis, "blood-cells", DEFINITIONS["blood-cells"])
    strict = register(
        local_apis,
        "blood-cells-strict",
        [detect(threshold=0.5), visualize(), count()],
    )
    image = save_image(tmp_path)

    first, _ = run(factory, default, image, tmp_path)
    second, _ = run(factory, strict, image, tmp_path)

    assert read(first, "count.counts.json")["detection_count"] == 4
    assert read(second, "count.counts.json")["detection_count"] == 3


def test_the_declaration_order_does_not_matter(
    local_apis, factory, tmp_path, save_image
):
    """Steps declared consumers first are wired and run like the original."""
    steps = list(reversed(DEFINITIONS["blood-cells"]))
    definition = register(local_apis, "blood-cells-reversed", steps)
    image = save_image(tmp_path)

    execution, pipeline = run(factory, definition, image, tmp_path)

    by_name = {step.step_name: step for step in pipeline.steps}
    detections = by_name["detect"].output_artifacts[0]
    assert by_name["visualize"].input_artifacts == (image, detections)
    assert by_name["count"].input_artifacts == (detections,)
    assert read(execution, "count.counts.json")["detection_count"] == 4


def test_two_executions_keep_their_own_results(
    local_apis, factory, tmp_path, save_image
):
    """Run the same definition twice; each execution has its own directory."""
    definition = register(local_apis, "blood-cells", DEFINITIONS["blood-cells"])
    image = save_image(tmp_path)

    first, _ = run(factory, definition, image, tmp_path)
    first_bytes = (first.output_path / "detect.detections.json").read_bytes()
    second, _ = run(factory, definition, image, tmp_path)

    assert first.output_path != second.output_path
    assert (first.output_path / "detect.detections.json").read_bytes() == first_bytes
    assert first.output_path.parent == tmp_path / "outputs" / "shop01" / "sensor01"


def test_each_sensor_gets_its_own_image(local_apis, factory, tmp_path, save_image):
    """Feed each event's own sensor data to the steps that read it."""
    definition = register(local_apis, "blood-cells", DEFINITIONS["blood-cells"])
    first_image = save_image(tmp_path, "first.png")
    second_image = save_image(tmp_path, "second.png")

    _, first = run(factory, definition, first_image, tmp_path, "sensor01")
    _, second = run(factory, definition, second_image, tmp_path, "sensor02")

    assert first.steps[0].input_artifacts == (first_image,)
    assert second.steps[0].input_artifacts == (second_image,)
    assert first.inputs == (first_image,)

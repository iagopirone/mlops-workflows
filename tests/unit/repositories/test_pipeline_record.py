"""Validate declarative pipeline definitions without creating components."""

import json

import pytest
from pydantic import ValidationError

from mlops_workflows.repositories.pipeline_record import MAX_STEPS, PipelineRecord

SENSOR = "event.sensor_data"


def step(name, component_type, inputs, **extra) -> dict:
    component = {"type": component_type}
    if component_type == "yolo_object_detection":
        component["model_path"] = "/models/best.onnx"
    return {"step_name": name, "component": component, "inputs": inputs, **extra}


def definition(*steps, pipeline_id="p1") -> PipelineRecord:
    return PipelineRecord.model_validate_json(
        json.dumps({"pipeline_id": pipeline_id, "steps": list(steps)})
    )


DETECT = step("detect", "yolo_object_detection", [SENSOR])
VISUALIZE = step("visualize", "detection_visualization", [SENSOR, "detect.detections"])
COUNT = step("count", "class_counting", ["detect.detections"])


def test_a_valid_definition_keeps_its_steps_in_order():
    record = definition(DETECT, VISUALIZE, COUNT)

    assert [s.step_name for s in record.steps] == ["detect", "visualize", "count"]
    assert record.active is True
    assert record.sensor_data_type == "image"


def test_steps_may_be_declared_in_any_order():
    record = definition(COUNT, VISUALIZE, DETECT)

    assert {s.step_name: s.dependencies for s in record.steps} == {
        "count": ("detect",),
        "visualize": ("detect",),
        "detect": (),
    }


def test_dependencies_add_the_explicit_ones_after_the_producers():
    record = definition(DETECT, VISUALIZE, {**COUNT, "depends_on": ["visualize"]})

    assert record.steps[2].dependencies == ("detect", "visualize")


def test_the_same_component_type_may_appear_in_several_steps():
    record = definition(
        DETECT,
        step("count_all", "class_counting", ["detect.detections"]),
        step("count_rbc", "class_counting", ["detect.detections"]),
    )

    assert len(record.steps) == 3


def test_the_json_round_trip_keeps_the_record():
    record = definition(DETECT, VISUALIZE, COUNT)

    assert PipelineRecord.model_validate_json(record.model_dump_json()) == record


@pytest.mark.parametrize(
    ("steps", "message"),
    [
        ([DETECT, DETECT], "Duplicated step names: detect"),
        ([DETECT, step("count", "class_counting", ["detect.boxes"])], "no step writes"),
        (
            [DETECT, step("count", "class_counting", ["other.detections"])],
            "no step writes",
        ),
        (
            [DETECT, step("count", "class_counting", [SENSOR])],
            "different types for 'event.sensor_data': \\['detection', 'image'\\]",
        ),
        (
            [
                DETECT,
                VISUALIZE,
                step("count", "class_counting", ["visualize.annotated_image"]),
            ],
            "must be 'detection', but 'visualize.annotated_image' is 'image'",
        ),
        ([DETECT, step("count", "class_counting", [])], "gives 0 inputs"),
        (
            [DETECT, {**COUNT, "depends_on": ["ghost"]}],
            "Dependencies outside the pipeline: count -> ghost",
        ),
        (
            [{**DETECT, "depends_on": ["count"]}, COUNT],
            "Circular dependency",
        ),
        (
            [step("count", "class_counting", ["count.class_counts"])],
            "input 0 must be 'detection', but 'count.class_counts' is 'class_count'",
        ),
        (
            [
                {**COUNT, "inputs": ["detect.detections"]},
                step("detect", "yolo_object_detection", ["count.class_counts"]),
            ],
            "input 0 must be 'image'",
        ),
        ([step("count", "class_counting", ["x.y"])], "no step writes"),
        ([{**DETECT, "depends_on": ["detect"]}], "depends on itself"),
        ([{**DETECT, "depends_on": ["a", "a"]}], "more than once"),
    ],
)
def test_inconsistent_definitions_are_refused(steps, message):
    with pytest.raises(ValidationError, match=message):
        definition(*steps)


@pytest.mark.parametrize(
    "changes",
    [
        {"component": {"type": "sam"}},
        {"component": {"type": "class_counting", "classes": ["RBC", "RBC"]}},
        {"component": {"type": "class_counting", "colour": "red"}},
        {"step_name": "a.b"},
        {"step_name": "../x"},
        {"inputs": ["detect"]},
        {"unknown": 1},
    ],
)
def test_types_configurations_and_names_are_validated_by_pydantic(changes):
    with pytest.raises(ValidationError):
        definition(DETECT, {**COUNT, **changes})


@pytest.mark.parametrize(
    "body",
    [
        {"pipeline_id": " ", "steps": [DETECT]},
        {"pipeline_id": "p1", "steps": []},
        {"pipeline_id": "p1", "steps": [DETECT], "config": {}},
    ],
)
def test_the_record_fields_are_validated(body):
    with pytest.raises(ValidationError):
        PipelineRecord.model_validate_json(json.dumps(body))


def counts(number: int) -> list[dict]:
    """Return ``number`` counting steps, each reading the detection."""
    return [
        step(f"count{index}", "class_counting", ["detect.detections"])
        for index in range(number)
    ]


def test_a_definition_may_have_up_to_the_maximum_of_steps():
    record = definition(DETECT, *counts(MAX_STEPS - 1))

    assert len(record.steps) == MAX_STEPS == 20


def test_a_definition_with_more_steps_is_refused():
    with pytest.raises(ValidationError, match="at most 20 items"):
        definition(DETECT, *counts(MAX_STEPS))


def test_a_long_chain_is_refused_by_size_before_the_graph_checks():
    """1200 steps declared from last to first used to exhaust the recursion
    of the cycle check (``RecursionError``, not a validation error)."""
    chain = [DETECT] + [
        step(f"s{index}", "class_counting", ["detect.detections"])
        | {"depends_on": [f"s{index - 1}"] if index > 1 else ["detect"]}
        for index in range(1, 1200)
    ]

    with pytest.raises(ValidationError, match="at most 20 items"):
        definition(*reversed(chain))

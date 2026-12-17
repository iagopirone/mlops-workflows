"""Describe component types, their configuration and their ports."""

import json

import pytest
from pydantic import TypeAdapter, ValidationError

from mlops_workflows.pipelines.component_specs import (
    ClassCountingSpec,
    ComponentSpec,
    DetectionVisualizationSpec,
    YoloObjectDetectionSpec,
)

SPEC = TypeAdapter(ComponentSpec)


def parse(config: dict):
    return SPEC.validate_json(json.dumps(config))


def test_the_type_selects_the_spec():
    assert isinstance(
        parse({"type": "yolo_object_detection", "model_path": "m.onnx"}),
        YoloObjectDetectionSpec,
    )
    assert isinstance(
        parse({"type": "detection_visualization"}), DetectionVisualizationSpec
    )
    assert isinstance(parse({"type": "class_counting"}), ClassCountingSpec)


def test_defaults_are_filled_and_dumped():
    spec = parse({"type": "yolo_object_detection", "model_path": "m.onnx"})

    assert spec.model_dump() == {
        "type": "yolo_object_detection",
        "model_path": "m.onnx",
        "class_names": None,
        "confidence_threshold": 0.25,
        "iou_threshold": 0.5,
    }
    assert parse({"type": "class_counting"}).classes is None


def test_each_spec_declares_its_ports():
    assert YoloObjectDetectionSpec.inputs == ("image",)
    assert [tuple(slot) for slot in YoloObjectDetectionSpec.outputs] == [
        ("detections", "detection", "detections.json")
    ]
    assert DetectionVisualizationSpec.inputs == ("image", "detection")
    assert ClassCountingSpec.inputs == ("detection",)


@pytest.mark.parametrize(
    "config",
    [
        {"type": "unknown"},
        {"model_path": "m.onnx"},
        {"type": "yolo_object_detection"},
        {"type": "yolo_object_detection", "model_path": "m.onnx", "x": 1},
        {
            "type": "yolo_object_detection",
            "model_path": "m.onnx",
            "confidence_threshold": 2,
        },
        {
            "type": "yolo_object_detection",
            "model_path": "m.onnx",
            "confidence_threshold": "0.5",
        },
        {"type": "detection_visualization", "color": "red"},
        {"type": "class_counting", "classes": ["RBC", "RBC"]},
        {"type": "class_counting", "classes": "RBC"},
    ],
)
def test_invalid_configurations_are_refused(config):
    with pytest.raises(ValidationError):
        parse(config)


def test_the_detector_config_drops_the_type_tag():
    spec = parse(
        {"type": "yolo_object_detection", "model_path": "m.onnx", "class_names": ["a"]}
    )

    assert "type" not in spec.detector_config().model_dump()
    assert spec.detector_config().class_names == ["a"]

"""Validate the YOLO settings strictly, without loading a model."""

import pytest
from pydantic import ValidationError

from mlops_workflows.components.object_detection.detectors import yolo_detector
from mlops_workflows.components.object_detection.detectors.yolo_detector_config import (
    YoloDetectorConfig,
)


def test_the_detector_module_still_exports_the_config():
    """Existing imports from ``yolo_detector`` keep working after the move."""
    assert yolo_detector.YoloDetectorConfig is YoloDetectorConfig


def test_the_usual_values_are_accepted():
    """The forms used by the tests, examples and experiments stay valid."""
    config = YoloDetectorConfig(
        model_path="best.onnx",
        class_names=["RBC", "WBC"],
        confidence_threshold=0.4,
        iou_threshold=0.5,
    )

    assert config.class_names == ["RBC", "WBC"]


def test_an_integer_threshold_is_accepted_as_a_float():
    """Strict mode still takes ``1`` or ``0`` for a float field."""
    assert (
        YoloDetectorConfig(
            model_path="m.onnx", confidence_threshold=1
        ).confidence_threshold
        == 1.0
    )


def test_a_misspelled_setting_is_refused():
    """Before ADR 025 an unknown field was ignored, silently keeping the default."""
    with pytest.raises(ValidationError, match="confidence_treshold"):
        YoloDetectorConfig(model_path="m.onnx", confidence_treshold=0.5)


@pytest.mark.parametrize(
    "changes",
    [
        {"confidence_threshold": "0.5"},
        {"class_names": ("RBC",)},
        {"model_path": 1},
    ],
)
def test_values_are_not_coerced(changes):
    with pytest.raises(ValidationError):
        YoloDetectorConfig(**{"model_path": "m.onnx", **changes})


def test_a_json_configuration_is_accepted():
    config = YoloDetectorConfig.model_validate_json(
        '{"model_path": "m.onnx", "class_names": ["a"], "confidence_threshold": 1}'
    )

    assert (config.class_names, config.confidence_threshold) == (["a"], 1.0)

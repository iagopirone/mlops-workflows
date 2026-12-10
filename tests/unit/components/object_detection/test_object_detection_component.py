"""Test the object detection component."""

from types import SimpleNamespace

import numpy as np
import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.detection.detection_reference import (
    DetectionReference,
)
from mlops_workflows.artifacts.image.image_content import ImageContent
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.components.object_detection.object_detection_component import (
    ObjectDetectionComponent,
)
from mlops_workflows.components.object_detection.object_detector import ObjectDetector


class FakeDetector(ObjectDetector):
    """Simulate object detection without loading a real model."""

    def __init__(self, detections: list[Detection]):
        self.detections = detections
        self.received_image = None

    def detect(self, image: np.ndarray) -> list[Detection]:
        """Return predefined detections."""
        self.received_image = image
        return self.detections


def test_prepare_loads_image_content_from_reference(tmp_path, monkeypatch):
    """Ensure prepare returns the content loaded from the artifact reference."""
    content = ImageContent(data=np.zeros((100, 200, 3), dtype=np.uint8))

    reference = ImageReference(
        name="test_image",
        location=str(tmp_path / "image.jpg"),
    )

    monkeypatch.setattr(ImageReference, "materialize", lambda self: content)

    output_reference = DetectionReference(
        name="detections",
        location=str(tmp_path / "detections.json"),
    )

    component = ObjectDetectionComponent(
        detector=FakeDetector([]),
        output_reference=output_reference,
    )

    prepared = component.prepare([reference])

    assert prepared is content


def test_declares_inputs_and_outputs(tmp_path):
    """Expose one ImageReference input and the detection output."""
    output_reference = DetectionReference(
        name="detections",
        location=str(tmp_path / "detections.json"),
    )
    component = ObjectDetectionComponent(FakeDetector([]), output_reference)

    assert component.input_types == (ImageReference,)
    assert component.output_artifacts == (output_reference,)


def test_constructor_rejects_invalid_dependencies(tmp_path):
    """Require an ObjectDetector and a DetectionReference."""
    output_reference = DetectionReference(
        name="detections",
        location=str(tmp_path / "detections.json"),
    )
    image_reference = ImageReference(name="image", location=str(tmp_path / "a.png"))

    with pytest.raises(ValidationError):
        ObjectDetectionComponent(SimpleNamespace(detect=None), output_reference)

    with pytest.raises(ValidationError):
        ObjectDetectionComponent(FakeDetector([]), image_reference)


def test_execute_saves_detections_and_returns_reference(tmp_path):
    """Ensure execute saves detections and returns an artifact reference."""
    image = np.zeros((100, 200, 3), dtype=np.uint8)

    detections = [
        Detection(
            cls="person",
            conf=0.95,
            box=[10, 20, 100, 90],
        )
    ]

    detector = FakeDetector(detections)

    output_reference = DetectionReference(
        name="detections",
        location=str(tmp_path / "detections.json"),
    )

    component = ObjectDetectionComponent(
        detector=detector,
        output_reference=output_reference,
    )

    result = component.execute(ImageContent(data=image))

    assert detector.received_image is image
    assert result == [output_reference]
    assert (tmp_path / "detections.json").is_file()

    restored = output_reference.materialize()

    assert restored.data == detections


def test_execute_handles_empty_detections(tmp_path):
    """Ensure an image without detections produces a valid artifact."""
    image = np.zeros((100, 200, 3), dtype=np.uint8)

    output_reference = DetectionReference(
        name="empty_detections",
        location=str(tmp_path / "empty.json"),
    )

    component = ObjectDetectionComponent(
        detector=FakeDetector([]),
        output_reference=output_reference,
    )

    result = component.execute(ImageContent(data=image))

    assert result == [output_reference]
    assert output_reference.materialize().data == []


def test_prepare_rejects_empty_artifact_list(tmp_path):
    """Ensure prepare requires exactly one input artifact."""
    output_reference = DetectionReference(
        name="detections",
        location=str(tmp_path / "detections.json"),
    )

    component = ObjectDetectionComponent(
        detector=FakeDetector([]),
        output_reference=output_reference,
    )

    with pytest.raises(ValidationError):
        component.prepare([])


def test_prepare_rejects_wrong_artifact_type(tmp_path):
    """Ensure prepare rejects non-image artifacts."""
    reference = DetectionReference(
        name="other_detections",
        location=str(tmp_path / "other.json"),
    )

    output_reference = DetectionReference(
        name="detections",
        location=str(tmp_path / "detections.json"),
    )

    component = ObjectDetectionComponent(
        detector=FakeDetector([]),
        output_reference=output_reference,
    )

    with pytest.raises(ValidationError):
        component.prepare([reference])


def test_execute_rejects_invalid_prepared_data(tmp_path):
    """Ensure execute rejects data that is not an ImageContent."""
    output_reference = DetectionReference(
        name="detections",
        location=str(tmp_path / "detections.json"),
    )

    component = ObjectDetectionComponent(
        detector=FakeDetector([]),
        output_reference=output_reference,
    )

    with pytest.raises(ValidationError):
        component.execute("invalid image")

    with pytest.raises(ValidationError):
        component.execute(np.zeros((10, 10, 3), dtype=np.uint8))

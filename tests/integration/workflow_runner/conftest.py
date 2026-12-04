"""Shared helpers for the detection flows run by the ``WorkflowRunner``.

The test modules run with ``--import-mode=importlib`` and cannot import this
file, so the helpers are exposed as fixtures that return them.
"""

import numpy as np
import pytest

from mlops_workflows.artifacts.class_count.class_count_reference import (
    ClassCountReference,
)
from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
from mlops_workflows.artifacts.image.image_content import ImageContent
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.components.class_counting.class_counting_component import (
    ClassCountingComponent,
)
from mlops_workflows.components.detection_visualization.detection_visualization_component import (
    DetectionVisualizationComponent,
)
from mlops_workflows.components.object_detection.object_detection_component import (
    ObjectDetectionComponent,
)
from mlops_workflows.components.object_detection.object_detector import ObjectDetector
from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step

OUTPUT_FILES = ("detections.json", "annotated.png", "counts.json")
COUNTED_CLASSES = ["RBC", "WBC", "Platelets"]


class FakeDetector(ObjectDetector):
    """Return predefined detections, one of them without confidence."""

    def __init__(self, detections: list[Detection] | None = None):
        self.detections = (
            detections
            if detections is not None
            else [
                Detection(cls="RBC", conf=0.9, box=[2.0, 2.0, 20.0, 20.0]),
                Detection(cls="RBC", conf=0.4, box=[24.0, 24.0, 40.0, 40.0]),
                Detection(cls="WBC", conf=None, box=[30.0, 5.0, 60.0, 30.0]),
                Detection(cls="Bacteria", conf=0.7, box=[5.0, 40.0, 15.0, 60.0]),
            ]
        )

    def detect(self, image: np.ndarray) -> list[Detection]:
        return list(self.detections)


def _save_image(directory, file_name: str = "image.png") -> ImageReference:
    """Save a small patterned image and return its reference."""
    image = np.zeros((64, 64, 3), dtype=np.uint8)
    image[10:50, 10:50] = (40, 80, 160)
    reference = ImageReference(name="image", location=str(directory / file_name))
    ImageContent(data=image).dematerialize(reference)
    return reference


def _build_pipeline(
    directory,
    image: ImageReference | None = None,
    detector: ObjectDetector | None = None,
    count_output: ClassCountReference | None = None,
) -> Pipeline:
    """Build detect -> (visualize, count) with outputs in ``directory``."""
    image = image or _save_image(directory)
    detections = DetectionReference(
        name="detections", location=str(directory / "detections.json")
    )
    annotated = ImageReference(
        name="annotated_image", location=str(directory / "annotated.png")
    )
    counts = ClassCountReference(
        name="class_counts", location=str(directory / "counts.json")
    )

    return Pipeline(
        pipeline_id="blood-cells",
        steps=(
            Step(
                step_name="detect",
                component=ObjectDetectionComponent(
                    detector or FakeDetector(), detections
                ),
                input_artifacts=(image,),
                output_artifacts=(detections,),
            ),
            Step(
                step_name="visualize",
                component=DetectionVisualizationComponent(annotated),
                depends_on=("detect",),
                input_artifacts=(image, detections),
                output_artifacts=(annotated,),
            ),
            Step(
                step_name="count",
                component=ClassCountingComponent(
                    COUNTED_CLASSES, count_output or counts
                ),
                depends_on=("detect",),
                input_artifacts=(detections,),
                output_artifacts=(counts,),
            ),
        ),
    )


@pytest.fixture
def save_image():
    """Return the helper that saves the patterned input image."""
    return _save_image


@pytest.fixture
def build_detection_pipeline():
    """Return the builder of the detect -> (visualize, count) pipeline."""
    return _build_pipeline


@pytest.fixture
def fake_detector_class():
    """Return the fake detector class, to build custom detections."""
    return FakeDetector


@pytest.fixture
def output_files():
    """Return the file names written by the detection pipeline."""
    return OUTPUT_FILES

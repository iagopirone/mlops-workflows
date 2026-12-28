"""Run detect -> (visualize, count) with the real YOLO ONNX model.

Optional: skipped unless ``DETECTION_MODEL_PATH`` and ``DETECTION_IMAGE_PATH``
point to local files. The detector runs on CPU and nothing is downloaded.
"""

import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from mlops_workflows.artifacts.class_count.class_count_reference import (
    ClassCountReference,
)
from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.components.class_counting.class_counting_component import (
    ClassCountingComponent,
)
from mlops_workflows.components.detection_visualization.detection_visualization_component import (
    DetectionVisualizationComponent,
)
from mlops_workflows.components.object_detection.detectors.yolo_detector import (
    YoloDetector,
    YoloDetectorConfig,
)
from mlops_workflows.components.object_detection.object_detection_component import (
    ObjectDetectionComponent,
)
from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step
from mlops_workflows.workflow_runner.workflow_runner import WorkflowRunner

pytestmark = pytest.mark.real_model


def build_pipeline(directory: Path, model_path: str, image_path: str) -> Pipeline:
    """Build the pipeline with the real detector; count every class."""
    image = ImageReference(name="image", location=image_path)
    detections = DetectionReference(
        name="detections", location=str(directory / "detections.json")
    )
    annotated = ImageReference(
        name="annotated_image", location=str(directory / "annotated.png")
    )
    counts = ClassCountReference(
        name="class_counts", location=str(directory / "counts.json")
    )
    detector = YoloDetector(YoloDetectorConfig(model_path=model_path))

    return Pipeline(
        pipeline_id="blood-cells-real",
        steps=(
            Step(
                step_name="detect",
                component=ObjectDetectionComponent(detector, detections),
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
                component=ClassCountingComponent(None, counts),
                depends_on=("detect",),
                input_artifacts=(detections,),
                output_artifacts=(counts,),
            ),
        ),
    )


def test_real_model_flow_matches_manual_chaining(tmp_path):
    """Run the real model through the runner and by hand, with equal results."""
    model_path = os.environ.get("DETECTION_MODEL_PATH")
    image_path = os.environ.get("DETECTION_IMAGE_PATH")
    if not model_path or not image_path:
        pytest.skip("Detection model and image paths are not configured.")
    assert Path(model_path).is_file()
    assert Path(image_path).is_file()

    runner_dir = tmp_path / "runner"
    manual_dir = tmp_path / "manual"
    runner_dir.mkdir()
    manual_dir.mkdir()
    pipeline = build_pipeline(runner_dir, model_path, image_path)
    manual = build_pipeline(manual_dir, model_path, image_path)

    WorkflowRunner().run(pipeline)
    for step in manual.steps:
        step.component.execute(step.component.prepare(list(step.input_artifacts)))

    detections = pipeline.steps[0].output_artifacts[0].materialize().data
    annotated = pipeline.steps[1].output_artifacts[0].materialize().data
    counts = pipeline.steps[2].output_artifacts[0].materialize().data
    original = cv2.imread(image_path)
    assert len(detections) > 0
    assert annotated.shape == original.shape
    assert counts.detection_count == len(detections)
    assert counts.total == len(detections)
    assert sum(counts.counts.values()) == len(detections)
    for name in ("detections.json", "counts.json"):
        assert (runner_dir / name).read_bytes() == (manual_dir / name).read_bytes()
    assert np.array_equal(
        cv2.imread(str(runner_dir / "annotated.png")),
        cv2.imread(str(manual_dir / "annotated.png")),
    )

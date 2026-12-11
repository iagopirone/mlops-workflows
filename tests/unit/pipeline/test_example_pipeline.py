"""Define the example blood-cell pipeline and check that its structure is valid.

The pipeline is only built and validated: nothing is executed, no model is
loaded and no file is read or written. Detection uses a fake detector.
Visualization and counting are independent terminal steps: no step depends
on them, and no finalization step exists.
"""

import numpy as np

from mlops_workflows.artifacts.class_count.class_count_reference import (
    ClassCountReference,
)
from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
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


class FakeDetector(ObjectDetector):
    """Stand in for a real model, which is never loaded here."""

    def detect(self, image: np.ndarray) -> list[Detection]:
        return []


def build_example_pipeline() -> Pipeline:
    """Build detection -> (visualization, counting)."""
    image = ImageReference(name="sensor_image", location="example/image.jpg")
    detections = DetectionReference(
        name="detections",
        location="example/detections.json",
    )
    annotated = ImageReference(name="annotated_image", location="example/annotated.jpg")
    counts = ClassCountReference(name="class_counts", location="example/counts.json")

    detect = Step(
        step_name="detect",
        component=ObjectDetectionComponent(FakeDetector(), detections),
        input_artifacts=(image,),
    )
    visualize = Step(
        step_name="visualize",
        component=DetectionVisualizationComponent(annotated),
        depends_on=("detect",),
        input_artifacts=(image, detections),
    )
    count = Step(
        step_name="count",
        component=ClassCountingComponent(["RBC", "WBC", "Platelets"], counts),
        depends_on=("detect",),
        input_artifacts=(detections,),
    )

    return Pipeline(
        pipeline_id="blood-cells",
        inputs=(image,),
        steps=(detect, visualize, count),
    )


def test_example_pipeline_is_valid():
    """Accept the example pipeline in declaration order."""
    pipeline = build_example_pipeline()

    assert pipeline.pipeline_id == "blood-cells"
    assert [step.step_name for step in pipeline.steps] == [
        "detect",
        "visualize",
        "count",
    ]


def test_visualization_and_counting_are_independent_terminal_steps():
    """Make both branches depend only on detection, with no step after them."""
    pipeline = build_example_pipeline()
    steps = {step.step_name: step for step in pipeline.steps}
    dependencies = {name for step in pipeline.steps for name in step.depends_on}

    terminal = [name for name in steps if name not in dependencies]

    assert terminal == ["visualize", "count"]
    assert steps["visualize"].depends_on == ("detect",)
    assert steps["count"].depends_on == ("detect",)
    assert steps["detect"].output_artifacts[0] in steps["count"].input_artifacts
    assert pipeline.inputs == (steps["detect"].input_artifacts[0],)

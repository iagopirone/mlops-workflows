"""Build the blood-cell pipeline for one execution."""

import numpy as np

from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.components.object_detection.object_detector import (
    ObjectDetector,
)
from mlops_workflows.event.event import Event
from mlops_workflows.execution.execution import Execution
from mlops_workflows.pipelines.blood_cells import BloodCellsPipelineBuilder


class NoDetector(ObjectDetector):
    def detect(self, image: np.ndarray) -> list[Detection]:
        return []


def test_builds_detect_then_visualize_and_count(tmp_path):
    """Read the event's image and write every output in the execution."""
    image = ImageReference(name="image", location=str(tmp_path / "in.png"))
    event = Event(
        pipeline_id="blood-cells", sensor_data=image, shop_id="s", sensor_id="c"
    )
    execution = Execution.start(event, tmp_path / "out", execution_id="exec01")

    pipeline = BloodCellsPipelineBuilder(NoDetector(), ["RBC"]).build(execution)

    assert [step.step_name for step in pipeline.steps] == [
        "detect",
        "visualize",
        "count",
    ]
    assert pipeline.inputs == (image,)
    locations = {
        reference.location
        for step in pipeline.steps
        for reference in step.output_artifacts
    }
    assert locations == {
        str(execution.output_path / name)
        for name in ("detections.json", "annotated.png", "counts.json")
    }

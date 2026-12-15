"""Define the blood-cell pipeline: detect, then draw and count in parallel."""

from pydantic import BaseModel, ConfigDict, InstanceOf, validate_call

from mlops_workflows.artifacts.class_count.class_count_reference import (
    ClassCountReference,
)
from mlops_workflows.artifacts.detection.detection_reference import (
    DetectionReference,
)
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.components.class_counting.class_counting_component import (
    ClassCountingComponent,
)
from mlops_workflows.components.detection_visualization.detection_visualization_component import (
    DetectionVisualizationComponent,
)
from mlops_workflows.components.object_detection.detectors.yolo_detector import (
    YoloDetectorConfig,
)
from mlops_workflows.components.object_detection.object_detection_component import (
    ObjectDetectionComponent,
)
from mlops_workflows.components.object_detection.object_detector import (
    ObjectDetector,
)
from mlops_workflows.execution.execution import Execution
from mlops_workflows.execution.pipeline_builder import PipelineBuilder
from mlops_workflows.pipeline.step import Step

BLOOD_CELLS_PIPELINE_ID = "blood-cells"


class BloodCellsSettings(BaseModel):
    """Configure the blood-cell pipeline: its detector and counted classes.

    The API validates a registration with it without loading the model;
    the execution worker uses it to create the detector and the builder.
    """

    model_config = ConfigDict(extra="forbid")

    detector: YoloDetectorConfig
    counted_classes: list[str] | None = None


class BloodCellsPipelineBuilder(PipelineBuilder):
    """Build detect -> (visualize, count) for each execution.

    The detector is injected once and shared by every execution; each
    execution gets new components writing ``detections.json``,
    ``annotated.png`` and ``counts.json`` in its own directory. ``classes``
    is passed to the ``ClassCountingComponent``: ``None`` counts every class
    found.
    """

    @validate_call(config=ConfigDict(strict=True))
    def __init__(
        self,
        detector: InstanceOf[ObjectDetector],
        classes: list[str] | None = None,
    ):
        self.detector = detector
        self.classes = classes

    @property
    def pipeline_id(self) -> str:
        """Return the identifier of the blood-cell pipeline."""
        return BLOOD_CELLS_PIPELINE_ID

    def create_steps(self, execution: Execution) -> tuple[Step, ...]:
        """Create the three steps of one execution."""
        image = execution.event.sensor_data
        directory = execution.output_path
        detections = DetectionReference(
            name="detections", location=str(directory / "detections.json")
        )
        annotated = ImageReference(
            name="annotated_image", location=str(directory / "annotated.png")
        )
        counts = ClassCountReference(
            name="class_counts", location=str(directory / "counts.json")
        )
        return (
            Step(
                step_name="detect",
                component=ObjectDetectionComponent(self.detector, detections),
                input_artifacts=(image,),
            ),
            Step(
                step_name="visualize",
                component=DetectionVisualizationComponent(annotated),
                depends_on=("detect",),
                input_artifacts=(image, detections),
            ),
            Step(
                step_name="count",
                component=ClassCountingComponent(self.classes, counts),
                depends_on=("detect",),
                input_artifacts=(detections,),
            ),
        )

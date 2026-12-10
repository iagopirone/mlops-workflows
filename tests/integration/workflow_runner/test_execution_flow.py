"""Run event -> execution -> builder -> ``WorkflowRunner`` end to end.

The blood-cell definition is built once, with one fake detector, and
rebuilt for every execution inside its own directory. No model is loaded.
"""

import json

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
from mlops_workflows.components.object_detection.object_detection_component import (
    ObjectDetectionComponent,
)
from mlops_workflows.components.object_detection.object_detector import ObjectDetector
from mlops_workflows.event.event import Event
from mlops_workflows.execution.execution import Execution
from mlops_workflows.execution.pipeline_builder import PipelineBuilder
from mlops_workflows.pipeline.step import Step
from mlops_workflows.workflow_runner.workflow_runner import WorkflowRunner


class BloodCellsBuilder(PipelineBuilder):
    """Build detect -> (visualize, count) for each execution."""

    pipeline_id = "blood-cells"

    def __init__(self, detector: ObjectDetector):
        self.detector = detector

    def create_steps(self, execution: Execution) -> tuple[Step, ...]:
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
                component=ClassCountingComponent(None, counts),
                depends_on=("detect",),
                input_artifacts=(detections,),
            ),
        )


def make_event(image: ImageReference, sensor_id: str = "sensor01") -> Event:
    return Event(
        pipeline_id="blood-cells",
        sensor_data=image,
        shop_id="shop01",
        sensor_id=sensor_id,
    )


def run(builder: PipelineBuilder, event: Event, root) -> Execution:
    execution = Execution.start(event, root / "outputs")
    WorkflowRunner().run(builder.build(execution))
    return execution


def test_event_runs_in_its_own_directory(tmp_path, save_image, fake_detector_class):
    """Read the event's image and write every output under the execution."""
    image = save_image(tmp_path)
    builder = BloodCellsBuilder(fake_detector_class())

    execution = run(builder, make_event(image), tmp_path)

    files = sorted(path.name for path in execution.output_path.iterdir())
    assert files == ["annotated.png", "counts.json", "detections.json"]
    counts = json.loads((execution.output_path / "counts.json").read_text("utf-8"))
    assert counts["detection_count"] == 4
    assert execution.output_path.parent == tmp_path / "outputs" / "shop01" / "sensor01"


def test_two_executions_keep_their_own_results(
    tmp_path, save_image, fake_detector_class
):
    """Keep the first results when the same definition runs again."""
    image = save_image(tmp_path)
    detector = fake_detector_class()
    builder = BloodCellsBuilder(detector)

    first = run(builder, make_event(image), tmp_path)
    first_bytes = (first.output_path / "detections.json").read_bytes()
    detector.detections = detector.detections[:1]
    second = run(builder, make_event(image), tmp_path)

    assert first.output_path != second.output_path
    assert (first.output_path / "detections.json").read_bytes() == first_bytes
    first_count = len(json.loads(first_bytes))
    second_count = len(
        json.loads((second.output_path / "detections.json").read_text("utf-8"))
    )
    assert (first_count, second_count) == (4, 1)


def test_each_sensor_gets_its_own_image(tmp_path, save_image, fake_detector_class):
    """Feed each event's own sensor data to the first step."""
    builder = BloodCellsBuilder(fake_detector_class())
    first_image = save_image(tmp_path, "first.png")
    second_image = save_image(tmp_path, "second.png")

    first = builder.build(
        Execution.start(make_event(first_image, "sensor01"), tmp_path / "out")
    )
    second = builder.build(
        Execution.start(make_event(second_image, "sensor02"), tmp_path / "out")
    )

    assert first.steps[0].input_artifacts == (first_image,)
    assert second.steps[0].input_artifacts == (second_image,)
    assert first.inputs == (first_image,)

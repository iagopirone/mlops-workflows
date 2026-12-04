"""Run detection -> (visualization, counting) with the ``WorkflowRunner``.

The existing components are used unchanged, with a fake detector: no model
is loaded. ``run_manually`` chains the same components by hand, calling
``prepare`` and ``execute`` directly, so the comparison checks the
orchestration, not two different processing paths.
"""

import cv2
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
from mlops_workflows.workflow_runner.step_execution_error import (
    StepExecutionError,
)
from mlops_workflows.workflow_runner.workflow_runner import WorkflowRunner

OUTPUT_FILES = ("detections.json", "annotated.png", "counts.json")


class FakeDetector(ObjectDetector):
    """Return predefined detections, one of them without confidence."""

    def detect(self, image: np.ndarray) -> list[Detection]:
        return [
            Detection(cls="RBC", conf=0.9, box=[2.0, 2.0, 20.0, 20.0]),
            Detection(cls="RBC", conf=0.4, box=[24.0, 24.0, 40.0, 40.0]),
            Detection(cls="WBC", conf=None, box=[30.0, 5.0, 60.0, 30.0]),
            Detection(cls="Bacteria", conf=0.7, box=[5.0, 40.0, 15.0, 60.0]),
        ]


def save_image(directory) -> ImageReference:
    """Save a small patterned image and return its reference."""
    image = np.zeros((64, 64, 3), dtype=np.uint8)
    image[10:50, 10:50] = (40, 80, 160)
    reference = ImageReference(name="image", location=str(directory / "image.png"))
    ImageContent(data=image).dematerialize(reference)
    return reference


def build_pipeline(
    directory,
    image: ImageReference | None = None,
    count_output: ClassCountReference | None = None,
) -> Pipeline:
    """Build detect -> (visualize, count) with outputs in ``directory``."""
    image = image or save_image(directory)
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
                component=ObjectDetectionComponent(FakeDetector(), detections),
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
                    ["RBC", "WBC", "Platelets"], count_output or counts
                ),
                depends_on=("detect",),
                input_artifacts=(detections,),
                output_artifacts=(counts,),
            ),
        ),
    )


def run_manually(pipeline: Pipeline) -> None:
    """Chain the components by hand, in a fixed valid order."""
    steps = {step.step_name: step for step in pipeline.steps}
    for name in ("detect", "visualize", "count"):
        component = steps[name].component
        component.execute(component.prepare(list(steps[name].input_artifacts)))


def run_recording_order(pipeline: Pipeline, monkeypatch) -> list[str]:
    """Run the pipeline with the runner and record the execution order."""
    order: list[str] = []
    original = Step.execute

    def recorded(step: Step):
        order.append(step.step_name)
        return original(step)

    monkeypatch.setattr(Step, "execute", recorded)

    WorkflowRunner().run(pipeline)
    return order


def test_full_flow_writes_every_output(tmp_path):
    """Write detections, the annotated image and the counts."""
    pipeline = build_pipeline(tmp_path)

    WorkflowRunner().run(pipeline)

    steps = {step.step_name: step for step in pipeline.steps}
    detections = steps["detect"].output_artifacts[0].materialize().data
    annotated = steps["visualize"].output_artifacts[0].materialize().data
    counts = steps["count"].output_artifacts[0].materialize().data

    assert len(detections) == 4
    assert detections[2].conf is None
    assert annotated.shape == (64, 64, 3)
    assert counts.counts == {"RBC": 2, "WBC": 1, "Platelets": 0}
    assert counts.excluded == {"Bacteria": 1}
    assert counts.detection_count == 4


def test_results_match_manual_chaining(tmp_path, monkeypatch):
    """Produce the same files as calling the components by hand."""
    manual_dir = tmp_path / "manual"
    runner_dir = tmp_path / "runner"
    manual_dir.mkdir()
    runner_dir.mkdir()

    run_manually(build_pipeline(manual_dir))
    order = run_recording_order(build_pipeline(runner_dir), monkeypatch)

    assert order == ["detect", "visualize", "count"]
    for name in ("detections.json", "counts.json"):
        assert (manual_dir / name).read_bytes() == (runner_dir / name).read_bytes()
    assert np.array_equal(
        cv2.imread(str(manual_dir / "annotated.png")),
        cv2.imread(str(runner_dir / "annotated.png")),
    )


def test_missing_input_image_fails_at_detection_without_outputs(tmp_path):
    """Stop at ``detect`` and write no output file."""
    missing = ImageReference(name="image", location=str(tmp_path / "missing.png"))
    pipeline = build_pipeline(tmp_path, image=missing)

    with pytest.raises(StepExecutionError) as error:
        WorkflowRunner().run(pipeline)

    assert error.value.step_name == "detect"
    assert isinstance(error.value.__cause__, FileNotFoundError)
    for name in OUTPUT_FILES:
        assert not (tmp_path / name).exists()


def test_component_output_divergent_from_the_step_fails_that_step(tmp_path):
    """Fail ``count`` when its component writes elsewhere than declared."""
    elsewhere = ClassCountReference(
        name="class_counts", location=str(tmp_path / "elsewhere.json")
    )
    pipeline = build_pipeline(tmp_path, count_output=elsewhere)

    with pytest.raises(StepExecutionError) as error:
        WorkflowRunner().run(pipeline)

    assert error.value.step_name == "count"
    assert isinstance(error.value.__cause__, ValueError)
    assert (tmp_path / "elsewhere.json").exists()
    assert not (tmp_path / "counts.json").exists()

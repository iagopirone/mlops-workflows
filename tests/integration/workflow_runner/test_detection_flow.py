"""Run detection -> (visualization, counting) with the ``WorkflowRunner``.

The existing components are used unchanged, with a fake detector: no model
is loaded. ``run_manually`` chains the same components by hand, calling
``prepare`` and ``execute`` directly, so the comparison checks the
orchestration, not two different processing paths. The pipeline builder and
the fake detector come from ``conftest.py``.
"""

import cv2
import numpy as np
import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.class_count.class_count_reference import (
    ClassCountReference,
)
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step
from mlops_workflows.workflow_runner.step_execution_error import (
    StepExecutionError,
)
from mlops_workflows.workflow_runner.workflow_runner import WorkflowRunner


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


def read_outputs(pipeline: Pipeline):
    """Materialize the detections, the annotated image and the counts."""
    steps = {step.step_name: step for step in pipeline.steps}
    return (
        steps["detect"].output_artifacts[0].materialize().data,
        steps["visualize"].output_artifacts[0].materialize().data,
        steps["count"].output_artifacts[0].materialize().data,
    )


def test_full_flow_writes_every_output(tmp_path, build_detection_pipeline):
    """Write detections, the annotated image and the counts."""
    pipeline = build_detection_pipeline(tmp_path)

    WorkflowRunner().run(pipeline)

    detections, annotated, counts = read_outputs(pipeline)
    assert len(detections) == 4
    assert detections[2].conf is None
    assert annotated.shape == (64, 64, 3)
    assert counts.counts == {"RBC": 2, "WBC": 1, "Platelets": 0}
    assert counts.excluded == {"Bacteria": 1}
    assert counts.detection_count == 4


def test_results_match_manual_chaining(tmp_path, monkeypatch, build_detection_pipeline):
    """Produce the same files as calling the components by hand."""
    manual_dir = tmp_path / "manual"
    runner_dir = tmp_path / "runner"
    manual_dir.mkdir()
    runner_dir.mkdir()

    run_manually(build_detection_pipeline(manual_dir))
    order = run_recording_order(build_detection_pipeline(runner_dir), monkeypatch)

    # The default runner runs the two branches together (ADR 026), so only
    # the dependency order is fixed.
    assert order[0] == "detect"
    assert sorted(order[1:]) == ["count", "visualize"]
    for name in ("detections.json", "counts.json"):
        assert (manual_dir / name).read_bytes() == (runner_dir / name).read_bytes()
    assert np.array_equal(
        cv2.imread(str(manual_dir / "annotated.png")),
        cv2.imread(str(runner_dir / "annotated.png")),
    )


def test_missing_input_image_fails_at_detection_without_outputs(
    tmp_path, build_detection_pipeline, output_files
):
    """Stop at ``detect`` and write no output file."""
    missing = ImageReference(name="image", location=str(tmp_path / "missing.png"))
    pipeline = build_detection_pipeline(tmp_path, image=missing)

    with pytest.raises(StepExecutionError) as error:
        WorkflowRunner().run(pipeline)

    assert error.value.step_name == "detect"
    assert isinstance(error.value.__cause__, FileNotFoundError)
    for name in output_files:
        assert not (tmp_path / name).exists()


def test_count_output_follows_its_component(tmp_path, build_detection_pipeline):
    """Write the counts where the component points: it is the only source."""
    elsewhere = ClassCountReference(
        name="class_counts", location=str(tmp_path / "elsewhere.json")
    )
    pipeline = build_detection_pipeline(tmp_path, count_output=elsewhere)

    WorkflowRunner().run(pipeline)

    assert pipeline.steps[2].output_artifacts == (elsewhere,)
    assert (tmp_path / "elsewhere.json").is_file()
    assert not (tmp_path / "counts.json").exists()


def test_two_steps_writing_the_same_file_are_refused_before_running(
    tmp_path, build_detection_pipeline, output_files
):
    """Refuse the pipeline when ``count`` would overwrite the detections."""
    clash = ClassCountReference(
        name="class_counts", location=str(tmp_path / "detections.json")
    )

    with pytest.raises(ValidationError, match="write to the same location"):
        build_detection_pipeline(tmp_path, count_output=clash)

    for name in output_files:
        assert not (tmp_path / name).exists()


def test_zero_detections_keep_the_image_and_zero_the_counts(
    tmp_path, build_detection_pipeline, fake_detector_class
):
    """Leave the image unchanged and count nothing when nothing is detected."""
    pipeline = build_detection_pipeline(tmp_path, detector=fake_detector_class([]))

    WorkflowRunner().run(pipeline)

    detections, annotated, counts = read_outputs(pipeline)
    original = pipeline.steps[0].input_artifacts[0].materialize().data
    assert detections == []
    assert np.array_equal(annotated, original)
    assert counts.counts == {"RBC": 0, "WBC": 0, "Platelets": 0}
    assert counts.total == 0
    assert counts.excluded == {}
    assert counts.detection_count == 0


def test_jpeg_input_produces_every_output(
    tmp_path, build_detection_pipeline, save_image, output_files
):
    """Accept a JPEG input; check formats and counts, not pixels."""
    image = save_image(tmp_path, "image.jpg")
    pipeline = build_detection_pipeline(tmp_path, image=image)

    WorkflowRunner().run(pipeline)

    detections, annotated, counts = read_outputs(pipeline)
    assert all((tmp_path / name).is_file() for name in output_files)
    assert (tmp_path / "annotated.png").read_bytes().startswith(b"\x89PNG")
    assert annotated.shape == (64, 64, 3)
    assert len(detections) == 4
    assert counts.detection_count == 4

"""Check how artifacts pass between steps run by the ``WorkflowRunner``.

The ``Pipeline`` does not check that a step's inputs match its component or
that they are produced by another step: these tests record what happens at
execution time, without changing the contracts.
"""

import cv2
import numpy as np
import pytest

from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step
from mlops_workflows.workflow_runner.step_execution_error import (
    StepExecutionError,
)
from mlops_workflows.workflow_runner.workflow_runner import WorkflowRunner


def replace_step(pipeline: Pipeline, step_name: str, **changes) -> Pipeline:
    """Return a validated copy of the pipeline with one step changed."""
    steps = []
    for step in pipeline.steps:
        fields = {name: getattr(step, name) for name in Step.model_fields}
        if step.step_name == step_name:
            fields.update(changes)
        steps.append(Step(**fields))
    return Pipeline(pipeline_id=pipeline.pipeline_id, steps=tuple(steps))


def copy_inputs(pipeline: Pipeline) -> Pipeline:
    """Give every step new, equivalent instances of its input references."""
    for step in pipeline.steps:
        copies = tuple(reference.model_copy() for reference in step.input_artifacts)
        pipeline = replace_step(pipeline, step.step_name, input_artifacts=copies)
    return pipeline


def test_equivalent_references_in_different_instances_link_the_steps(
    tmp_path, build_detection_pipeline
):
    """Produce the same files when inputs are equal, not identical, objects."""
    shared_dir = tmp_path / "shared"
    copied_dir = tmp_path / "copied"
    shared_dir.mkdir()
    copied_dir.mkdir()
    shared = build_detection_pipeline(shared_dir)
    copied = copy_inputs(build_detection_pipeline(copied_dir))
    detect, visualize, count = copied.steps
    assert visualize.input_artifacts[1] == detect.output_artifacts[0]
    assert visualize.input_artifacts[1] is not detect.output_artifacts[0]
    assert count.input_artifacts[0] is not detect.output_artifacts[0]

    WorkflowRunner().run(shared)
    WorkflowRunner().run(copied)

    for name in ("detections.json", "counts.json"):
        assert (shared_dir / name).read_bytes() == (copied_dir / name).read_bytes()
    assert np.array_equal(
        cv2.imread(str(shared_dir / "annotated.png")),
        cv2.imread(str(copied_dir / "annotated.png")),
    )


def test_inputs_in_the_wrong_order_fail_at_execution(
    tmp_path, build_detection_pipeline
):
    """Accept the pipeline, then fail ``visualize`` after ``detect`` wrote."""
    pipeline = build_detection_pipeline(tmp_path)
    image, detections = pipeline.steps[1].input_artifacts
    swapped = replace_step(pipeline, "visualize", input_artifacts=(detections, image))

    with pytest.raises(StepExecutionError) as error:
        WorkflowRunner().run(swapped)

    assert error.value.step_name == "visualize"
    assert isinstance(error.value.__cause__, ValueError)
    assert (tmp_path / "detections.json").exists()
    assert not (tmp_path / "annotated.png").exists()
    assert not (tmp_path / "counts.json").exists()


def test_input_that_no_step_produces_fails_the_consumer(
    tmp_path, build_detection_pipeline
):
    """Fail ``count`` when it reads a path that no step writes."""
    pipeline = build_detection_pipeline(tmp_path)
    unproduced = DetectionReference(
        name="detections", location=str(tmp_path / "other.json")
    )
    broken = replace_step(pipeline, "count", input_artifacts=(unproduced,))

    with pytest.raises(StepExecutionError) as error:
        WorkflowRunner().run(broken)

    assert error.value.step_name == "count"
    assert isinstance(error.value.__cause__, FileNotFoundError)
    assert (tmp_path / "detections.json").exists()
    assert (tmp_path / "annotated.png").exists()
    assert not (tmp_path / "other.json").exists()
    assert not (tmp_path / "counts.json").exists()

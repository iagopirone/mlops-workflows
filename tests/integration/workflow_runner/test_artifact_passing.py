"""Check how artifacts pass between steps run by the ``WorkflowRunner``.

The ``Pipeline`` checks the data flow when it is built: every input of a
step must be a declared pipeline input or the output of a step it depends
on, and must match the types its component expects. A wrong wiring is
refused before any step runs, so no file is written.
"""

import cv2
import numpy as np
import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.detection.detection_content import DetectionContent
from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step
from mlops_workflows.workflow_runner.workflow_runner import WorkflowRunner


def replace_step(pipeline: Pipeline, step_name: str, **changes) -> Pipeline:
    """Return a validated copy of the pipeline with one step changed."""
    steps = []
    for step in pipeline.steps:
        fields = {name: getattr(step, name) for name in Step.model_fields}
        if step.step_name == step_name:
            fields.update(changes)
        steps.append(Step(**fields))
    return Pipeline(
        pipeline_id=pipeline.pipeline_id,
        inputs=pipeline.inputs,
        steps=tuple(steps),
    )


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


def test_inputs_in_the_wrong_order_are_refused_before_running(
    tmp_path, build_detection_pipeline, output_files
):
    """Refuse the step when its inputs are swapped; nothing is written."""
    pipeline = build_detection_pipeline(tmp_path)
    image, detections = pipeline.steps[1].input_artifacts

    with pytest.raises(ValidationError, match="inputs do not match its component"):
        replace_step(pipeline, "visualize", input_artifacts=(detections, image))

    for name in output_files:
        assert not (tmp_path / name).exists()


def test_stale_file_that_no_step_writes_is_refused(tmp_path, build_detection_pipeline):
    """Refuse an input that is neither declared nor produced, even if it exists.

    Before the data-flow check, ``count`` would silently read a leftover file
    from an earlier run.
    """
    pipeline = build_detection_pipeline(tmp_path)
    stale = DetectionReference(name="detections", location=str(tmp_path / "old.json"))
    DetectionContent(data=[]).dematerialize(stale)

    with pytest.raises(ValidationError, match="neither a pipeline input"):
        replace_step(pipeline, "count", input_artifacts=(stale,))


def test_reading_an_output_without_depending_on_its_step_is_refused(
    tmp_path, build_detection_pipeline
):
    """Require the execution dependency when a step reads another's output."""
    pipeline = build_detection_pipeline(tmp_path)

    with pytest.raises(ValidationError, match="without depending on it"):
        replace_step(pipeline, "count", depends_on=())


def test_reading_a_produced_location_with_another_reference_is_refused(
    tmp_path, build_detection_pipeline
):
    """Refuse a reference that disagrees with the producer about a location."""
    pipeline = build_detection_pipeline(tmp_path)
    renamed = DetectionReference(
        name="other", location=pipeline.steps[0].output_artifacts[0].location
    )

    with pytest.raises(ValidationError, match="writes"):
        replace_step(pipeline, "count", input_artifacts=(renamed,))

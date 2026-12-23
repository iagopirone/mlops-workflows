"""Check partial failures and reruns of the detection pipeline.

The paths of the outputs are fixed between runs and there is no rollback:
these tests record what stays on disk.
"""

import numpy as np
import pytest

from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.image.image_content import ImageContent
from mlops_workflows.components.object_detection.object_detector import ObjectDetector
from mlops_workflows.pipeline.step import Step
from mlops_workflows.workflow_runner.step_execution_error import (
    StepExecutionError,
)
from mlops_workflows.workflow_runner.workflow_runner import WorkflowRunner


class BrightnessDetector(ObjectDetector):
    """Detect one ``WBC`` on bright images and two ``RBC`` on dark ones."""

    def detect(self, image: np.ndarray) -> list[Detection]:
        if image.mean() > 127:
            return [Detection(cls="WBC", conf=0.8, box=[8.0, 8.0, 40.0, 40.0])]
        return [
            Detection(cls="RBC", conf=0.9, box=[2.0, 2.0, 20.0, 20.0]),
            Detection(cls="RBC", conf=0.6, box=[30.0, 30.0, 50.0, 50.0]),
        ]


def read_files(directory, names) -> dict[str, bytes]:
    """Read the bytes of each named file."""
    return {name: (directory / name).read_bytes() for name in names}


def test_failure_in_one_branch_stops_the_sibling(
    tmp_path, monkeypatch, build_detection_pipeline
):
    """Do not start ``count`` after ``visualize`` fails; keep the detections.

    One thread makes ``count`` wait for ``visualize``. With more threads the
    two branches run together, and ``count`` may already be running when
    ``visualize`` fails (ADR 026; covered by the unit tests).
    """
    (tmp_path / "annotated.png").mkdir()
    pipeline = build_detection_pipeline(tmp_path)
    started: list[str] = []
    original = Step.execute

    def recorded(step: Step):
        started.append(step.step_name)
        return original(step)

    monkeypatch.setattr(Step, "execute", recorded)

    with pytest.raises(StepExecutionError) as error:
        WorkflowRunner(max_workers=1).run(pipeline)

    assert error.value.step_name == "visualize"
    assert isinstance(error.value.__cause__, OSError)
    assert started == ["detect", "visualize"]
    assert (tmp_path / "detections.json").is_file()
    assert not (tmp_path / "counts.json").exists()


def test_rerun_with_the_same_inputs_repeats_the_outputs(
    tmp_path, build_detection_pipeline, output_files
):
    """Write byte-identical outputs when nothing changes between runs."""
    pipeline = build_detection_pipeline(tmp_path)

    WorkflowRunner().run(pipeline)
    first = read_files(tmp_path, output_files)
    WorkflowRunner().run(pipeline)

    assert read_files(tmp_path, output_files) == first


def test_rerun_after_an_input_change_updates_every_output(
    tmp_path, build_detection_pipeline, output_files
):
    """Replace every output when the input image changes between runs."""
    pipeline = build_detection_pipeline(tmp_path, detector=BrightnessDetector())
    image_reference = pipeline.steps[0].input_artifacts[0]
    ImageContent(data=np.full((64, 64, 3), 30, dtype=np.uint8)).dematerialize(
        image_reference
    )
    WorkflowRunner().run(pipeline)
    first = read_files(tmp_path, output_files)

    ImageContent(data=np.full((64, 64, 3), 220, dtype=np.uint8)).dematerialize(
        image_reference
    )
    WorkflowRunner().run(pipeline)

    second = read_files(tmp_path, output_files)
    assert all(first[name] != second[name] for name in output_files)
    detections = pipeline.steps[0].output_artifacts[0].materialize().data
    annotated = pipeline.steps[1].output_artifacts[0].materialize().data
    counts = pipeline.steps[2].output_artifacts[0].materialize().data
    assert [detection.cls for detection in detections] == ["WBC"]
    assert annotated[0, 0].tolist() == [220, 220, 220]
    assert counts.counts == {"RBC": 0, "WBC": 1, "Platelets": 0}


def test_failed_rerun_keeps_the_previous_outputs(
    tmp_path, build_detection_pipeline, output_files
):
    """Leave the outputs of the last successful run when ``detect`` fails."""
    pipeline = build_detection_pipeline(tmp_path)
    WorkflowRunner().run(pipeline)
    previous = read_files(tmp_path, output_files)
    (tmp_path / "image.png").unlink()

    with pytest.raises(StepExecutionError) as error:
        WorkflowRunner().run(pipeline)

    assert error.value.step_name == "detect"
    assert isinstance(error.value.__cause__, FileNotFoundError)
    assert read_files(tmp_path, output_files) == previous

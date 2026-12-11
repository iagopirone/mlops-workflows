"""Unit tests for ``Step.execute``."""

import pydantic
import pytest

from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.text.text_reference import TextReference
from mlops_workflows.pipeline.step import Step

IMAGE = ImageReference(name="image", location="in/image.png")
DETECTIONS = DetectionReference(name="detections", location="in/detections.json")
FIRST = TextReference(name="first", location="out/first.txt")
SECOND = TextReference(name="second", location="out/second.txt")


def build_step(component, inputs=()) -> Step:
    return Step(step_name="step", component=component, input_artifacts=inputs)


def test_execute_calls_prepare_then_execute_with_inputs_in_order(
    recording_component, calls
):
    """Pass the declared inputs as a list, in declaration order."""
    component = recording_component(
        "step",
        outputs=(FIRST,),
        input_types=(ImageReference, DetectionReference),
    )
    step = build_step(component, inputs=(IMAGE, DETECTIONS))

    assert step.execute() == [FIRST]
    assert calls == ["step.prepare", "step.execute"]
    assert component.received == [IMAGE, DETECTIONS]
    assert isinstance(component.received, list)


def test_execute_supports_several_inputs_and_outputs(recording_component):
    """Accept two inputs and return two outputs in declaration order."""
    component = recording_component(
        "step",
        outputs=(FIRST, SECOND),
        input_types=(ImageReference, DetectionReference),
    )
    step = build_step(component, inputs=(IMAGE, DETECTIONS))

    assert step.output_artifacts == (FIRST, SECOND)
    assert step.execute() == [FIRST, SECOND]


def test_outputs_come_from_the_component(recording_component):
    """Read the outputs from the component: the step has no copy of them."""
    component = recording_component("step", outputs=(FIRST,))
    step = build_step(component)

    assert "output_artifacts" not in Step.model_fields
    assert step.output_artifacts == component.output_artifacts == (FIRST,)


def test_execute_accepts_an_equivalent_reference_from_another_instance(
    recording_component,
):
    """Compare references by type, name and location, not by identity."""
    copy = TextReference(name="first", location="out/first.txt")
    step = build_step(recording_component("step", outputs=(FIRST,), returned=(copy,)))

    assert copy is not FIRST
    assert step.execute() == [copy]


@pytest.mark.parametrize(
    "returned",
    [
        pytest.param(
            (TextReference(name="other", location="out/first.txt"),), id="name"
        ),
        pytest.param(
            (TextReference(name="first", location="out/other.txt"),), id="location"
        ),
        pytest.param(
            (DetectionReference(name="first", location="out/first.txt"),), id="type"
        ),
        pytest.param((FIRST, SECOND), id="more-outputs"),
        pytest.param((), id="fewer-outputs"),
        pytest.param((SECOND,), id="other-reference"),
    ],
)
def test_execute_rejects_outputs_that_differ_from_the_declaration(
    recording_component, returned
):
    """Raise when the component returns other references than it declares."""
    step = build_step(recording_component("step", outputs=(FIRST,), returned=returned))

    with pytest.raises(ValueError, match="Step 'step' expected outputs"):
        step.execute()


def test_execute_rejects_outputs_in_another_order(recording_component):
    """Pair outputs by position: the same references reordered fail."""
    component = recording_component(
        "step", outputs=(FIRST, SECOND), returned=(SECOND, FIRST)
    )

    with pytest.raises(ValueError, match="expected outputs"):
        build_step(component).execute()


def test_broken_declaration_is_detected_only_after_the_write(
    tmp_path, writing_component
):
    """Document the remaining limitation: the divergent file already exists.

    With the outputs read from the component, a mismatch can only come from
    a component that writes somewhere other than it declares.
    """
    written = TextReference(name="first", location=str(tmp_path / "written.txt"))
    declared = TextReference(name="first", location=str(tmp_path / "declared.txt"))
    step = build_step(writing_component("hello", written, declared=declared))

    with pytest.raises(ValueError, match="expected outputs"):
        step.execute()

    assert (tmp_path / "written.txt").read_text("utf-8") == "hello"
    assert not (tmp_path / "declared.txt").exists()


def test_shared_reference_cannot_be_changed_after_the_step_is_built(
    tmp_path, writing_component
):
    """Refuse to move a reference: references are frozen."""
    shared = TextReference(name="first", location=str(tmp_path / "original.txt"))
    step = build_step(writing_component("hello", shared))

    with pytest.raises(pydantic.ValidationError) as error:
        shared.location = str(tmp_path / "changed.txt")

    assert error.value.errors()[0]["type"] == "frozen_instance"
    assert step.execute() == [shared]
    assert (tmp_path / "original.txt").read_text("utf-8") == "hello"


def test_failure_in_prepare_skips_execute(recording_component, calls):
    """Let the error propagate without calling ``execute``."""
    step = build_step(recording_component("step", fail_on="prepare"))

    with pytest.raises(OSError, match="could not load"):
        step.execute()

    assert calls == ["step.prepare"]


def test_execute_leaves_the_step_unchanged(recording_component):
    """Keep the structure frozen and reusable across executions."""
    step = build_step(recording_component("step", outputs=(FIRST,)))
    before = step.model_dump()

    assert step.execute() == step.execute() == [FIRST]
    assert step.model_dump() == before
    with pytest.raises(pydantic.ValidationError):
        step.step_name = "renamed"

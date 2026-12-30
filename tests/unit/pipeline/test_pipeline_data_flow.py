"""Unit tests for the data-flow rules of ``Pipeline``.

Placeholder components declare the inputs and outputs of each step; nothing
runs and no file is touched.
"""

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.text.text_reference import TextReference
from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step

IMAGE = ImageReference(name="image", location="in/image.png")
DETECTIONS = DetectionReference(name="detections", location="out/detections.json")
ANNOTATED = ImageReference(name="annotated", location="out/annotated.png")
REPORT = TextReference(name="report", location="out/report.txt")


@pytest.fixture
def step(placeholder):
    """Build a step whose component declares the given inputs and outputs."""

    def build(name, inputs=(), outputs=(), depends_on=()):
        component = placeholder(
            *(type(reference) for reference in inputs), outputs=outputs
        )
        return Step(
            step_name=name,
            component=component,
            depends_on=depends_on,
            input_artifacts=inputs,
        )

    return build


def test_accepts_inputs_and_upstream_outputs(step):
    """Accept a step that reads a pipeline input and an upstream output."""
    pipeline = Pipeline(
        pipeline_id="ok",
        inputs=(IMAGE,),
        steps=(
            step("detect", (IMAGE,), (DETECTIONS,)),
            step("visualize", (IMAGE, DETECTIONS), (ANNOTATED,), ("detect",)),
        ),
    )

    assert pipeline.inputs == (IMAGE,)


def test_accepts_an_output_from_an_indirect_dependency(step):
    """Follow dependencies transitively: c reads a's output through b."""
    Pipeline(
        pipeline_id="chain",
        inputs=(IMAGE,),
        steps=(
            step("a", (IMAGE,), (DETECTIONS,)),
            step("b", (DETECTIONS,), (ANNOTATED,), ("a",)),
            step("c", (DETECTIONS,), (REPORT,), ("b",)),
        ),
    )


def test_accepts_declaration_out_of_order(step):
    """Check the data flow regardless of declaration order."""
    Pipeline(
        pipeline_id="unordered",
        inputs=(IMAGE,),
        steps=(
            step("visualize", (IMAGE, DETECTIONS), (ANNOTATED,), ("detect",)),
            step("detect", (IMAGE,), (DETECTIONS,)),
        ),
    )


def test_rejects_an_undeclared_external_input(step):
    """Refuse a step that reads a file no one declares or writes."""
    with pytest.raises(ValidationError, match="neither a pipeline input"):
        Pipeline(pipeline_id="missing", steps=(step("detect", (IMAGE,)),))


def test_rejects_reading_without_depending(step):
    """Refuse a data dependency that is not an execution dependency."""
    with pytest.raises(ValidationError, match="without depending on it"):
        Pipeline(
            pipeline_id="no-dependency",
            inputs=(IMAGE,),
            steps=(
                step("detect", (IMAGE,), (DETECTIONS,)),
                step("visualize", (IMAGE, DETECTIONS), (ANNOTATED,)),
            ),
        )


def test_rejects_a_step_reading_its_own_output(step):
    """Refuse a step that would read what it writes."""
    with pytest.raises(ValidationError, match="without depending on it"):
        Pipeline(
            pipeline_id="loop",
            steps=(step("detect", (DETECTIONS,), (DETECTIONS,)),),
        )


def test_rejects_two_steps_writing_the_same_location(step):
    """Refuse two producers of one location, even with different types."""
    clash = TextReference(name="text", location=DETECTIONS.location)

    with pytest.raises(ValidationError, match="write to the same location"):
        Pipeline(
            pipeline_id="clash",
            inputs=(IMAGE,),
            steps=(
                step("detect", (IMAGE,), (DETECTIONS,)),
                step("report", (IMAGE,), (clash,)),
            ),
        )


def test_rejects_writing_over_a_pipeline_input(step):
    """Refuse a step that overwrites an external input."""
    with pytest.raises(ValidationError, match="writes over the pipeline input"):
        Pipeline(
            pipeline_id="overwrite",
            inputs=(IMAGE,),
            steps=(step("annotate", (IMAGE,), (IMAGE,)),),
        )


def test_rejects_a_reference_that_disagrees_with_the_producer(step):
    """Match by location: same path, other type or name, is refused."""
    other = ImageReference(name="detections", location=DETECTIONS.location)

    with pytest.raises(ValidationError, match="writes"):
        Pipeline(
            pipeline_id="disagree",
            inputs=(IMAGE,),
            steps=(
                step("detect", (IMAGE,), (DETECTIONS,)),
                step("read", (other,), (ANNOTATED,), ("detect",)),
            ),
        )


def test_rejects_a_reference_that_disagrees_with_the_input(step):
    """Refuse a step reading an input location under another name."""
    renamed = ImageReference(name="other", location=IMAGE.location)

    with pytest.raises(ValidationError, match="pipeline input at that location"):
        Pipeline(
            pipeline_id="renamed",
            inputs=(IMAGE,),
            steps=(step("detect", (renamed,), (DETECTIONS,)),),
        )


def test_rejects_inputs_that_disagree_about_a_location(component):
    """Refuse two pipeline inputs with the same location and other fields."""
    renamed = ImageReference(name="other", location=IMAGE.location)

    with pytest.raises(ValidationError, match="inputs disagree"):
        Pipeline(
            pipeline_id="inputs",
            inputs=(IMAGE, renamed),
            steps=(Step(step_name="noop", component=component),),
        )


@pytest.mark.parametrize(
    "inputs",
    [
        pytest.param([IMAGE], id="list"),
        pytest.param(("in/image.png",), id="string"),
        pytest.param(({"name": "image", "location": "in/image.png"},), id="dict"),
    ],
)
def test_rejects_invalid_inputs_field(component, inputs):
    """Require a tuple of reference instances."""
    with pytest.raises(ValidationError):
        Pipeline(
            pipeline_id="types",
            inputs=inputs,
            steps=(Step(step_name="noop", component=component),),
        )

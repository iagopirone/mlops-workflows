"""Unit tests for the pipeline step definition."""

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.text.text_reference import TextReference
from mlops_workflows.pipeline.step import Step


def assert_single_error(error, loc, error_type):
    """Check the location and type of the only error Pydantic reported."""
    [detail] = error.value.errors()
    assert detail["loc"] == loc
    assert detail["type"] == error_type


def test_valid_step_keeps_its_fields(component):
    """Keep the identifier, component, dependencies, and artifacts."""
    prompt = TextReference(name="prompt", location="prompt.txt")
    answer = TextReference(name="answer", location="answer.txt")

    step = Step(
        step_name="answer",
        component=component,
        depends_on=("load", "resize"),
        input_artifacts=(prompt,),
        output_artifacts=(answer,),
    )

    assert step.step_name == "answer"
    assert step.component is component
    assert step.depends_on == ("load", "resize")
    assert step.input_artifacts == (prompt,)
    assert step.output_artifacts == (answer,)


def test_step_defaults_to_no_dependencies_or_artifacts(component):
    """Accept a step without dependencies or artifacts."""
    step = Step(step_name="load", component=component)

    assert step.depends_on == ()
    assert step.input_artifacts == ()
    assert step.output_artifacts == ()


@pytest.mark.parametrize("step_name", ["", "   "])
def test_rejects_empty_step_name(component, step_name):
    """Reject an empty or blank identifier."""
    with pytest.raises(ValidationError) as error:
        Step(step_name=step_name, component=component)

    assert_single_error(error, ("step_name",), "string_pattern_mismatch")


def test_rejects_non_string_step_name(component):
    """Reject an identifier that is not text."""
    with pytest.raises(ValidationError) as error:
        Step(step_name=1, component=component)

    assert_single_error(error, ("step_name",), "string_type")


def test_rejects_self_dependency(component):
    """Reject a step that depends on itself."""
    with pytest.raises(ValidationError, match="depends on itself"):
        Step(step_name="count", component=component, depends_on=("count",))


def test_rejects_repeated_dependency(component):
    """Reject the same dependency listed twice."""
    with pytest.raises(ValidationError, match="more than once"):
        Step(
            step_name="count",
            component=component,
            depends_on=("detect", "detect"),
        )


@pytest.mark.parametrize(
    "field_name",
    ["depends_on", "input_artifacts", "output_artifacts"],
)
def test_rejects_lists_instead_of_tuples(component, field_name):
    """Reject mutable collections, which would make the step mutable."""
    with pytest.raises(ValidationError) as error:
        Step(step_name="count", component=component, **{field_name: []})

    assert_single_error(error, (field_name,), "tuple_type")


def test_rejects_non_string_dependency(component):
    """Reject dependencies that are not step identifiers."""
    other = Step(step_name="detect", component=component)

    with pytest.raises(ValidationError) as error:
        Step(step_name="count", component=component, depends_on=(other,))

    assert_single_error(error, ("depends_on", 0), "string_type")


def test_rejects_component_that_is_not_a_component():
    """Reject an object that does not implement the Component contract."""
    with pytest.raises(ValidationError) as error:
        Step(step_name="count", component=object())

    assert_single_error(error, ("component",), "is_instance_of")


@pytest.mark.parametrize("field_name", ["input_artifacts", "output_artifacts"])
def test_rejects_items_that_are_not_artifact_references(component, field_name):
    """Reject artifacts given as plain locations instead of references."""
    with pytest.raises(ValidationError) as error:
        Step(
            step_name="count",
            component=component,
            **{field_name: ("detections.json",)},
        )

    assert_single_error(error, (field_name, 0), "is_instance_of")


@pytest.mark.parametrize("field_name", ["input_artifacts", "output_artifacts"])
def test_rejects_artifacts_given_as_dicts(component, field_name):
    """Reject a dict, which strict mode would otherwise try to build."""
    with pytest.raises(ValidationError) as error:
        Step(
            step_name="count",
            component=component,
            **{field_name: ({"name": "detections", "location": "d.txt"},)},
        )

    assert_single_error(error, (field_name, 0), "is_instance_of")


def test_rejects_non_reference_mixed_with_references(component):
    """Reject a tuple where only some items are artifact references."""
    detections = TextReference(name="detections", location="detections.txt")

    with pytest.raises(ValidationError) as error:
        Step(
            step_name="count",
            component=component,
            input_artifacts=(detections, None),
        )

    assert_single_error(error, ("input_artifacts", 1), "is_instance_of")


def test_step_is_immutable(component):
    """Reject changes after creation."""
    step = Step(step_name="count", component=component)

    with pytest.raises(ValidationError) as error:
        step.depends_on = ("detect",)

    assert_single_error(error, ("depends_on",), "frozen_instance")


def test_rejects_unknown_field(component):
    """Reject fields that the step does not define."""
    with pytest.raises(ValidationError) as error:
        Step(step_name="count", component=component, retries=3)

    assert_single_error(error, ("retries",), "extra_forbidden")

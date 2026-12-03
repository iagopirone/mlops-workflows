"""Unit tests for the pipeline structure validation."""

import pytest
from pydantic import ValidationError

from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step


def assert_single_error(error, loc, error_type):
    """Check the location and type of the only error Pydantic reported."""
    [detail] = error.value.errors()
    assert detail["loc"] == loc
    assert detail["type"] == error_type


def names(pipeline: Pipeline) -> list[str]:
    """Return the step names in declaration order."""
    return [step.step_name for step in pipeline.steps]


@pytest.fixture
def make_step(component):
    """Build a step with the placeholder component."""

    def build(step_name: str, *depends_on: str) -> Step:
        return Step(step_name=step_name, component=component, depends_on=depends_on)

    return build


# Valid structures


def test_accepts_single_step_pipeline(make_step):
    """Accept a pipeline with one step, which is also its terminal step."""
    pipeline = Pipeline(pipeline_id="single", steps=(make_step("a"),))

    assert names(pipeline) == ["a"]


def test_accepts_sequential_pipeline(make_step):
    """Accept a chain of steps."""
    pipeline = Pipeline(
        pipeline_id="sequential",
        steps=(make_step("a"), make_step("b", "a"), make_step("c", "b")),
    )

    assert names(pipeline) == ["a", "b", "c"]


def test_accepts_several_terminal_steps(make_step):
    """Accept independent branches that never meet again."""
    pipeline = Pipeline(
        pipeline_id="terminals",
        steps=(make_step("a"), make_step("b", "a"), make_step("c", "a")),
    )

    assert names(pipeline) == ["a", "b", "c"]


def test_accepts_independent_branches(make_step):
    """Accept branches that never share a step, each with its own terminal."""
    pipeline = Pipeline(
        pipeline_id="independent",
        steps=(
            make_step("a"),
            make_step("b", "a"),
            make_step("c"),
            make_step("d", "c"),
        ),
    )

    assert names(pipeline) == ["a", "b", "c", "d"]


def test_accepts_parallel_branches_joined_later(make_step):
    """Accept parallel branches that a later step joins."""
    pipeline = Pipeline(
        pipeline_id="parallel",
        steps=(
            make_step("a"),
            make_step("b"),
            make_step("c", "a"),
            make_step("d", "b"),
            make_step("e", "c", "d"),
        ),
    )

    assert names(pipeline) == ["a", "b", "c", "d", "e"]


def test_accepts_unconnected_steps(make_step):
    """Accept steps without any dependency between them."""
    pipeline = Pipeline(
        pipeline_id="unconnected",
        steps=(make_step("a"), make_step("b")),
    )

    assert names(pipeline) == ["a", "b"]


def test_accepts_steps_out_of_topological_order(make_step):
    """Accept dependents declared before their dependencies."""
    pipeline = Pipeline(
        pipeline_id="unordered",
        steps=(make_step("c", "b"), make_step("b", "a"), make_step("a")),
    )

    assert names(pipeline) == ["c", "b", "a"]


def test_keeps_the_given_step_instances(make_step):
    """Keep the very Step objects, which the step selector relies on."""
    first = make_step("a")
    second = make_step("b", "a")

    pipeline = Pipeline(pipeline_id="identity", steps=(first, second))

    assert pipeline.steps[0] is first
    assert pipeline.steps[1] is second


# Field validation by Pydantic


@pytest.mark.parametrize("pipeline_id", ["", "  "])
def test_rejects_empty_pipeline_id(make_step, pipeline_id):
    """Reject an empty or blank pipeline identifier."""
    with pytest.raises(ValidationError) as error:
        Pipeline(pipeline_id=pipeline_id, steps=(make_step("a"),))

    assert_single_error(error, ("pipeline_id",), "string_pattern_mismatch")


def test_rejects_non_string_pipeline_id(make_step):
    """Reject a pipeline identifier that is not text."""
    with pytest.raises(ValidationError) as error:
        Pipeline(pipeline_id=1, steps=(make_step("a"),))

    assert_single_error(error, ("pipeline_id",), "string_type")


def test_rejects_pipeline_without_steps():
    """Reject a pipeline without any step."""
    with pytest.raises(ValidationError) as error:
        Pipeline(pipeline_id="empty", steps=())

    assert_single_error(error, ("steps",), "too_short")


def test_rejects_list_of_steps(make_step):
    """Reject a mutable collection of steps."""
    with pytest.raises(ValidationError) as error:
        Pipeline(pipeline_id="mutable", steps=[make_step("a")])

    assert_single_error(error, ("steps",), "tuple_type")


def test_rejects_items_that_are_not_steps(make_step):
    """Reject an item of another type among the steps."""
    with pytest.raises(ValidationError) as error:
        Pipeline(pipeline_id="wrong-type", steps=(make_step("a"), "b"))

    assert_single_error(error, ("steps", 1), "is_instance_of")


def test_rejects_steps_given_as_dicts(component):
    """Accept only Step instances, never dicts that would build new steps."""
    with pytest.raises(ValidationError) as error:
        Pipeline(
            pipeline_id="dict",
            steps=({"step_name": "a", "component": component},),
        )

    item_error = error.value.errors()[0]
    assert item_error["loc"] == ("steps", 0)
    assert item_error["type"] == "is_instance_of"


def test_rejects_finalization_field(make_step):
    """Reject the former finalization field, which no longer exists."""
    with pytest.raises(ValidationError) as error:
        Pipeline(
            pipeline_id="legacy",
            steps=(make_step("a"),),
            finalization=make_step("finalize", "a"),
        )

    assert_single_error(error, ("finalization",), "extra_forbidden")


def test_pipeline_is_immutable(make_step):
    """Reject changes after the structure was validated."""
    pipeline = Pipeline(pipeline_id="frozen", steps=(make_step("a"),))

    with pytest.raises(ValidationError) as error:
        pipeline.steps = ()

    assert_single_error(error, ("steps",), "frozen_instance")


# Structure validation


def test_rejects_duplicated_step_names(make_step):
    """Reject two steps with the same identifier."""
    with pytest.raises(ValidationError, match="Duplicated step names: a"):
        Pipeline(
            pipeline_id="duplicated",
            steps=(make_step("a"), make_step("a")),
        )


def test_rejects_dependency_outside_the_pipeline(make_step):
    """Reject a dependency on a step that the pipeline does not define."""
    with pytest.raises(
        ValidationError,
        match="outside the pipeline: b -> missing",
    ):
        Pipeline(
            pipeline_id="external",
            steps=(make_step("a"), make_step("b", "missing")),
        )


def test_rejects_two_step_cycle(make_step):
    """Reject steps that depend on each other."""
    with pytest.raises(ValidationError, match="Circular dependency: a -> b -> a"):
        Pipeline(
            pipeline_id="cycle",
            steps=(make_step("a", "b"), make_step("b", "a")),
        )


def test_rejects_longer_cycle(make_step):
    """Reject a cycle that goes through three steps."""
    with pytest.raises(
        ValidationError,
        match="Circular dependency: a -> c -> b -> a",
    ):
        Pipeline(
            pipeline_id="cycle",
            steps=(
                make_step("a", "c"),
                make_step("b", "a"),
                make_step("c", "b"),
            ),
        )


def test_rejects_cycle_beside_a_valid_branch(make_step):
    """Reject a cycle even when another branch of the pipeline is valid."""
    with pytest.raises(ValidationError, match="Circular dependency: b -> c -> b"):
        Pipeline(
            pipeline_id="partial-cycle",
            steps=(make_step("a"), make_step("b", "c"), make_step("c", "b")),
        )

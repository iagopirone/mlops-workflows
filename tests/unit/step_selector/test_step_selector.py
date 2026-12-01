"""Unit tests for the selection of ready steps."""

import copy

import pytest
from pydantic import ValidationError

from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step
from mlops_workflows.step_selector.invalid_execution_state_error import (
    InvalidExecutionStateError,
)


def steps(pipeline: Pipeline, *step_names: str) -> list[Step]:
    """Return the pipeline's own step instances with the given names."""
    steps_by_name = {step.step_name: step for step in pipeline.steps}
    return [steps_by_name[name] for name in step_names]


def names(selected: list[Step]) -> list[str]:
    """Return the names of the selected steps, keeping their order."""
    return [step.step_name for step in selected]


# Selection


def test_selects_steps_without_dependencies_at_start(selector, example_pipeline):
    """Select only the steps that depend on nothing."""
    assert names(selector.execute(example_pipeline, [], [])) == ["detect"]


def test_selects_all_independent_steps_at_start(selector, make_step):
    """Select every step without dependencies, in declaration order."""
    pipeline = Pipeline(
        pipeline_id="independent",
        steps=(make_step("b"), make_step("a")),
    )

    assert names(selector.execute(pipeline, [], [])) == ["b", "a"]


def test_advances_sequential_pipeline_one_step_at_a_time(selector, make_step):
    """Release each step of a chain only after the previous one completes."""
    pipeline = Pipeline(
        pipeline_id="sequential",
        steps=(make_step("a"), make_step("b", "a"), make_step("c", "b")),
    )
    a, b = steps(pipeline, "a", "b")

    assert names(selector.execute(pipeline, [], [])) == ["a"]
    assert names(selector.execute(pipeline, [a], [a])) == ["b"]
    assert names(selector.execute(pipeline, [a, b], [a, b])) == ["c"]


def test_selects_single_step_pipeline(selector, make_step):
    """Select the only step, then nothing once it is completed."""
    pipeline = Pipeline(pipeline_id="single", steps=(make_step("a"),))
    [a] = steps(pipeline, "a")

    assert names(selector.execute(pipeline, [], [])) == ["a"]
    assert selector.execute(pipeline, [a], [a]) == []


def test_selects_several_terminal_steps_together(selector, example_pipeline):
    """Release both terminal branches once their shared dependency completes."""
    detect = steps(example_pipeline, "detect")

    selected = selector.execute(example_pipeline, detect, detect)

    assert names(selected) == ["visualize", "count"]


def test_waits_for_every_dependency(selector, make_step):
    """Keep a step with several dependencies until all of them complete."""
    pipeline = Pipeline(
        pipeline_id="join",
        steps=(make_step("a"), make_step("b"), make_step("c", "a", "b")),
    )
    a, b = steps(pipeline, "a", "b")

    assert names(selector.execute(pipeline, [a, b], [a])) == []
    assert names(selector.execute(pipeline, [a, b], [a, b])) == ["c"]


def test_skips_started_step_and_holds_its_dependents(selector, example_pipeline):
    """Neither repeat a running step nor release the steps waiting for it."""
    detect = steps(example_pipeline, "detect")

    assert selector.execute(example_pipeline, detect, []) == []


def test_skips_completed_steps(selector, example_pipeline):
    """Never select a completed step again."""
    progress = steps(example_pipeline, "detect", "visualize")

    selected = selector.execute(example_pipeline, progress, progress)

    assert names(selected) == ["count"]


def test_returns_nothing_while_a_terminal_step_is_running(selector, example_pipeline):
    """Return an empty list although the workflow is not completed yet."""
    started = steps(example_pipeline, "detect", "visualize", "count")
    completed = steps(example_pipeline, "detect", "count")

    assert selector.execute(example_pipeline, started, completed) == []


def test_completed_branch_does_not_release_pending_branch(selector, make_step):
    """Keep a branch pending while the other one is already completed."""
    pipeline = Pipeline(
        pipeline_id="branches",
        steps=(
            make_step("detect"),
            make_step("visualize", "detect"),
            make_step("count", "detect"),
            make_step("report", "count"),
        ),
    )
    detect, visualize, count = steps(pipeline, "detect", "visualize", "count")

    running = selector.execute(
        pipeline, [detect, visualize, count], [detect, visualize]
    )
    released = selector.execute(
        pipeline, [detect, visualize, count], [detect, visualize, count]
    )

    assert running == []
    assert names(released) == ["report"]


def test_follows_declaration_order_not_topological_order(selector, make_step):
    """Select steps declared before their dependencies once these complete."""
    pipeline = Pipeline(
        pipeline_id="unordered",
        steps=(make_step("c", "a"), make_step("b", "a"), make_step("a")),
    )
    [a] = steps(pipeline, "a")

    assert names(selector.execute(pipeline, [], [])) == ["a"]
    assert names(selector.execute(pipeline, [a], [a])) == ["c", "b"]


def test_selects_nothing_after_completion(selector, example_pipeline):
    """Return an empty list when every step is completed."""
    progress = list(example_pipeline.steps)

    assert selector.execute(example_pipeline, progress, progress) == []


def test_selects_each_step_once_in_a_full_run(selector, example_pipeline):
    """Walk the pipeline as a sequential runner and run every step once."""
    started: list[Step] = []
    completed: list[Step] = []
    run_order: list[str] = []

    while ready := selector.execute(example_pipeline, started, completed):
        step = ready[0]
        started.append(step)
        run_order.append(step.step_name)
        completed.append(step)

    assert run_order == ["detect", "visualize", "count"]


def test_ignores_order_of_progress_lists(selector, example_pipeline):
    """Follow the pipeline order, whatever the order of the progress."""
    started = steps(example_pipeline, "count", "detect")
    completed = steps(example_pipeline, "count", "detect")

    selected = selector.execute(example_pipeline, started, completed)

    assert names(selected) == ["visualize"]


def test_returns_pipeline_instances(selector, example_pipeline):
    """Return the pipeline's own steps, not copies."""
    detect = steps(example_pipeline, "detect")

    selected = selector.execute(example_pipeline, detect, detect)

    assert all(
        step is pipeline_step
        for step, pipeline_step in zip(
            selected, steps(example_pipeline, "visualize", "count"), strict=True
        )
    )


# Invalid progress


def test_rejects_unknown_step(selector, example_pipeline, make_step):
    """Reject a step whose name is not in the pipeline."""
    unknown = make_step("unknown")

    with pytest.raises(InvalidExecutionStateError, match="unknown"):
        selector.execute(example_pipeline, [unknown], [])


def test_rejects_same_name_step_from_another_instance(
    selector, example_pipeline, make_step
):
    """Reject a step that shares a name but is not the pipeline's instance."""
    lookalike = make_step("detect")

    with pytest.raises(InvalidExecutionStateError, match="detect"):
        selector.execute(example_pipeline, [lookalike], [lookalike])


def test_reports_each_foreign_step_once(selector, example_pipeline, make_step):
    """Name a foreign step once, even when it is in both progress lists."""
    lookalike = make_step("detect")

    with pytest.raises(InvalidExecutionStateError) as error:
        selector.execute(example_pipeline, [lookalike], [lookalike])

    assert str(error.value) == "Steps not taken from the pipeline: detect."


def test_rejects_equal_copy_of_pipeline_step(selector, example_pipeline):
    """Match by identity, so even an equal copy is rejected."""
    original = steps(example_pipeline, "detect")[0]
    duplicate = copy.copy(original)
    assert duplicate == original

    with pytest.raises(InvalidExecutionStateError, match="detect"):
        selector.execute(example_pipeline, [duplicate], [])


def test_rejects_step_repeated_in_started_steps(selector, example_pipeline):
    """Reject a step started twice."""
    detect = steps(example_pipeline, "detect")

    with pytest.raises(InvalidExecutionStateError, match="started_steps: detect"):
        selector.execute(example_pipeline, detect * 2, [])


def test_rejects_step_repeated_in_completed_steps(selector, example_pipeline):
    """Reject a step completed twice."""
    detect = steps(example_pipeline, "detect")

    with pytest.raises(InvalidExecutionStateError, match="completed_steps: detect"):
        selector.execute(example_pipeline, detect, detect * 2)


def test_rejects_completed_step_never_started(selector, example_pipeline):
    """Reject a completed step missing from the cumulative started steps."""
    detect = steps(example_pipeline, "detect")

    with pytest.raises(InvalidExecutionStateError, match="never started: detect"):
        selector.execute(example_pipeline, [], detect)


def test_error_is_a_value_error():
    """Keep the execution state error catchable as a ValueError."""
    assert issubclass(InvalidExecutionStateError, ValueError)


@pytest.mark.parametrize(
    ("pipeline", "started", "completed", "loc", "error_type"),
    [
        ("not a pipeline", [], [], (1,), "is_instance_of"),
        (None, [], [], (1,), "is_instance_of"),
        ("example", (), [], (2,), "list_type"),
        ("example", [], (), (3,), "list_type"),
        ("example", None, [], (2,), "list_type"),
        ("example", ["detect"], [], (2, 0), "is_instance_of"),
        ("example", [], ["detect"], (3, 0), "is_instance_of"),
    ],
)
def test_rejects_wrong_types(
    selector, example_pipeline, pipeline, started, completed, loc, error_type
):
    """Let Pydantic reject arguments of the wrong type.

    The location counts ``self`` as argument 0, so ``pipeline`` is 1,
    ``started_steps`` is 2 and ``completed_steps`` is 3.
    """
    if pipeline == "example":
        pipeline = example_pipeline

    with pytest.raises(ValidationError) as error:
        selector.execute(pipeline, started, completed)

    [detail] = error.value.errors()
    assert detail["loc"] == loc
    assert detail["type"] == error_type


# Preservation


def test_leaves_inputs_unchanged(selector, example_pipeline):
    """Read the pipeline and the progress without changing them."""
    started = steps(example_pipeline, "detect", "visualize")
    completed = steps(example_pipeline, "detect")
    started_before = list(started)
    completed_before = list(completed)
    pipeline_steps_before = example_pipeline.steps

    selector.execute(example_pipeline, started, completed)

    assert started == started_before
    assert completed == completed_before
    assert all(
        after is before for after, before in zip(started, started_before, strict=True)
    )
    assert all(
        after is before
        for after, before in zip(completed, completed_before, strict=True)
    )
    assert all(
        after is before
        for after, before in zip(
            example_pipeline.steps, pipeline_steps_before, strict=True
        )
    )


def test_returned_list_is_independent(selector, example_pipeline):
    """Changing the result affects neither the pipeline nor later calls."""
    selected = selector.execute(example_pipeline, [], [])
    selected.clear()

    assert names(selector.execute(example_pipeline, [], [])) == ["detect"]
    assert len(example_pipeline.steps) == 3

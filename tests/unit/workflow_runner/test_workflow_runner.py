"""Unit tests for the ``WorkflowRunner``.

The selection cases come from the former ``StepSelector`` suite (ADR 013),
now checked through the execution order. The cases about progress given from
outside (foreign, repeated or never-started steps, identity, order of the
progress lists) no longer apply: the runner builds that state itself
(ADR 016).
"""

import pytest
from pydantic import ValidationError

from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.workflow_runner.step_execution_error import (
    StepExecutionError,
)


def executed(calls: list[str]) -> list[str]:
    """Return the names of the steps whose ``execute`` was called."""
    return [
        call.removesuffix(".execute") for call in calls if call.endswith(".execute")
    ]


# Selection and order


def test_starts_with_steps_without_dependencies(runner, example_pipeline, calls):
    """Run ``detect`` first, then both terminal steps in declaration order."""
    runner.run(example_pipeline)

    assert executed(calls) == ["detect", "visualize", "count"]


def test_runs_independent_steps_in_declaration_order(runner, make_step, calls):
    """Follow the declaration order among steps without dependencies."""
    pipeline = Pipeline(
        pipeline_id="independent",
        steps=(make_step("b"), make_step("a")),
    )

    runner.run(pipeline)

    assert executed(calls) == ["b", "a"]


def test_runs_a_sequential_pipeline_in_chain_order(runner, make_step, calls):
    """Release each step of a chain only after the previous one completes."""
    pipeline = Pipeline(
        pipeline_id="sequential",
        steps=(make_step("c", "b"), make_step("b", "a"), make_step("a")),
    )

    runner.run(pipeline)

    assert executed(calls) == ["a", "b", "c"]


def test_runs_a_single_step_pipeline(runner, make_step, calls):
    """Run the only step once."""
    runner.run(Pipeline(pipeline_id="single", steps=(make_step("a"),)))

    assert executed(calls) == ["a"]


def test_waits_for_every_dependency(runner, make_step, calls):
    """Start a join only after all of its dependencies complete."""
    pipeline = Pipeline(
        pipeline_id="join",
        steps=(make_step("c", "a", "b"), make_step("a"), make_step("b")),
    )

    runner.run(pipeline)

    assert executed(calls) == ["a", "b", "c"]


def test_runs_a_diamond_after_both_branches(runner, make_step, calls):
    """Start ``d`` only after ``b`` and ``c`` are completed."""
    pipeline = Pipeline(
        pipeline_id="diamond",
        steps=(
            make_step("d", "b", "c"),
            make_step("b", "a"),
            make_step("c", "a"),
            make_step("a"),
        ),
    )

    runner.run(pipeline)

    assert executed(calls) == ["a", "b", "c", "d"]


def test_releases_a_dependent_only_after_its_own_branch(runner, make_step, calls):
    """Run ``report`` after ``count``, not as soon as another branch ends."""
    pipeline = Pipeline(
        pipeline_id="branches",
        steps=(
            make_step("report", "count"),
            make_step("detect"),
            make_step("visualize", "detect"),
            make_step("count", "detect"),
        ),
    )

    runner.run(pipeline)

    order = executed(calls)
    assert order == ["detect", "visualize", "count", "report"]
    assert order.index("report") > order.index("count")


def test_follows_declaration_order_not_topological_order(runner, make_step, calls):
    """Run steps declared before their dependencies once these complete."""
    pipeline = Pipeline(
        pipeline_id="unordered",
        steps=(make_step("c", "a"), make_step("b", "a"), make_step("a")),
    )

    runner.run(pipeline)

    assert executed(calls) == ["a", "c", "b"]


def test_finishes_the_current_round_before_newly_ready_steps(runner, make_step, calls):
    """Run ``b``, left from the first round, before ``d``, released by ``a``.

    Regression (ADR 026): a runner that looked for ready steps after every
    completion ran ``d`` first, because it is declared before ``b``.
    """
    pipeline = Pipeline(
        pipeline_id="rounds",
        steps=(make_step("a"), make_step("d", "a"), make_step("b")),
    )

    runner.run(pipeline)

    assert executed(calls) == ["a", "b", "d"]


@pytest.mark.parametrize(
    ("failing", "expected"),
    [
        pytest.param("d", ["a", "b", "d"], id="d-fails-after-b"),
        pytest.param("b", ["a", "b"], id="b-fails-before-d"),
    ],
)
def test_failure_keeps_the_round_order(runner, make_step, calls, failing, expected):
    """Run the same steps as the sequential runner before the failure."""
    pipeline = Pipeline(
        pipeline_id="rounds",
        steps=tuple(
            make_step(name, *deps, fail_on="execute" if name == failing else None)
            for name, deps in (("a", ()), ("d", ("a",)), ("b", ()))
        ),
    )

    with pytest.raises(StepExecutionError) as error:
        runner.run(pipeline)

    assert error.value.step_name == failing
    assert executed(calls) == expected


def test_runs_each_step_exactly_once(runner, example_pipeline, calls):
    """Prepare and execute every step once, in that order."""
    runner.run(example_pipeline)

    assert calls == [
        "detect.prepare",
        "detect.execute",
        "visualize.prepare",
        "visualize.execute",
        "count.prepare",
        "count.execute",
    ]


# Failures and completion


def test_failure_stops_the_run_and_names_the_step(runner, make_step, calls):
    """Wrap the first error and start no dependent step."""
    pipeline = Pipeline(
        pipeline_id="example",
        steps=(
            make_step("detect", fail_on="execute"),
            make_step("visualize", "detect"),
            make_step("count", "detect"),
        ),
    )

    with pytest.raises(StepExecutionError, match="Step 'detect' failed") as error:
        runner.run(pipeline)

    assert error.value.step_name == "detect"
    assert isinstance(error.value.__cause__, ValueError)
    assert calls == ["detect.prepare", "detect.execute"]


def test_failure_stops_independent_siblings_not_yet_started(runner, make_step, calls):
    """Stop at the first failure: ``count`` is not started after ``visualize``."""
    pipeline = Pipeline(
        pipeline_id="example",
        steps=(
            make_step("detect"),
            make_step("visualize", "detect", fail_on="prepare"),
            make_step("count", "detect"),
        ),
    )

    with pytest.raises(StepExecutionError) as error:
        runner.run(pipeline)

    assert error.value.step_name == "visualize"
    assert isinstance(error.value.__cause__, OSError)
    assert "count.prepare" not in calls


def test_step_execution_error_is_a_runtime_error():
    """Keep step failures catchable as ``RuntimeError``."""
    assert issubclass(StepExecutionError, RuntimeError)


def test_incomplete_run_is_never_silent(runner, example_pipeline, calls, monkeypatch):
    """Raise if the selection stops before every step is completed."""
    monkeypatch.setattr(runner, "_ready_steps", lambda *arguments: [])

    with pytest.raises(RuntimeError, match="not completed: detect, visualize, count"):
        runner.run(example_pipeline)

    assert calls == []


# Types and preservation


@pytest.mark.parametrize(
    "argument",
    [
        pytest.param("not a pipeline", id="string"),
        pytest.param(None, id="none"),
        pytest.param({"pipeline_id": "x", "steps": ()}, id="dict"),
    ],
)
def test_rejects_an_argument_that_is_not_a_pipeline(runner, argument):
    """Let Pydantic reject anything other than a ``Pipeline``.

    The location counts ``self`` as argument 0, so ``pipeline`` is 1.
    """
    with pytest.raises(ValidationError) as error:
        runner.run(argument)

    [detail] = error.value.errors()
    assert detail["loc"] == (1,)
    assert detail["type"] == "is_instance_of"


def test_leaves_the_pipeline_unchanged(runner, example_pipeline):
    """Keep the pipeline's own step instances and their fields."""
    steps_before = example_pipeline.steps
    dumps_before = [step.model_dump() for step in steps_before]

    runner.run(example_pipeline)

    assert all(
        after is before
        for after, before in zip(example_pipeline.steps, steps_before, strict=True)
    )
    assert [step.model_dump() for step in example_pipeline.steps] == dumps_before


def test_runner_and_pipeline_can_be_reused(runner, example_pipeline, calls):
    """Keep no state between runs of the same pipeline."""
    runner.run(example_pipeline)
    runner.run(example_pipeline)

    assert executed(calls) == ["detect", "visualize", "count"] * 2

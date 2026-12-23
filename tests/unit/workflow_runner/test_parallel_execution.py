"""Unit tests for the parallel execution of the ``WorkflowRunner`` (ADR 026).

The steps synchronize through ``threading`` primitives instead of sleeping:
a runner that ran the steps one at a time, or that waited for unrelated
steps, would break a barrier or time out an event, and the test would fail
instead of passing by luck. The failure tests wait until the failing future
holds its exception (``failure_recorded``), so no thread interleaving can
change their outcome.
"""

import threading
from collections.abc import Callable
from concurrent.futures import Future

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.components.interface import Component
from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step
from mlops_workflows.workflow_runner import workflow_runner as workflow_runner_module
from mlops_workflows.workflow_runner.step_execution_error import (
    StepExecutionError,
)
from mlops_workflows.workflow_runner.workflow_runner import (
    DEFAULT_MAX_WORKERS,
    WorkflowRunner,
)

TIMEOUT_SECONDS = 5


class ActionComponent(Component):
    """Run an action in ``execute`` and record start and end, without outputs."""

    def __init__(
        self,
        name: str,
        events: list[str],
        action: Callable[[], None] = lambda: None,
    ):
        self.name = name
        self.events = events
        self.action = action

    @property
    def input_types(self) -> tuple[type[ArtifactReference], ...]:
        return ()

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        return ()

    def prepare(self, input_artifacts: list[ArtifactReference]) -> object:
        return input_artifacts

    def execute(self, prepared_data: object) -> list[ArtifactReference]:
        self.events.append(f"{self.name}.start")
        self.action()
        self.events.append(f"{self.name}.end")
        return []


@pytest.fixture
def events() -> list[str]:
    """Return the list shared by the components (``append`` is atomic)."""
    return []


@pytest.fixture
def make_step(events):
    """Build a step that runs ``action`` when executed."""

    def build(
        step_name: str,
        *depends_on: str,
        action: Callable[[], None] = lambda: None,
    ) -> Step:
        return Step(
            step_name=step_name,
            component=ActionComponent(step_name, events, action),
            depends_on=depends_on,
        )

    return build


@pytest.fixture
def failure_recorded(monkeypatch) -> threading.Event:
    """Return an event set once a future has stored a step's exception.

    A sibling that waits for it is still running when the runner can first
    see the failure. Waiting only for the failing action to start would be
    racy: the sibling could finish before the failure reaches its future.
    """
    recorded = threading.Event()
    original = Future.set_exception

    def set_exception(self: Future, exception: BaseException | None) -> None:
        original(self, exception)
        recorded.set()

    monkeypatch.setattr(Future, "set_exception", set_exception)
    return recorded


def wait_for(event: threading.Event) -> Callable[[], None]:
    """Return an action that fails if ``event`` is not set in time."""

    def action() -> None:
        if not event.wait(TIMEOUT_SECONDS):
            raise TimeoutError("The event was never set.")

    return action


def test_independent_steps_run_at_the_same_time(make_step):
    """Run both branches of a fan-out together.

    Each branch waits at a barrier for the other; one at a time, the first
    would break the barrier and the run would fail.
    """
    barrier = threading.Barrier(2, timeout=TIMEOUT_SECONDS)
    pipeline = Pipeline(
        pipeline_id="fan-out",
        steps=(
            make_step("detect"),
            make_step("visualize", "detect", action=barrier.wait),
            make_step("count", "detect", action=barrier.wait),
        ),
    )

    WorkflowRunner(max_workers=2).run(pipeline)


def test_runs_any_number_of_independent_steps_together(make_step):
    """Run five independent steps at once with five threads."""
    barrier = threading.Barrier(5, timeout=TIMEOUT_SECONDS)
    pipeline = Pipeline(
        pipeline_id="wide",
        steps=tuple(make_step(f"s{i}", action=barrier.wait) for i in range(5)),
    )

    WorkflowRunner(max_workers=5).run(pipeline)


def test_dependents_start_only_after_their_dependencies_end(make_step, events):
    """Keep the dependency order with several threads."""
    pipeline = Pipeline(
        pipeline_id="diamond",
        steps=(
            make_step("d", "b", "c"),
            make_step("b", "a"),
            make_step("c", "a"),
            make_step("a"),
        ),
    )

    WorkflowRunner(max_workers=4).run(pipeline)

    assert events.index("a.end") < events.index("b.start")
    assert events.index("a.end") < events.index("c.start")
    assert events.index("b.end") < events.index("d.start")
    assert events.index("c.end") < events.index("d.start")


def test_releases_a_step_without_waiting_for_unrelated_steps(make_step):
    """Start ``after_fast`` while ``slow`` is still running.

    ``slow`` only ends when ``after_fast`` runs; a runner that waited for
    the whole group of ready steps would never start ``after_fast``, and
    ``slow`` would time out.
    """
    released = threading.Event()
    pipeline = Pipeline(
        pipeline_id="branches",
        steps=(
            make_step("slow", action=wait_for(released)),
            make_step("fast"),
            make_step("after_fast", "fast", action=released.set),
        ),
    )

    WorkflowRunner(max_workers=2).run(pipeline)


def test_fills_free_threads_with_the_next_round_at_once(make_step, monkeypatch):
    """Start ``w`` when ``x`` and ``y`` end together, without another completion.

    Three threads; the first round is ``x``, ``y``, ``hold`` and ``v``, so
    ``v`` waits as pending. ``x`` and ``y`` are reported done in the same
    ``wait``: ``v`` takes one free thread and ``w`` (ready once ``x`` ends)
    must take the other. ``hold`` and ``v`` only end after ``w`` runs, so a
    runner that left the thread idle until the next completion would hang
    and time out.
    """
    w_ran = threading.Event()
    both_done = threading.Barrier(2, timeout=TIMEOUT_SECONDS)
    pipeline = Pipeline(
        pipeline_id="refill",
        steps=(
            make_step("x", action=both_done.wait),
            make_step("y", action=both_done.wait),
            make_step("hold", action=wait_for(w_ran)),
            make_step("v", action=wait_for(w_ran)),
            make_step("w", "x", action=w_ran.set),
        ),
    )
    original_wait = workflow_runner_module.wait

    def grouped_wait(futures, return_when):
        """Wait as usual, then give a step at the same barrier time to end."""
        original_wait(futures, return_when=return_when)
        original_wait(futures, timeout=0.5)
        done = {future for future in futures if future.done()}
        return done, set(futures) - done

    monkeypatch.setattr(workflow_runner_module, "wait", grouped_wait)

    WorkflowRunner(max_workers=3).run(pipeline)


def test_failure_lets_running_steps_finish_and_starts_no_new_step(
    make_step, events, failure_recorded
):
    """Report the failing step, wait for the running sibling, start nothing.

    ``count`` is already running when ``visualize`` fails: it is allowed to
    finish, and ``report``, which depends on it, is not started.
    """

    def fail() -> None:
        raise ValueError("visualize could not process its inputs.")

    pipeline = Pipeline(
        pipeline_id="failure",
        steps=(
            make_step("detect"),
            make_step("visualize", "detect", action=fail),
            make_step("count", "detect", action=wait_for(failure_recorded)),
            make_step("report", "count"),
        ),
    )

    with pytest.raises(StepExecutionError) as error:
        WorkflowRunner(max_workers=2).run(pipeline)

    assert error.value.step_name == "visualize"
    assert isinstance(error.value.__cause__, ValueError)
    assert "count.end" in events
    assert "report.start" not in events


def test_ready_step_without_a_free_thread_never_starts_after_a_failure(
    make_step, events, failure_recorded
):
    """Start ``c`` neither late nor from a queue once ``a`` has failed.

    With two threads, ``a`` and ``b`` take both; ``c`` is ready but waits
    for a free thread. ``a`` fails while ``b`` still runs, so ``c`` must not
    start. Regression: a version that queued every ready step in the pool
    started ``c`` as soon as a thread was free.
    """

    def fail() -> None:
        raise ValueError("a failed")

    pipeline = Pipeline(
        pipeline_id="queue",
        steps=(
            make_step("a", action=fail),
            make_step("b", action=wait_for(failure_recorded)),
            make_step("c"),
        ),
    )

    with pytest.raises(StepExecutionError) as error:
        WorkflowRunner(max_workers=2).run(pipeline)

    assert error.value.step_name == "a"
    assert "b.end" in events
    assert "c.start" not in events


@pytest.mark.parametrize("max_workers", [1, 2])
def test_an_error_that_is_not_an_exception_propagates_unchanged(make_step, max_workers):
    """Let ``SystemExit`` through without ``StepExecutionError``, as before."""

    def leave() -> None:
        raise SystemExit(3)

    pipeline = Pipeline(pipeline_id="exit", steps=(make_step("a", action=leave),))

    with pytest.raises(SystemExit) as error:
        WorkflowRunner(max_workers=max_workers).run(pipeline)

    assert error.value.code == 3


def test_one_thread_runs_one_step_at_a_time(make_step):
    """Never overlap steps when ``max_workers`` is 1."""
    lock = threading.Lock()
    active = 0
    peak = 0

    def track() -> None:
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        threading.Event().wait(0.01)
        with lock:
            active -= 1

    pipeline = Pipeline(
        pipeline_id="wide",
        steps=tuple(make_step(f"s{i}", action=track) for i in range(4)),
    )

    WorkflowRunner(max_workers=1).run(pipeline)

    assert peak == 1


def test_leaves_no_thread_behind(make_step):
    """Close the pool at the end of every run, also after a failure."""

    def fail() -> None:
        raise ValueError("boom")

    WorkflowRunner().run(Pipeline(pipeline_id="ok", steps=(make_step("a"),)))
    with pytest.raises(StepExecutionError):
        WorkflowRunner().run(
            Pipeline(pipeline_id="fails", steps=(make_step("a", action=fail),))
        )

    assert not [
        thread for thread in threading.enumerate() if thread.name.startswith("step")
    ]


def test_default_max_workers():
    """Use ``DEFAULT_MAX_WORKERS`` when the caller does not choose."""
    assert WorkflowRunner().max_workers == DEFAULT_MAX_WORKERS


@pytest.mark.parametrize(
    "max_workers",
    [
        pytest.param(0, id="zero"),
        pytest.param(-1, id="negative"),
        pytest.param("2", id="string"),
        pytest.param(2.0, id="float"),
        pytest.param(True, id="bool"),
    ],
)
def test_rejects_an_invalid_max_workers(max_workers):
    """Let Pydantic reject sizes below 1 and values that are not ``int``."""
    with pytest.raises(ValidationError):
        WorkflowRunner(max_workers=max_workers)

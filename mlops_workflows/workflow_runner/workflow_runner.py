"""Run a pipeline, starting each step as soon as its dependencies complete."""

from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from typing import Annotated

from pydantic import ConfigDict, Field, InstanceOf, validate_call

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step
from mlops_workflows.workflow_runner.step_execution_error import (
    StepExecutionError,
)

DEFAULT_MAX_WORKERS = 4
"""Steps that may run at the same time when the caller does not choose."""


class WorkflowRunner:
    """Coordinate the steps of a pipeline until completion or failure.

    A step is ready when it has not started and every step it depends on is
    completed. The ready steps form a round, in the declaration order of
    ``pipeline.steps``; they are handed to a thread pool as threads become
    free, and at most ``max_workers`` steps run at the same time, so
    independent steps (for example, two steps that only read the same
    detections) run together. Once a round has been handed out, the next
    one is looked for after every completion, so a step starts as soon as
    its own dependencies complete and a thread is free, without waiting for
    unrelated steps. The runner never submits more steps than it has
    threads, so no step waits in the pool's queue. With ``max_workers=1``
    the steps run one at a time, in the same order as the sequential runner
    of ADR 016, which ran each round to the end before the next.

    Threads help because the heavy work of the components (ONNX inference,
    OpenCV, file I/O) releases the GIL. Every step has its own component and
    writes its own outputs (the ``Pipeline`` refuses two producers of the
    same file), so steps share nothing but files they only read.

    The progress of each run (``started``, ``completed`` and the running
    futures) lives in local variables of ``run`` and is changed only by the
    calling thread; the pool threads only call ``step.execute``. The runner
    keeps no state between runs.

    The first failure stops the run: no further step is started, and steps
    already running are allowed to finish (a thread cannot be stopped from
    outside); then ``StepExecutionError`` names the step that failed first.
    An error that is not an ``Exception`` (``KeyboardInterrupt``,
    ``SystemExit``) propagates unchanged. Outputs already written are kept.
    """

    @validate_call(config=ConfigDict(strict=True))
    def __init__(
        self, max_workers: Annotated[int, Field(ge=1)] = DEFAULT_MAX_WORKERS
    ) -> None:
        """Keep the size of the thread pool; Pydantic rejects values below 1."""
        self.max_workers = max_workers

    @validate_call(config=ConfigDict(strict=True))
    def run(self, pipeline: InstanceOf[Pipeline]) -> None:
        """Run every step of the pipeline, respecting its dependencies.

        The run succeeds only when the completed steps are exactly the steps
        of the pipeline; otherwise it raises instead of finishing silently.
        Pydantic validates the argument type.
        """
        started: set[str] = set()
        completed: set[str] = set()
        pending: list[Step] = []
        running: dict[Future[list[ArtifactReference]], Step] = {}
        failure: tuple[str, BaseException] | None = None

        with ThreadPoolExecutor(
            max_workers=self.max_workers, thread_name_prefix="step"
        ) as pool:
            while True:
                if failure is None:
                    # A new round of ready steps starts only when the previous
                    # one has been handed out, as in the sequential runner.
                    # Submit only what can start now: nothing waits in the
                    # pool's queue, so after a failure no step starts late.
                    while len(running) < self.max_workers:
                        if not pending:
                            pending = self._ready_steps(
                                pipeline.steps, started, completed
                            )
                        if not pending:
                            break
                        step = pending.pop(0)
                        started.add(step.step_name)
                        running[pool.submit(step.execute)] = step

                if not running:
                    break

                done, _ = wait(running, return_when=FIRST_COMPLETED)
                # Submission order, so the outcome does not depend on the
                # iteration order of the ``done`` set.
                for future in [future for future in running if future in done]:
                    step = running.pop(future)
                    error = future.exception()
                    if error is None:
                        completed.add(step.step_name)
                    elif failure is None:
                        failure = (step.step_name, error)

        if failure is not None:
            step_name, error = failure
            # Like the sequential runner, wrap only ``Exception``: a
            # ``KeyboardInterrupt`` or ``SystemExit`` propagates unchanged.
            if not isinstance(error, Exception):
                raise error
            raise StepExecutionError(step_name) from error

        expected = {step.step_name for step in pipeline.steps}
        if completed != expected:
            missing = [
                step.step_name
                for step in pipeline.steps
                if step.step_name not in completed
            ]
            raise RuntimeError(
                f"Workflow '{pipeline.pipeline_id}' ended with steps not "
                f"completed: {', '.join(missing)}."
            )

    @staticmethod
    def _ready_steps(
        steps: tuple[Step, ...],
        started: set[str],
        completed: set[str],
    ) -> list[Step]:
        """Return the unstarted steps whose dependencies are all completed."""
        return [
            step
            for step in steps
            if step.step_name not in started
            and all(dependency in completed for dependency in step.depends_on)
        ]

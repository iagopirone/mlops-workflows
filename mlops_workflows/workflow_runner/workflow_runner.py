"""Run a pipeline step by step, selecting the steps that are ready."""

from pydantic import ConfigDict, InstanceOf, validate_call

from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step
from mlops_workflows.workflow_runner.step_execution_error import (
    StepExecutionError,
)


class WorkflowRunner:
    """Coordinate the steps of a pipeline until completion or failure.

    A step is ready when it has not started and every step it depends on is
    completed. The progress of each run lives in local variables of ``run``,
    keyed by ``step_name``, so the runner keeps no state between runs. Ready
    steps run one at a time, in the declaration order of ``pipeline.steps``.
    The first failure stops the run: no further step is started, and outputs
    already written are kept.
    """

    @validate_call(config=ConfigDict(strict=True))
    def run(self, pipeline: InstanceOf[Pipeline]) -> None:
        """Run every step of the pipeline, respecting its dependencies.

        The run succeeds only when the completed steps are exactly the steps
        of the pipeline; otherwise it raises instead of finishing silently.
        Pydantic validates the argument type.
        """
        started: set[str] = set()
        completed: set[str] = set()

        while ready := self._ready_steps(pipeline.steps, started, completed):
            for step in ready:
                started.add(step.step_name)
                try:
                    step.execute()
                except Exception as error:
                    raise StepExecutionError(step.step_name) from error
                completed.add(step.step_name)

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

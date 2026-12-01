"""Select the pipeline steps that are ready to start."""

from collections import Counter

from pydantic import ConfigDict, InstanceOf, validate_call

from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step
from mlops_workflows.step_selector.invalid_execution_state_error import (
    InvalidExecutionStateError,
)


class StepSelector:
    """Identify the steps whose dependencies are completed.

    The selector keeps no state and runs nothing: it only reads the pipeline
    and the progress of one execution. ``started_steps`` is cumulative, so a
    completed step stays in it. Steps are matched by ``step_name`` and must be
    the very instances held by the pipeline.
    """

    @validate_call(config=ConfigDict(strict=True))
    def execute(
        self,
        pipeline: InstanceOf[Pipeline],
        started_steps: list[InstanceOf[Step]],
        completed_steps: list[InstanceOf[Step]],
    ) -> list[Step]:
        """Return the unstarted steps whose dependencies are all completed.

        The result follows the declaration order of ``pipeline.steps``.
        Terminal steps get no special treatment. An empty list means either
        that every step is completed or that no step can start yet, because
        steps are running or blocked; telling them apart is up to the
        caller, which tracks the completion of the workflow.

        Pydantic validates the argument types; the progress rules are
        checked here.
        """
        self._check_progress(pipeline, started_steps, completed_steps)

        started = {step.step_name for step in started_steps}
        completed = {step.step_name for step in completed_steps}

        return [
            step
            for step in pipeline.steps
            if step.step_name not in started
            and all(dependency in completed for dependency in step.depends_on)
        ]

    @staticmethod
    def _check_progress(
        pipeline: Pipeline,
        started_steps: list[Step],
        completed_steps: list[Step],
    ) -> None:
        steps_by_name = {step.step_name: step for step in pipeline.steps}

        foreign = list(
            dict.fromkeys(
                step.step_name
                for step in (*started_steps, *completed_steps)
                if steps_by_name.get(step.step_name) is not step
            )
        )
        if foreign:
            raise InvalidExecutionStateError(
                f"Steps not taken from the pipeline: {', '.join(foreign)}."
            )

        for field_name, steps in (
            ("started_steps", started_steps),
            ("completed_steps", completed_steps),
        ):
            counts = Counter(step.step_name for step in steps)
            repeated = [name for name, count in counts.items() if count > 1]
            if repeated:
                raise InvalidExecutionStateError(
                    f"Steps repeated in {field_name}: {', '.join(repeated)}."
                )

        started = {step.step_name for step in started_steps}
        not_started = [
            step.step_name for step in completed_steps if step.step_name not in started
        ]
        if not_started:
            raise InvalidExecutionStateError(
                f"Completed steps that were never started: {', '.join(not_started)}."
            )

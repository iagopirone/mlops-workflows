"""Provide simulated steps and pipelines for the workflow runner tests.

Every step uses a recording component that writes nothing: it records its
calls in a shared list, so the tests can check which steps ran and in which
order, and it can fail on demand. These fixtures are local on purpose: they
do not change the scope of the other suites.
"""

import pytest

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.components.interface import Component
from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step
from mlops_workflows.workflow_runner.workflow_runner import WorkflowRunner


class RecordingComponent(Component):
    """Record calls and fail on demand, without outputs."""

    def __init__(self, name: str, calls: list[str], fail_on: str | None = None):
        self.name = name
        self.calls = calls
        self.fail_on = fail_on

    @property
    def input_types(self) -> tuple[type[ArtifactReference], ...]:
        return ()

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        return ()

    def prepare(self, input_artifacts: list[ArtifactReference]) -> object:
        self.calls.append(f"{self.name}.prepare")
        if self.fail_on == "prepare":
            raise OSError(f"{self.name} could not load its inputs.")
        return input_artifacts

    def execute(self, prepared_data: object) -> list[ArtifactReference]:
        self.calls.append(f"{self.name}.execute")
        if self.fail_on == "execute":
            raise ValueError(f"{self.name} could not process its inputs.")
        return []


@pytest.fixture
def calls() -> list[str]:
    """Return the list shared by the recording components."""
    return []


@pytest.fixture
def make_step(calls):
    """Build a step backed by a recording component."""

    def build(
        step_name: str,
        *depends_on: str,
        fail_on: str | None = None,
    ) -> Step:
        return Step(
            step_name=step_name,
            component=RecordingComponent(step_name, calls, fail_on),
            depends_on=depends_on,
        )

    return build


@pytest.fixture
def example_pipeline(make_step) -> Pipeline:
    """Build detect -> (visualize, count), with two terminal steps."""
    return Pipeline(
        pipeline_id="example",
        steps=(
            make_step("detect"),
            make_step("visualize", "detect"),
            make_step("count", "detect"),
        ),
    )


@pytest.fixture
def runner() -> WorkflowRunner:
    """Return a runner with one thread, so the execution order is fixed.

    The order and failure tests check the sequential semantics, which
    ``max_workers=1`` keeps; the parallel behavior has its own tests in
    ``test_parallel_execution.py``.
    """
    return WorkflowRunner(max_workers=1)

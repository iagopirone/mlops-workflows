"""Provide placeholder steps and pipelines for the step selection tests.

The selector never runs components, so every step uses a placeholder that
only fills the ``component`` field. These fixtures are local on purpose:
they do not change the scope of the other suites.
"""

import pytest

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.components.interface import Component
from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step
from mlops_workflows.step_selector.step_selector import StepSelector


class PlaceholderComponent(Component):
    """Fill a step without implementing any processing."""

    def prepare(self, input_artifacts: list[ArtifactReference]) -> object:
        raise NotImplementedError

    def execute(self, prepared_data: object) -> list[ArtifactReference]:
        raise NotImplementedError


@pytest.fixture
def make_step():
    """Build a step with a placeholder component."""

    def build(step_name: str, *depends_on: str) -> Step:
        return Step(
            step_name=step_name,
            component=PlaceholderComponent(),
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
def selector() -> StepSelector:
    """Return the selector under test."""
    return StepSelector()

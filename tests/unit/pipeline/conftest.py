"""Provide simulated components for the pipeline tests.

Pipeline validation never runs the components, so the structure tests use a
placeholder that only fills the ``component`` field of each step. The tests
of ``Step.execute`` use a recording component, which returns preconfigured
references and can fail on demand, and a writing component, which saves a
text artifact so the tests can observe what is on disk. They are exposed
through fixtures because the suite imports test modules in ``importlib``
mode.
"""

import pytest

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.artifacts.text.text_content import TextContent
from mlops_workflows.artifacts.text.text_reference import TextReference
from mlops_workflows.components.interface import Component


class PlaceholderComponent(Component):
    """Fill a step without implementing any processing."""

    def prepare(self, input_artifacts: list[ArtifactReference]) -> object:
        raise NotImplementedError

    def execute(self, prepared_data: object) -> list[ArtifactReference]:
        raise NotImplementedError


class RecordingComponent(Component):
    """Record calls and return preconfigured output references."""

    def __init__(
        self,
        name: str,
        calls: list[str],
        outputs: tuple[ArtifactReference, ...] = (),
        fail_on: str | None = None,
    ):
        self.name = name
        self.calls = calls
        self.outputs = outputs
        self.fail_on = fail_on
        self.received: list[ArtifactReference] | None = None

    def prepare(self, input_artifacts: list[ArtifactReference]) -> object:
        self.calls.append(f"{self.name}.prepare")
        self.received = input_artifacts
        if self.fail_on == "prepare":
            raise OSError(f"{self.name} could not load its inputs.")
        return input_artifacts

    def execute(self, prepared_data: object) -> list[ArtifactReference]:
        self.calls.append(f"{self.name}.execute")
        if self.fail_on == "execute":
            raise ValueError(f"{self.name} could not process its inputs.")
        return list(self.outputs)


class WritingComponent(Component):
    """Save a text artifact to its own output reference."""

    def __init__(self, text: str, output_reference: TextReference):
        self.text = text
        self.output_reference = output_reference

    def prepare(self, input_artifacts: list[ArtifactReference]) -> object:
        return None

    def execute(self, prepared_data: object) -> list[ArtifactReference]:
        TextContent(data=self.text).dematerialize(self.output_reference)
        return [self.output_reference]


@pytest.fixture
def component() -> Component:
    """Return a component that is never executed."""
    return PlaceholderComponent()


@pytest.fixture
def calls() -> list[str]:
    """Return the list shared by the recording components."""
    return []


@pytest.fixture
def recording_component(calls):
    """Build a recording component that shares the ``calls`` list."""

    def build(
        name: str,
        outputs: tuple[ArtifactReference, ...] = (),
        fail_on: str | None = None,
    ) -> RecordingComponent:
        return RecordingComponent(name, calls, outputs, fail_on)

    return build


@pytest.fixture
def writing_component():
    """Build a component that writes a text file to its output reference."""
    return WritingComponent

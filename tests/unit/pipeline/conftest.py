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
    """Fill a step without implementing any processing.

    The declared inputs and outputs are configurable, so the structure tests
    can wire steps freely while ``Step`` still checks the inputs.
    """

    def __init__(
        self,
        input_types: tuple[type[ArtifactReference], ...] = (),
        outputs: tuple[ArtifactReference, ...] = (),
    ):
        self._input_types = input_types
        self._outputs = outputs

    @property
    def input_types(self) -> tuple[type[ArtifactReference], ...]:
        return self._input_types

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        return self._outputs

    def prepare(self, input_artifacts: list[ArtifactReference]) -> object:
        raise NotImplementedError

    def execute(self, prepared_data: object) -> list[ArtifactReference]:
        raise NotImplementedError


class RecordingComponent(Component):
    """Record calls and return preconfigured output references.

    ``outputs`` is what the component declares; ``returned`` is what
    ``execute`` returns, the declared outputs unless given, so the tests can
    simulate a component that breaks its own declaration.
    """

    def __init__(
        self,
        name: str,
        calls: list[str],
        outputs: tuple[ArtifactReference, ...] = (),
        fail_on: str | None = None,
        input_types: tuple[type[ArtifactReference], ...] = (),
        returned: tuple[ArtifactReference, ...] | None = None,
    ):
        self.name = name
        self.calls = calls
        self.outputs = outputs
        self.fail_on = fail_on
        self._input_types = input_types
        self.returned = outputs if returned is None else returned
        self.received: list[ArtifactReference] | None = None

    @property
    def input_types(self) -> tuple[type[ArtifactReference], ...]:
        return self._input_types

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        return self.outputs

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
        return list(self.returned)


class WritingComponent(Component):
    """Save a text artifact to its own output reference.

    ``declared`` overrides the declared output, the written reference unless
    given, to simulate a component that writes somewhere else.
    """

    def __init__(
        self,
        text: str,
        output_reference: TextReference,
        declared: TextReference | None = None,
    ):
        self.text = text
        self.output_reference = output_reference
        self.declared = output_reference if declared is None else declared

    @property
    def input_types(self) -> tuple[type[ArtifactReference], ...]:
        return ()

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        return (self.declared,)

    def prepare(self, input_artifacts: list[ArtifactReference]) -> object:
        return None

    def execute(self, prepared_data: object) -> list[ArtifactReference]:
        TextContent(data=self.text).dematerialize(self.output_reference)
        return [self.output_reference]


@pytest.fixture
def component() -> Component:
    """Return a component that is never executed, without inputs or outputs."""
    return PlaceholderComponent()


@pytest.fixture
def placeholder():
    """Build a never-executed component with the given inputs and outputs."""

    def build(
        *input_types: type[ArtifactReference],
        outputs: tuple[ArtifactReference, ...] = (),
    ) -> PlaceholderComponent:
        return PlaceholderComponent(input_types, outputs)

    return build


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
        input_types: tuple[type[ArtifactReference], ...] = (),
        returned: tuple[ArtifactReference, ...] | None = None,
    ) -> RecordingComponent:
        return RecordingComponent(name, calls, outputs, fail_on, input_types, returned)

    return build


@pytest.fixture
def writing_component():
    """Build a component that writes a text file to its output reference."""
    return WritingComponent

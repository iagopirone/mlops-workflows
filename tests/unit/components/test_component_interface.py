"""Test the input checks shared by every component."""

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.artifacts.text.text_reference import TextReference
from mlops_workflows.components.interface import Component


class DeclaredComponent(Component):
    """Declare the given input types and never run."""

    def __init__(self, *input_types: type[ArtifactReference]):
        self._input_types = input_types

    @property
    def input_types(self) -> tuple[type[ArtifactReference], ...]:
        return self._input_types

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        return ()

    def prepare(self, input_artifacts: list[ArtifactReference]) -> object:
        raise NotImplementedError

    def execute(self, prepared_data: object) -> list[ArtifactReference]:
        raise NotImplementedError


IMAGE = ImageReference(name="image", location="image.png")
DETECTIONS = DetectionReference(name="detections", location="detections.json")
TEXT = TextReference(name="text", location="text.txt")


def test_interface_requires_the_declarations():
    """Refuse a subclass that does not declare its inputs and outputs."""

    class Undeclared(Component):
        def prepare(self, input_artifacts):
            return None

        def execute(self, prepared_data):
            return []

    with pytest.raises(TypeError, match="abstract"):
        Undeclared()


@pytest.mark.parametrize("inputs", [[IMAGE, DETECTIONS], (IMAGE, DETECTIONS)])
def test_matching_inputs_are_returned_as_a_tuple(inputs):
    """Accept a list or a tuple with the declared types, in order."""
    component = DeclaredComponent(ImageReference, DetectionReference)

    assert component.validate_inputs(inputs) == (IMAGE, DETECTIONS)


def test_no_declared_inputs_accepts_only_an_empty_sequence():
    """Accept no inputs when the component declares none."""
    component = DeclaredComponent()

    assert component.validate_inputs([]) == ()

    with pytest.raises(ValidationError):
        component.validate_inputs([IMAGE])


@pytest.mark.parametrize(
    "inputs",
    [
        [],
        [IMAGE],
        [DETECTIONS, IMAGE],
        [IMAGE, TEXT],
        [IMAGE, DETECTIONS, DETECTIONS],
        [IMAGE, {"name": "detections", "location": "detections.json"}],
    ],
)
def test_mismatched_inputs_are_rejected(inputs):
    """Reject a wrong count, order or type, and dicts posing as references."""
    component = DeclaredComponent(ImageReference, DetectionReference)

    with pytest.raises(ValidationError):
        component.validate_inputs(inputs)

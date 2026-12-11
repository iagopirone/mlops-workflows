"""Store references as plain data and rebuild them in their own class."""

import json

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.class_count.class_count_reference import (
    ClassCountReference,
)
from mlops_workflows.artifacts.detection.detection_reference import (
    DetectionReference,
)
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.artifacts.reference_serialization import SerializedReference
from mlops_workflows.artifacts.report.execution_report_reference import (
    ExecutionReportReference,
)
from mlops_workflows.artifacts.text.text_reference import TextReference
from mlops_workflows.artifacts.video.video_reference import VideoReference


@pytest.mark.parametrize(
    ("reference_class", "tag"),
    [
        (ImageReference, "image"),
        (VideoReference, "video"),
        (DetectionReference, "detection"),
        (TextReference, "text"),
        (ClassCountReference, "class_count"),
        (ExecutionReportReference, "execution_report"),
    ],
)
def test_round_trip_keeps_the_class(reference_class, tag):
    """Rebuild every reference type through JSON with its own class."""
    reference = reference_class(name="artifact", location="/data/artifact")

    serialized = SerializedReference.from_reference(reference)
    rebuilt = SerializedReference.model_validate_json(
        serialized.model_dump_json()
    ).to_reference()

    assert serialized.type == tag
    assert type(rebuilt) is reference_class
    assert rebuilt == reference


def test_json_names_the_type():
    """Write the type tag next to the name and the location."""
    serialized = SerializedReference.from_reference(
        ImageReference(name="image", location="in.png")
    )

    assert json.loads(serialized.model_dump_json()) == {
        "type": "image",
        "name": "image",
        "location": "in.png",
    }


def test_rejects_an_unknown_type_tag():
    """Refuse a stored reference whose type has no class."""
    with pytest.raises(ValidationError):
        SerializedReference.model_validate_json(
            '{"type": "audio", "name": "a", "location": "a.wav"}'
        )


def test_rejects_a_reference_class_without_tag():
    """Refuse to store a reference class missing from the table."""

    class OtherReference(ArtifactReference):
        def materialize(self):
            raise NotImplementedError

    with pytest.raises(ValueError, match="No type tag"):
        SerializedReference.from_reference(OtherReference(name="x", location="x"))


def test_rejects_extra_fields():
    """Refuse fields that are not part of a stored reference."""
    with pytest.raises(ValidationError):
        SerializedReference.model_validate_json(
            '{"type": "image", "name": "a", "location": "a.png", "size": 3}'
        )


def test_rebuilt_reference_is_validated_again():
    """Apply the reference's own rules when rebuilding it."""
    serialized = SerializedReference(type="image", name="image", location="  ")

    with pytest.raises(ValidationError):
        serialized.to_reference()

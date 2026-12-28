"""Test DetectionContent validation and the location it returns.

The ``detections`` fixture comes from ``tests/conftest.py``. The content of the
saved JSON file is tested in ``tests/integration/artifacts/detection/``.
"""

from pathlib import Path

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.detection.detection_content import (
    DetectionContent,
)
from mlops_workflows.artifacts.detection.detection_reference import (
    DetectionReference,
)


def _reference(path: Path) -> DetectionReference:
    """Point a reference to a JSON file."""
    return DetectionReference(name="detections", location=str(path))


def test_content_requires_data():
    """Require data when creating detection content."""
    with pytest.raises(ValidationError):
        DetectionContent()


def test_content_accepts_an_empty_list():
    """Allow content without detections."""
    assert DetectionContent(data=[]).data == []


@pytest.mark.parametrize(
    "data",
    [
        None,
        "detections",
        Detection(cls="WBC", conf=0.9, box=[1, 2, 3, 4]),
        (Detection(cls="WBC", conf=0.9, box=[1, 2, 3, 4]),),
    ],
)
def test_content_rejects_data_that_is_not_a_list(data: object):
    """Reject values that are not lists, including tuples in strict mode."""
    with pytest.raises(ValidationError):
        DetectionContent(data=data)


@pytest.mark.parametrize("item", [None, "WBC", 1])
def test_content_rejects_items_that_are_not_detections(
    detections: list[Detection],
    item: object,
):
    """Reject a list that contains anything other than detections."""
    with pytest.raises(ValidationError):
        DetectionContent(data=[*detections, item])


def test_content_rejects_extra_fields(detections: list[Detection]):
    """Reject fields other than data."""
    with pytest.raises(ValidationError):
        DetectionContent(data=detections, source="model")


def test_content_validates_assignment(detections: list[Detection]):
    """Reject incompatible data assigned after construction."""
    content = DetectionContent(data=detections)

    with pytest.raises(ValidationError):
        content.data = "detections"

    assert content.data == detections


def test_dematerialize_returns_the_reference_location(
    tmp_path: Path,
    detections: list[Detection],
):
    """Return the location where the detections were saved."""
    reference = _reference(tmp_path / "detections.json")

    location = DetectionContent(data=detections).dematerialize(reference)

    assert location == reference.location

"""Test the JSON file written by DetectionContent.

The saved file is read directly with ``json`` so these tests do not depend on
``DetectionReference.materialize()``. The ``detections`` fixture comes from
``tests/conftest.py``.
"""

import json
from pathlib import Path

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


def _saved(path: Path) -> object:
    """Read the saved JSON file without materializing it."""
    return json.loads(path.read_text(encoding="utf-8"))


def test_dematerialize_saves_detections_as_a_json_list(
    tmp_path: Path,
    detections: list[Detection],
):
    """Save every field of every detection, in order."""
    path = tmp_path / "detections.json"

    DetectionContent(data=detections).dematerialize(_reference(path))

    assert _saved(path) == [
        {"cls": "WBC", "conf": 0.95, "box": [10.0, 20.0, 100.0, 200.0]},
        {"cls": "RBC", "conf": None, "box": [30.5, 40.0, 150.0, 250.25]},
    ]


def test_dematerialize_saves_missing_confidence_as_null(tmp_path: Path):
    """Keep conf as JSON null instead of inventing a value."""
    path = tmp_path / "detections.json"
    content = DetectionContent(data=[Detection(cls="WBC", conf=None, box=[1, 2, 3, 4])])

    content.dematerialize(_reference(path))

    assert _saved(path)[0]["conf"] is None


def test_dematerialize_saves_an_empty_list(tmp_path: Path):
    """Save content without detections as an empty JSON list."""
    path = tmp_path / "detections.json"

    DetectionContent(data=[]).dematerialize(_reference(path))

    assert _saved(path) == []


def test_dematerialize_creates_parent_directories(
    tmp_path: Path,
    detections: list[Detection],
):
    """Create missing parent directories before saving."""
    path = tmp_path / "nested" / "run" / "detections.json"

    DetectionContent(data=detections).dematerialize(_reference(path))

    assert path.is_file()


def test_dematerialize_overwrites_an_existing_file(
    tmp_path: Path,
    detections: list[Detection],
):
    """Replace the previous content of the destination file."""
    path = tmp_path / "detections.json"
    path.write_text("previous content", encoding="utf-8")

    DetectionContent(data=detections[:1]).dematerialize(_reference(path))

    assert _saved(path) == [
        {"cls": "WBC", "conf": 0.95, "box": [10.0, 20.0, 100.0, 200.0]},
    ]

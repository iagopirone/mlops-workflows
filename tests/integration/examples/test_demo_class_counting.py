"""Run ``examples/demo_class_counting.py --detections`` as a command.

The detections file is written by the test; no model is loaded.
"""

import json
import subprocess
import sys
from pathlib import Path

from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.detection.detection_content import DetectionContent
from mlops_workflows.artifacts.detection.detection_reference import DetectionReference

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def save_detections(directory: Path) -> Path:
    """Write three detections of two classes and return the file path."""
    path = directory / "detections.json"
    DetectionContent(
        data=[
            Detection(cls="RBC", conf=0.9, box=[0.0, 0.0, 10.0, 10.0]),
            Detection(cls="RBC", conf=None, box=[5.0, 5.0, 15.0, 15.0]),
            Detection(cls="WBC", conf=0.7, box=[20.0, 20.0, 40.0, 40.0]),
        ]
    ).dematerialize(DetectionReference(name="detections", location=str(path)))
    return path


def run_demo(*arguments: str) -> subprocess.CompletedProcess:
    """Run the demonstration as a module from the project root."""
    return subprocess.run(
        [sys.executable, "-m", "examples.demo_class_counting", *arguments],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )


def test_counts_the_selected_classes_of_a_detections_file(tmp_path):
    """Count only the named classes and print the saved counts."""
    detections = save_detections(tmp_path)
    output_dir = tmp_path / "out"

    result = run_demo(
        "--detections",
        str(detections),
        "--classes",
        "RBC",
        "Platelets",
        "--output-dir",
        str(output_dir),
    )

    saved = (output_dir / "class_counts.json").read_text(encoding="utf-8")
    counts = json.loads(saved)
    assert result.stdout == saved
    assert counts["counts"] == {"RBC": 2, "Platelets": 0}
    assert counts["excluded"] == {"WBC": 1}
    assert counts["detection_count"] == 3


def test_counts_every_class_without_class_selection(tmp_path):
    """Count every class found when ``--classes`` is omitted."""
    detections = save_detections(tmp_path)
    output_dir = tmp_path / "out"

    run_demo("--detections", str(detections), "--output-dir", str(output_dir))

    counts = json.loads((output_dir / "class_counts.json").read_text("utf-8"))
    assert counts["classes"] is None
    assert counts["counts"] == {"RBC": 2, "WBC": 1}
    assert counts["excluded"] == {}

"""Provide example data shared by unit and integration tests.

This is the smallest scope common to ``tests/unit/artifacts/`` and
``tests/integration/artifacts/``, and to the APIs and worker tests in
``tests/unit/`` and ``tests/integration/``. No fixture here is ``autouse``:
each one runs only for the tests that request it by name.

The report builders return valid objects by default. Each test passes only the
fields it changes, so the intent of the test stays visible at the call site.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone

import pytest

from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.report.execution_report import (
    ArtifactRecord,
    Evaluation,
    ExecutionReport,
    InferenceCheck,
    ModelIdentity,
    PipelineRun,
)
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.repositories.execution_record import (
    ExecutionRecord,
    ExecutionStatus,
)
from mlops_workflows.repositories.execution_repository import ExecutionRepository
from mlops_workflows.repositories.json_file_execution_repository import (
    JsonFileExecutionRepository,
)
from mlops_workflows.repositories.pipeline_record import PipelineRecord
from mlops_workflows.repositories.pipeline_repository import (
    PipelineNotFoundError,
    PipelineRepository,
)

HASH = "a" * 64


YOLO = ModelIdentity(
    key="yolo",
    kind="onnx_object_detector",
    name="best.onnx",
    source="/models/best.onnx",
    revision="sha256:" + "0" * 64,
    details={"confidence_threshold": "0.25"},
)


MIRAGE = ModelIdentity(
    key="mirage",
    kind="mirage_official",
    name="tsunghanwu/mirage-llama3.1-8.3B",
    source="/ckpt/mirage-llama3.1-8.3B",
    revision="100ea29f5fb9dbd35d52390075abd9f60b225478",
)


QWEN = ModelIdentity(
    key="qwen3vl",
    kind="llamacpp_gguf",
    name="Qwen/Qwen3-VL-2B-Instruct-GGUF Q4_K_M",
    source="experiments/qwen3vl/models/Qwen3VL-2B-Instruct-Q4_K_M.gguf",
    revision="52d6c8ffea26cc873ac5ad116f8631268d7eb503",
    details={"llama_cpp_commit": "6f1e6543704bc5b080c7a98e7b6f707b31f6ed51"},
)


PASSED = [InferenceCheck(name="gpu_memory_loaded", passed=True, detail="20100 MiB")]


def record(kind="image", name="image", location="in.jpg") -> ArtifactRecord:
    return ArtifactRecord(kind=kind, name=name, location=location, sha256=HASH)


def run(**changes) -> PipelineRun:
    values = {
        "pipeline": "yolo",
        "experiment": "detection",
        "model_key": "yolo",
        "image_id": "BloodImage_00001",
        "status": "succeeded",
        "class_source": "model",
        "error": None,
        "detection_count": 3,
        "duration_seconds": 0.5,
        "inputs": [record()],
        "outputs": [
            record("detection", "detections", "d.json"),
            record("image", "annotated", "a.png"),
        ],
        "evidence": [],
        "inference_checks": PASSED,
    }
    values.update(changes)
    return PipelineRun(**values)


def evaluation(**changes) -> Evaluation:
    values = {
        "pipeline": "yolo",
        "experiment": "detection",
        "ground_truth": "annotations.json",
        "iou_threshold": 0.5,
        "coordinate_format": "pixel",
        "class_source": "model",
        "report": record("file", "yolo-eval", "yolo-eval.json"),
        "summary": {"true_positives": 1, "precision": 0.5, "recall": None},
        "per_class": {"WBC": {"true_positives": 1, "precision": 1.0}},
    }
    values.update(changes)
    return Evaluation(**values)


def report(**changes) -> ExecutionReport:
    values = {
        "run_id": "2026-11-18-e2e",
        "created_at": datetime(
            2026, 11, 18, 15, 0, tzinfo=timezone(timedelta(hours=-3))
        ),
        "environment": {"python": "3.12.14"},
        "inputs": [record("file", "annotations", "annotations.json")],
        "criteria": {"iou_threshold": 0.5, "min_valid_response_rate": 0.8},
        "models": [YOLO, MIRAGE],
        "pipelines": [
            run(),
            run(
                pipeline="mirage",
                experiment="json_prompt",
                model_key="mirage",
                status="invalid_response",
                error="The response is not valid JSON",
                detection_count=None,
                outputs=[],
                evidence=[record("file", "run", "run.json")],
            ),
        ],
        "evaluations": [evaluation()],
        "deviations": ["torchvision 0.16.2 instead of 0.15.2"],
    }
    values.update(changes)
    return ExecutionReport(**values)


@pytest.fixture
def sha256() -> str:
    """Provide a valid SHA-256 hex digest."""
    return HASH


@pytest.fixture
def yolo_model() -> ModelIdentity:
    """Provide the identity of a real ONNX detector."""
    return YOLO


@pytest.fixture
def qwen_model() -> ModelIdentity:
    """Provide the identity of a real llama.cpp GGUF model."""
    return QWEN


@pytest.fixture
def passed_checks() -> list[InferenceCheck]:
    """Provide real-inference checks that all passed."""
    return PASSED


@pytest.fixture
def make_run() -> Callable[..., PipelineRun]:
    """Build a valid YOLO pipeline run, overriding the given fields."""
    return run


@pytest.fixture
def make_evaluation() -> Callable[..., Evaluation]:
    """Build a valid YOLO evaluation, overriding the given fields."""
    return evaluation


@pytest.fixture
def make_report() -> Callable[..., ExecutionReport]:
    """Build a valid report with YOLO and MIRAGE, overriding the given fields."""
    return report


@pytest.fixture
def detections() -> list[Detection]:
    """Provide detections with and without confidence."""
    return [
        Detection(cls="WBC", conf=0.95, box=[10, 20, 100, 200]),
        Detection(cls="RBC", conf=None, box=[30.5, 40, 150, 250.25]),
    ]


BLOOD_CELL_CLASSES = ["RBC", "WBC", "Platelets"]


def blood_cells_steps(model_path: str = "/models/best.onnx") -> list[dict]:
    """Return the declarative steps detect -> (visualize, count), as JSON data."""
    return [
        {
            "step_name": "detect",
            "component": {
                "type": "yolo_object_detection",
                "model_path": model_path,
                "class_names": BLOOD_CELL_CLASSES,
            },
            "inputs": ["event.sensor_data"],
        },
        {
            "step_name": "visualize",
            "component": {"type": "detection_visualization"},
            "inputs": ["event.sensor_data", "detect.detections"],
        },
        {
            "step_name": "count",
            "component": {"type": "class_counting", "classes": BLOOD_CELL_CLASSES},
            "inputs": ["detect.detections"],
        },
    ]


def pipeline_record(detector: dict | None = None, **changes) -> PipelineRecord:
    """Build the blood-cell registration from JSON, as the API receives it.

    ``detector`` updates the settings of the ``detect`` step; the other
    keyword arguments replace top-level fields (``pipeline_id``, ``steps``
    as JSON data, ``active``).
    """
    steps = blood_cells_steps()
    steps[0]["component"].update(detector or {})
    values = {"pipeline_id": "blood-cells", "steps": steps, **changes}
    return PipelineRecord.model_validate_json(json.dumps(values))


@pytest.fixture
def make_pipeline_record() -> Callable[..., PipelineRecord]:
    """Build a valid blood-cell registration, overriding the given fields."""
    return pipeline_record


def execution_record(**changes) -> ExecutionRecord:
    """Build a queued blood-cell execution with a copy of its registration."""
    event = Event(
        pipeline_id="blood-cells",
        sensor_data=ImageReference(name="image", location="/data/in.png"),
        shop_id="shop01",
        sensor_id="cam01",
    )
    values = {
        "execution_id": "exec01",
        "event": SerializedEvent.from_event(event),
        "pipeline": pipeline_record(),
        "created_at": datetime(2026, 12, 14, 9, 0, tzinfo=UTC),
        **changes,
    }
    return ExecutionRecord(**values)


@pytest.fixture
def make_execution_record() -> Callable[..., ExecutionRecord]:
    """Build a valid queued execution record, overriding the given fields."""
    return execution_record


class InMemoryPipelineRepository(PipelineRepository):
    """Keep pipeline registrations in a dictionary (test stand-in for Mongo)."""

    def __init__(self):
        self.records: dict[str, PipelineRecord] = {}

    def create(self, record: PipelineRecord) -> None:
        if record.pipeline_id in self.records:
            raise FileExistsError(record.pipeline_id)
        self.records[record.pipeline_id] = record

    def get(self, pipeline_id: str) -> PipelineRecord:
        try:
            return self.records[pipeline_id]
        except KeyError:
            raise PipelineNotFoundError(f"Pipeline not found: {pipeline_id}") from None

    def list(self) -> tuple[PipelineRecord, ...]:
        return tuple(self.records[key] for key in sorted(self.records))

    def update(self, record: PipelineRecord) -> None:
        self.get(record.pipeline_id)
        self.records[record.pipeline_id] = record


class UnreadableExecutionRepository(ExecutionRepository):
    """Hold one queued execution stored in a format that no longer validates.

    Like ``MongoExecutionRepository``, the transitions update the stored
    status without reading the record, and only ``get`` validates it. The
    calls are kept, so a test can tell whether anything was written.
    """

    def __init__(self):
        self.status = ExecutionStatus.QUEUED
        self.calls: list[str] = []

    def create(self, record: ExecutionRecord) -> None:
        raise FileExistsError(record.execution_id)

    def get(self, execution_id: str) -> ExecutionRecord:
        self.calls.append("get")
        # A document of the format before ADR 025 (``pipeline_config``).
        return ExecutionRecord.model_validate({"pipeline_config": {}})

    def try_start(self, execution_id: str) -> bool:
        self.calls.append("try_start")
        if self.status is not ExecutionStatus.QUEUED:
            return False
        self.status = ExecutionStatus.RUNNING
        return True

    def mark_succeeded(self, execution_id: str, outputs) -> None:
        self.calls.append("mark_succeeded")
        self.status = ExecutionStatus.SUCCEEDED

    def mark_failed(self, execution_id: str, error: str) -> None:
        self.calls.append("mark_failed")
        self.status = ExecutionStatus.FAILED


@pytest.fixture
def unreadable_execution_api() -> tuple[UnreadableExecutionRepository, object]:
    """Serve the Execution API over an ``UnreadableExecutionRepository``.

    Return the repository and the HTTP client of the API.
    """
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from api.executions.app import create_execution_app

    repository = UnreadableExecutionRepository()
    client = TestClient(
        create_execution_app(repository), base_url="http://execution-api"
    )
    return repository, client


@dataclass
class LocalApis:
    """Both APIs in process: one HTTP client per service and the repositories
    behind them."""

    pipeline_client: object
    execution_client: object
    pipelines: InMemoryPipelineRepository
    executions: JsonFileExecutionRepository


@pytest.fixture
def local_apis(tmp_path) -> LocalApis:
    """Serve the Pipeline API and the Execution API in process (ADR 024).

    Each client is FastAPI's ``TestClient``, an ``httpx.Client``, over its
    own app and with its own ``base_url``: a repository wired to the wrong
    service gets a 404, as it would against the running services.
    """
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from api.executions.app import create_execution_app
    from api.pipelines.app import create_pipeline_app

    pipelines = InMemoryPipelineRepository()
    executions = JsonFileExecutionRepository(tmp_path / "executions")
    return LocalApis(
        pipeline_client=TestClient(
            create_pipeline_app(pipelines), base_url="http://pipeline-api"
        ),
        execution_client=TestClient(
            create_execution_app(executions), base_url="http://execution-api"
        ),
        pipelines=pipelines,
        executions=executions,
    )

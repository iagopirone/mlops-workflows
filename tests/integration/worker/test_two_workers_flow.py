"""Run an event through both workers and both APIs, without RabbitMQ.

The queue between the workers is a list: the preparation worker publishes
into it, and the execution worker handles what it holds. Both workers reach
the records only through the API (in process, over local repositories);
the blood-cell pipeline runs for real with a fake detector.
"""

import numpy as np
import pytest

pytest.importorskip("httpx")

from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.image.image_content import ImageContent
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.components.object_detection.object_detector import (
    ObjectDetector,
)
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.execution.execution_message import ExecutionMessage
from mlops_workflows.pipelines.blood_cells import BloodCellsPipelineBuilder
from mlops_workflows.repositories.execution_record import ExecutionStatus
from mlops_workflows.repositories.pipeline_record import PipelineRecord
from worker.api_client import HttpExecutionRepository, HttpPipelineRepository
from worker.execution_handler import ExecutionHandler
from worker.execution_publisher import ExecutionPublisher
from worker.outcome import Outcome
from worker.pipeline_factory import create_builder
from worker.preparation_handler import PreparationHandler

CONFIG = {
    "detector": {"model_path": "/models/best.onnx"},
    "counted_classes": ["RBC", "WBC"],
}


class OneCellDetector(ObjectDetector):
    def detect(self, image: np.ndarray) -> list[Detection]:
        return [Detection(cls="RBC", conf=0.9, box=[2.0, 2.0, 20.0, 20.0])]


class ListQueue(ExecutionPublisher):
    """Stand in for the execution queue."""

    def __init__(self):
        self.messages: list[bytes] = []

    def publish(self, execution_id: str) -> None:
        message = ExecutionMessage(execution_id=execution_id)
        self.messages.append(message.model_dump_json().encode())


def fake_builder(pipeline_id, config):
    """Build the real pipeline from the copy, with a fake detector."""
    return create_builder(
        pipeline_id,
        config,
        {
            "blood-cells": lambda c: BloodCellsPipelineBuilder(
                OneCellDetector(), c["counted_classes"]
            )
        },
    )


def test_an_event_ends_as_a_succeeded_record(local_apis, tmp_path):
    """Event → Worker 1 → queue → Worker 2 → record read from the Execution API.

    Worker 1 gets both API clients; Worker 2 only the Execution API's.
    """
    registration = PipelineRecord(pipeline_id="blood-cells", config=CONFIG)
    response = local_apis.pipeline_client.post(
        "/pipelines",
        content=registration.model_dump_json(),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 201

    image = ImageReference(name="image", location=str(tmp_path / "in.png"))
    ImageContent(data=np.zeros((32, 32, 3), dtype=np.uint8)).dematerialize(image)
    event = Event(
        pipeline_id="blood-cells", sensor_data=image, shop_id="s1", sensor_id="c1"
    )
    queue = ListQueue()
    preparation = PreparationHandler(
        HttpPipelineRepository(local_apis.pipeline_client),
        HttpExecutionRepository(local_apis.execution_client),
        queue,
    )
    execution = ExecutionHandler(
        HttpExecutionRepository(local_apis.execution_client),
        tmp_path / "outputs",
        fake_builder,
    )

    body = SerializedEvent.from_event(event).model_dump_json().encode()
    assert preparation.handle(body) is Outcome.ACK
    (message,) = queue.messages
    assert execution.handle_message(message) is Outcome.ACK
    assert execution.handle_message(message) is Outcome.ACK  # redelivery

    execution_id = ExecutionMessage.model_validate_json(message).execution_id
    record = local_apis.execution_client.get(f"/executions/{execution_id}").json()
    assert record["status"] == ExecutionStatus.SUCCEEDED
    assert record["pipeline_config"] == CONFIG
    assert {output["name"] for output in record["outputs"]} == {
        "detections",
        "annotated_image",
        "class_counts",
    }
    counts = tmp_path / "outputs" / "s1" / "c1" / execution_id / "counts.json"
    assert counts.is_file()

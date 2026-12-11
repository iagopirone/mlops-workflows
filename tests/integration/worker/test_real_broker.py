"""Run one execution through a real RabbitMQ (skipped by default).

Needs a running broker and its URL in ``RABBITMQ_URL``; only the presence of
the variable is checked here. Queue names are unique per run.
"""

import json
import os
import threading
import time
from datetime import UTC, datetime
from uuid import uuid4

import numpy as np
import pytest

pika = pytest.importorskip("pika")

from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.image.image_content import ImageContent
from mlops_workflows.artifacts.image.image_reference import (
    ImageReference,
)
from mlops_workflows.components.object_detection.object_detector import (
    ObjectDetector,
)
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.execution.execution_message import (
    ExecutionMessage,
)
from mlops_workflows.pipelines.blood_cells import (
    BloodCellsPipelineBuilder,
)
from mlops_workflows.repositories.execution_record import (
    ExecutionRecord,
)
from mlops_workflows.repositories.in_memory_pipeline_repository import (
    InMemoryPipelineRepository,
)
from mlops_workflows.repositories.json_file_execution_repository import (
    JsonFileExecutionRepository,
)
from worker.execution_handler import ExecutionHandler
from worker.outcome import Outcome
from worker.rabbitmq import (
    RabbitMqConsumer,
    RabbitMqResultPublisher,
    RabbitMqSettings,
    declare_topology,
    publish_json,
    settle,
)

pytestmark = [
    pytest.mark.real_broker,
    pytest.mark.skipif(
        "RABBITMQ_URL" not in os.environ, reason="RABBITMQ_URL is not set"
    ),
]


class OneCellDetector(ObjectDetector):
    def detect(self, image: np.ndarray) -> list[Detection]:
        return [Detection(cls="RBC", conf=0.9, box=[2.0, 2.0, 20.0, 20.0])]


def test_message_runs_and_publishes_the_result(tmp_path):
    suffix = uuid4().hex[:8]
    settings = RabbitMqSettings(
        url=os.environ["RABBITMQ_URL"],
        queue=f"test-executions-{suffix}",
        dead_letter_queue=f"test-executions-dead-{suffix}",
        result_queue=f"test-results-{suffix}",
    )
    image = ImageReference(name="image", location=str(tmp_path / "in.png"))
    ImageContent(data=np.zeros((32, 32, 3), dtype=np.uint8)).dematerialize(image)
    repository = JsonFileExecutionRepository(tmp_path / "executions")
    event = Event(
        pipeline_id="blood-cells", sensor_data=image, shop_id="s", sensor_id="c"
    )
    repository.create(
        ExecutionRecord(
            execution_id="exec01",
            event=SerializedEvent.from_event(event),
            created_at=datetime.now(UTC),
        )
    )

    connection = pika.BlockingConnection(pika.URLParameters(settings.url))
    channel = connection.channel()
    try:
        declare_topology(channel, settings)
        handler = ExecutionHandler(
            InMemoryPipelineRepository((BloodCellsPipelineBuilder(OneCellDetector()),)),
            repository,
            RabbitMqResultPublisher(connection, channel, settings),
            tmp_path / "outputs",
        )
        consumer = RabbitMqConsumer(connection, channel, handler, settings)
        publish_json(
            channel,
            settings.queue,
            ExecutionMessage(execution_id="exec01").model_dump_json(),
        )
        # Safety net: stop consuming if no result arrives.
        timeout = threading.Timer(
            20, lambda: connection.add_callback_threadsafe(channel.stop_consuming)
        )
        timeout.start()

        result: dict = {}

        def on_result(ch, method, properties, body):
            result.update(json.loads(body))
            ch.basic_ack(method.delivery_tag)
            ch.stop_consuming()

        channel.basic_consume(settings.result_queue, on_result)
        consumer.run()

        timeout.cancel()

        assert result["execution_id"] == "exec01"
        assert result["status"] == "succeeded"
    finally:
        for queue in (
            settings.queue,
            settings.dead_letter_queue,
            settings.result_queue,
        ):
            channel.queue_delete(queue)
        connection.close()


def unique_settings() -> RabbitMqSettings:
    suffix = uuid4().hex[:8]
    return RabbitMqSettings(
        url=os.environ["RABBITMQ_URL"],
        queue=f"test-executions-{suffix}",
        dead_letter_queue=f"test-executions-dead-{suffix}",
        result_queue=f"test-results-{suffix}",
    )


def count_deliveries(outcome: Outcome) -> tuple[int, int]:
    """Settle one message with the same outcome until it leaves the queue.

    Returns how many times it was delivered and how many messages ended in
    the dead-letter queue.
    """
    settings = unique_settings()
    connection = pika.BlockingConnection(pika.URLParameters(settings.url))
    channel = connection.channel()
    try:
        declare_topology(channel, settings)
        publish_json(
            channel,
            settings.queue,
            ExecutionMessage(execution_id="exec01").model_dump_json(),
        )
        deliveries = 0
        while deliveries < 10:
            method = None
            for _ in range(10):
                method, _, _ = channel.basic_get(settings.queue)
                if method is not None:
                    break
                time.sleep(0.1)
            if method is None:
                break
            deliveries += 1
            settle(channel, method.delivery_tag, outcome)
        time.sleep(0.5)
        dead = channel.queue_declare(
            settings.dead_letter_queue, passive=True
        ).method.message_count
        return deliveries, dead
    finally:
        for queue in (
            settings.queue,
            settings.dead_letter_queue,
            settings.result_queue,
        ):
            channel.queue_delete(queue)
        connection.close()


def test_retry_allows_three_redeliveries_then_dead_letters():
    """Deliver four times in all (1 + delivery_limit), then dead-letter."""
    assert count_deliveries(Outcome.RETRY) == (4, 1)


def test_dead_letter_moves_the_message_at_once():
    """Dead-letter on the first delivery, without retrying."""
    assert count_deliveries(Outcome.DEAD_LETTER) == (1, 1)

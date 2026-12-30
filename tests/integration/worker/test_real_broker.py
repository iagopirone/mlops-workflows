"""Run events through a real RabbitMQ (skipped by default).

Needs a running broker and its URL in ``RABBITMQ_URL``; only the presence of
the variable is checked here. Queue names are unique per run. The API runs
in process over local repositories; both workers share one connection.
"""

import os
import threading
import time
from functools import partial
from uuid import uuid4

import numpy as np
import pytest

pika = pytest.importorskip("pika")
pytest.importorskip("httpx")

from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.image.image_content import ImageContent
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.components.object_detection.object_detection_component import (
    ObjectDetectionComponent,
)
from mlops_workflows.components.object_detection.object_detector import (
    ObjectDetector,
)
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.execution.execution_message import ExecutionMessage
from mlops_workflows.repositories.execution_record import ExecutionStatus
from worker.api_client import HttpExecutionRepository, HttpPipelineRepository
from worker.execution_handler import ExecutionHandler
from worker.outcome import Outcome
from worker.pipeline_factory import FACTORIES, build_pipeline
from worker.preparation_handler import PreparationHandler
from worker.rabbitmq import (
    RabbitMqConsumer,
    RabbitMqExecutionPublisher,
    RabbitMqSettings,
    dead_letter_queue,
    declare_work_queue,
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


def unique_settings() -> RabbitMqSettings:
    suffix = uuid4().hex[:8]
    return RabbitMqSettings(
        url=os.environ["RABBITMQ_URL"],
        event_queue=f"test-events-{suffix}",
        execution_queue=f"test-executions-{suffix}",
    )


def delete_queues(channel, *queues: str) -> None:
    for queue in queues:
        channel.queue_delete(queue)
        channel.queue_delete(dead_letter_queue(queue))


def test_an_event_runs_through_both_queues(local_apis, tmp_path, make_pipeline_record):
    """Event → events → Worker 1 → executions → Worker 2 → succeeded record."""
    settings = unique_settings()
    local_apis.pipelines.create(make_pipeline_record())
    image = ImageReference(name="image", location=str(tmp_path / "in.png"))
    ImageContent(data=np.zeros((32, 32, 3), dtype=np.uint8)).dematerialize(image)
    event = Event(
        pipeline_id="blood-cells", sensor_data=image, shop_id="s", sensor_id="c"
    )

    connection = pika.BlockingConnection(pika.URLParameters(settings.url))
    channel = connection.channel()
    channel.confirm_delivery()
    executed: list[str] = []
    try:
        declare_work_queue(channel, settings.event_queue, settings.delivery_limit)
        declare_work_queue(channel, settings.execution_queue, settings.delivery_limit)
        preparation = PreparationHandler(
            HttpPipelineRepository(local_apis.pipeline_client),
            HttpExecutionRepository(local_apis.execution_client),
            RabbitMqExecutionPublisher(connection, channel, settings),
        )
        execution = ExecutionHandler(
            HttpExecutionRepository(local_apis.execution_client),
            tmp_path / "outputs",
            partial(
                build_pipeline,
                factories={
                    **FACTORIES,
                    "yolo_object_detection": lambda spec, outputs: (
                        ObjectDetectionComponent(OneCellDetector(), *outputs)
                    ),
                },
            ),
        )

        def execute(body: bytes) -> Outcome:
            outcome = execution.handle_message(body)
            executed.append(ExecutionMessage.model_validate_json(body).execution_id)
            # Stop after this message is settled (callbacks run in order).
            connection.add_callback_threadsafe(
                lambda: connection.add_callback_threadsafe(channel.stop_consuming)
            )
            return outcome

        RabbitMqConsumer(
            connection, channel, settings.event_queue, preparation.handle
        ).subscribe()
        RabbitMqConsumer(
            connection, channel, settings.execution_queue, execute
        ).subscribe()
        publish_json(
            channel,
            settings.event_queue,
            SerializedEvent.from_event(event).model_dump_json(),
        )
        # Safety net: stop consuming if nothing arrives.
        timeout = threading.Timer(
            30, lambda: connection.add_callback_threadsafe(channel.stop_consuming)
        )
        timeout.start()
        channel.start_consuming()
        timeout.cancel()

        assert len(executed) == 1
        record = local_apis.executions.get(executed[0])
        assert record.status is ExecutionStatus.SUCCEEDED
        for queue in (settings.event_queue, settings.execution_queue):
            declared = channel.queue_declare(queue, passive=True)
            assert declared.method.message_count == 0
    finally:
        delete_queues(channel, settings.event_queue, settings.execution_queue)
        connection.close()


def count_deliveries(outcome: Outcome) -> tuple[int, int]:
    """Settle one message with the same outcome until it leaves the queue.

    Returns how many times it was delivered and how many messages ended in
    the dead-letter queue.
    """
    settings = unique_settings()
    queue = settings.execution_queue
    connection = pika.BlockingConnection(pika.URLParameters(settings.url))
    channel = connection.channel()
    try:
        declare_work_queue(channel, queue, settings.delivery_limit)
        publish_json(
            channel, queue, ExecutionMessage(execution_id="exec01").model_dump_json()
        )
        deliveries = 0
        while deliveries < 10:
            method = None
            for _ in range(10):
                method, _, _ = channel.basic_get(queue)
                if method is not None:
                    break
                time.sleep(0.1)
            if method is None:
                break
            deliveries += 1
            settle(channel, method.delivery_tag, outcome)
        time.sleep(0.5)
        dead = channel.queue_declare(
            dead_letter_queue(queue), passive=True
        ).method.message_count
        return deliveries, dead
    finally:
        delete_queues(channel, queue)
        connection.close()


def test_retry_allows_three_redeliveries_then_dead_letters():
    """Deliver four times in all (1 + delivery_limit), then dead-letter."""
    assert count_deliveries(Outcome.RETRY) == (4, 1)


def test_dead_letter_moves_the_message_at_once():
    """Dead-letter on the first delivery, without retrying."""
    assert count_deliveries(Outcome.DEAD_LETTER) == (1, 1)


def test_an_unroutable_request_is_refused_in_confirm_mode():
    """Raise instead of losing a request published to a missing queue."""
    settings = unique_settings()
    connection = pika.BlockingConnection(pika.URLParameters(settings.url))
    channel = connection.channel()
    channel.confirm_delivery()
    try:
        with pytest.raises(pika.exceptions.UnroutableError):
            publish_json(channel, f"missing-{uuid4().hex}", "{}")
    finally:
        connection.close()

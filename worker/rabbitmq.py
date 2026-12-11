"""Connect the ``ExecutionHandler`` to RabbitMQ with pika.

The adapter is kept thin: queue setup, message decoding, and the mapping of
an ``Outcome`` to ack or reject. Everything else is in the handler.

Threading: ``pika.BlockingConnection`` is not thread-safe, and a long
callback stops the heartbeats that keep the connection alive. Each message
is therefore handled in its own thread, and every channel operation from
that thread (publishing the result, settling the message) is sent back to
the connection thread with ``add_callback_threadsafe``. ``prefetch_count=1``
keeps one message in flight at a time.
"""

import functools
import logging
import threading

import pika
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from mlops_workflows.execution.execution_message import ExecutionMessage
from mlops_workflows.repositories.execution_record import ExecutionRecord
from worker.execution_handler import ExecutionHandler
from worker.outcome import Outcome
from worker.result_publisher import ResultPublisher

logger = logging.getLogger(__name__)


class RabbitMqSettings(BaseModel):
    """Name the broker, the queues and the delivery limit."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    url: str = "amqp://guest:guest@localhost:5672/%2F"
    queue: str = "executions"
    dead_letter_queue: str = "executions.dead-letter"
    result_queue: str = "execution-results"
    delivery_limit: int = Field(default=3, ge=0)
    publish_timeout_seconds: float = Field(default=30.0, gt=0)


def declare_topology(channel, settings: RabbitMqSettings) -> None:
    """Declare the durable quorum queues used by the worker.

    The request queue dead-letters, through the default exchange, to the
    dead-letter queue: messages rejected without requeue, and messages
    returned more times than ``delivery_limit``.
    """
    quorum = {"x-queue-type": "quorum"}
    channel.queue_declare(settings.dead_letter_queue, durable=True, arguments=quorum)
    channel.queue_declare(settings.result_queue, durable=True, arguments=quorum)
    channel.queue_declare(
        settings.queue,
        durable=True,
        arguments={
            **quorum,
            "x-delivery-limit": settings.delivery_limit,
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": settings.dead_letter_queue,
        },
    )


def publish_json(channel, routing_key: str, body: str) -> None:
    """Publish a persistent JSON message through the default exchange."""
    channel.basic_publish(
        exchange="",
        routing_key=routing_key,
        body=body.encode("utf-8"),
        properties=pika.BasicProperties(
            content_type="application/json", delivery_mode=2
        ),
    )


def decode_message(body: bytes) -> str | None:
    """Return the ``execution_id`` of a message, or ``None`` if invalid."""
    try:
        return ExecutionMessage.model_validate_json(body).execution_id
    except ValidationError:
        return None


def settle(channel, delivery_tag: int, outcome: Outcome) -> None:
    """Acknowledge or reject a message according to the outcome.

    ``RETRY`` uses ``basic_reject`` with requeue: quorum queues count
    rejects (not ``basic_nack``) toward the delivery limit.
    """
    if not channel.is_open:
        logger.warning("Channel closed; message %s will be redelivered", delivery_tag)
        return
    if outcome is Outcome.ACK:
        channel.basic_ack(delivery_tag)
    elif outcome is Outcome.RETRY:
        channel.basic_reject(delivery_tag, requeue=True)
    else:
        channel.basic_reject(delivery_tag, requeue=False)


class RabbitMqResultPublisher(ResultPublisher):
    """Publish results from the handler thread through the connection thread."""

    def __init__(self, connection, channel, settings: RabbitMqSettings):
        self.connection = connection
        self.channel = channel
        self.settings = settings

    def publish(self, record: ExecutionRecord) -> None:
        """Publish the record and wait until the connection thread did it."""
        done = threading.Event()
        errors: list[Exception] = []

        def send() -> None:
            try:
                publish_json(
                    self.channel, self.settings.result_queue, record.model_dump_json()
                )
            # Re-raised in the handler thread below, which reports it.
            except Exception as error:  # noqa: BLE001
                errors.append(error)
            finally:
                done.set()

        self.connection.add_callback_threadsafe(send)
        if not done.wait(self.settings.publish_timeout_seconds):
            raise TimeoutError("The result was not published in time.")
        if errors:
            raise errors[0]


class RabbitMqConsumer:
    """Consume execution requests and settle them by the handler's outcome."""

    def __init__(
        self,
        connection,
        channel,
        handler: ExecutionHandler,
        settings: RabbitMqSettings,
    ):
        self.connection = connection
        self.channel = channel
        self.handler = handler
        self.settings = settings

    def run(self) -> None:
        """Consume until the connection is closed."""
        self.channel.basic_qos(prefetch_count=1)
        self.channel.basic_consume(self.settings.queue, self._on_message)
        self.channel.start_consuming()

    def _on_message(self, channel, method, properties, body: bytes) -> None:
        threading.Thread(
            target=self.work, args=(method.delivery_tag, body), daemon=True
        ).start()

    def work(self, delivery_tag: int, body: bytes) -> None:
        """Handle one message and schedule its settlement on the connection."""
        execution_id = decode_message(body)
        if execution_id is None:
            logger.error("Invalid message %s; dead-lettering it", delivery_tag)
            outcome = Outcome.DEAD_LETTER
        else:
            outcome = self.handler.handle(execution_id)
        self.connection.add_callback_threadsafe(
            functools.partial(settle, self.channel, delivery_tag, outcome)
        )

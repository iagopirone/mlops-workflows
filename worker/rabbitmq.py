"""Connect the handlers to RabbitMQ with pika.

The adapter is kept thin: queue setup, the mapping of an ``Outcome`` to ack
or reject, and publishing. Everything else is in the handlers, which take
the message body and return an ``Outcome``.

Two work queues, each with its own dead-letter queue:

- ``events``: original events, consumed by the preparation worker;
- ``executions``: ``{"execution_id": ...}`` requests, published by the
  preparation worker and consumed by the execution worker.

Threading: ``pika.BlockingConnection`` is not thread-safe, and a long
callback stops the heartbeats that keep the connection alive. Each message
is therefore handled in its own thread, and every channel operation from
that thread (publishing, settling the message) is sent back to the
connection thread with ``add_callback_threadsafe``. ``prefetch_count=1``
keeps one message in flight at a time.
"""

import functools
import logging
import threading
from collections.abc import Callable

import pika
from pydantic import BaseModel, ConfigDict, Field

from mlops_workflows.execution.execution_message import ExecutionMessage
from worker.execution_publisher import ExecutionPublisher
from worker.outcome import Outcome

logger = logging.getLogger(__name__)


class RabbitMqSettings(BaseModel):
    """Name the broker, the queues and the delivery limit."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    url: str = "amqp://guest:guest@localhost:5672/%2F"
    event_queue: str = "events"
    execution_queue: str = "executions"
    delivery_limit: int = Field(default=3, ge=0)
    publish_timeout_seconds: float = Field(default=30.0, gt=0)


def dead_letter_queue(queue: str) -> str:
    """Name the dead-letter queue of a work queue."""
    return f"{queue}.dead-letter"


def declare_work_queue(channel, queue: str, delivery_limit: int) -> None:
    """Declare a durable quorum queue and its dead-letter queue.

    The queue dead-letters, through the default exchange, messages rejected
    without requeue and messages returned more times than ``delivery_limit``.
    """
    quorum = {"x-queue-type": "quorum"}
    channel.queue_declare(dead_letter_queue(queue), durable=True, arguments=quorum)
    channel.queue_declare(
        queue,
        durable=True,
        arguments={
            **quorum,
            "x-delivery-limit": delivery_limit,
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": dead_letter_queue(queue),
        },
    )


def publish_json(channel, routing_key: str, body: str) -> None:
    """Publish a persistent JSON message through the default exchange.

    ``mandatory=True`` makes a channel in confirm mode raise when no queue
    received the message, instead of dropping it silently.
    """
    channel.basic_publish(
        exchange="",
        routing_key=routing_key,
        body=body.encode("utf-8"),
        properties=pika.BasicProperties(
            content_type="application/json", delivery_mode=2
        ),
        mandatory=True,
    )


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


class RabbitMqExecutionPublisher(ExecutionPublisher):
    """Publish execution requests from a handler thread.

    The channel must be in confirm mode (``channel.confirm_delivery()``):
    ``basic_publish`` then waits for the broker and raises if the message
    was refused or not routed, so the event is not acknowledged for a
    request that was lost.
    """

    def __init__(self, connection, channel, settings: RabbitMqSettings):
        self.connection = connection
        self.channel = channel
        self.settings = settings

    def publish(self, execution_id: str) -> None:
        """Publish the request and wait until the connection thread did it."""
        body = ExecutionMessage(execution_id=execution_id).model_dump_json()
        done = threading.Event()
        errors: list[Exception] = []

        def send() -> None:
            try:
                publish_json(self.channel, self.settings.execution_queue, body)
            # Re-raised in the handler thread below, which reports it.
            except Exception as error:  # noqa: BLE001
                errors.append(error)
            finally:
                done.set()

        self.connection.add_callback_threadsafe(send)
        if not done.wait(self.settings.publish_timeout_seconds):
            raise TimeoutError("The execution request was not published in time.")
        if errors:
            raise errors[0]


class RabbitMqConsumer:
    """Consume one queue and settle each message by the handler's outcome."""

    def __init__(
        self,
        connection,
        channel,
        queue: str,
        handle: Callable[[bytes], Outcome],
    ):
        self.connection = connection
        self.channel = channel
        self.queue = queue
        self.handle = handle

    def subscribe(self) -> None:
        """Register the consumer, one unacknowledged message at a time."""
        self.channel.basic_qos(prefetch_count=1)
        self.channel.basic_consume(self.queue, self._on_message)

    def run(self) -> None:
        """Consume until ``stop_consuming`` or the connection closes."""
        self.subscribe()
        self.channel.start_consuming()

    def _on_message(self, channel, method, properties, body: bytes) -> None:
        threading.Thread(
            target=self.work, args=(method.delivery_tag, body), daemon=True
        ).start()

    def work(self, delivery_tag: int, body: bytes) -> None:
        """Handle one message and schedule its settlement on the connection."""
        try:
            outcome = self.handle(body)
        # A handler bug must not leave the message unsettled forever.
        except Exception:
            logger.exception("Handler failed on message %s", delivery_tag)
            outcome = Outcome.DEAD_LETTER
        self.connection.add_callback_threadsafe(
            functools.partial(settle, self.channel, delivery_tag, outcome)
        )

"""Map outcomes to RabbitMQ operations, with a fake channel and connection."""

import pytest

pika = pytest.importorskip("pika")

from worker.outcome import Outcome
from worker.rabbitmq import (
    RabbitMqConsumer,
    RabbitMqExecutionPublisher,
    RabbitMqSettings,
    declare_work_queue,
    settle,
)


class FakeChannel:
    def __init__(self, is_open: bool = True, publish_error: Exception | None = None):
        self.is_open = is_open
        self.publish_error = publish_error
        self.calls: list[tuple] = []

    def basic_ack(self, delivery_tag):
        self.calls.append(("ack", delivery_tag))

    def basic_reject(self, delivery_tag, requeue):
        self.calls.append(("reject", delivery_tag, requeue))

    def queue_declare(self, queue, durable, arguments):
        self.calls.append(("declare", queue, durable, arguments))

    def basic_publish(self, exchange, routing_key, body, properties, mandatory):
        if self.publish_error is not None:
            raise self.publish_error
        self.calls.append(("publish", routing_key, body, mandatory))


class ImmediateConnection:
    """Run thread-safe callbacks at once, as the connection thread would."""

    def add_callback_threadsafe(self, callback):
        callback()


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        (Outcome.ACK, ("ack", 7)),
        (Outcome.RETRY, ("reject", 7, True)),
        (Outcome.DEAD_LETTER, ("reject", 7, False)),
    ],
)
def test_settle_maps_each_outcome(outcome, expected):
    """Retry with a requeued reject, which counts toward the limit."""
    channel = FakeChannel()

    settle(channel, 7, outcome)

    assert channel.calls == [expected]


def test_settle_does_nothing_on_a_closed_channel():
    """Leave the message to be redelivered when the channel is gone."""
    channel = FakeChannel(is_open=False)

    settle(channel, 7, Outcome.ACK)

    assert channel.calls == []


def test_declare_work_queue_dead_letters_to_its_own_queue():
    """Declare quorum queues with the delivery limit and dead-letter target."""
    channel = FakeChannel()

    declare_work_queue(channel, "events", 3)

    assert channel.calls == [
        ("declare", "events.dead-letter", True, {"x-queue-type": "quorum"}),
        (
            "declare",
            "events",
            True,
            {
                "x-queue-type": "quorum",
                "x-delivery-limit": 3,
                "x-dead-letter-exchange": "",
                "x-dead-letter-routing-key": "events.dead-letter",
            },
        ),
    ]


def test_the_two_work_queues_have_their_default_names():
    settings = RabbitMqSettings()

    assert (settings.event_queue, settings.execution_queue) == ("events", "executions")


def test_work_passes_the_body_to_the_handler_and_settles_it():
    """Settle by the outcome the handler returns."""
    channel = FakeChannel()
    bodies: list[bytes] = []

    def handle(body: bytes) -> Outcome:
        bodies.append(body)
        return Outcome.RETRY

    consumer = RabbitMqConsumer(ImmediateConnection(), channel, "events", handle)

    consumer.work(3, b"body")

    assert bodies == [b"body"]
    assert channel.calls == [("reject", 3, True)]


def test_work_dead_letters_when_the_handler_raises():
    """Never leave a message unsettled because of a handler bug."""
    channel = FakeChannel()

    def handle(body: bytes) -> Outcome:
        raise RuntimeError("bug")

    consumer = RabbitMqConsumer(ImmediateConnection(), channel, "events", handle)

    consumer.work(3, b"body")

    assert channel.calls == [("reject", 3, False)]


def test_publisher_sends_the_execution_message_as_mandatory():
    """Publish only the id, asking the broker to refuse unroutable messages."""
    channel = FakeChannel()
    publisher = RabbitMqExecutionPublisher(
        ImmediateConnection(), channel, RabbitMqSettings()
    )

    publisher.publish("exec01")

    assert channel.calls == [
        ("publish", "executions", b'{"execution_id":"exec01"}', True)
    ]


def test_publisher_raises_what_the_channel_raised():
    """Let an unconfirmed publish reach the handler, which retries."""
    channel = FakeChannel(publish_error=pika.exceptions.UnroutableError([]))
    publisher = RabbitMqExecutionPublisher(
        ImmediateConnection(), channel, RabbitMqSettings()
    )

    with pytest.raises(pika.exceptions.UnroutableError):
        publisher.publish("exec01")

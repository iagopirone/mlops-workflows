"""Map outcomes to RabbitMQ operations, with a fake channel and connection."""

import pytest

pika = pytest.importorskip("pika")

from worker.outcome import Outcome
from worker.rabbitmq import (
    RabbitMqConsumer,
    RabbitMqSettings,
    declare_topology,
    decode_message,
    settle,
)


class FakeChannel:
    def __init__(self, is_open: bool = True):
        self.is_open = is_open
        self.calls: list[tuple] = []

    def basic_ack(self, delivery_tag):
        self.calls.append(("ack", delivery_tag))

    def basic_reject(self, delivery_tag, requeue):
        self.calls.append(("reject", delivery_tag, requeue))

    def queue_declare(self, queue, durable, arguments):
        self.calls.append(("declare", queue, durable, arguments))


class ImmediateConnection:
    """Run thread-safe callbacks at once, as the connection thread would."""

    def add_callback_threadsafe(self, callback):
        callback()


class StubHandler:
    def __init__(self, outcome: Outcome):
        self.outcome = outcome
        self.handled: list[str] = []

    def handle(self, execution_id: str) -> Outcome:
        self.handled.append(execution_id)
        return self.outcome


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


def test_decode_message_reads_the_execution_id():
    assert decode_message(b'{"execution_id": "exec01"}') == "exec01"


@pytest.mark.parametrize(
    "body",
    [
        b"exec01",
        b"\xff\xfe",
        b'{"execution_id": "../x"}',
        b'{"execution_id": "exec01", "event": {}}',
    ],
)
def test_decode_message_refuses_invalid_bodies(body):
    """Refuse bodies that are not a valid execution message."""
    assert decode_message(body) is None


def test_declare_topology_dead_letters_to_its_queue():
    """Declare quorum queues with the delivery limit and dead-letter target."""
    channel = FakeChannel()

    declare_topology(channel, RabbitMqSettings())

    requests = [call for call in channel.calls if call[1] == "executions"]
    assert requests == [
        (
            "declare",
            "executions",
            True,
            {
                "x-queue-type": "quorum",
                "x-delivery-limit": 3,
                "x-dead-letter-exchange": "",
                "x-dead-letter-routing-key": "executions.dead-letter",
            },
        )
    ]


def test_work_handles_a_valid_message_and_settles_it():
    """Pass the execution id to the handler and settle by its outcome."""
    channel = FakeChannel()
    handler = StubHandler(Outcome.RETRY)
    consumer = RabbitMqConsumer(
        ImmediateConnection(), channel, handler, RabbitMqSettings()
    )

    consumer.work(3, b'{"execution_id": "exec01"}')

    assert handler.handled == ["exec01"]
    assert channel.calls == [("reject", 3, True)]


def test_work_dead_letters_an_invalid_message_without_handling_it():
    """Never retry a message that cannot be read."""
    channel = FakeChannel()
    handler = StubHandler(Outcome.ACK)
    consumer = RabbitMqConsumer(
        ImmediateConnection(), channel, handler, RabbitMqSettings()
    )

    consumer.work(3, b"not json")

    assert handler.handled == []
    assert channel.calls == [("reject", 3, False)]

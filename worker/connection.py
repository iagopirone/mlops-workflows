"""Share the command-line options and the consume loop of both workers."""

import argparse
import logging
from collections.abc import Callable

import pika

from worker.outcome import Outcome
from worker.rabbitmq import RabbitMqConsumer, RabbitMqSettings

DEFAULT_API_URL = "http://127.0.0.1:8000"


def common_arguments(description: str) -> argparse.ArgumentParser:
    """Return a parser with the broker and API addresses."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--amqp-url", default=RabbitMqSettings().url)
    parser.add_argument("--api-url", default=DEFAULT_API_URL)
    return parser


def consume(
    connection: pika.BlockingConnection,
    channel,
    queue: str,
    handle: Callable[[bytes], Outcome],
) -> None:
    """Consume ``queue`` until Ctrl+C, then close the connection."""
    logging.getLogger(__name__).info("Consuming %s", queue)
    try:
        RabbitMqConsumer(connection, channel, queue, handle).run()
    except KeyboardInterrupt:
        channel.stop_consuming()
    finally:
        connection.close()

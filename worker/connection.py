"""Share the command-line options and the consume loop of both workers.

Each address flag defaults to an environment variable, then to a local
default, so the same command works on a laptop and in Docker Compose.
"""

import argparse
import logging
import os
from collections.abc import Callable

import pika

from worker.outcome import Outcome
from worker.rabbitmq import RabbitMqConsumer, RabbitMqSettings

DEFAULT_PIPELINE_API_URL = "http://127.0.0.1:8001"
DEFAULT_EXECUTION_API_URL = "http://127.0.0.1:8002"


def amqp_url_argument(parser: argparse.ArgumentParser) -> None:
    """Add ``--amqp-url``, defaulting to ``RABBITMQ_URL``."""
    parser.add_argument(
        "--amqp-url", default=os.environ.get("RABBITMQ_URL", RabbitMqSettings().url)
    )


def common_arguments(description: str) -> argparse.ArgumentParser:
    """Return a parser with the broker and Execution API addresses.

    Both workers reach the Execution API; only the preparation worker adds
    the Pipeline API address.
    """
    parser = argparse.ArgumentParser(description=description)
    amqp_url_argument(parser)
    parser.add_argument(
        "--execution-api-url",
        default=os.environ.get("EXECUTION_API_URL", DEFAULT_EXECUTION_API_URL),
    )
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

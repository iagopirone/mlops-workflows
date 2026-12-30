"""Start the preparation worker (Worker 1).

Consumes events from the ``events`` queue, reads each pipeline registration
from the Pipeline API, stores the execution request through the Execution
API and publishes its ``execution_id`` to ``executions``::

    uv run --extra worker python -m worker.preparation \\
        --pipeline-api-url http://127.0.0.1:8001 \\
        --execution-api-url http://127.0.0.1:8002
"""

import argparse
import logging
import os

import httpx
import pika

from worker.api_client import (
    DEFAULT_TIMEOUT_SECONDS,
    HttpExecutionRepository,
    HttpPipelineRepository,
)
from worker.connection import DEFAULT_PIPELINE_API_URL, common_arguments, consume
from worker.preparation_handler import PreparationHandler
from worker.rabbitmq import (
    RabbitMqExecutionPublisher,
    RabbitMqSettings,
    declare_work_queue,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Read the broker and both API addresses (flags or environment)."""
    parser = common_arguments(__doc__)
    parser.add_argument(
        "--pipeline-api-url",
        default=os.environ.get("PIPELINE_API_URL", DEFAULT_PIPELINE_API_URL),
    )
    return parser.parse_args(argv)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    args = parse_args()
    settings = RabbitMqSettings(url=args.amqp_url)
    pipeline_client = httpx.Client(
        base_url=args.pipeline_api_url, timeout=DEFAULT_TIMEOUT_SECONDS
    )
    execution_client = httpx.Client(
        base_url=args.execution_api_url, timeout=DEFAULT_TIMEOUT_SECONDS
    )

    connection = pika.BlockingConnection(pika.URLParameters(settings.url))
    channel = connection.channel()
    channel.confirm_delivery()
    declare_work_queue(channel, settings.event_queue, settings.delivery_limit)
    declare_work_queue(channel, settings.execution_queue, settings.delivery_limit)
    handler = PreparationHandler(
        HttpPipelineRepository(pipeline_client),
        HttpExecutionRepository(execution_client),
        RabbitMqExecutionPublisher(connection, channel, settings),
    )
    consume(connection, channel, settings.event_queue, handler.handle)


if __name__ == "__main__":
    main()

"""Start the preparation worker (Worker 1).

Consumes events from the ``events`` queue, stores each execution request
through the API and publishes its ``execution_id`` to ``executions``::

    uv run --extra worker python -m worker.preparation --api-url http://127.0.0.1:8000
"""

import logging

import httpx
import pika

from worker.api_client import (
    DEFAULT_TIMEOUT_SECONDS,
    HttpExecutionRepository,
    HttpPipelineRepository,
)
from worker.connection import common_arguments, consume
from worker.preparation_handler import PreparationHandler
from worker.rabbitmq import (
    RabbitMqExecutionPublisher,
    RabbitMqSettings,
    declare_work_queue,
)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    args = common_arguments(__doc__).parse_args()
    settings = RabbitMqSettings(url=args.amqp_url)
    client = httpx.Client(base_url=args.api_url, timeout=DEFAULT_TIMEOUT_SECONDS)

    connection = pika.BlockingConnection(pika.URLParameters(settings.url))
    channel = connection.channel()
    channel.confirm_delivery()
    declare_work_queue(channel, settings.event_queue, settings.delivery_limit)
    declare_work_queue(channel, settings.execution_queue, settings.delivery_limit)
    handler = PreparationHandler(
        HttpPipelineRepository(client),
        HttpExecutionRepository(client),
        RabbitMqExecutionPublisher(connection, channel, settings),
    )
    consume(connection, channel, settings.event_queue, handler.handle)


if __name__ == "__main__":
    main()

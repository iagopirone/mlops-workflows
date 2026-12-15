"""Start the execution worker (Worker 2).

Consumes ``{"execution_id": ...}`` requests from the ``executions`` queue,
runs each pipeline and updates its record through the API::

    uv run --extra worker python -m worker.execution --data-dir data
"""

import logging
from pathlib import Path

import httpx
import pika

from worker.api_client import DEFAULT_TIMEOUT_SECONDS, HttpExecutionRepository
from worker.connection import common_arguments, consume
from worker.execution_handler import ExecutionHandler
from worker.rabbitmq import RabbitMqSettings, declare_work_queue


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = common_arguments(__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        required=True,
        help="Holds outputs/<shop>/<sensor>/<execution_id>/.",
    )
    args = parser.parse_args()
    settings = RabbitMqSettings(url=args.amqp_url)
    client = httpx.Client(base_url=args.api_url, timeout=DEFAULT_TIMEOUT_SECONDS)

    connection = pika.BlockingConnection(pika.URLParameters(settings.url))
    channel = connection.channel()
    declare_work_queue(channel, settings.execution_queue, settings.delivery_limit)
    handler = ExecutionHandler(
        HttpExecutionRepository(client), args.data_dir / "outputs"
    )
    consume(connection, channel, settings.execution_queue, handler.handle_message)


if __name__ == "__main__":
    main()

"""Start the execution worker (Worker 2).

Consumes ``{"execution_id": ...}`` requests from the ``executions`` queue,
runs each pipeline and updates its record through the Execution API (the
only API this worker reaches)::

    uv run --extra worker python -m worker.execution --data-dir data
"""

import argparse
import logging
import os
from pathlib import Path

import httpx
import pika
from pydantic import PositiveInt, TypeAdapter, ValidationError

from mlops_workflows.workflow_runner.workflow_runner import (
    DEFAULT_MAX_WORKERS,
    WorkflowRunner,
)
from worker.api_client import DEFAULT_TIMEOUT_SECONDS, HttpExecutionRepository
from worker.connection import common_arguments, consume
from worker.execution_handler import ExecutionHandler
from worker.rabbitmq import RabbitMqSettings, declare_work_queue

_POSITIVE_INT = TypeAdapter(PositiveInt)


def _positive_int(text: str) -> int:
    """Read an integer of at least 1, so a bad value stops the worker early.

    Pydantic validates; ``ArgumentTypeError`` lets argparse report the
    value and exit before any connection is opened.
    """
    try:
        return _POSITIVE_INT.validate_strings(text)
    except ValidationError as error:
        raise argparse.ArgumentTypeError(
            f"expected an integer of at least 1, got {text!r}"
        ) from error


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Read the broker, the Execution API and the data directory."""
    parser = common_arguments(__doc__)
    data_dir = os.environ.get("DATA_DIR")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=data_dir,
        required=data_dir is None,
        help="Holds outputs/<shop>/<sensor>/<execution_id>/ (default: DATA_DIR).",
    )
    parser.add_argument(
        "--max-parallel-steps",
        type=_positive_int,
        default=os.environ.get("MAX_PARALLEL_STEPS", DEFAULT_MAX_WORKERS),
        help=(
            "Steps of one execution that may run at the same time; 1 runs "
            "them one at a time (default: MAX_PARALLEL_STEPS, then "
            f"{DEFAULT_MAX_WORKERS})."
        ),
    )
    return parser.parse_args(argv)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    args = parse_args()
    settings = RabbitMqSettings(url=args.amqp_url)
    client = httpx.Client(
        base_url=args.execution_api_url, timeout=DEFAULT_TIMEOUT_SECONDS
    )

    connection = pika.BlockingConnection(pika.URLParameters(settings.url))
    channel = connection.channel()
    declare_work_queue(channel, settings.execution_queue, settings.delivery_limit)
    handler = ExecutionHandler(
        HttpExecutionRepository(client),
        args.data_dir / "outputs",
        runner=WorkflowRunner(max_workers=args.max_parallel_steps),
    )
    consume(connection, channel, settings.execution_queue, handler.handle_message)


if __name__ == "__main__":
    main()

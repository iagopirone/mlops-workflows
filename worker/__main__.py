"""Start the worker: ``python -m worker --catalog ... --data-dir ...``."""

import argparse
import logging
from pathlib import Path

import pika

from mlops_workflows.repositories.in_memory_pipeline_repository import (
    InMemoryPipelineRepository,
)
from mlops_workflows.repositories.json_file_execution_repository import (
    JsonFileExecutionRepository,
)
from worker.execution_handler import ExecutionHandler
from worker.pipeline_catalog import build_pipelines, load_catalog
from worker.rabbitmq import (
    RabbitMqConsumer,
    RabbitMqResultPublisher,
    RabbitMqSettings,
    declare_topology,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument(
        "--data-dir",
        type=Path,
        required=True,
        help="Holds executions/ (records) and outputs/ (results).",
    )
    parser.add_argument("--amqp-url", default=RabbitMqSettings().url)
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    args = parse_args()
    settings = RabbitMqSettings(url=args.amqp_url)
    pipelines = InMemoryPipelineRepository(build_pipelines(load_catalog(args.catalog)))
    executions = JsonFileExecutionRepository(args.data_dir / "executions")

    connection = pika.BlockingConnection(pika.URLParameters(settings.url))
    channel = connection.channel()
    declare_topology(channel, settings)
    handler = ExecutionHandler(
        pipelines,
        executions,
        RabbitMqResultPublisher(connection, channel, settings),
        args.data_dir / "outputs",
    )
    try:
        RabbitMqConsumer(connection, channel, handler, settings).run()
    except KeyboardInterrupt:
        channel.stop_consuming()
    finally:
        connection.close()


if __name__ == "__main__":
    main()

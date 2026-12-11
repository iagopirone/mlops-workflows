"""Request an execution, playing the role of the future API.

Stores the execution record first (event and a copy of the pipeline
configuration from the catalog) and only then publishes its
``execution_id`` to the request queue, as the API will do::

    uv run --extra worker python -m worker.submit \\
        --catalog pipelines.json --data-dir data \\
        --pipeline-id blood-cells --image photo.jpg --shop shop01 --sensor cam01
"""

import argparse
from pathlib import Path
from uuid import uuid4

import pika

from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent
from mlops_workflows.execution.execution_message import ExecutionMessage
from mlops_workflows.repositories.execution_record import ExecutionRecord, utc_now
from mlops_workflows.repositories.json_file_execution_repository import (
    JsonFileExecutionRepository,
)
from worker.pipeline_catalog import config_of, load_catalog
from worker.rabbitmq import RabbitMqSettings, declare_topology, publish_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--pipeline-id", required=True)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--shop", required=True)
    parser.add_argument("--sensor", required=True)
    parser.add_argument("--amqp-url", default=RabbitMqSettings().url)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = RabbitMqSettings(url=args.amqp_url)
    event = Event(
        pipeline_id=args.pipeline_id,
        sensor_data=ImageReference(
            name="sensor_image", location=str(args.image.resolve())
        ),
        shop_id=args.shop,
        sensor_id=args.sensor,
    )
    record = ExecutionRecord(
        execution_id=uuid4().hex,
        event=SerializedEvent.from_event(event),
        pipeline_config=config_of(load_catalog(args.catalog), args.pipeline_id),
        created_at=utc_now(),
    )
    JsonFileExecutionRepository(args.data_dir / "executions").create(record)

    connection = pika.BlockingConnection(pika.URLParameters(settings.url))
    try:
        channel = connection.channel()
        declare_topology(channel, settings)
        message = ExecutionMessage(execution_id=record.execution_id)
        publish_json(channel, settings.queue, message.model_dump_json())
    finally:
        connection.close()
    print(record.execution_id)


if __name__ == "__main__":
    main()

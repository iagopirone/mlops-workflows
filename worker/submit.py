"""Publish one event to the ``events`` queue, as a sensor would.

The preparation worker takes it from there::

    uv run --extra worker python -m worker.submit \\
        --pipeline-id blood-cells --image photo.jpg --shop shop01 --sensor cam01
"""

import argparse
from pathlib import Path

import pika

from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent
from worker.connection import amqp_url_argument
from worker.rabbitmq import RabbitMqSettings, declare_work_queue, publish_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pipeline-id", required=True)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--shop", required=True)
    parser.add_argument("--sensor", required=True)
    amqp_url_argument(parser)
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
    connection = pika.BlockingConnection(pika.URLParameters(settings.url))
    try:
        channel = connection.channel()
        channel.confirm_delivery()
        declare_work_queue(channel, settings.event_queue, settings.delivery_limit)
        publish_json(
            channel,
            settings.event_queue,
            SerializedEvent.from_event(event).model_dump_json(),
        )
    finally:
        connection.close()
    print("Event published.")


if __name__ == "__main__":
    main()

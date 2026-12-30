"""Store events as plain data and rebuild them."""

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent


def make_event() -> Event:
    return Event(
        pipeline_id="blood-cells",
        sensor_data=ImageReference(name="image", location="/data/in.png"),
        shop_id="shop01",
        sensor_id="sensor01",
    )


def test_round_trip_through_json_rebuilds_the_event():
    """Rebuild an equal event, with the image reference in its class."""
    event = make_event()

    stored = SerializedEvent.from_event(event).model_dump_json()
    rebuilt = SerializedEvent.model_validate_json(stored).to_event()

    assert rebuilt == event
    assert type(rebuilt.sensor_data) is ImageReference


def test_rejects_a_blank_pipeline_id():
    """Keep the event's rules for identifiers."""
    with pytest.raises(ValidationError):
        SerializedEvent.model_validate_json(
            '{"pipeline_id": " ", "shop_id": "s", "sensor_id": "c",'
            ' "sensor_data": {"type": "image", "name": "i", "location": "i.png"}}'
        )


def test_rejects_a_missing_sensor_data():
    """Refuse a stored event without its sensor data."""
    with pytest.raises(ValidationError):
        SerializedEvent.model_validate_json(
            '{"pipeline_id": "p", "shop_id": "s", "sensor_id": "c"}'
        )

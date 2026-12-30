"""Unit tests for the validation of the processing event."""

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.event.event import Event

IDENTIFIERS = ("pipeline_id", "shop_id", "sensor_id")


def assert_single_error(error, loc, error_type):
    """Check the location and type of the only error Pydantic reported."""
    [detail] = error.value.errors()
    assert detail["loc"] == loc
    assert detail["type"] == error_type


@pytest.fixture
def sensor_data() -> ImageReference:
    """Build a reference to an image; it is never materialized."""
    return ImageReference(name="frame", location="/data/frame.jpg")


@pytest.fixture
def fields(sensor_data) -> dict[str, object]:
    """Return the fields of a valid event."""
    return {
        "pipeline_id": "blood-cells",
        "sensor_data": sensor_data,
        "shop_id": "shop-1",
        "sensor_id": "camera-1",
    }


# Valid events


def test_accepts_valid_event(fields, sensor_data):
    """Accept an event with every field valid and keep the values given."""
    event = Event(**fields)

    assert event.pipeline_id == "blood-cells"
    assert event.shop_id == "shop-1"
    assert event.sensor_id == "camera-1"
    assert event.sensor_data is sensor_data


def test_accepts_identifiers_with_surrounding_spaces(fields):
    """Accept identifiers with a non-blank character, without stripping them."""
    event = Event(**{**fields, "pipeline_id": " blood-cells "})

    assert event.pipeline_id == " blood-cells "


# Missing fields


@pytest.mark.parametrize("field", [*IDENTIFIERS, "sensor_data"])
def test_rejects_missing_field(fields, field):
    """Reject an event without one of its required fields."""
    del fields[field]

    with pytest.raises(ValidationError) as error:
        Event(**fields)

    assert_single_error(error, (field,), "missing")


# Invalid identifiers


@pytest.mark.parametrize("field", IDENTIFIERS)
@pytest.mark.parametrize("value", ["", "  ", "\t\n"])
def test_rejects_blank_identifier(fields, field, value):
    """Reject an empty identifier or one with only whitespace."""
    fields[field] = value

    with pytest.raises(ValidationError) as error:
        Event(**fields)

    assert_single_error(error, (field,), "string_pattern_mismatch")


@pytest.mark.parametrize("field", IDENTIFIERS)
@pytest.mark.parametrize("value", [1, None, b"id"])
def test_rejects_non_string_identifier(fields, field, value):
    """Reject an identifier that is not a string, without coercion."""
    fields[field] = value

    with pytest.raises(ValidationError) as error:
        Event(**fields)

    assert_single_error(error, (field,), "string_type")


# Invalid sensor data


@pytest.mark.parametrize(
    "value",
    [{"name": "frame", "location": "/data/frame.jpg"}, "/data/frame.jpg", None],
)
def test_rejects_sensor_data_that_is_not_a_reference(fields, value):
    """Reject sensor data that is not an ArtifactReference instance.

    A dict is refused too: it is not turned into a reference.
    """
    fields["sensor_data"] = value

    with pytest.raises(ValidationError) as error:
        Event(**fields)

    assert_single_error(error, ("sensor_data",), "is_instance_of")


# Unknown fields


def test_rejects_unknown_field(fields):
    """Reject a field that the event does not define."""
    with pytest.raises(ValidationError) as error:
        Event(**fields, priority="high")

    assert_single_error(error, ("priority",), "extra_forbidden")

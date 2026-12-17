"""Test the rules of ``ExecutionRecord`` that tie the copy to the event."""

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.text.text_reference import TextReference
from mlops_workflows.event.event import Event
from mlops_workflows.event.serialized_event import SerializedEvent


def test_the_event_artifact_must_be_the_type_the_definition_reads(
    make_execution_record,
):
    """The blood-cell definition reads an image; a text artifact is refused."""
    event = Event(
        pipeline_id="blood-cells",
        sensor_data=TextReference(name="prompt", location="/data/prompt.txt"),
        shop_id="shop01",
        sensor_id="cam01",
    )

    with pytest.raises(ValidationError, match="reads a 'image' artifact"):
        make_execution_record(event=SerializedEvent.from_event(event))

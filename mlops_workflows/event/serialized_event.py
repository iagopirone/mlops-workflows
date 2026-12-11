"""Convert events to and from plain data that can be stored as JSON."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, InstanceOf, validate_call

from mlops_workflows.artifacts.reference_serialization import SerializedReference
from mlops_workflows.event.event import Event


class SerializedEvent(BaseModel):
    """Represent an event as plain data.

    ``Event.sensor_data`` holds an abstract reference instance, which JSON
    cannot rebuild; here it is a ``SerializedReference`` with a type tag.
    ``to_event`` validates the result again as an ``Event``.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    pipeline_id: str = Field(pattern=r"\S")
    sensor_data: SerializedReference
    shop_id: str = Field(pattern=r"\S")
    sensor_id: str = Field(pattern=r"\S")

    @classmethod
    @validate_call(config=ConfigDict(strict=True))
    def from_event(cls, event: InstanceOf[Event]) -> Self:
        """Describe an event as plain data."""
        return cls(
            pipeline_id=event.pipeline_id,
            sensor_data=SerializedReference.from_reference(event.sensor_data),
            shop_id=event.shop_id,
            sensor_id=event.sensor_id,
        )

    def to_event(self) -> Event:
        """Rebuild the event, with the reference in its concrete class."""
        return Event(
            pipeline_id=self.pipeline_id,
            sensor_data=self.sensor_data.to_reference(),
            shop_id=self.shop_id,
            sensor_id=self.sensor_id,
        )

"""Define the event that requests the processing of sensor data."""

from pydantic import BaseModel, ConfigDict, Field, InstanceOf

from mlops_workflows.artifacts.interface import ArtifactReference


class Event(BaseModel):
    """Represent a request that starts processing.

    The event only carries and validates data: it does not materialize the
    sensor data, select a pipeline or run anything. It names the pipeline
    to run, the sensor data it receives and where that data came from.

    Pydantic validates it on creation: every field is required, the
    identifiers must contain a non-blank character and unknown fields are
    refused. ``sensor_data`` must be an ``ArtifactReference`` instance:
    ``InstanceOf`` keeps strict mode from trying to build the abstract
    reference from a dict, and the instance is kept without a copy.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    pipeline_id: str = Field(pattern=r"\S")
    sensor_data: InstanceOf[ArtifactReference]
    shop_id: str = Field(pattern=r"\S")
    sensor_id: str = Field(pattern=r"\S")

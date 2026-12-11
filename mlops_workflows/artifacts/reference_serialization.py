"""Convert artifact references to and from plain data with a type tag.

A reference is abstract: its class decides how the content is loaded, so a
stored ``{"name": ..., "location": ...}`` cannot say which class to rebuild.
``SerializedReference`` adds a ``type`` tag and maps it to the concrete class
through one table, so storing a reference in a JSON file or a database keeps
its class.
"""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, InstanceOf, validate_call

from mlops_workflows.artifacts.class_count.class_count_reference import (
    ClassCountReference,
)
from mlops_workflows.artifacts.detection.detection_reference import (
    DetectionReference,
)
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.artifacts.report.execution_report_reference import (
    ExecutionReportReference,
)
from mlops_workflows.artifacts.text.text_reference import TextReference
from mlops_workflows.artifacts.video.video_reference import VideoReference

ReferenceType = Literal[
    "image", "video", "detection", "text", "class_count", "execution_report"
]

_CLASSES: dict[str, type[ArtifactReference]] = {
    "image": ImageReference,
    "video": VideoReference,
    "detection": DetectionReference,
    "text": TextReference,
    "class_count": ClassCountReference,
    "execution_report": ExecutionReportReference,
}
_TAGS: dict[type[ArtifactReference], str] = {cls: tag for tag, cls in _CLASSES.items()}


class SerializedReference(BaseModel):
    """Represent a reference as plain data: its type tag, name and location.

    Pydantic validates it on creation: the tag must be a known reference
    type, every field is required and unknown fields are refused. Name and
    location are validated again by the reference class in ``to_reference``.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    type: ReferenceType
    name: str = Field(min_length=1)
    location: str = Field(min_length=1)

    @classmethod
    @validate_call(config=ConfigDict(strict=True))
    def from_reference(cls, reference: InstanceOf[ArtifactReference]) -> Self:
        """Describe a reference, refusing classes without a type tag."""
        tag = _TAGS.get(type(reference))
        if tag is None:
            raise ValueError(
                f"No type tag for reference class {type(reference).__name__}."
            )
        return cls(type=tag, name=reference.name, location=reference.location)

    def to_reference(self) -> ArtifactReference:
        """Rebuild the reference with the class named by the type tag."""
        return _CLASSES[self.type](name=self.name, location=self.location)

"""Describe the components a registered pipeline can use, without creating them.

Each spec is the configuration a step gives to one component type, and it
also declares, as class variables, the component's ports: the reference
types it reads, in order, and the outputs it writes. A pipeline definition
can then be validated (types, configuration, wiring) without loading a
model. This module imports only Pydantic and light modules, so the APIs can
use it; the worker's ``FACTORIES`` turn each spec into a real component.

Adding a component type means one spec here, one factory in
``worker/pipeline_factory.py`` (a test keeps the two in step) and no code
per pipeline.
"""

from typing import Annotated, ClassVar, Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field

from mlops_workflows.artifacts.reference_types import ReferenceType
from mlops_workflows.components.class_counting.class_counting_component import (
    UniqueClasses,
)
from mlops_workflows.components.object_detection.detectors.yolo_detector_config import (
    YoloDetectorConfig,
)


class OutputSlot(NamedTuple):
    """Name one output of a component, its reference type and its file name.

    The file extension matters: images are encoded by it.
    """

    name: str
    type: ReferenceType
    file_name: str


class ComponentSpecBase(BaseModel):
    """Share the strict, closed configuration and declare the ports."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    inputs: ClassVar[tuple[ReferenceType, ...]]
    outputs: ClassVar[tuple[OutputSlot, ...]]


class YoloObjectDetectionSpec(ComponentSpecBase, YoloDetectorConfig):
    """Detect objects in an image with a YOLO ONNX model."""

    type: Literal["yolo_object_detection"]

    inputs: ClassVar[tuple[ReferenceType, ...]] = ("image",)
    outputs: ClassVar[tuple[OutputSlot, ...]] = (
        OutputSlot("detections", "detection", "detections.json"),
    )

    def detector_config(self) -> YoloDetectorConfig:
        """Return the detector settings, without the spec's ``type`` tag."""
        return YoloDetectorConfig.model_validate(self.model_dump(exclude={"type"}))


class DetectionVisualizationSpec(ComponentSpecBase):
    """Draw detections over their image."""

    type: Literal["detection_visualization"]

    inputs: ClassVar[tuple[ReferenceType, ...]] = ("image", "detection")
    outputs: ClassVar[tuple[OutputSlot, ...]] = (
        OutputSlot("annotated_image", "image", "annotated.png"),
    )


class ClassCountingSpec(ComponentSpecBase):
    """Count detections by class; ``classes=None`` counts every class found."""

    type: Literal["class_counting"]
    classes: UniqueClasses | None = None

    inputs: ClassVar[tuple[ReferenceType, ...]] = ("detection",)
    outputs: ClassVar[tuple[OutputSlot, ...]] = (
        OutputSlot("class_counts", "class_count", "counts.json"),
    )


ComponentSpec = Annotated[
    YoloObjectDetectionSpec | DetectionVisualizationSpec | ClassCountingSpec,
    Field(discriminator="type"),
]
"""The configuration of one step's component, chosen by its ``type``."""

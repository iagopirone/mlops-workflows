"""Integrate object detection with the artifact workflow."""

from pydantic import ConfigDict, InstanceOf, TypeAdapter, validate_call

from mlops_workflows.artifacts.detection.detection_content import (
    DetectionContent,
)
from mlops_workflows.artifacts.detection.detection_reference import (
    DetectionReference,
)
from mlops_workflows.artifacts.image.image_content import ImageContent
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.components.interface import Component
from mlops_workflows.components.object_detection.object_detector import ObjectDetector

_PREPARED = TypeAdapter(InstanceOf[ImageContent])


class ObjectDetectionComponent(Component):
    """Execute object detection using image artifacts.

    ``prepare`` returns the loaded ``ImageContent``; ``execute`` passes its
    BGR array to the injected detector. Pydantic validates the constructor
    arguments, the inputs and the prepared data.
    """

    @validate_call(config=ConfigDict(strict=True))
    def __init__(
        self,
        detector: InstanceOf[ObjectDetector],
        output_reference: InstanceOf[DetectionReference],
    ):
        self.detector = detector
        self.output_reference = output_reference

    @property
    def input_types(self) -> tuple[type[ArtifactReference], ...]:
        """Expect a single image."""
        return (ImageReference,)

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        """Write the detections to the output reference."""
        return (self.output_reference,)

    def prepare(
        self,
        input_artifacts: list[ArtifactReference],
    ) -> ImageContent:
        """Load the image from its artifact reference."""
        (image_reference,) = self.validate_inputs(input_artifacts)

        return image_reference.materialize()

    def execute(
        self,
        prepared_data: object,
    ) -> list[ArtifactReference]:
        """Detect objects and save the results as an artifact."""
        image_content = _PREPARED.validate_python(prepared_data)

        detections = self.detector.detect(image_content.data)

        content = DetectionContent(data=detections)
        content.dematerialize(self.output_reference)

        return [self.output_reference]

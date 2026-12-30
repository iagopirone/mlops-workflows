"""Component for visualizing object detections."""

import cv2
from pydantic import ConfigDict, InstanceOf, TypeAdapter, validate_call

from mlops_workflows.artifacts.detection.detection_content import DetectionContent
from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
from mlops_workflows.artifacts.image.image_content import ImageContent
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.components.interface import Component

_PREPARED = TypeAdapter(tuple[InstanceOf[ImageContent], InstanceOf[DetectionContent]])


class DetectionVisualizationComponent(Component):
    """Draw object detections on an image.

    Pydantic validates the constructor argument, the inputs and the prepared
    data.
    """

    @validate_call(config=ConfigDict(strict=True))
    def __init__(self, output_reference: InstanceOf[ImageReference]):
        self.output_reference = output_reference

    @property
    def input_types(self) -> tuple[type[ArtifactReference], ...]:
        """Expect the image, then its detections."""
        return (ImageReference, DetectionReference)

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        """Write the annotated image to the output reference."""
        return (self.output_reference,)

    def prepare(
        self,
        input_artifacts: list[ArtifactReference],
    ) -> tuple[ImageContent, DetectionContent]:
        """Load the image and detection artifacts."""
        image_reference, detection_reference = self.validate_inputs(input_artifacts)

        return image_reference.materialize(), detection_reference.materialize()

    def execute(
        self,
        prepared_data: object,
    ) -> list[ArtifactReference]:
        """Draw bounding boxes and save the annotated image."""
        image_content, detection_content = _PREPARED.validate_python(
            prepared_data, strict=True
        )

        annotated_image = image_content.data.copy()

        for detection in detection_content.data:
            x1, y1, x2, y2 = map(int, detection.box)

            cv2.rectangle(
                annotated_image,
                (x1, y1),
                (x2, y2),
                (0, 255, 0),
                2,
            )

            if detection.conf is None:
                label = detection.cls
            else:
                label = f"{detection.cls} {detection.conf:.2f}"

            cv2.putText(
                annotated_image,
                label,
                (x1, max(20, y1 - 5)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 255, 0),
                1,
            )

        content = ImageContent(data=annotated_image)
        content.dematerialize(self.output_reference)

        return [self.output_reference]

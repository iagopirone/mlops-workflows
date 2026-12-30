"""Turn a model's text response into a detection artifact."""

from pydantic import ConfigDict, InstanceOf, TypeAdapter, validate_call

from mlops_workflows.artifacts.detection.detection_content import DetectionContent
from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
from mlops_workflows.artifacts.image.image_content import ImageContent
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.artifacts.text.text_content import TextContent
from mlops_workflows.artifacts.text.text_reference import TextReference
from mlops_workflows.components.interface import Component
from mlops_workflows.components.text_detection_parsing.text_detection_parser import (
    TextDetectionParser,
)

_PREPARED = TypeAdapter(tuple[InstanceOf[ImageContent], InstanceOf[TextContent]])


class TextDetectionParsingComponent(Component):
    """Parse detections from a text response and save them as JSON.

    Pydantic validates the constructor arguments, the inputs and the prepared
    data.
    """

    @validate_call(config=ConfigDict(strict=True))
    def __init__(
        self,
        parser: InstanceOf[TextDetectionParser],
        output_reference: InstanceOf[DetectionReference],
    ):
        self.parser = parser
        self.output_reference = output_reference

    @property
    def input_types(self) -> tuple[type[ArtifactReference], ...]:
        """Expect the source image, then the text response."""
        return (ImageReference, TextReference)

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        """Write the parsed detections to the output reference."""
        return (self.output_reference,)

    def prepare(
        self,
        input_artifacts: list[ArtifactReference],
    ) -> tuple[ImageContent, TextContent]:
        """Load the source image and the text response."""
        image_reference, response_reference = self.validate_inputs(input_artifacts)

        return image_reference.materialize(), response_reference.materialize()

    def execute(
        self,
        prepared_data: object,
    ) -> list[ArtifactReference]:
        """Parse the response and save the detections."""
        image_content, response_content = _PREPARED.validate_python(
            prepared_data, strict=True
        )

        height, width = image_content.data.shape[:2]

        # Parse everything before saving so no partial artifact is written.
        detections = self.parser.parse(response_content.data, width, height)

        DetectionContent(data=detections).dematerialize(self.output_reference)

        return [self.output_reference]

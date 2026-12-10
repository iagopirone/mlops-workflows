"""Integrate visual question answering with the artifact workflow."""

from typing import Annotated

from pydantic import (
    ConfigDict,
    Field,
    InstanceOf,
    StrictStr,
    TypeAdapter,
    validate_call,
)

from mlops_workflows.artifacts.image.image_content import ImageContent
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.artifacts.text.text_content import TextContent
from mlops_workflows.artifacts.text.text_reference import TextReference
from mlops_workflows.components.interface import Component
from mlops_workflows.components.visual_question_answering.visual_question_answerer import (
    VisualQuestionAnswerer,
)

_PREPARED = TypeAdapter(tuple[InstanceOf[ImageContent], InstanceOf[TextContent]])
_PROMPT = TypeAdapter(Annotated[StrictStr, Field(pattern=r"\S")])
_ANSWER = TypeAdapter(StrictStr)


class VisualQuestionAnsweringComponent(Component):
    """Answer a text prompt about an image and save the answer as text.

    Pydantic validates the constructor arguments, the inputs, the prepared
    data, the prompt (not blank) and the answer (a string).
    """

    @validate_call(config=ConfigDict(strict=True))
    def __init__(
        self,
        answerer: InstanceOf[VisualQuestionAnswerer],
        output_reference: InstanceOf[TextReference],
    ):
        self.answerer = answerer
        self.output_reference = output_reference

    @property
    def input_types(self) -> tuple[type[ArtifactReference], ...]:
        """Expect the image, then the prompt."""
        return (ImageReference, TextReference)

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        """Write the answer to the output reference."""
        return (self.output_reference,)

    def prepare(
        self,
        input_artifacts: list[ArtifactReference],
    ) -> tuple[ImageContent, TextContent]:
        """Load the image and prompt artifacts."""
        image_reference, prompt_reference = self.validate_inputs(input_artifacts)

        return image_reference.materialize(), prompt_reference.materialize()

    def execute(
        self,
        prepared_data: object,
    ) -> list[ArtifactReference]:
        """Answer the prompt and save the answer as a text artifact."""
        image_content, prompt_content = _PREPARED.validate_python(
            prepared_data, strict=True
        )
        prompt = _PROMPT.validate_python(prompt_content.data)

        # Pass a copy so the answerer cannot modify the loaded image.
        answer = _ANSWER.validate_python(
            self.answerer.answer(image_content.data.copy(), prompt)
        )

        TextContent(data=answer).dematerialize(self.output_reference)

        return [self.output_reference]

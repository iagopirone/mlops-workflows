"""Run VQA -> parser -> (visualization, counting) with the ``WorkflowRunner``.

The answerer is simulated; the parser, the visualization, the counting and
the artifacts on disk are the real ones.
"""

import numpy as np
import pytest

from mlops_workflows.artifacts.class_count.class_count_reference import (
    ClassCountReference,
)
from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
from mlops_workflows.artifacts.image.image_content import ImageContent
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.text.text_content import TextContent
from mlops_workflows.artifacts.text.text_reference import TextReference
from mlops_workflows.components.class_counting.class_counting_component import (
    ClassCountingComponent,
)
from mlops_workflows.components.detection_visualization.detection_visualization_component import (
    DetectionVisualizationComponent,
)
from mlops_workflows.components.text_detection_parsing.text_detection_parser import (
    TextDetectionParser,
)
from mlops_workflows.components.text_detection_parsing.text_detection_parsing_component import (
    TextDetectionParsingComponent,
)
from mlops_workflows.components.visual_question_answering.visual_question_answerer import (
    VisualQuestionAnswerer,
)
from mlops_workflows.components.visual_question_answering.visual_question_answering_component import (
    VisualQuestionAnsweringComponent,
)
from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step
from mlops_workflows.workflow_runner.step_execution_error import (
    StepExecutionError,
)
from mlops_workflows.workflow_runner.workflow_runner import WorkflowRunner

VALID_RESPONSE = '[{"cls": "WBC", "box": [0.1, 0.35, 0.5, 0.65]}]'
DOWNSTREAM_FILES = ("detections.json", "annotated.png", "counts.json")


class FakeAnswerer(VisualQuestionAnswerer):
    """Return a fixed text response instead of running a multimodal model."""

    def __init__(self, response: str):
        self.response = response

    def answer(self, image: np.ndarray, question: str) -> str:
        """Return the predefined response."""
        return self.response


def build_pipeline(directory, response: str) -> Pipeline:
    """Build answer -> parse -> (visualize, count) with files in ``directory``."""
    image = ImageReference(name="image", location=str(directory / "image.png"))
    prompt = TextReference(name="prompt", location=str(directory / "prompt.txt"))
    answer = TextReference(name="answer", location=str(directory / "answer.txt"))
    detections = DetectionReference(
        name="detections", location=str(directory / "detections.json")
    )
    annotated = ImageReference(
        name="annotated_image", location=str(directory / "annotated.png")
    )
    counts = ClassCountReference(
        name="class_counts", location=str(directory / "counts.json")
    )

    ImageContent(data=np.zeros((50, 100, 3), dtype=np.uint8)).dematerialize(image)
    TextContent(data="Locate the white blood cell.").dematerialize(prompt)

    return Pipeline(
        pipeline_id="text-detections",
        steps=(
            Step(
                step_name="answer",
                component=VisualQuestionAnsweringComponent(
                    FakeAnswerer(response), answer
                ),
                input_artifacts=(image, prompt),
                output_artifacts=(answer,),
            ),
            Step(
                step_name="parse",
                component=TextDetectionParsingComponent(
                    parser=TextDetectionParser("normalized_padded_square"),
                    output_reference=detections,
                ),
                depends_on=("answer",),
                input_artifacts=(image, answer),
                output_artifacts=(detections,),
            ),
            Step(
                step_name="visualize",
                component=DetectionVisualizationComponent(annotated),
                depends_on=("parse",),
                input_artifacts=(image, detections),
                output_artifacts=(annotated,),
            ),
            Step(
                step_name="count",
                component=ClassCountingComponent(["WBC", "RBC"], counts),
                depends_on=("parse",),
                input_artifacts=(detections,),
                output_artifacts=(counts,),
            ),
        ),
    )


def test_text_answer_flows_to_annotation_and_counts(tmp_path):
    """Turn the text answer into detections, an annotated image and counts."""
    pipeline = build_pipeline(tmp_path, VALID_RESPONSE)

    WorkflowRunner().run(pipeline)

    steps = {step.step_name: step for step in pipeline.steps}
    answer = steps["answer"].output_artifacts[0].materialize().data
    detections = steps["parse"].output_artifacts[0].materialize().data
    annotated = steps["visualize"].output_artifacts[0].materialize().data
    counts = steps["count"].output_artifacts[0].materialize().data

    assert answer == VALID_RESPONSE
    assert len(detections) == 1
    assert detections[0].cls == "WBC"
    assert detections[0].conf is None
    assert detections[0].box == pytest.approx([10.0, 10.0, 50.0, 40.0])
    assert annotated[10, 10].tolist() == [0, 255, 0]
    assert counts.counts == {"WBC": 1, "RBC": 0}
    assert counts.detection_count == 1


def test_invalid_answer_fails_at_parsing_and_keeps_the_answer(tmp_path):
    """Stop at ``parse``; keep ``answer.txt`` and write nothing downstream."""
    pipeline = build_pipeline(tmp_path, "There is one white cell.")

    with pytest.raises(StepExecutionError) as error:
        WorkflowRunner().run(pipeline)

    assert error.value.step_name == "parse"
    assert isinstance(error.value.__cause__, ValueError)
    assert "not valid JSON" in str(error.value.__cause__)
    assert (tmp_path / "answer.txt").read_text(encoding="utf-8") == (
        "There is one white cell."
    )
    for name in DOWNSTREAM_FILES:
        assert not (tmp_path / name).exists()

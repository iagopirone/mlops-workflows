"""Unit tests for ``PipelineBuilder``.

The builders below use the real visualization component, which is never
run: only the pipeline construction is checked.
"""

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.artifacts.text.text_reference import TextReference
from mlops_workflows.components.detection_visualization.detection_visualization_component import (
    DetectionVisualizationComponent,
)
from mlops_workflows.event.event import Event
from mlops_workflows.execution.execution import Execution
from mlops_workflows.execution.pipeline_builder import PipelineBuilder
from mlops_workflows.pipeline.step import Step

DETECTIONS = DetectionReference(name="detections", location="shared/detections.json")


class AnnotateBuilder(PipelineBuilder):
    """Annotate the sensor image with detections given as a fixed input."""

    pipeline_id = "annotate"

    @property
    def fixed_inputs(self) -> tuple[ArtifactReference, ...]:
        return (DETECTIONS,)

    def create_steps(self, execution: Execution) -> tuple[Step, ...]:
        annotated = ImageReference(
            name="annotated", location=str(execution.output_path / "annotated.png")
        )
        return (
            Step(
                step_name="annotate",
                component=DetectionVisualizationComponent(annotated),
                input_artifacts=(execution.event.sensor_data, DETECTIONS),
            ),
        )


def start(tmp_path, sensor_data, pipeline_id="annotate") -> Execution:
    event = Event(
        pipeline_id=pipeline_id,
        sensor_data=sensor_data,
        shop_id="shop01",
        sensor_id="sensor01",
    )
    return Execution.start(event, tmp_path)


def test_build_uses_the_sensor_data_and_fixed_inputs(tmp_path):
    """Declare the event's sensor data, then the fixed inputs, as inputs."""
    image = ImageReference(name="image", location="sensor/image.png")
    execution = start(tmp_path, image)

    pipeline = AnnotateBuilder().build(execution)

    assert pipeline.pipeline_id == "annotate"
    assert pipeline.inputs == (image, DETECTIONS)
    [step] = pipeline.steps
    assert step.input_artifacts[0] is image
    assert step.output_artifacts[0].location.startswith(execution.output_dir)


def test_each_execution_gets_its_own_outputs(tmp_path):
    """Build two pipelines from one definition, writing to different files."""
    image = ImageReference(name="image", location="sensor/image.png")
    builder = AnnotateBuilder()

    first = builder.build(start(tmp_path, image))
    second = builder.build(start(tmp_path, image))

    first_output = first.steps[0].output_artifacts[0].location
    second_output = second.steps[0].output_artifacts[0].location
    assert first_output != second_output


def test_build_refuses_an_event_for_another_pipeline(tmp_path):
    """Refuse to build when the event names another pipeline."""
    image = ImageReference(name="image", location="sensor/image.png")
    execution = start(tmp_path, image, pipeline_id="other")

    with pytest.raises(ValueError, match="cannot build pipeline 'other'"):
        AnnotateBuilder().build(execution)


def test_build_refuses_sensor_data_of_the_wrong_type(tmp_path):
    """Refuse a sensor artifact the first step cannot consume."""
    text = TextReference(name="text", location="sensor/text.txt")

    with pytest.raises(ValidationError, match="inputs do not match"):
        AnnotateBuilder().build(start(tmp_path, text))


def test_build_refuses_steps_that_ignore_the_sensor_data(tmp_path):
    """Refuse steps that read an external file instead of the sensor data."""

    class IgnoringBuilder(AnnotateBuilder):
        def create_steps(self, execution: Execution) -> tuple[Step, ...]:
            other = ImageReference(name="image", location="elsewhere/image.png")
            annotated = ImageReference(
                name="annotated",
                location=str(execution.output_path / "annotated.png"),
            )
            return (
                Step(
                    step_name="annotate",
                    component=DetectionVisualizationComponent(annotated),
                    input_artifacts=(other, DETECTIONS),
                ),
            )

    image = ImageReference(name="image", location="sensor/image.png")

    with pytest.raises(ValidationError, match="neither a pipeline input"):
        IgnoringBuilder().build(start(tmp_path, image))


def test_build_requires_an_execution():
    """Validate the argument type with Pydantic."""
    with pytest.raises(ValidationError):
        AnnotateBuilder().build({"execution_id": "x"})


def test_builder_must_define_its_steps():
    """Refuse a builder without ``create_steps``."""

    class Incomplete(PipelineBuilder):
        pipeline_id = "incomplete"

    with pytest.raises(TypeError, match="abstract"):
        Incomplete()

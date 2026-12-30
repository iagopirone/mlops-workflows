"""Build executable pipelines from declarative definitions."""

import json
import typing
from functools import partial

import pytest
from pydantic import TypeAdapter, ValidationError

from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.artifacts.reference_serialization import SerializedReference
from mlops_workflows.components.object_detection.detectors.yolo_detector_config import (
    YoloDetectorConfig,
)
from mlops_workflows.components.object_detection.object_detection_component import (
    ObjectDetectionComponent,
)
from mlops_workflows.components.object_detection.object_detector import ObjectDetector
from mlops_workflows.event.event import Event
from mlops_workflows.execution.execution import Execution
from mlops_workflows.pipelines.component_specs import ComponentSpec
from mlops_workflows.repositories.pipeline_record import PipelineRecord
from worker.pipeline_factory import FACTORIES, build_pipeline

SPECS = typing.get_args(typing.get_args(ComponentSpec)[0])
SPEC = TypeAdapter(ComponentSpec)
MINIMAL_CONFIG = {"yolo_object_detection": {"model_path": "/models/best.onnx"}}


class NoDetections(ObjectDetector):
    def __init__(self, config=None):
        self.config = config

    def detect(self, image):
        return []


def tag_of(reference_class) -> str:
    return SerializedReference.from_reference(
        reference_class(name="x", location="x")
    ).type


def spec_of(component_type: str):
    config = {"type": component_type, **MINIMAL_CONFIG.get(component_type, {})}
    return SPEC.validate_json(json.dumps(config))


@pytest.fixture
def no_model(monkeypatch):
    """Replace the YOLO detector, so the real factories load no model."""
    monkeypatch.setattr("worker.pipeline_factory.YoloDetector", NoDetections)


@pytest.fixture
def execution(tmp_path):
    def start(pipeline_id: str = "blood-cells") -> Execution:
        event = Event(
            pipeline_id=pipeline_id,
            sensor_data=ImageReference(name="image", location="/data/in.png"),
            shop_id="shop01",
            sensor_id="cam01",
        )
        return Execution.start(event, tmp_path / "outputs")

    return start


def test_every_component_type_has_a_factory():
    """A spec without a factory would be accepted by the API and fail in
    every execution; a factory without a spec could never be registered."""
    assert {spec.model_fields["type"].annotation.__args__[0] for spec in SPECS} == (
        FACTORIES.keys()
    )


@pytest.mark.parametrize("component_type", sorted(FACTORIES))
def test_each_spec_declares_the_ports_of_its_real_component(no_model, component_type):
    """The API checks wiring with the spec's tags; the real component must
    read and write exactly those types, in the same order."""
    spec = spec_of(component_type)
    outputs = tuple(
        SerializedReference(
            type=slot.type, name=slot.name, location=f"/out/{slot.file_name}"
        ).to_reference()
        for slot in spec.outputs
    )

    component = FACTORIES[component_type](spec, outputs)

    assert tuple(tag_of(cls) for cls in component.input_types) == spec.inputs
    assert component.output_artifacts == outputs


def test_the_yolo_factory_gives_the_detector_its_settings(no_model):
    """The detector gets a plain ``YoloDetectorConfig``, defaults included."""
    spec = spec_of("yolo_object_detection")
    (slot,) = spec.outputs
    output = SerializedReference(
        type=slot.type, name=slot.name, location="/out/d.json"
    ).to_reference()

    component = FACTORIES["yolo_object_detection"](spec, (output,))

    config = component.detector.config
    assert type(config) is YoloDetectorConfig
    assert config.model_dump() == {
        "model_path": "/models/best.onnx",
        "class_names": None,
        "confidence_threshold": 0.25,
        "iou_threshold": 0.5,
    }


def test_outputs_are_named_and_placed_by_step(
    no_model, execution, make_pipeline_record
):
    started = execution()

    pipeline = build_pipeline(make_pipeline_record(), started)

    assert [
        (ref.name, ref.location)
        for step in pipeline.steps
        for ref in step.output_artifacts
    ] == [
        ("detect.detections", str(started.output_path / "detect.detections.json")),
        (
            "visualize.annotated_image",
            str(started.output_path / "visualize.annotated.png"),
        ),
        ("count.class_counts", str(started.output_path / "count.counts.json")),
    ]


def test_an_explicit_dependency_is_kept_next_to_the_derived_ones(
    no_model, execution, make_pipeline_record
):
    """``depends_on`` orders steps that pass no data."""
    body = json.loads(make_pipeline_record().model_dump_json())
    body["steps"][2]["depends_on"] = ["visualize"]
    definition = PipelineRecord.model_validate_json(json.dumps(body))

    pipeline = build_pipeline(definition, execution())

    assert pipeline.steps[2].depends_on == ("detect", "visualize")


def test_a_definition_of_another_pipeline_is_refused(
    no_model, execution, make_pipeline_record
):
    with pytest.raises(ValueError, match="cannot build pipeline 'people'"):
        build_pipeline(make_pipeline_record(), execution("people"))


def test_a_component_type_without_factory_is_refused(
    no_model, execution, make_pipeline_record
):
    factories = {**FACTORIES}
    del factories["detection_visualization"]

    with pytest.raises(ValueError, match="No factory for component type"):
        build_pipeline(make_pipeline_record(), execution(), factories)


def test_arguments_are_validated(execution, make_pipeline_record):
    with pytest.raises(ValidationError):
        build_pipeline({"pipeline_id": "blood-cells"}, execution())


def test_a_factory_can_be_replaced_for_tests(execution, make_pipeline_record):
    """The seam the worker tests use: inject a fake detector."""
    detector = NoDetections()
    factory = partial(
        build_pipeline,
        factories={
            **FACTORIES,
            "yolo_object_detection": lambda spec, outputs: ObjectDetectionComponent(
                detector, *outputs
            ),
        },
    )

    pipeline = factory(make_pipeline_record(), execution())

    assert pipeline.steps[0].component.detector is detector

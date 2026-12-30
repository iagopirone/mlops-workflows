"""Build the executable pipeline of one execution from its stored definition.

The execution worker builds each execution's pipeline from the definition
copied into the record, so a later change to the registration does not
affect executions already queued, and no pipeline needs its own code.

``FACTORIES`` turns each component spec into a real component. This is the
only place that creates detectors (and loads models); the definition and
its specs stay free of them, so the APIs can validate without loading
anything. A test checks that every spec type has a factory.
"""

from collections.abc import Callable, Mapping

from pydantic import ConfigDict, InstanceOf, validate_call

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.artifacts.reference_serialization import SerializedReference
from mlops_workflows.components.class_counting.class_counting_component import (
    ClassCountingComponent,
)
from mlops_workflows.components.detection_visualization.detection_visualization_component import (
    DetectionVisualizationComponent,
)
from mlops_workflows.components.interface import Component
from mlops_workflows.components.object_detection.detectors.yolo_detector import (
    YoloDetector,
)
from mlops_workflows.components.object_detection.object_detection_component import (
    ObjectDetectionComponent,
)
from mlops_workflows.execution.execution import Execution
from mlops_workflows.pipeline.pipeline import Pipeline
from mlops_workflows.pipeline.step import Step
from mlops_workflows.pipelines.component_specs import (
    ClassCountingSpec,
    DetectionVisualizationSpec,
    YoloObjectDetectionSpec,
)
from mlops_workflows.repositories.pipeline_record import (
    EVENT_SENSOR_DATA,
    PipelineRecord,
)

ComponentFactory = Callable[..., Component]
"""Create a component from its spec and its output references, in order."""

PipelineFactory = Callable[[PipelineRecord, Execution], Pipeline]


def _yolo_object_detection(
    spec: YoloObjectDetectionSpec, outputs: tuple[ArtifactReference, ...]
) -> Component:
    (detections,) = outputs
    return ObjectDetectionComponent(YoloDetector(spec.detector_config()), detections)


def _detection_visualization(
    spec: DetectionVisualizationSpec, outputs: tuple[ArtifactReference, ...]
) -> Component:
    (annotated,) = outputs
    return DetectionVisualizationComponent(annotated)


def _class_counting(
    spec: ClassCountingSpec, outputs: tuple[ArtifactReference, ...]
) -> Component:
    (counts,) = outputs
    return ClassCountingComponent(spec.classes, counts)


FACTORIES: dict[str, ComponentFactory] = {
    "yolo_object_detection": _yolo_object_detection,
    "detection_visualization": _detection_visualization,
    "class_counting": _class_counting,
}


@validate_call(config=ConfigDict(strict=True, arbitrary_types_allowed=True))
def build_pipeline(
    definition: InstanceOf[PipelineRecord],
    execution: InstanceOf[Execution],
    factories: Mapping[str, ComponentFactory] = FACTORIES,
) -> Pipeline:
    """Return the validated pipeline of one execution.

    Every output is written in the execution's directory as
    ``<step_name>.<file_name>`` and named ``<step_name>.<output_name>``, the
    same name steps use to read it, so one component type can appear in
    several steps. All outputs are created before any input is resolved, so
    the order in which steps are declared does not matter.

    Raises ``ValueError`` when the event asks for another pipeline or a
    component type has no factory, and ``pydantic.ValidationError`` when the
    resulting pipeline is invalid (the ``Pipeline`` checks it again, now
    with the real component classes).
    """
    event = execution.event
    if event.pipeline_id != definition.pipeline_id:
        raise ValueError(
            f"Definition '{definition.pipeline_id}' cannot build pipeline "
            f"'{event.pipeline_id}'."
        )

    sources: dict[str, ArtifactReference] = {EVENT_SENSOR_DATA: event.sensor_data}
    for step in definition.steps:
        for slot in step.component.outputs:
            name = f"{step.step_name}.{slot.name}"
            sources[name] = SerializedReference(
                type=slot.type,
                name=name,
                location=str(
                    execution.output_path / f"{step.step_name}.{slot.file_name}"
                ),
            ).to_reference()

    steps = []
    for step in definition.steps:
        factory = factories.get(step.component.type)
        if factory is None:
            raise ValueError(f"No factory for component type: {step.component.type}")
        outputs = tuple(
            sources[f"{step.step_name}.{slot.name}"] for slot in step.component.outputs
        )
        steps.append(
            Step(
                step_name=step.step_name,
                component=factory(step.component, outputs),
                depends_on=step.dependencies,
                input_artifacts=tuple(sources[source] for source in step.inputs),
            )
        )

    return Pipeline(
        pipeline_id=definition.pipeline_id,
        inputs=(event.sensor_data,),
        steps=tuple(steps),
    )

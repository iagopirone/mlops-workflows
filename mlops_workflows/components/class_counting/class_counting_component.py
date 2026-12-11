"""Count detections by class."""

from collections import Counter
from typing import Annotated

from pydantic import AfterValidator, ConfigDict, InstanceOf, TypeAdapter, validate_call

from mlops_workflows.artifacts.class_count.class_count import ClassCount
from mlops_workflows.artifacts.class_count.class_count_content import (
    ClassCountContent,
)
from mlops_workflows.artifacts.class_count.class_count_reference import (
    ClassCountReference,
)
from mlops_workflows.artifacts.detection.detection import Detection
from mlops_workflows.artifacts.detection.detection_content import DetectionContent
from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.components.interface import Component

_PREPARED = TypeAdapter(InstanceOf[DetectionContent])


def _reject_duplicates(classes: list[str]) -> list[str]:
    """Reject a domain that lists a class more than once."""
    if len(set(classes)) != len(classes):
        raise ValueError("The configured classes must be unique.")
    return classes


UniqueClasses = Annotated[list[str], AfterValidator(_reject_duplicates)]


class ClassCountingComponent(Component):
    """Count the received detections grouped by their ``cls`` field.

    ``classes=None`` counts every class found, in order of first appearance.
    A list counts only those classes, in the configured order, listing absent
    ones with zero and recording the other detected classes as excluded; an
    empty list counts nothing. Detections are counted as received: no
    confidence filter and no change to class names. Pydantic validates the
    constructor arguments (a strict list of unique names, or ``None``), the
    inputs and the prepared data.
    """

    @validate_call(config=ConfigDict(strict=True))
    def __init__(
        self,
        classes: UniqueClasses | None,
        output_reference: InstanceOf[ClassCountReference],
    ):
        # Pydantic already returns a new list; the copy keeps that explicit.
        self.classes = None if classes is None else list(classes)
        self.output_reference = output_reference

    @property
    def input_types(self) -> tuple[type[ArtifactReference], ...]:
        """Expect a single detection artifact."""
        return (DetectionReference,)

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        """Write the counts to the output reference."""
        return (self.output_reference,)

    def prepare(
        self,
        input_artifacts: list[ArtifactReference],
    ) -> DetectionContent:
        """Load the detection artifact."""
        (detection_reference,) = self.validate_inputs(input_artifacts)

        return detection_reference.materialize()

    def execute(
        self,
        prepared_data: object,
    ) -> list[ArtifactReference]:
        """Count the detections and save the counts."""
        detection_content = _PREPARED.validate_python(prepared_data)

        class_count = self._count(detection_content.data)

        ClassCountContent(data=class_count).dematerialize(self.output_reference)

        return [self.output_reference]

    def _count(self, detections: list[Detection]) -> ClassCount:
        """Build the counts for the configured domain."""
        detected = dict(Counter(detection.cls for detection in detections))

        if self.classes is None:
            counts = detected
            excluded = {}
        else:
            counts = {name: detected.get(name, 0) for name in self.classes}
            excluded = {
                name: count for name, count in detected.items() if name not in counts
            }

        return ClassCount(
            classes=None if self.classes is None else list(self.classes),
            counts=counts,
            total=sum(counts.values()),
            excluded=excluded,
            detection_count=len(detections),
        )

"""Create a pipeline builder from the configuration copied into a record.

The execution worker builds each execution's pipeline from the
``pipeline_config`` stored with the record, so a later change to the
registration does not affect executions already queued.
"""

from collections.abc import Callable

from pydantic import JsonValue

from mlops_workflows.components.object_detection.detectors.yolo_detector import (
    YoloDetector,
)
from mlops_workflows.execution.pipeline_builder import PipelineBuilder
from mlops_workflows.pipelines.blood_cells import (
    BLOOD_CELLS_PIPELINE_ID,
    BloodCellsPipelineBuilder,
    BloodCellsSettings,
)
from mlops_workflows.repositories.pipeline_repository import PipelineNotFoundError

Config = dict[str, JsonValue]
BuilderFactory = Callable[[str, Config], PipelineBuilder]


def _blood_cells(config: Config) -> PipelineBuilder:
    settings = BloodCellsSettings.model_validate(config)
    return BloodCellsPipelineBuilder(
        YoloDetector(settings.detector), settings.counted_classes
    )


FACTORIES: dict[str, Callable[[Config], PipelineBuilder]] = {
    BLOOD_CELLS_PIPELINE_ID: _blood_cells,
}


def create_builder(
    pipeline_id: str,
    config: Config,
    factories: dict[str, Callable[[Config], PipelineBuilder]] = FACTORIES,
) -> PipelineBuilder:
    """Create the builder of ``pipeline_id`` with its configuration.

    Raises ``PipelineNotFoundError`` when no code builds that pipeline.
    """
    try:
        factory = factories[pipeline_id]
    except KeyError:
        raise PipelineNotFoundError(f"No pipeline builder for: {pipeline_id}") from None
    return factory(config)

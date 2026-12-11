"""Read the local pipeline catalog and create the builders it lists.

The catalog is a JSON object mapping each ``pipeline_id`` to its
configuration. It is the local stand-in for the pipeline collection of the
database: the worker builds every pipeline from it at startup, and the
submission script copies an entry into each new execution record.
"""

import json
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter

from mlops_workflows.components.object_detection.detectors.yolo_detector import (
    YoloDetector,
    YoloDetectorConfig,
)
from mlops_workflows.execution.pipeline_builder import PipelineBuilder
from mlops_workflows.pipelines.blood_cells import (
    BLOOD_CELLS_PIPELINE_ID,
    BloodCellsPipelineBuilder,
)

Catalog = dict[str, dict[str, JsonValue]]

_CATALOG = TypeAdapter(Catalog)


class BloodCellsSettings(BaseModel):
    """Configure the blood-cell pipeline: its detector and counted classes."""

    model_config = ConfigDict(extra="forbid")

    detector: YoloDetectorConfig
    counted_classes: list[str] | None = None


def _blood_cells(config: dict[str, JsonValue]) -> PipelineBuilder:
    settings = BloodCellsSettings.model_validate(config)
    return BloodCellsPipelineBuilder(
        YoloDetector(settings.detector), settings.counted_classes
    )


FACTORIES: dict[str, Callable[[dict[str, JsonValue]], PipelineBuilder]] = {
    BLOOD_CELLS_PIPELINE_ID: _blood_cells,
}


def load_catalog(path: Path) -> Catalog:
    """Read and validate the catalog file."""
    return _CATALOG.validate_json(path.read_text(encoding="utf-8"))


def config_of(catalog: Catalog, pipeline_id: str) -> dict[str, JsonValue]:
    """Return a pipeline's configuration, refusing unknown pipelines."""
    if pipeline_id not in catalog:
        raise ValueError(f"Pipeline not in the catalog: {pipeline_id}")
    return json.loads(json.dumps(catalog[pipeline_id]))


def build_pipelines(
    catalog: Catalog,
    factories: dict[str, Callable[[dict[str, JsonValue]], PipelineBuilder]]
    | None = None,
) -> tuple[PipelineBuilder, ...]:
    """Create one builder per catalog entry, refusing ids with no factory."""
    factories = FACTORIES if factories is None else factories
    unknown = sorted(set(catalog) - set(factories))
    if unknown:
        raise ValueError(f"No pipeline builder for: {', '.join(unknown)}")
    return tuple(
        factories[pipeline_id](config) for pipeline_id, config in catalog.items()
    )

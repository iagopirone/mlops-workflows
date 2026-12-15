"""List the pipelines that have code, with the parameters each one accepts."""

from pydantic import BaseModel

from mlops_workflows.pipelines.blood_cells import (
    BLOOD_CELLS_PIPELINE_ID,
    BloodCellsSettings,
)

PIPELINE_SETTINGS: dict[str, type[BaseModel]] = {
    BLOOD_CELLS_PIPELINE_ID: BloodCellsSettings,
}
"""Map each ``pipeline_id`` with a builder to the model of its parameters."""

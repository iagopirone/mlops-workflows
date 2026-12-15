"""Create builders from the configuration copied into a record."""

import pytest
from pydantic import ValidationError

from mlops_workflows.execution.pipeline_builder import PipelineBuilder
from mlops_workflows.pipelines.blood_cells import BloodCellsSettings
from mlops_workflows.pipelines.registry import PIPELINE_SETTINGS
from mlops_workflows.repositories.pipeline_repository import PipelineNotFoundError
from worker.pipeline_factory import FACTORIES, create_builder


class StubBuilder(PipelineBuilder):
    def __init__(self, config):
        self.config = config

    @property
    def pipeline_id(self) -> str:
        return "stub"

    def create_steps(self, execution):
        raise NotImplementedError


def test_the_api_accepts_only_pipelines_the_worker_can_build():
    """Keep the API's settings and the worker's factories in step.

    A pipeline in only one of them would be accepted by the API and fail
    in every execution, or have code the API never accepts.
    """
    assert PIPELINE_SETTINGS.keys() == FACTORIES.keys()


def test_create_builder_passes_the_configuration():
    """Give the factory the configuration of this execution."""
    builder = create_builder("stub", {"threshold": 0.5}, {"stub": StubBuilder})

    assert builder.config == {"threshold": 0.5}


def test_create_builder_refuses_a_pipeline_without_code():
    """Signal a missing builder with the repository's not-found error."""
    with pytest.raises(PipelineNotFoundError, match="people"):
        create_builder("people", {}, {"stub": StubBuilder})


def test_blood_cells_settings_refuse_unknown_fields():
    """Catch typos in the blood-cell configuration."""
    with pytest.raises(ValidationError):
        BloodCellsSettings.model_validate(
            {"detector": {"model_path": "best.onnx"}, "counted": ["RBC"]}
        )

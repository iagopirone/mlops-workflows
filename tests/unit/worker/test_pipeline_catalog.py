"""Read the local catalog and create one builder per pipeline."""

import pytest
from pydantic import ValidationError

from mlops_workflows.execution.pipeline_builder import PipelineBuilder
from worker.pipeline_catalog import (
    BloodCellsSettings,
    build_pipelines,
    config_of,
    load_catalog,
)


class StubBuilder(PipelineBuilder):
    def __init__(self, config):
        self.config = config

    @property
    def pipeline_id(self) -> str:
        return "stub"

    def create_steps(self, execution):
        raise NotImplementedError


def test_load_catalog_reads_the_json_object(tmp_path):
    """Read each pipeline's configuration by its id."""
    path = tmp_path / "pipelines.json"
    path.write_text('{"stub": {"threshold": 0.5}}', encoding="utf-8")

    assert load_catalog(path) == {"stub": {"threshold": 0.5}}


def test_load_catalog_refuses_a_non_object_entry(tmp_path):
    """Refuse a catalog whose entries are not objects."""
    path = tmp_path / "pipelines.json"
    path.write_text('{"stub": [1, 2]}', encoding="utf-8")

    with pytest.raises(ValidationError):
        load_catalog(path)


def test_build_pipelines_uses_the_factory_of_each_id():
    """Give each factory its own configuration."""
    (builder,) = build_pipelines({"stub": {"threshold": 0.5}}, {"stub": StubBuilder})

    assert builder.config == {"threshold": 0.5}


def test_build_pipelines_refuses_ids_without_a_builder():
    """Refuse a catalog entry that no code can build."""
    with pytest.raises(ValueError, match="No pipeline builder for: people"):
        build_pipelines({"people": {}}, {"stub": StubBuilder})


def test_config_of_returns_a_copy():
    """Copy the configuration, so later changes do not reach the record."""
    catalog = {"stub": {"classes": ["RBC"]}}

    config = config_of(catalog, "stub")
    catalog["stub"]["classes"].append("WBC")

    assert config == {"classes": ["RBC"]}


def test_config_of_refuses_an_unknown_pipeline():
    """Refuse to request a pipeline missing from the catalog."""
    with pytest.raises(ValueError, match="not in the catalog"):
        config_of({}, "people")


def test_blood_cells_settings_refuse_unknown_fields():
    """Catch typos in the blood-cell configuration."""
    with pytest.raises(ValidationError):
        BloodCellsSettings.model_validate(
            {"detector": {"model_path": "best.onnx"}, "counted": ["RBC"]}
        )

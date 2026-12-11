"""Find pipeline builders given at startup."""

import pytest

from mlops_workflows.domain import PipelineNotFoundError
from mlops_workflows.execution.pipeline_builder import PipelineBuilder
from mlops_workflows.repositories.in_memory_pipeline_repository import (
    InMemoryPipelineRepository,
)


class NamedBuilder(PipelineBuilder):
    def __init__(self, pipeline_id: str):
        self._pipeline_id = pipeline_id

    @property
    def pipeline_id(self) -> str:
        return self._pipeline_id

    def create_steps(self, execution):
        raise NotImplementedError


def test_returns_the_builder_with_the_id():
    """Answer with the builder registered under the identifier."""
    cells = NamedBuilder("blood-cells")
    people = NamedBuilder("people")

    repository = InMemoryPipelineRepository((cells, people))

    assert repository.get_by_id("people") is people


def test_refuses_an_unknown_id():
    """Signal a missing pipeline with its own error."""
    repository = InMemoryPipelineRepository((NamedBuilder("blood-cells"),))

    with pytest.raises(PipelineNotFoundError, match="people"):
        repository.get_by_id("people")


def test_refuses_duplicate_ids():
    """Refuse two builders answering to the same identifier."""
    with pytest.raises(ValueError, match="Duplicate"):
        InMemoryPipelineRepository(
            (NamedBuilder("blood-cells"), NamedBuilder("blood-cells"))
        )

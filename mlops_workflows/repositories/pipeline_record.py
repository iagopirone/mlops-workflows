"""Describe the stored registration of one pipeline."""

from pydantic import BaseModel, ConfigDict, Field, JsonValue


class PipelineRecord(BaseModel):
    """Keep a pipeline's parameters, not its logic.

    The steps and components stay in Python, in the ``PipelineBuilder`` of
    each pipeline; the record only holds the parameters (model, classes)
    that the builder needs. ``active = False`` stops new executions while
    keeping the history.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    pipeline_id: str = Field(pattern=r"\S")
    config: dict[str, JsonValue] = Field(default_factory=dict)
    active: bool = True

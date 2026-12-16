"""Expose the pipeline repository over HTTP (Pipeline API, CRUD only).

The Pipeline API manages registrations only: it does not know executions,
select pipelines, run them or touch the queues.
"""

from fastapi import FastAPI, Response
from pydantic import BaseModel, TypeAdapter

from api.common import ConflictError, RawBody, add_error_handlers, json_response
from mlops_workflows.pipelines.registry import PIPELINE_SETTINGS
from mlops_workflows.repositories.pipeline_record import PipelineRecord
from mlops_workflows.repositories.pipeline_repository import (
    PipelineNotFoundError,
    PipelineRepository,
)

_PIPELINE_LIST = TypeAdapter(tuple[PipelineRecord, ...])


def create_pipeline_app(
    pipelines: PipelineRepository,
    pipeline_settings: dict[str, type[BaseModel]] = PIPELINE_SETTINGS,
) -> FastAPI:
    """Create the Pipeline API on top of the given repository.

    ``pipeline_settings`` lists the pipelines that have code: a registration
    is refused when its id has no builder or its parameters are invalid.
    """
    app = FastAPI(title="MLOps Workflows — Pipeline API")
    add_error_handlers(app, PipelineNotFoundError)

    def check_config(record: PipelineRecord) -> None:
        settings = pipeline_settings.get(record.pipeline_id)
        if settings is None:
            raise ConflictError(f"No pipeline builder for: {record.pipeline_id}")
        settings.model_validate(record.config)

    @app.post("/pipelines", status_code=201)
    def create_pipeline(body: RawBody) -> Response:
        record = PipelineRecord.model_validate_json(body)
        check_config(record)
        pipelines.create(record)
        return json_response(record, 201)

    @app.get("/pipelines")
    def list_pipelines() -> Response:
        return Response(
            content=_PIPELINE_LIST.dump_json(pipelines.list()),
            media_type="application/json",
        )

    @app.get("/pipelines/{pipeline_id}")
    def get_pipeline(pipeline_id: str) -> Response:
        return json_response(pipelines.get(pipeline_id))

    @app.put("/pipelines/{pipeline_id}")
    def update_pipeline(pipeline_id: str, body: RawBody) -> Response:
        record = PipelineRecord.model_validate_json(body)
        if record.pipeline_id != pipeline_id:
            raise ConflictError("The body's pipeline_id differs from the URL.")
        check_config(record)
        pipelines.update(record)
        return json_response(record)

    @app.delete("/pipelines/{pipeline_id}")
    def deactivate_pipeline(pipeline_id: str) -> Response:
        record = pipelines.get(pipeline_id).model_copy(update={"active": False})
        pipelines.update(record)
        return json_response(record)

    return app

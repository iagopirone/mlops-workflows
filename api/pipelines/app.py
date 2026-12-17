"""Expose the pipeline repository over HTTP (Pipeline API, CRUD only).

The Pipeline API manages registrations only: it does not know executions,
select pipelines, run them or touch the queues. A registration is a
declarative definition, validated as a whole by ``PipelineRecord`` without
creating components or loading models.
"""

from fastapi import FastAPI, Response
from pydantic import TypeAdapter

from api.common import ConflictError, RawBody, add_error_handlers, json_response
from mlops_workflows.repositories.pipeline_record import PipelineRecord
from mlops_workflows.repositories.pipeline_repository import (
    PipelineNotFoundError,
    PipelineRepository,
)

_PIPELINE_LIST = TypeAdapter(tuple[PipelineRecord, ...])


def create_pipeline_app(pipelines: PipelineRepository) -> FastAPI:
    """Create the Pipeline API on top of the given repository.

    Every write stores a complete record validated as a whole: ``POST`` and
    ``PUT`` read the full definition from the body, and ``DELETE`` validates
    the deactivated record again before storing it. An invalid definition
    (unknown component type, bad configuration, wrong wiring, cycle) is
    refused with 422.
    """
    app = FastAPI(title="MLOps Workflows — Pipeline API")
    add_error_handlers(app, PipelineNotFoundError)

    @app.post("/pipelines", status_code=201)
    def create_pipeline(body: RawBody) -> Response:
        record = PipelineRecord.model_validate_json(body)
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
        pipelines.update(record)
        return json_response(record)

    @app.delete("/pipelines/{pipeline_id}")
    def deactivate_pipeline(pipeline_id: str) -> Response:
        stored = pipelines.get(pipeline_id)
        # model_copy would skip validation; the stored result must be a
        # complete, valid record like any other write.
        record = PipelineRecord.model_validate({**dict(stored), "active": False})
        pipelines.update(record)
        return json_response(record)

    return app

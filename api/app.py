"""Expose the pipeline and execution repositories over HTTP (CRUD only).

The API does not select pipelines, run them or touch the queues: it only
reads and writes records through the repository interfaces it receives.

Bodies are read and written as raw JSON with ``model_validate_json`` and
``model_dump_json``: the records are strict models, and FastAPI's own body
parsing validates in Python mode, where a strict model refuses dates and
enums written as JSON strings.
"""

import json
from typing import Annotated

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, TypeAdapter, ValidationError

from mlops_workflows.pipelines.registry import PIPELINE_SETTINGS
from mlops_workflows.repositories.execution_record import (
    ExecutionRecord,
    ExecutionStatus,
)
from mlops_workflows.repositories.execution_repository import (
    ExecutionNotFoundError,
    ExecutionRepository,
)
from mlops_workflows.repositories.execution_update import (
    EXECUTION_UPDATE,
    FailExecution,
    StartExecution,
    SucceedExecution,
)
from mlops_workflows.repositories.pipeline_record import PipelineRecord
from mlops_workflows.repositories.pipeline_repository import (
    PipelineNotFoundError,
    PipelineRepository,
)

_PIPELINE_LIST = TypeAdapter(tuple[PipelineRecord, ...])


class ConflictError(Exception):
    """Signal a request that the current state of a record does not allow."""


async def raw_body(request: Request) -> bytes:
    """Read the request body, unparsed, for ``model_validate_json``."""
    return await request.body()


RawBody = Annotated[bytes, Depends(raw_body)]
"""The body of a ``def`` endpoint: read here, so the endpoint itself can be
synchronous and run in FastAPI's thread pool, where the blocking repository
calls (``pymongo``) do not stop the event loop."""


def json_response(model: BaseModel, status_code: int = 200) -> Response:
    """Answer with the model's own JSON."""
    return Response(
        content=model.model_dump_json(),
        media_type="application/json",
        status_code=status_code,
    )


def create_app(
    pipelines: PipelineRepository,
    executions: ExecutionRepository,
    pipeline_settings: dict[str, type[BaseModel]] = PIPELINE_SETTINGS,
) -> FastAPI:
    """Create the API on top of the given repositories.

    ``pipeline_settings`` lists the pipelines that have code: a registration
    is refused when its id has no builder or its parameters are invalid.
    """
    app = FastAPI(title="MLOps Workflows API")

    def check_config(record: PipelineRecord) -> None:
        settings = pipeline_settings.get(record.pipeline_id)
        if settings is None:
            raise ConflictError(f"No pipeline builder for: {record.pipeline_id}")
        settings.model_validate(record.config)

    @app.exception_handler(ValidationError)
    async def invalid(request: Request, error: ValidationError) -> JSONResponse:
        detail = json.loads(error.json(include_url=False))
        return JSONResponse({"detail": detail}, status_code=422)

    @app.exception_handler(PipelineNotFoundError)
    @app.exception_handler(ExecutionNotFoundError)
    async def not_found(request: Request, error: LookupError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=404)

    @app.exception_handler(FileExistsError)
    @app.exception_handler(ConflictError)
    @app.exception_handler(ValueError)
    async def conflict(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)

    # Pipelines -----------------------------------------------------------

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

    # Executions ----------------------------------------------------------

    @app.post("/executions", status_code=201)
    def create_execution(body: RawBody) -> Response:
        record = ExecutionRecord.model_validate_json(body)
        if record.status is not ExecutionStatus.QUEUED:
            raise ConflictError("A new execution must be queued.")
        executions.create(record)
        return json_response(record, 201)

    @app.get("/executions/{execution_id}")
    def get_execution(execution_id: str) -> Response:
        return json_response(executions.get(execution_id))

    @app.patch("/executions/{execution_id}")
    def update_execution(execution_id: str, body: RawBody) -> Response:
        match EXECUTION_UPDATE.validate_json(body):
            case StartExecution():
                if not executions.try_start(execution_id):
                    raise ConflictError(f"Execution {execution_id} is not queued.")
            case SucceedExecution(outputs=outputs):
                executions.mark_succeeded(
                    execution_id, tuple(output.to_reference() for output in outputs)
                )
            case FailExecution(error=error):
                executions.mark_failed(execution_id, error)
        return json_response(executions.get(execution_id))

    return app

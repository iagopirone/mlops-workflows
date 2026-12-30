"""Expose the execution repository over HTTP (Execution API).

The Execution API creates, reads and updates execution records: status,
output references and failure messages. It does not know pipeline
registrations, does not run pipelines and does not touch the queues.
"""

from fastapi import FastAPI, Response

from api.common import ConflictError, RawBody, add_error_handlers, json_response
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


def create_execution_app(executions: ExecutionRepository) -> FastAPI:
    """Create the Execution API on top of the given repository."""
    app = FastAPI(title="MLOps Workflows — Execution API")
    add_error_handlers(app, ExecutionNotFoundError)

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
        update = EXECUTION_UPDATE.validate_json(body)
        # Read before writing: a missing record is a 404 and one that no
        # longer validates (an old format) a 422, with nothing changed.
        # Mongo updates the status without reading the record, so checking
        # only the answer would leave an execution running that no worker
        # can read or finish.
        executions.get(execution_id)
        match update:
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

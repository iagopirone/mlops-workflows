"""Share the HTTP and storage helpers of the Pipeline API and the Execution API.

Both services read and write bodies as raw JSON with ``model_validate_json``
and ``model_dump_json``: the records are strict models, and FastAPI's own
body parsing validates in Python mode, where a strict model refuses dates
and enums written as JSON strings.

Stored documents are the records' own JSON (dates as ISO strings), with the
identifier as ``_id``, read back with ``model_validate_json``.
"""

import argparse
import json
import os
from typing import Annotated

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError


def service_arguments(
    description: str, default_port: int, argv: list[str] | None = None
) -> argparse.Namespace:
    """Read the service's address and database from flags or the environment.

    Each flag defaults to its variable (``MONGODB_URL``, ``MONGODB_DATABASE``,
    ``API_HOST``, ``API_PORT``), then to a local default.
    """
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--mongo-url",
        default=os.environ.get("MONGODB_URL", "mongodb://localhost:27017"),
    )
    parser.add_argument(
        "--database", default=os.environ.get("MONGODB_DATABASE", "mlops_workflows")
    )
    parser.add_argument("--host", default=os.environ.get("API_HOST", "127.0.0.1"))
    parser.add_argument(
        "--port", type=int, default=os.environ.get("API_PORT", default_port)
    )
    return parser.parse_args(argv)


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


def add_error_handlers(app: FastAPI, not_found: type[LookupError]) -> None:
    """Map domain errors to HTTP answers.

    ``not_found`` → 404; ``ValidationError`` → 422; ``FileExistsError``,
    ``ConflictError`` and any other ``ValueError`` (invalid transition) → 409.
    """

    @app.exception_handler(ValidationError)
    async def invalid(request: Request, error: ValidationError) -> JSONResponse:
        detail = json.loads(error.json(include_url=False))
        return JSONResponse({"detail": detail}, status_code=422)

    @app.exception_handler(not_found)
    async def missing(request: Request, error: LookupError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=404)

    @app.exception_handler(FileExistsError)
    @app.exception_handler(ConflictError)
    @app.exception_handler(ValueError)
    async def conflict(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=409)


def to_document(record: BaseModel, identifier: str) -> dict:
    """Return the record's JSON as a document keyed by ``_id``."""
    return {"_id": identifier, **json.loads(record.model_dump_json())}


def from_document[T: BaseModel](model: type[T], document: dict) -> T:
    """Validate a stored document as the strict model it came from."""
    document = {key: value for key, value in document.items() if key != "_id"}
    return model.model_validate_json(json.dumps(document))

"""Reach the records through the API, behind the repository interfaces.

The workers never talk to the database. ``HttpExecutionRepository`` keeps
the ``ExecutionRepository`` contract, so the ``ExecutionHandler`` does not
know whether records live in local files or behind the API.

HTTP answers are mapped back to the exceptions the contract names, which
the handlers turn into an ``Outcome``:

- 404 → ``ExecutionNotFoundError`` / ``PipelineNotFoundError`` (dead letter);
- 409 on start → ``try_start`` returns ``False`` (already started: ack);
- 409 on create → ``FileExistsError``; other 409 and 422 → ``ValueError``;
- connection errors, timeouts and 5xx → ``httpx`` errors, which are not
  any of the above and therefore end in a retry when nothing ran yet.

Each repository receives the ``httpx.Client`` of its own service, with its
``base_url`` and timeout (ADR 024): ``HttpPipelineRepository`` the Pipeline
API's, ``HttpExecutionRepository`` the Execution API's. The addresses are
wired in the workers' entry points, not here. Tests pass each API's
``TestClient``, which is an ``httpx.Client``.
"""

from urllib.parse import quote

import httpx

from mlops_workflows.artifacts.interface import ArtifactReference
from mlops_workflows.artifacts.reference_serialization import SerializedReference
from mlops_workflows.repositories.execution_record import ExecutionRecord
from mlops_workflows.repositories.execution_repository import (
    ExecutionNotFoundError,
    ExecutionRepository,
)
from mlops_workflows.repositories.execution_update import (
    FailExecution,
    StartExecution,
    SucceedExecution,
)
from mlops_workflows.repositories.pipeline_record import PipelineRecord
from mlops_workflows.repositories.pipeline_repository import PipelineNotFoundError

DEFAULT_TIMEOUT_SECONDS = 10.0

_JSON = {"content-type": "application/json"}


def raise_for_answer(response: httpx.Response, not_found: LookupError) -> None:
    """Translate an error answer into the repository's exceptions."""
    if response.status_code == 404:
        raise not_found
    if response.status_code in (409, 422):
        raise ValueError(response.text)
    response.raise_for_status()


class HttpPipelineRepository:
    """Read pipeline registrations through the API.

    Read-only on purpose: the preparation worker only needs ``get``, so this
    class does not implement the whole ``PipelineRepository``.
    """

    def __init__(self, client: httpx.Client):
        self.client = client

    def get(self, pipeline_id: str) -> PipelineRecord:
        """Return a registration; raise ``PipelineNotFoundError`` if missing."""
        response = self.client.get(f"/pipelines/{quote(pipeline_id, safe='')}")
        raise_for_answer(
            response, PipelineNotFoundError(f"Pipeline not found: {pipeline_id}")
        )
        return PipelineRecord.model_validate_json(response.content)


class HttpExecutionRepository(ExecutionRepository):
    """Store and update execution records through the API."""

    def __init__(self, client: httpx.Client):
        self.client = client

    def create(self, record: ExecutionRecord) -> None:
        response = self.client.post(
            "/executions", content=record.model_dump_json(), headers=_JSON
        )
        if response.status_code == 409:
            raise FileExistsError(response.text)
        raise_for_answer(response, self._not_found(record.execution_id))

    def get(self, execution_id: str) -> ExecutionRecord:
        response = self.client.get(self._url(execution_id))
        raise_for_answer(response, self._not_found(execution_id))
        return ExecutionRecord.model_validate_json(response.content)

    def try_start(self, execution_id: str) -> bool:
        response = self._patch(execution_id, StartExecution())
        if response.status_code == 409:
            return False
        raise_for_answer(response, self._not_found(execution_id))
        return True

    def mark_succeeded(
        self, execution_id: str, outputs: tuple[ArtifactReference, ...]
    ) -> None:
        update = SucceedExecution(
            outputs=tuple(SerializedReference.from_reference(o) for o in outputs)
        )
        raise_for_answer(
            self._patch(execution_id, update), self._not_found(execution_id)
        )

    def mark_failed(self, execution_id: str, error: str) -> None:
        raise_for_answer(
            self._patch(execution_id, FailExecution(error=error)),
            self._not_found(execution_id),
        )

    def _patch(self, execution_id: str, update) -> httpx.Response:
        return self.client.patch(
            self._url(execution_id), content=update.model_dump_json(), headers=_JSON
        )

    @staticmethod
    def _url(execution_id: str) -> str:
        return f"/executions/{quote(execution_id, safe='')}"

    @staticmethod
    def _not_found(execution_id: str) -> ExecutionNotFoundError:
        return ExecutionNotFoundError(f"Execution not found: {execution_id}")

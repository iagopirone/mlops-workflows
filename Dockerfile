# One image for the Pipeline API, the Execution API and both workers (ADR 024).
# Each service in docker-compose.yml chooses its own command.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first, so code changes do not reinstall them. The project has
# no build system: it is not installed, the code runs from /app.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --extra api --extra worker

COPY mlops_workflows ./mlops_workflows
COPY api ./api
COPY worker ./worker

ENV PATH="/app/.venv/bin:$PATH"

CMD ["python", "-m", "api.pipelines"]

"""Check which API each worker reaches, and where the addresses come from.

Worker 1 (preparation) reaches the Pipeline API and the Execution API;
Worker 2 (execution) only the Execution API (ADR 024). Each flag defaults to
an environment variable, then to a local address.
"""

from pathlib import Path

import pytest

pytest.importorskip("pika")
pytest.importorskip("httpx")

from mlops_workflows.workflow_runner.workflow_runner import DEFAULT_MAX_WORKERS
from worker import execution, preparation
from worker.connection import DEFAULT_EXECUTION_API_URL, DEFAULT_PIPELINE_API_URL

VARIABLES = (
    "PIPELINE_API_URL",
    "EXECUTION_API_URL",
    "RABBITMQ_URL",
    "DATA_DIR",
    "MAX_PARALLEL_STEPS",
)


@pytest.fixture
def env(monkeypatch):
    """Start without the workers' variables, whatever the shell has."""
    for name in VARIABLES:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_the_preparation_worker_reaches_both_apis(env):
    args = preparation.parse_args([])

    assert args.pipeline_api_url == DEFAULT_PIPELINE_API_URL
    assert args.execution_api_url == DEFAULT_EXECUTION_API_URL
    assert DEFAULT_PIPELINE_API_URL != DEFAULT_EXECUTION_API_URL


def test_the_execution_worker_reaches_only_the_execution_api(env):
    args = execution.parse_args(["--data-dir", "data"])

    assert args.execution_api_url == DEFAULT_EXECUTION_API_URL
    assert not hasattr(args, "pipeline_api_url")
    with pytest.raises(SystemExit):
        execution.parse_args(["--pipeline-api-url", "http://x", "--data-dir", "d"])


def test_worker_addresses_come_from_the_environment(env):
    env.setenv("PIPELINE_API_URL", "http://pipeline-api:8001")
    env.setenv("EXECUTION_API_URL", "http://execution-api:8002")
    env.setenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/%2F")
    env.setenv("DATA_DIR", "/data")

    prepared = preparation.parse_args([])
    executed = execution.parse_args([])

    assert prepared.pipeline_api_url == "http://pipeline-api:8001"
    assert prepared.execution_api_url == "http://execution-api:8002"
    assert prepared.amqp_url == "amqp://guest:guest@rabbitmq:5672/%2F"
    assert executed.data_dir == Path("/data")


def test_the_data_dir_is_required_without_its_variable(env):
    with pytest.raises(SystemExit):
        execution.parse_args([])


def test_flags_override_the_environment(env):
    env.setenv("EXECUTION_API_URL", "http://execution-api:8002")

    args = execution.parse_args(
        ["--execution-api-url", "http://other", "--data-dir", "d"]
    )

    assert args.execution_api_url == "http://other"


def test_parallel_steps_default_to_the_runner_default(env):
    args = execution.parse_args(["--data-dir", "d"])

    assert args.max_parallel_steps == DEFAULT_MAX_WORKERS


def test_parallel_steps_come_from_the_environment_or_the_flag(env):
    env.setenv("MAX_PARALLEL_STEPS", "1")

    from_env = execution.parse_args(["--data-dir", "d"])
    from_flag = execution.parse_args(["--data-dir", "d", "--max-parallel-steps", "3"])

    assert from_env.max_parallel_steps == 1
    assert from_flag.max_parallel_steps == 3


@pytest.mark.parametrize("value", ["two", "0", "-1", "1.5"])
def test_parallel_steps_must_be_a_positive_integer(env, value):
    with pytest.raises(SystemExit):
        execution.parse_args(["--data-dir", "d", "--max-parallel-steps", value])


def test_an_invalid_parallel_steps_variable_stops_at_parsing(env):
    env.setenv("MAX_PARALLEL_STEPS", "0")

    with pytest.raises(SystemExit):
        execution.parse_args(["--data-dir", "d"])

"""Check where each API reads its address and database from."""

import pytest

pytest.importorskip("fastapi")

from api.common import service_arguments

VARIABLES = ("MONGODB_URL", "MONGODB_DATABASE", "API_HOST", "API_PORT")


@pytest.fixture
def env(monkeypatch):
    """Start without the APIs' variables, whatever the shell has."""
    for name in VARIABLES:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_each_service_has_its_own_default_port(env):
    assert service_arguments("", 8001, []).port == 8001
    assert service_arguments("", 8002, []).port == 8002
    assert service_arguments("", 8001, []).database == "mlops_workflows"


def test_settings_come_from_the_environment(env):
    env.setenv("MONGODB_URL", "mongodb://mongo:27017")
    env.setenv("MONGODB_DATABASE", "workflows")
    env.setenv("API_HOST", "0.0.0.0")
    env.setenv("API_PORT", "9000")

    args = service_arguments("", 8001, [])

    assert args.mongo_url == "mongodb://mongo:27017"
    assert args.database == "workflows"
    assert (args.host, args.port) == ("0.0.0.0", 9000)


def test_flags_override_the_environment(env):
    env.setenv("API_PORT", "9000")

    assert service_arguments("", 8001, ["--port", "8101"]).port == 8101

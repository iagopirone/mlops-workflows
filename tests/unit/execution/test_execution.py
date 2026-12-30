"""Unit tests for ``Execution``."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.event.event import Event
from mlops_workflows.execution.execution import Execution

IMAGE = ImageReference(name="image", location="sensor/image.png")


def make_event(shop_id: str = "shop01", sensor_id: str = "sensor01") -> Event:
    return Event(
        pipeline_id="blood-cells",
        sensor_data=IMAGE,
        shop_id=shop_id,
        sensor_id=sensor_id,
    )


def test_start_creates_a_directory_per_shop_sensor_and_execution(tmp_path):
    """Create ``<root>/<shop>/<sensor>/<execution_id>`` and describe it."""
    event = make_event()

    execution = Execution.start(event, tmp_path, execution_id="run-1")

    expected = tmp_path / "shop01" / "sensor01" / "run-1"
    assert execution.execution_id == "run-1"
    assert execution.event is event
    assert execution.output_path == expected
    assert expected.is_dir()
    assert list(expected.iterdir()) == []


def test_start_generates_a_new_identifier_each_time(tmp_path):
    """Give two executions of the same event different directories."""
    event = make_event()

    first = Execution.start(event, tmp_path)
    second = Execution.start(event, tmp_path)

    assert first.execution_id != second.execution_id
    assert first.output_path != second.output_path
    assert first.output_path.is_dir()
    assert second.output_path.is_dir()


def test_start_refuses_an_existing_directory(tmp_path):
    """Never reuse a directory: an execution cannot overwrite another."""
    event = make_event()
    Execution.start(event, tmp_path, execution_id="run-1")

    with pytest.raises(FileExistsError):
        Execution.start(event, tmp_path, execution_id="run-1")


@pytest.mark.parametrize(
    ("shop_id", "sensor_id"),
    [
        ("../outside", "sensor01"),
        ("shop01", "a/b"),
        (".", "sensor01"),
        ("shop01", ".."),
        ("shop 01", "sensor01"),
    ],
)
def test_start_refuses_identifiers_that_are_not_directory_names(
    tmp_path, shop_id, sensor_id
):
    """Keep every execution under the output root, with no nesting."""
    with pytest.raises(ValidationError):
        Execution.start(make_event(shop_id, sensor_id), tmp_path)

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("execution_id", ["", " ", "../x", "a/b", "-x"])
def test_start_refuses_an_invalid_execution_id(tmp_path, execution_id):
    """Require the execution identifier to be a single directory name."""
    with pytest.raises(ValidationError):
        Execution.start(make_event(), tmp_path, execution_id=execution_id)

    assert list(tmp_path.iterdir()) == []


def test_start_requires_a_path_root(tmp_path):
    """Take the output root as a ``Path``, not as text."""
    with pytest.raises(ValidationError):
        Execution.start(make_event(), str(tmp_path))


def test_execution_is_strict_and_immutable(tmp_path):
    """Validate fields on creation and refuse changes afterwards."""
    execution = Execution(
        execution_id="run-1", event=make_event(), output_dir=str(tmp_path)
    )

    with pytest.raises(ValidationError):
        execution.execution_id = "run-2"

    with pytest.raises(ValidationError):
        Execution(execution_id="run-1", event={}, output_dir=str(tmp_path))

    with pytest.raises(ValidationError):
        Execution(
            execution_id="run-1",
            event=make_event(),
            output_dir=str(tmp_path),
            retries=1,
        )

    assert isinstance(execution.output_path, Path)

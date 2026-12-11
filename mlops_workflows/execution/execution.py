"""Define one execution of a pipeline for one event."""

from pathlib import Path
from typing import Annotated, Self
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    InstanceOf,
    TypeAdapter,
    validate_call,
)

from mlops_workflows.event.event import Event

# A single directory name: starts with a letter or digit, so "." and ".."
# are refused, and has no path separator.
PathSegment = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")]

_SEGMENT = TypeAdapter(PathSegment)


class Execution(BaseModel):
    """Identify one run of a pipeline and where it writes its outputs.

    The pipeline definition is shared by every run; an execution is not.
    Each one has its own identifier and its own output directory,
    ``<output_root>/<shop_id>/<sensor_id>/<execution_id>``, so two runs never
    write to the same files. ``start`` creates that directory and refuses one
    that already exists.

    Pydantic validates it on creation: every field is required, the
    identifier is a single directory name and unknown fields are refused.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    execution_id: PathSegment
    event: InstanceOf[Event]
    output_dir: str = Field(pattern=r"\S")

    @classmethod
    @validate_call(config=ConfigDict(strict=True, arbitrary_types_allowed=True))
    def start(
        cls,
        event: InstanceOf[Event],
        output_root: InstanceOf[Path],
        execution_id: PathSegment | None = None,
    ) -> Self:
        """Create the output directory of a new execution and describe it.

        The identifier defaults to a random UUID. ``shop_id`` and
        ``sensor_id`` become directory names, so they must be single,
        path-safe names: the event accepts any non-blank text, and a value
        such as ``"../x"`` must not escape ``output_root``. Raises
        ``FileExistsError`` if the directory already exists.
        """
        if execution_id is None:
            execution_id = uuid4().hex
        directory = (
            output_root
            / _SEGMENT.validate_python(event.shop_id)
            / _SEGMENT.validate_python(event.sensor_id)
            / execution_id
        )
        directory.mkdir(parents=True, exist_ok=False)

        return cls(execution_id=execution_id, event=event, output_dir=str(directory))

    @property
    def output_path(self) -> Path:
        """Return the output directory as a path."""
        return Path(self.output_dir)

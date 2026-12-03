"""Define a pipeline and validate the structure of its steps."""

from collections import Counter
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, InstanceOf, model_validator

from mlops_workflows.pipeline.step import Step


class Pipeline(BaseModel):
    """Group the steps of a workflow and their dependencies.

    Every step has the same structure: none is special. A step that no
    other step depends on is a terminal step; a pipeline may have one or
    several, and they need no explicit marking. Steps may be declared in
    any order, not only in topological order.

    The structure is validated on creation: an invalid pipeline cannot be
    built. Pydantic validates the field types, the blank identifier and the
    empty ``steps``; ``InstanceOf`` accepts only ``Step`` instances, never
    dicts, so the steps are kept as given. The validator below covers the
    rules that depend on the whole set of steps.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    pipeline_id: str = Field(pattern=r"\S")
    steps: tuple[InstanceOf[Step], ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_structure(self) -> Self:
        """Reject inconsistent pipeline structures, first failure only."""
        self._reject_duplicate_names()
        self._reject_unknown_dependencies()
        self._reject_cycles()
        return self

    def _dependencies(self) -> dict[str, tuple[str, ...]]:
        return {step.step_name: step.depends_on for step in self.steps}

    def _reject_duplicate_names(self) -> None:
        counts = Counter(step.step_name for step in self.steps)
        duplicated = [name for name, count in counts.items() if count > 1]

        if duplicated:
            raise ValueError(f"Duplicated step names: {', '.join(duplicated)}.")

    def _reject_unknown_dependencies(self) -> None:
        names = {step.step_name for step in self.steps}
        unknown = [
            f"{step.step_name} -> {dependency}"
            for step in self.steps
            for dependency in step.depends_on
            if dependency not in names
        ]

        if unknown:
            raise ValueError(
                f"Dependencies outside the pipeline: {', '.join(unknown)}."
            )

    def _reject_cycles(self) -> None:
        dependencies = self._dependencies()
        completed: set[str] = set()

        def find_cycle(name: str, path: list[str]) -> list[str] | None:
            if name in path:
                return [*path[path.index(name) :], name]
            if name in completed:
                return None

            for dependency in dependencies[name]:
                cycle = find_cycle(dependency, [*path, name])
                if cycle:
                    return cycle

            completed.add(name)
            return None

        for name in dependencies:
            cycle = find_cycle(name, [])
            if cycle:
                raise ValueError(f"Circular dependency: {' -> '.join(cycle)}.")

"""Check the dependency graph of a set of named steps.

The rules depend only on the step names and on what each one depends on,
so the executable ``Pipeline`` and the stored ``PipelineRecord`` share
them. Each function returns what it found and leaves the error message to
the caller.
"""

from collections import Counter
from collections.abc import Iterable, Mapping


def find_duplicates(names: Iterable[str]) -> list[str]:
    """Return the names that appear more than once, in first-seen order."""
    counts = Counter(names)
    return [name for name, count in counts.items() if count > 1]


def find_unknown_dependencies(
    dependencies: Mapping[str, Iterable[str]],
) -> list[str]:
    """Return every ``step -> dependency`` whose dependency is not a step."""
    return [
        f"{name} -> {dependency}"
        for name, depends_on in dependencies.items()
        for dependency in depends_on
        if dependency not in dependencies
    ]


def find_cycle(dependencies: Mapping[str, Iterable[str]]) -> list[str] | None:
    """Return one circular path (first name repeated at the end), or ``None``.

    Every dependency must be a known step: call
    ``find_unknown_dependencies`` first.
    """
    completed: set[str] = set()

    def visit(name: str, path: list[str]) -> list[str] | None:
        if name in path:
            return [*path[path.index(name) :], name]
        if name in completed:
            return None

        for dependency in dependencies[name]:
            cycle = visit(dependency, [*path, name])
            if cycle:
                return cycle

        completed.add(name)
        return None

    for name in dependencies:
        cycle = visit(name, [])
        if cycle:
            return cycle
    return None

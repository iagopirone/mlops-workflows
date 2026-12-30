"""Check the graph rules shared by ``Pipeline`` and ``PipelineRecord``."""

from mlops_workflows.pipeline.graph import (
    find_cycle,
    find_duplicates,
    find_unknown_dependencies,
)


def test_find_duplicates_keeps_first_seen_order():
    assert find_duplicates(["b", "a", "b", "c", "a"]) == ["b", "a"]
    assert find_duplicates(["a", "b"]) == []


def test_find_unknown_dependencies_names_the_edge():
    assert find_unknown_dependencies({"a": (), "b": ("a", "x")}) == ["b -> x"]
    assert find_unknown_dependencies({"a": (), "b": ("a",)}) == []


def test_find_cycle_returns_the_closed_path():
    assert find_cycle({"a": ("c",), "b": ("a",), "c": ("b",)}) == ["a", "c", "b", "a"]
    assert find_cycle({"a": ("a",)}) == ["a", "a"]


def test_find_cycle_accepts_shared_ancestors():
    """A diamond is not a cycle."""
    assert find_cycle({"a": (), "b": ("a",), "c": ("a",), "d": ("b", "c")}) is None

import pytest
from deps import resolve_order


def test_linear_and_branch_order():
    graph = {
        "deploy": ["build", "test"],
        "test": ["build"],
        "build": ["install"],
        "install": [],
    }
    order = resolve_order(graph)
    assert order.index("install") < order.index("build")
    assert order.index("build") < order.index("test")
    assert order.index("test") < order.index("deploy")
    assert set(order) == {"install", "build", "test", "deploy"}


def test_deterministic_tie_breaking():
    graph = {"b": [], "a": [], "c": ["a", "b"]}
    assert resolve_order(graph) == ["a", "b", "c"]


def test_cycle_raises_value_error():
    graph = {"a": ["b"], "b": ["c"], "c": ["a"]}
    with pytest.raises(ValueError, match="[Cc]ycle"):
        resolve_order(graph)

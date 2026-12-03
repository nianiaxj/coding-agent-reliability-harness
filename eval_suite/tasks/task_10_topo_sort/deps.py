"""Resolve task dependency order."""


def resolve_order(graph: dict[str, list[str]]) -> list[str]:
    """graph maps node -> list of dependencies that must run BEFORE node."""
    visited = set()
    order = []

    def dfs(node):
        if node in visited:
            return
        visited.add(node)
        # BUG 1: no cycle detection
        # BUG 2: appends node before its dependencies (reversed order)
        order.append(node)
        for dep in graph.get(node, []):
            dfs(dep)

    for node in graph:
        dfs(node)
    return order

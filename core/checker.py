"""Solution checking and loop finding (used by every solver and by the experiments)."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Iterable

from core.grid import EdgeKey, Grid, PuzzleLike, all_edge_keys, as_puzzle, cell_edge_keys, edge_dots


def find_loops(edges: Iterable[EdgeKey]) -> list:
    """Split drawn edges into connected components.

    Returns a list of components, each a sorted list of edge keys. In a valid
    solution there is exactly one component. If every dot has degree 0 or 2,
    each component is a closed loop (this is what the z3 sub-loop cut uses).
    """
    edges = set(edges)
    at = defaultdict(list)  # dot -> incident drawn edges
    for e in edges:
        for d in edge_dots(e):
            at[d].append(e)

    seen, components = set(), []
    for start in sorted(edges):
        if start in seen:
            continue
        seen.add(start)
        comp, stack = [], [start]
        while stack:
            e = stack.pop()
            comp.append(e)
            for d in edge_dots(e):
                for nxt in at[d]:
                    if nxt not in seen:
                        seen.add(nxt)
                        stack.append(nxt)
        components.append(sorted(comp))
    return components


def count_components(grid: Grid, edge_ids: Iterable[int]) -> int:
    """Fast integer version of len(find_loops(...)) for solvers."""
    parent = {}

    def root(v):
        while parent.setdefault(v, v) != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v

    for e in edge_ids:
        a, b = grid.edge_vertices[e]
        ra, rb = root(a), root(b)
        if ra != rb:
            parent[ra] = rb
    return sum(1 for v in parent if parent[v] == v)


@dataclass
class CheckResult:
    ok: bool
    errors: list = field(default_factory=list)

    def __bool__(self) -> bool:
        return self.ok


def check_solution(puzzle: PuzzleLike, edges: Iterable[EdgeKey]) -> CheckResult:
    """Verify clue counts, vertex degrees (0 or 2) and the single-loop rule."""
    p = as_puzzle(puzzle)
    on = set(edges)
    errors = []

    unknown = on - set(all_edge_keys(p.rows, p.cols))
    if unknown:
        errors.append(f"edges outside the grid: {sorted(unknown)[:5]}")
        return CheckResult(False, errors)
    if not on:
        return CheckResult(False, ["no edges drawn"])

    for r in range(p.rows):
        for c in range(p.cols):
            k = p.clues[r][c]
            if k is not None:
                n = sum(e in on for e in cell_edge_keys(r, c))
                if n != k:
                    errors.append(f"cell ({r},{c}) has clue {k} but {n} edges")

    degree = defaultdict(int)
    for e in on:
        for d in edge_dots(e):
            degree[d] += 1
    for d, n in sorted(degree.items()):
        if n != 2:
            errors.append(f"dot {d} has degree {n}")

    n_comp = len(find_loops(on))
    if n_comp != 1:
        errors.append(f"{n_comp} separate loops/paths, expected 1")

    return CheckResult(not errors, errors)


def is_solution(puzzle: PuzzleLike, edges: Iterable[EdgeKey]) -> bool:
    return check_solution(puzzle, edges).ok

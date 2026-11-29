"""Baseline: blind depth-first search over edges (course topic 4).

Edges are assigned one at a time in fixed reading order, trying 0 then 1.

check="partial"  after each assignment, check only the clue cells and dots touching
                 that edge (too many / too few edges possible). Single loop is checked
                 at the leaf. This is plain backtracking: it never deduces anything.
check="leaf"     generate-and-test: check nothing until every edge is assigned.
                 Only usable on tiny grids; shows the 2^E blow-up.
"""
from __future__ import annotations

import sys
import time

from core.checker import count_components
from core.grid import PuzzleLike, as_puzzle
from core.result import DECIDE, SOLVED, TIMEOUT, UNDO, UNSAT, SolveResult, StepCallback


class _Stop(Exception):
    pass


def solve(puzzle: PuzzleLike, *, timeout: float = 60.0, on_step: StepCallback = None,
          check: str = "partial", node_limit: int = None) -> SolveResult:
    if check not in ("partial", "leaf"):
        raise ValueError(f"check must be 'partial' or 'leaf', got {check!r}")
    p = as_puzzle(puzzle)
    g = p.grid
    E = g.num_edges
    clue = [p.clues[r][c] for r in range(p.rows) for c in range(p.cols)]
    clue_cells_of = [tuple(c for c in g.edge_cells[e] if clue[c] is not None) for e in range(E)]

    val = [-1] * E
    cell_ones, cell_unk = [0] * g.num_cells, [4] * g.num_cells
    v_ones = [0] * g.num_vertices
    v_unk = [len(es) for es in g.vertex_edges]
    partial = check == "partial"
    deadline = time.perf_counter() + timeout if timeout else float("inf")
    stats = {"nodes": 0, "backtracks": 0, "leaves": 0}

    def assign(e, x):
        val[e] = x
        for c in g.edge_cells[e]:
            cell_unk[c] -= 1
            cell_ones[c] += x
        for v in g.edge_vertices[e]:
            v_unk[v] -= 1
            v_ones[v] += x

    def unassign(e):
        x = val[e]
        val[e] = -1
        for c in g.edge_cells[e]:
            cell_unk[c] += 1
            cell_ones[c] -= x
        for v in g.edge_vertices[e]:
            v_unk[v] += 1
            v_ones[v] -= x

    def locally_consistent(e):
        for c in clue_cells_of[e]:
            o = cell_ones[c]
            if o > clue[c] or o + cell_unk[c] < clue[c]:
                return False
        for v in g.edge_vertices[e]:
            d = v_ones[v]
            if d > 2 or (d == 1 and v_unk[v] == 0):
                return False
        return True

    def leaf_ok():
        stats["leaves"] += 1
        if not partial:  # nothing was checked on the way down
            if any(clue[c] is not None and cell_ones[c] != clue[c] for c in range(g.num_cells)):
                return False
            if any(d not in (0, 2) for d in v_ones):
                return False
        on = [e for e in range(E) if val[e] == 1]
        return bool(on) and count_components(g, on) == 1

    def dfs(i):
        if i == E:
            return leaf_ok()
        for x in (0, 1):
            stats["nodes"] += 1
            if node_limit and stats["nodes"] > node_limit:
                raise _Stop("node limit")
            if (stats["nodes"] & 1023) == 0 and time.perf_counter() > deadline:
                raise _Stop("timeout")
            assign(i, x)
            if on_step:
                on_step(DECIDE, g.keys[i], x)
            if (not partial or locally_consistent(i)) and dfs(i + 1):
                return True
            unassign(i)
            if on_step:
                on_step(UNDO, g.keys[i], None)
            stats["backtracks"] += 1
        return False

    sys.setrecursionlimit(max(sys.getrecursionlimit(), 2 * E + 1000))
    start = time.perf_counter()
    try:
        status = SOLVED if dfs(0) else UNSAT
    except _Stop as stop:
        status = TIMEOUT
        stats["stopped_by"] = str(stop)
    elapsed = time.perf_counter() - start

    edges = g.keys_of(e for e in range(E) if val[e] == 1) if status == SOLVED else None
    nodes, backtracks = stats.pop("nodes"), stats.pop("backtracks")
    return SolveResult(status, edges, elapsed, nodes, backtracks, f"dfs[{check}]", stats)

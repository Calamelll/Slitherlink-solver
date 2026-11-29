"""Simulated Annealing (course topic 6, local search).

State: which edges are drawn. Cost (0 = solved):
    cost = sum over clue cells |drawn - k|
         + alpha * (dots whose degree is not 0 or 2)
         + beta  * (number of loops - 1)          (no edges at all counts as 1 loop missing)

`move` chooses the neighbourhood:
    "cell"  flip all 4 edges of a random cell (default). The drawn edges are then
            always the boundary of a set of "inside" cells, so every dot has an even
            degree (0, 2 or 4): no dead ends ever appear, and every loop on the grid
            is reachable because it is the boundary of the cells it encloses.
    "edge"  flip one random edge (plain bit-flip neighbourhood, for comparison).

Schedule: geometric cooling T <- T * cooling every step from t_start down to t_end,
then restart from the best state seen (reheat). Stops on cost 0, timeout or max_steps.

How it fails (measured on the 5x5-10x10 sets, results/*.csv and results/loopy/*.csv):
the best state is almost always ONE valid loop that misses a few clues (cell-flip: all
43 failures end as one loop, 42 with no bad dot, clue error 1-6, mostly 1-3). Fixing the last
clues means breaking satisfied ones first, so every neighbour costs more: a classic
local minimum. "Several loops that satisfy every clue" almost never happens (1 run out
of 540+, edge-flip); edge-flip failures also keep dead ends (bad dots > 0).

nodes = steps tried, backtracks = rejected moves. stats: best_cost, accepted, restarts,
and the best state's clue_error / bad_dots / loops.
"""
from __future__ import annotations

import math
import random
import time

from core.checker import count_components
from core.grid import PuzzleLike, as_puzzle
from core.result import DECIDE, SOLVED, TIMEOUT, UNDO, SolveResult, StepCallback

MOVES = ("cell", "edge")


def solve(puzzle: PuzzleLike, *, timeout: float = 60.0, on_step: StepCallback = None,
          move: str = "cell", alpha: float = 2.0, beta: float = 2.0,
          t_start: float = 2.0, t_end: float = 0.02, cooling: float = 0.9995,
          max_steps: int = None, seed: int = None, init: float = 0.0) -> SolveResult:
    """`init` = probability that each cell (move="cell") or edge (move="edge") starts on."""
    if move not in MOVES:
        raise ValueError(f"move must be one of {MOVES}, got {move!r}")
    if not (0 < cooling < 1 and t_start > t_end > 0):
        raise ValueError("need 0 < cooling < 1 and t_start > t_end > 0")

    t0 = time.perf_counter()
    deadline = t0 + timeout if timeout else float("inf")
    rng = random.Random(seed)
    p = as_puzzle(puzzle)
    g = p.grid
    E, V, C = g.num_edges, g.num_vertices, g.num_cells
    clue = [p.clues[r][c] for r in range(p.rows) for c in range(p.cols)]

    on = [0] * E
    cell_n = [0] * C          # drawn edges around each cell
    deg = [0] * V
    drawn = set()

    def toggle(e):
        x = 1 - on[e]
        on[e] = x
        d = 1 if x else -1
        for c in g.edge_cells[e]:
            cell_n[c] += d
        for v in g.edge_vertices[e]:
            deg[v] += d
        if x:
            drawn.add(e)
        else:
            drawn.discard(e)
        if on_step:
            on_step(DECIDE if x else UNDO, g.keys[e], 1 if x else None)

    def clue_err(c):
        k = clue[c]
        return 0 if k is None else abs(cell_n[c] - k)

    def bad(v):
        return 0 if deg[v] in (0, 2) else 1

    def n_loops():
        return count_components(g, drawn) if drawn else 0

    def move_edges():
        if move == "cell":
            return g.cell_edges[rng.randrange(C)]
        return (rng.randrange(E),)

    def apply(edges):
        for e in edges:
            toggle(e)

    def touched(edges):
        cells, verts = set(), set()
        for e in edges:
            cells.update(g.edge_cells[e])
            verts.update(g.edge_vertices[e])
        return cells, verts

    # ---- initial state
    if move == "cell":
        for c in range(C):
            if rng.random() < init:
                apply(g.cell_edges[c])
    else:
        for e in range(E):
            if rng.random() < init:
                toggle(e)

    clue_total = sum(clue_err(c) for c in range(C))
    bad_total = sum(bad(v) for v in range(V))
    loops = n_loops()
    cost = clue_total + alpha * bad_total + beta * abs(loops - 1)

    best_cost, best_state, best_parts = cost, list(on), (clue_total, bad_total, loops)
    steps = accepted = restarts = 0
    T = t_start
    stopped = TIMEOUT

    while cost > 0:
        if max_steps is not None and steps >= max_steps:
            break
        if (steps & 255) == 0 and time.perf_counter() > deadline:
            break
        steps += 1
        edges = move_edges()
        cells, verts = touched(edges)
        before_c = sum(clue_err(c) for c in cells)
        before_b = sum(bad(v) for v in verts)
        apply(edges)
        new_clue = clue_total - before_c + sum(clue_err(c) for c in cells)
        new_bad = bad_total - before_b + sum(bad(v) for v in verts)
        new_loops = n_loops()
        new_cost = new_clue + alpha * new_bad + beta * abs(new_loops - 1)
        delta = new_cost - cost
        if delta <= 0 or rng.random() < math.exp(-delta / T):
            accepted += 1
            cost, clue_total, bad_total, loops = new_cost, new_clue, new_bad, new_loops
            if cost < best_cost:
                best_cost, best_state, best_parts = cost, list(on), (clue_total, bad_total, loops)
        else:
            apply(edges)  # every move is its own inverse

        T *= cooling
        if T < t_end:  # reheat from the best state found so far
            restarts += 1
            T = t_start
            for e in range(E):
                if on[e] != best_state[e]:
                    toggle(e)
            cost = best_cost
            clue_total, bad_total, loops = best_parts

    if cost == 0:
        stopped = SOLVED
    edges = g.keys_of(e for e in range(E) if best_state[e]) if stopped == SOLVED else None
    stats = {"best_cost": round(best_cost, 4), "best_clue_error": best_parts[0],
             "best_bad_dots": best_parts[1], "best_loops": best_parts[2],
             "accepted": accepted, "restarts": restarts, "edges": E}
    # SA cannot prove anything, so it never returns UNSAT
    return SolveResult(stopped, edges, time.perf_counter() - t0, steps, steps - accepted,
                       f"sa[{move}]", stats)

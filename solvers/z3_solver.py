"""z3 SMT solver + lazy sub-loop elimination (symbolic side of Neuro-Symbolic AI).

Variables: one Bool per edge. z3 gets the two local constraints:
    clue   cell with clue k has exactly k drawn edges         PbEq(edges, k)
    degree every dot has 0 or 2 drawn edges                   AtMost(edges, 2) and not exactly 1
    plus "at least one edge is drawn"

The single-loop rule is global and awkward to write directly, so it is added lazily:
    1. ask z3 for a model
    2. split its drawn edges into loops (core.checker.find_loops)
    3. one loop -> done. Several loops -> add a cut that forbids a sub-loop, go to 1

Cut for a sub-loop L (edges l1..ln), "L may only appear as the whole answer":
    And(l1..ln)  ->  every edge outside L is off
Because every dot has degree <= 2, a closed loop L can never be part of a bigger
component, so a model containing all of L is either exactly L or L plus other loops.

Why not the plan's Not(And(L))? It is unsound: if the model is "the real answer L +
an extra loop L2 drawn among blank cells", Not(And(L)) also forbids the real answer
and z3 can end with a wrong "unsat". cut="naive" keeps that version for the video.

`cut` chooses which cuts to add each round:
    "all"    cut every loop of the model (default)
    "one"    cut only the smallest loop of the model (more rounds, fewer clauses)
    "naive"  Not(And(L)) for every loop, as in plan 4.3 (may give a wrong UNSAT)

on_step trace: z3 does not expose its search, so the trace replays the candidate
models: each round UNDOes the previous candidate and INFERs the new one (value 1),
ending on the solution. `record=True` also stores every round in
stats["history"] = [[loop, loop, ...], ...] for the video.
"""
from __future__ import annotations

import time

import z3

from core.checker import find_loops
from core.grid import PuzzleLike, all_edge_keys, as_puzzle, cell_edge_keys, edge_dots
from core.result import INFER, SOLVED, TIMEOUT, UNDO, UNSAT, SolveResult, StepCallback

CUTS = ("all", "one", "naive")


def build_model(puzzle: PuzzleLike):
    """Return (solver, {edge_key: Bool}) with the clue + degree constraints only."""
    p = as_puzzle(puzzle)
    var = {k: z3.Bool(f"{k[0]}_{k[1]}_{k[2]}") for k in all_edge_keys(p.rows, p.cols)}
    s = z3.Solver()

    for r in range(p.rows):
        for c in range(p.cols):
            k = p.clues[r][c]
            if k is not None:
                s.add(z3.PbEq([(var[e], 1) for e in cell_edge_keys(r, c)], k))

    at = {}
    for key, v in var.items():
        for d in edge_dots(key):
            at.setdefault(d, []).append(v)
    for d, inc in at.items():
        s.add(z3.AtMost(*inc, 2))
        s.add(z3.Not(z3.PbEq([(v, 1) for v in inc], 1)))

    s.add(z3.Or(list(var.values())))
    return s, var


def loop_cut(var: dict, loop, naive: bool = False):
    """Constraint forbidding `loop` as a sub-loop (see module docstring)."""
    inside = set(loop)
    all_on = z3.And([var[k] for k in loop])
    if naive:
        return z3.Not(all_on)
    return z3.Implies(all_on, z3.Not(z3.Or([v for k, v in var.items() if k not in inside])))


def solve(puzzle: PuzzleLike, *, timeout: float = 60.0, on_step: StepCallback = None,
          cut: str = "all", record: bool = False, max_rounds: int = None) -> SolveResult:
    if cut not in CUTS:
        raise ValueError(f"cut must be one of {CUTS}, got {cut!r}")
    t0 = time.perf_counter()
    deadline = t0 + timeout if timeout else float("inf")
    p = as_puzzle(puzzle)
    s, var = build_model(p)
    build_time = time.perf_counter() - t0

    rounds, cuts, max_loops = 0, 0, 0
    history = []
    shown = frozenset()
    status, solution = TIMEOUT, None

    while True:
        left = deadline - time.perf_counter()
        if left <= 0 or (max_rounds is not None and rounds >= max_rounds):
            break
        s.set("timeout", max(1, int(left * 1000)))
        res = s.check()
        if res == z3.unsat:
            status = UNSAT
            break
        if res != z3.sat:  # unknown = z3 hit the timeout
            break
        rounds += 1
        m = s.model()
        on = frozenset(k for k, v in var.items() if z3.is_true(m.evaluate(v, model_completion=True)))
        loops = find_loops(on)
        max_loops = max(max_loops, len(loops))
        if record:
            history.append(loops)
        if on_step:
            for k in sorted(shown - on):
                on_step(UNDO, k, None)
            for k in sorted(on - shown):
                on_step(INFER, k, 1)
            shown = on
        if len(loops) == 1:
            status, solution = SOLVED, on
            break
        for loop in (loops if cut != "one" else [min(loops, key=len)]):
            s.add(loop_cut(var, loop, naive=(cut == "naive")))
            cuts += 1

    stats = {"rounds": rounds, "cuts": cuts, "max_loops": max_loops,
             "edges": len(var), "build_time": round(build_time, 6)}
    if record:
        stats["history"] = history
    # nodes = number of z3 calls that returned a model, so it lines up with other solvers' rows
    return SolveResult(status, solution, time.perf_counter() - t0, rounds, max(0, rounds - 1),
                       f"z3[{cut}]", stats)

"""CSP solver: backtracking + forward checking / constraint propagation (course topics 5-6).

Variables: one boolean per edge. Constraints: clue cells, dot degree in {0, 2}, single loop.

`level` controls how much inference runs after each assignment (for the ablation graph):
    "bt"    backtracking with consistency checks only (no deductions)
    "fc"    forward checking: apply the rules to the constraints of the edge just
            decided, without cascading
    "prop"  propagate cell + dot rules to a fixpoint
    "full"  "prop" + closed-loop pruning (track path segments; forbid edges that
            would close a loop too early)

`heuristic` chooses the next edge to branch on:
    "static" first unassigned edge in reading order
    "mrv"    fail-first on constraints: the clue cell (then dot) with the fewest ways
             left to complete it, e.g. a 3 with 4 unknown edges = C(4,3) = 4 ways;
             branch on one of its unknown edges. (Plain MRV is useless here: after
             propagation every unassigned boolean edge has exactly 2 values left.)

`value_order` (0, 1) tries "no edge" first; it beat (1, 0) on our benchmark.

Rules (cell with clue k, o drawn, u unknown; dot with d drawn, u unknown):
    cell  o == k          -> unknowns are 0       (covers clue 0)
    cell  o + u == k      -> unknowns are 1
    dot   d == 2          -> unknowns are 0
    dot   d == 1, u == 1  -> that edge is 1
    dot   d == 0, u == 1  -> that edge is 0       (dead end)
    loop  closing edge e would finish a loop while other edges exist, or while some
          clue is still unsatisfied -> e is 0
"""
from __future__ import annotations

import sys
import time
from collections import deque
from math import comb

from core.checker import count_components
from core.grid import PuzzleLike, as_puzzle
from core.result import DECIDE, INFER, SOLVED, TIMEOUT, UNDO, UNSAT, SolveResult, StepCallback

LEVELS = ("bt", "fc", "prop", "full")
HEURISTICS = ("static", "mrv")

_CHECK, _INFER = 1, 2  # queue flags: just check a constraint / also deduce from it


class _Conflict(Exception):
    pass


class _Stop(Exception):
    pass


class CSPSolver:
    def __init__(self, puzzle: PuzzleLike, *, level: str = "full", heuristic: str = "mrv",
                 value_order=(0, 1), timeout: float = 60.0, on_step: StepCallback = None,
                 node_limit: int = None, solution_limit: int = 1):
        if level not in LEVELS:
            raise ValueError(f"level must be one of {LEVELS}, got {level!r}")
        if heuristic not in HEURISTICS:
            raise ValueError(f"heuristic must be one of {HEURISTICS}, got {heuristic!r}")
        self.p = p = as_puzzle(puzzle)
        self.g = g = p.grid
        self.level, self.heuristic = level, heuristic
        self.value_order = tuple(value_order)
        self.timeout, self.on_step = timeout, on_step
        self.node_limit, self.solution_limit = node_limit, solution_limit

        E = g.num_edges
        self.clue = [p.clues[r][c] for r in range(p.rows) for c in range(p.cols)]
        self.clue_cells = [c for c in range(g.num_cells) if self.clue[c] is not None]
        self.clue_cells_of = [tuple(c for c in g.edge_cells[e] if self.clue[c] is not None)
                              for e in range(E)]

        # assignment state
        self.val = [-1] * E
        self.cell_ones, self.cell_unk = [0] * g.num_cells, [4] * g.num_cells
        self.v_ones = [0] * g.num_vertices
        self.v_unk = [len(es) for es in g.vertex_edges]
        self.total_ones = 0
        self.trail = []

        # path-segment tracking for closed-loop pruning ("full" only)
        self.track = level == "full"
        self.partner = [-1] * g.num_vertices  # for a dot of degree 1: the other end of its path
        self.seglen = [0] * g.num_vertices    # for a path end: edges in the path
        self.seg_trail = []
        self.closed = False                   # a loop has been closed
        self.pending_close = False            # ...so every unknown edge must become 0

        # propagation queue
        self.queue = deque()
        self.cell_q, self.vert_q = [0] * g.num_cells, [0] * g.num_vertices
        self.decide_flag = _CHECK if level == "bt" else _INFER
        self.infer_flag = _INFER if level in ("prop", "full") else _CHECK

        self.stats = {"nodes": 0, "backtracks": 0, "inferences": 0, "loop_prunes": 0,
                      "max_depth": 0, "root_assigned": 0, "solutions": 0}
        self.solution = None
        self.deadline = float("inf")

    # ------------------------------------------------------------ state changes

    def _enqueue(self, kind, i, flag):
        q = self.cell_q if kind == 0 else self.vert_q
        if q[i] < flag:
            if q[i] == 0:
                self.queue.append((kind, i))
            q[i] = flag

    def _set(self, e, x, flag, kind):
        g = self.g
        self.val[e] = x
        self.trail.append(e)
        for c in self.clue_cells_of[e]:
            self.cell_unk[c] -= 1
            self.cell_ones[c] += x
            self._enqueue(0, c, flag)
        a, b = g.edge_vertices[e]
        da, db = self.v_ones[a], self.v_ones[b]
        for v in (a, b):
            self.v_unk[v] -= 1
            self.v_ones[v] += x
            self._enqueue(1, v, flag)
        self.total_ones += x
        if kind == INFER:
            self.stats["inferences"] += 1
        if self.on_step:
            self.on_step(kind, g.keys[e], x)
        # all counters are updated before this point, so _undo stays exact even if it raises
        if x and self.track:
            self._link(a, b, da, db)

    def _link(self, a, b, da, db):
        """Join the path segments ending at dots a and b (degrees da, db before the new edge)."""
        partner, seglen = self.partner, self.seglen
        if da >= 2 or db >= 2 or self.closed:
            raise _Conflict  # branch, or an edge after the loop was finished
        if da == 1 and db == 1 and partner[a] == b:  # closes a loop
            self.seg_trail += [(a, partner[a], seglen[a]), (b, partner[b], seglen[b])]
            length = seglen[a] + 1
            partner[a] = partner[b] = -1
            self.closed = True
            if self.total_ones != length:
                raise _Conflict  # other edges exist outside this loop
            self.pending_close = True
            return
        ea, la = (partner[a], seglen[a]) if da == 1 else (a, 0)
        eb, lb = (partner[b], seglen[b]) if db == 1 else (b, 0)
        for v in (a, b, ea, eb):
            self.seg_trail.append((v, partner[v], seglen[v]))
        partner[a] = partner[b] = -1
        partner[ea], partner[eb] = eb, ea
        seglen[ea] = seglen[eb] = la + lb + 1

    def _mark(self):
        return len(self.trail), len(self.seg_trail), self.closed

    def _undo(self, mark):
        n_trail, n_seg, closed = mark
        g, val = self.g, self.val
        while len(self.trail) > n_trail:
            e = self.trail.pop()
            x = val[e]
            val[e] = -1
            for c in self.clue_cells_of[e]:
                self.cell_unk[c] += 1
                self.cell_ones[c] -= x
            for v in g.edge_vertices[e]:
                self.v_unk[v] += 1
                self.v_ones[v] -= x
            self.total_ones -= x
            if self.on_step:
                self.on_step(UNDO, g.keys[e], None)
        while len(self.seg_trail) > n_seg:
            v, p, length = self.seg_trail.pop()
            self.partner[v], self.seglen[v] = p, length
        self.closed, self.pending_close = closed, False
        for kind, i in self.queue:
            (self.cell_q if kind == 0 else self.vert_q)[i] = 0
        self.queue.clear()

    # ------------------------------------------------------------ propagation

    def _cell_rule(self, c, infer):
        k, o, u = self.clue[c], self.cell_ones[c], self.cell_unk[c]
        if o > k or o + u < k:
            raise _Conflict
        if not infer or u == 0:
            return
        if o == k:
            x = 0
        elif o + u == k:
            x = 1
        else:
            return
        for e in self.g.cell_edges[c]:
            if self.val[e] == -1:
                self._set(e, x, self.infer_flag, INFER)

    def _vertex_rule(self, v, infer):
        d, u = self.v_ones[v], self.v_unk[v]
        if d > 2 or (d == 1 and u == 0):
            raise _Conflict
        if not infer or u == 0:
            return
        if d == 2 or (d == 0 and u == 1):
            x = 0
        elif d == 1 and u == 1:
            x = 1
        else:
            return
        for e in self.g.vertex_edges[v]:
            if self.val[e] == -1:
                self._set(e, x, self.infer_flag, INFER)

    def _closing_ok(self, e):
        """Would drawing e (and nothing else) satisfy every clue?"""
        extra = self.clue_cells_of[e]
        return all(self.cell_ones[c] + (c in extra) == self.clue[c] for c in self.clue_cells)

    def _loop_prune(self):
        if self.closed:
            return False
        g, changed = self.g, False
        for v in range(g.num_vertices):
            if self.v_ones[v] != 1:
                continue
            w = self.partner[v]
            if w <= v:
                continue
            e = g.edge_between.get((v, w))
            if e is None or self.val[e] != -1:
                continue
            if self.total_ones > self.seglen[v] or not self._closing_ok(e):
                self._set(e, 0, self.infer_flag, INFER)
                self.stats["loop_prunes"] += 1
                changed = True
        return changed

    def _propagate(self):
        while True:
            while self.queue:
                kind, i = self.queue.popleft()
                if kind == 0:
                    flag, self.cell_q[i] = self.cell_q[i], 0
                    self._cell_rule(i, flag == _INFER)
                else:
                    flag, self.vert_q[i] = self.vert_q[i], 0
                    self._vertex_rule(i, flag == _INFER)
            if self.pending_close:
                self.pending_close = False
                for e in range(self.g.num_edges):
                    if self.val[e] == -1:
                        self._set(e, 0, self.infer_flag, INFER)
                continue
            if self.track and self._loop_prune():
                continue
            return

    # ------------------------------------------------------------ search

    def _choose(self):
        val = self.val
        if self.heuristic == "static":
            for e in range(self.g.num_edges):
                if val[e] == -1:
                    return e
            return None

        # fail-first on constraints: the clue cell (then dot) with the fewest ways left to
        # complete it; clue cells win ties. Branch on one of its unknown edges.
        best, best_ways = None, None
        for c in self.clue_cells:
            u = self.cell_unk[c]
            if u:
                ways = comb(u, self.clue[c] - self.cell_ones[c])
                if best_ways is None or ways < best_ways:
                    best, best_ways = self.g.cell_edges[c], ways
                    if ways <= 2:
                        break
        if best_ways is None or best_ways > 2:
            for v in range(self.g.num_vertices):
                u = self.v_unk[v]
                if u == 0:
                    continue
                d = self.v_ones[v]
                # path end: pick 1 of u exits; unused dot: stay empty or pick 2 of u
                ways = u if d == 1 else 1 + u * (u - 1) // 2 if d == 0 else 1
                if best_ways is None or ways < best_ways:
                    best, best_ways = self.g.vertex_edges[v], ways
                    if ways <= 2:
                        break
        if best is None:
            return None  # every edge is assigned
        return next(e for e in best if val[e] == -1)

    def _leaf(self):
        on = [e for e in range(self.g.num_edges) if self.val[e] == 1]
        if not on or count_components(self.g, on) != 1:
            return False
        self.stats["solutions"] += 1
        if self.solution is None:
            self.solution = self.g.keys_of(on)
        return self.stats["solutions"] >= self.solution_limit

    def _search(self, depth):
        stats = self.stats
        stats["max_depth"] = max(stats["max_depth"], depth)
        e = self._choose()
        if e is None:
            return self._leaf()
        for x in self.value_order:
            stats["nodes"] += 1
            if self.node_limit and stats["nodes"] > self.node_limit:
                raise _Stop("node limit")
            if time.perf_counter() > self.deadline:
                raise _Stop("timeout")
            mark = self._mark()
            try:
                self._set(e, x, self.decide_flag, DECIDE)
                self._propagate()
                if self._search(depth + 1):
                    return True
            except _Conflict:
                pass
            self._undo(mark)
            stats["backtracks"] += 1
        return False

    def run(self) -> SolveResult:
        g = self.g
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 2 * g.num_edges + 1000))
        start = time.perf_counter()
        if self.timeout:
            self.deadline = start + self.timeout
        try:
            for c in self.clue_cells:
                self._enqueue(0, c, self.decide_flag)
            for v in range(g.num_vertices):
                self._enqueue(1, v, self.decide_flag)
            self._propagate()
            self.stats["root_assigned"] = len(self.trail)
            self._search(0)
            status = SOLVED if self.solution else UNSAT
        except _Conflict:  # contradiction before any branching
            status = UNSAT
        except _Stop as stop:
            status = SOLVED if self.solution else TIMEOUT
            self.stats["stopped_by"] = str(stop)
        elapsed = time.perf_counter() - start

        stats = dict(self.stats)
        stats["edges"] = g.num_edges
        nodes, backtracks = stats.pop("nodes"), stats.pop("backtracks")
        name = f"csp[{self.level},{self.heuristic}]"
        return SolveResult(status, self.solution, elapsed, nodes, backtracks, name, stats)


def solve(puzzle: PuzzleLike, *, timeout: float = 60.0, on_step: StepCallback = None,
          level: str = "full", heuristic: str = "mrv", value_order=(0, 1),
          node_limit: int = None) -> SolveResult:
    return CSPSolver(puzzle, level=level, heuristic=heuristic, value_order=value_order,
                     timeout=timeout, on_step=on_step, node_limit=node_limit).run()


def count_solutions(puzzle: PuzzleLike, limit: int = 2, timeout: float = 60.0) -> int:
    """Count solutions up to `limit` (limit=2 tests uniqueness). Raises TimeoutError."""
    res = CSPSolver(puzzle, timeout=timeout, solution_limit=limit).run()
    if "stopped_by" in res.stats:
        raise TimeoutError("count_solutions timed out")
    return res.stats["solutions"]

"""Common result type and trace events for every solver.

Solver interface (all solvers follow it):

    solve(puzzle, *, timeout=60.0, on_step=None, **options) -> SolveResult

`puzzle` may be a Puzzle, puzzle text, or a 2D list of clues.
`on_step(kind, edge_key, value)` is called for every change of the search state,
which is what the animation replays:
    kind = DECIDE  the search branched: edge set to value (0 or 1)
    kind = INFER   propagation deduced edge = value
    kind = UNDO    backtracking erased edge (value is None)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

SOLVED, UNSAT, TIMEOUT = "solved", "unsat", "timeout"
DECIDE, INFER, UNDO = "decide", "infer", "undo"

StepCallback = Callable[[str, tuple, Optional[int]], None]


@dataclass
class SolveResult:
    status: str                      # SOLVED | UNSAT | TIMEOUT (TIMEOUT also covers node limits)
    edges: Optional[frozenset]       # drawn edge keys when solved, else None
    time: float                      # seconds
    nodes: int = 0                   # search nodes = values tried at branch points
    backtracks: int = 0              # values that led to a dead end
    solver: str = ""
    stats: dict = field(default_factory=dict)  # solver-specific extras

    @property
    def solved(self) -> bool:
        return self.status == SOLVED

    def as_row(self) -> dict:
        """Flat dict for writing experiment CSVs."""
        row = {"solver": self.solver, "status": self.status, "time": round(self.time, 6),
               "nodes": self.nodes, "backtracks": self.backtracks}
        row.update(self.stats)
        return row

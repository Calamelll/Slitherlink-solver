"""Random puzzles with a known solution, for tests and quick experiments.

Grow a random region of cells while its boundary stays one simple loop; the
boundary is the solution and each cell's clue is its count of boundary edges.
Removing clues keeps the known loop valid but may allow other solutions, so use
solvers.csp.count_solutions to test uniqueness. Real benchmark puzzles should
come from Loopy (person 3).
"""
from __future__ import annotations

import random
from typing import Optional

from core.checker import is_solution
from core.grid import Puzzle, cell_edge_keys


def _boundary(region):
    edges = set()
    for r, c in region:
        edges.symmetric_difference_update(cell_edge_keys(r, c))
    return edges


def random_loop(rows: int, cols: int, rng: random.Random, fill: float = 0.5) -> frozenset:
    blank = Puzzle.from_clues([[None] * cols for _ in range(rows)])
    region = {(rng.randrange(rows), rng.randrange(cols))}
    target = max(1, round(fill * rows * cols))
    while len(region) < target:
        frontier = sorted({(r + dr, c + dc) for r, c in region
                           for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
                           if 0 <= r + dr < rows and 0 <= c + dc < cols} - region)
        rng.shuffle(frontier)
        for cell in frontier:
            region.add(cell)
            if is_solution(blank, _boundary(region)):  # still one loop, no holes or pinches
                break
            region.discard(cell)
        else:
            break  # no cell can be added any more
    return frozenset(_boundary(region))


def random_puzzle(rows: int, cols: int, seed: Optional[int] = None, fill: float = 0.5,
                  keep: float = 1.0) -> tuple:
    """Return (puzzle, known_solution). `keep` = fraction of clues left visible."""
    rng = random.Random(seed)
    loop = random_loop(rows, cols, rng, fill)
    clues = [[sum(k in loop for k in cell_edge_keys(r, c)) if rng.random() < keep else None
              for c in range(cols)] for r in range(rows)]
    return Puzzle.from_clues(clues, name=f"random_{rows}x{cols}_s{seed}"), loop


def unique_puzzle(rows: int, cols: int, seed: Optional[int] = None, fill: float = 0.5,
                  timeout: float = 10.0, easy: bool = False) -> tuple:
    """Start from all clues and greedily remove clues while the solution stays unique.

    easy=False  keep removing while the solution is unique (minimal clues, "hard")
    easy=True   keep removing only while CSP propagation alone still solves it with
                no branching ("easy"; such a puzzle is automatically unique)

    Returns (puzzle, solution).
    """
    from solvers.csp import count_solutions, solve  # local import: solvers depend on core

    def acceptable(clues):
        if easy:
            r = solve(clues, timeout=timeout)
            return r.solved and r.nodes == 0
        try:
            return count_solutions(clues, limit=2, timeout=timeout) == 1
        except TimeoutError:
            return False

    rng = random.Random(seed)
    puzzle, loop = random_puzzle(rows, cols, rng.randrange(1 << 30), fill)
    clues = [list(row) for row in puzzle.clues]
    cells = [(r, c) for r in range(rows) for c in range(cols)]
    rng.shuffle(cells)
    for r, c in cells:
        saved, clues[r][c] = clues[r][c], None
        if not acceptable(clues):
            clues[r][c] = saved
    kind = "easy" if easy else "unique"
    return Puzzle.from_clues(clues, name=f"{kind}_{rows}x{cols}_s{seed}"), loop

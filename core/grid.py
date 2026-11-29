"""Puzzle format, grid topology and text rendering shared by every solver.

Edge keys (the shared vocabulary between solvers, checker and visualizer):

    ('H', r, c)  horizontal edge from dot (r, c) to dot (r, c+1)   0 <= r <= R, 0 <= c < C
    ('V', r, c)  vertical edge   from dot (r, c) to dot (r+1, c)   0 <= r < R,  0 <= c <= C

A solution is a frozenset of the keys of the edges that are drawn.

Puzzle text format: one line per row, '.' = blank cell, '0'-'3' = clue.
Blank lines and lines starting with '#' are ignored; spaces inside a line are ignored.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional, Sequence, Union

EdgeKey = tuple  # ('H' | 'V', r, c)
Clue = Optional[int]


# ---------------------------------------------------------------- puzzle

@dataclass(frozen=True)
class Puzzle:
    clues: tuple  # tuple[tuple[Clue, ...], ...], clues[r][c] in {0,1,2,3,None}
    name: str = ""

    def __post_init__(self):
        if not self.clues or not self.clues[0]:
            raise ValueError("puzzle must have at least one row and one column")
        width = len(self.clues[0])
        for r, row in enumerate(self.clues):
            if len(row) != width:
                raise ValueError(f"row {r} has {len(row)} cells, expected {width}")
            for c, k in enumerate(row):
                if k is not None and k not in (0, 1, 2, 3):
                    raise ValueError(f"clue at ({r}, {c}) must be 0-3 or None, got {k!r}")

    @classmethod
    def from_clues(cls, clues: Sequence[Sequence[Clue]], name: str = "") -> "Puzzle":
        return cls(tuple(tuple(row) for row in clues), name)

    @property
    def rows(self) -> int:
        return len(self.clues)

    @property
    def cols(self) -> int:
        return len(self.clues[0])

    @property
    def grid(self) -> "Grid":
        return grid_for(self.rows, self.cols)

    def to_text(self) -> str:
        return "\n".join("".join("." if k is None else str(k) for k in row) for row in self.clues)

    def __str__(self) -> str:
        return render_ascii(self)


PuzzleLike = Union[Puzzle, str, Sequence[Sequence[Clue]]]


def as_puzzle(p: PuzzleLike) -> Puzzle:
    """Accept a Puzzle, puzzle text, or a 2D list of clues."""
    if isinstance(p, Puzzle):
        return p
    if isinstance(p, str):
        return parse_puzzle(p)
    return Puzzle.from_clues(p)


def parse_puzzle(text: str, name: str = "") -> Puzzle:
    rows = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = "".join(raw.split())
        if not line or line.startswith("#"):
            continue
        row = []
        for ch in line:
            if ch == ".":
                row.append(None)
            elif ch in "0123":
                row.append(int(ch))
            else:
                raise ValueError(f"line {lineno}: unexpected character {ch!r}")
        rows.append(row)
    if not rows:
        raise ValueError("puzzle text is empty")
    return Puzzle.from_clues(rows, name)


def load_puzzle(path: Union[str, Path]) -> Puzzle:
    path = Path(path)
    return parse_puzzle(path.read_text(encoding="utf-8"), name=path.stem)


# ---------------------------------------------------------------- edge keys

def edge_dots(key: EdgeKey) -> tuple:
    """The two dots (r, c) joined by an edge."""
    d, r, c = key
    return ((r, c), (r, c + 1)) if d == "H" else ((r, c), (r + 1, c))


def cell_edge_keys(r: int, c: int) -> list:
    """Top, bottom, left, right edges of cell (r, c)."""
    return [("H", r, c), ("H", r + 1, c), ("V", r, c), ("V", r, c + 1)]


def all_edge_keys(rows: int, cols: int) -> list:
    """Every edge in reading order: row of H edges, then row of V edges, ..."""
    keys = []
    for r in range(rows + 1):
        keys.extend(("H", r, c) for c in range(cols))
        if r < rows:
            keys.extend(("V", r, c) for c in range(cols + 1))
    return keys


# ---------------------------------------------------------------- integer topology

class Grid:
    """Integer-indexed topology for fast solvers. Build with grid_for(rows, cols).

    Edge ids follow all_edge_keys order. Dot id = r*(cols+1)+c, cell id = r*cols+c.
    """

    def __init__(self, rows: int, cols: int):
        self.rows, self.cols = rows, cols
        self.keys = all_edge_keys(rows, cols)
        self.index = {k: i for i, k in enumerate(self.keys)}
        self.num_edges = len(self.keys)
        self.num_vertices = (rows + 1) * (cols + 1)
        self.num_cells = rows * cols

        self.edge_vertices = []
        vertex_edges = [[] for _ in range(self.num_vertices)]
        self.edge_between = {}
        for e, key in enumerate(self.keys):
            a, b = (self.vertex_id(*d) for d in edge_dots(key))
            self.edge_vertices.append((a, b))
            vertex_edges[a].append(e)
            vertex_edges[b].append(e)
            self.edge_between[a, b] = self.edge_between[b, a] = e
        self.vertex_edges = [tuple(es) for es in vertex_edges]

        self.cell_edges = []
        edge_cells = [[] for _ in range(self.num_edges)]
        for r in range(rows):
            for c in range(cols):
                es = tuple(self.index[k] for k in cell_edge_keys(r, c))
                self.cell_edges.append(es)
                for e in es:
                    edge_cells[e].append(self.cell_id(r, c))
        self.edge_cells = [tuple(cs) for cs in edge_cells]

    def vertex_id(self, r: int, c: int) -> int:
        return r * (self.cols + 1) + c

    def cell_id(self, r: int, c: int) -> int:
        return r * self.cols + c

    def keys_of(self, edge_ids: Iterable[int]) -> frozenset:
        return frozenset(self.keys[e] for e in edge_ids)


@lru_cache(maxsize=None)
def grid_for(rows: int, cols: int) -> Grid:
    return Grid(rows, cols)


# ---------------------------------------------------------------- rendering

def render_ascii(puzzle: PuzzleLike, edges: Iterable[EdgeKey] = (), crossed: Iterable[EdgeKey] = ()) -> str:
    """Draw the puzzle; `edges` are drawn, `crossed` (known-empty) edges are shown as x."""
    p = as_puzzle(puzzle)
    on, off = set(edges), set(crossed)
    out = []
    for r in range(p.rows + 1):
        line = ""
        for c in range(p.cols):
            k = ("H", r, c)
            line += "+" + ("---" if k in on else " x " if k in off else "   ")
        out.append(line + "+")
        if r == p.rows:
            break
        line = ""
        for c in range(p.cols + 1):
            k = ("V", r, c)
            line += "|" if k in on else "x" if k in off else " "
            if c < p.cols:
                clue = p.clues[r][c]
                line += "   " if clue is None else f" {clue} "
        out.append(line)
    return "\n".join(out)

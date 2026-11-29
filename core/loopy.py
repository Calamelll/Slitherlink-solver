"""Convert between Simon Tatham's Loopy game IDs and Puzzle.

A Loopy game ID looks like   7x7t0de:a2b3a1...
    7x7   width x height
    t0    grid type 0 = square grid (the only type that is Slitherlink)
    de    difficulty: e=easy, n=normal, t=tricky, h=hard (optional)
    after ':' the clues in row-major order: '0'-'9' = clue,
    'a'-'z' = a run of 1-26 blank cells

In the Loopy game (desktop or https://www.chiark.greenend.org.uk/~sgtatham/puzzles/js/loopy.html)
use Game > Specific... or Game > Game ID to copy an ID, or paste one of ours to play it.
"""
from __future__ import annotations

import re

from core.grid import Puzzle

_ID = re.compile(r"^(?P<w>\d+)x(?P<h>\d+)(?P<rest>[^:]*):(?P<desc>[0-9a-zA-Z]+)$")
DIFFICULTIES = {"e": "easy", "n": "normal", "t": "tricky", "h": "hard"}


def parse_loopy_id(game_id: str, name: str = "") -> Puzzle:
    m = _ID.match(game_id.strip())
    if not m:
        raise ValueError(f"not a Loopy game ID: {game_id!r}")
    w, h, rest = int(m["w"]), int(m["h"]), m["rest"]
    grid_type = re.search(r"t(\d+)", rest)
    if grid_type and grid_type[1] != "0":
        raise ValueError(f"only square grids (t0) are Slitherlink, got t{grid_type[1]}")

    cells = []
    for ch in m["desc"]:
        if ch.isdigit():
            if int(ch) > 3:
                raise ValueError(f"clue {ch} is impossible on a square grid")
            cells.append(int(ch))
        elif "a" <= ch <= "z":
            cells.extend([None] * (ord(ch) - ord("a") + 1))
        else:
            raise ValueError(f"unexpected character {ch!r} in description")
    if len(cells) != w * h:
        raise ValueError(f"description has {len(cells)} cells, expected {w}x{h}={w * h}")
    return Puzzle.from_clues([cells[r * w:(r + 1) * w] for r in range(h)], name)


def loopy_difficulty(game_id: str):
    """'easy' / 'normal' / 'tricky' / 'hard', or None if the ID does not say."""
    m = _ID.match(game_id.strip())
    d = re.search(r"d([entfh])", m["rest"]) if m else None
    return DIFFICULTIES.get(d[1]) if d else None


def to_loopy_id(puzzle: Puzzle) -> str:
    """Encode a puzzle as a Loopy game ID (so it can be played in the real game)."""
    out, run = [], 0
    for row in puzzle.clues:
        for k in row:
            if k is None:
                run += 1
                if run == 26:
                    out.append("z")
                    run = 0
                continue
            if run:
                out.append(chr(ord("a") + run - 1))
                run = 0
            out.append(str(k))
    if run:
        out.append(chr(ord("a") + run - 1))
    return f"{puzzle.cols}x{puzzle.rows}t0:{''.join(out)}"

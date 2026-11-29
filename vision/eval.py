"""Experiments for the neuro-symbolic section of the video.

    python -m vision.eval              # all three, writes results/vision_*.csv

1. reading   CNN accuracy per cell / per puzzle, by image style and resolution
2. repair    end-to-end accuracy of CNN alone vs CNN + symbolic repair (photo style)
3. inject    corrupt one clue at random: does the solver notice? (unsat / ambiguous /
             silently different answer / harmless)
"""
from __future__ import annotations

import argparse
import csv
import random
import time
from pathlib import Path

from core.grid import Puzzle, load_puzzle
from solvers.csp import count_solutions, solve
from vision.synth import heldout_fonts, render_puzzle_image

ROOT = Path(__file__).resolve().parent.parent
STYLES = {"screen": {}, "loopy": {"grid_lines": True}, "photo": {"photo": True}}


def _puzzles(max_size: int):
    files = sorted((ROOT / "puzzles").glob("[0-9]*/[eh]*.txt"))  # generator puzzles (not loopy_*)
    return [load_puzzle(f) for f in files if load_puzzle(f).rows <= max_size]


def _wrong_cells(a: Puzzle, b: Puzzle) -> int:
    return sum(x != y for ra, rb in zip(a.clues, b.clues) for x, y in zip(ra, rb))


def _write(rows, name):
    out = ROOT / "results" / name
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return out


def reading(model, puzzles, cells=(60, 30, 22, 18)):
    from vision.pipeline import read_puzzle

    rows = []
    for style, opts in STYLES.items():
        for px in cells:
            n_cells = wrong = perfect = 0
            for i, p in enumerate(puzzles):
                img = render_puzzle_image(p, heldout_fonts()[i % 3], seed=i, cell=px, **opts)
                w = _wrong_cells(read_puzzle(img, model).puzzle, p)
                n_cells, wrong, perfect = n_cells + p.rows * p.cols, wrong + w, perfect + (w == 0)
            rows.append({"style": style, "cell_px": px, "puzzles": len(puzzles),
                         "cell_acc": round(1 - wrong / n_cells, 5),
                         "puzzle_acc": round(perfect / len(puzzles), 4)})
            print(rows[-1], flush=True)
    return rows


def repair(model, puzzles, cells=(22, 18), timeout=5.0):
    from vision.pipeline import solve_image

    rows = []
    for px in cells:
        for i, p in enumerate(puzzles):
            truth = solve(p).edges
            img = render_puzzle_image(p, heldout_fonts()[i % 3], seed=i, cell=px, photo=True)
            t = time.perf_counter()
            sol = solve_image(img, model, timeout=timeout)
            wrong = _wrong_cells(sol.reading.puzzle, p)
            rows.append({"cell_px": px, "puzzle": p.name, "size": p.rows, "wrong_cells": wrong,
                         "solved": sol.solved, "correct": sol.solved and sol.result.edges == truth,
                         "corrections": len(sol.corrections), "attempts": sol.attempts,
                         "seconds": round(time.perf_counter() - t, 2)})
        sub = [r for r in rows if r["cell_px"] == px]
        misread = [r for r in sub if r["wrong_cells"]]
        print(f"{px}px: CNN alone {len(sub) - len(misread)}/{len(sub)} correct; "
              f"{len(misread)} misread -> {sum(r['correct'] for r in misread)} repaired, "
              f"{sum(r['solved'] and not r['correct'] for r in misread)} wrong answer, "
              f"{sum(not r['solved'] for r in misread)} gave up; "
              f"CNN + solver {sum(r['correct'] for r in sub)}/{len(sub)} correct", flush=True)
    return rows


def inject(puzzles, per_puzzle=10, seed=0, timeout=5.0):
    rng = random.Random(seed)
    rows = []
    for p in puzzles:
        truth = solve(p).edges
        for _ in range(per_puzzle):
            r, c = rng.randrange(p.rows), rng.randrange(p.cols)
            old = p.clues[r][c]
            new = rng.choice([k for k in (None, 0, 1, 2, 3) if k != old])
            clues = [list(row) for row in p.clues]
            clues[r][c] = new
            bad = Puzzle.from_clues(clues)
            try:
                n = count_solutions(bad, limit=2, timeout=timeout)
            except TimeoutError:
                n = -1
            if n == 0:
                outcome = "unsat (detected)"
            elif n == 2:
                outcome = "multiple solutions (detected)"
            elif n == -1:
                outcome = "timeout"
            else:
                outcome = "same answer (harmless)" if solve(bad).edges == truth \
                    else "different answer (missed)"
            rows.append({"puzzle": p.name, "size": p.rows, "cell": f"{r},{c}", "read_as": new,
                         "truth": old, "outcome": outcome})
    counts = {}
    for row in rows:
        counts[row["outcome"]] = counts.get(row["outcome"], 0) + 1
    for k, v in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {k:32} {v:4d}  ({v / len(rows):.1%})")
    return rows


def main():
    from vision.model import load

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("which", nargs="*", default=["reading", "repair", "inject"])
    ap.add_argument("--max-size", type=int, default=10)
    args = ap.parse_args()
    puzzles = _puzzles(args.max_size)
    model = load() if {"reading", "repair"} & set(args.which) else None
    if "reading" in args.which:
        print("== 1. CNN reading accuracy")
        print(_write(reading(model, puzzles), "vision_reading.csv"))
    if "repair" in args.which:
        print("== 2. symbolic repair of misread puzzles")
        rows = repair(model, puzzles)
        if rows:
            print(_write(rows, "vision_repair.csv"))
    if "inject" in args.which:
        print("== 3. one corrupted clue: does the solver notice?")
        print(_write(inject(puzzles), "vision_inject.csv"))


if __name__ == "__main__":
    main()

"""Neuro-symbolic pipeline: puzzle image -> CNN reads clues -> symbolic solver -> answer drawn on the image.

    python -m vision.pipeline photo.jpg --out solved.png

    image --(OpenCV: dots, perspective)--> cells --(CNN: blank/0-3 + confidence)--> clues
          --(symbolic solver)--> unique solution?  yes -> draw it
                                                   no  -> the reading must be wrong: re-read
                                                          the least confident cells with their
                                                          next-best labels until it is unique

The symbolic side checks the neural side: a misread clue usually makes the puzzle
unsolvable or ambiguous, and the solver can tell.
"""
from __future__ import annotations

import argparse
import itertools
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image

from core.grid import Puzzle, edge_dots
from core.result import SolveResult
from vision.grid_detect import P, GridDetection, detect_grid
from vision.synth import CLASSES


@dataclass
class Reading:
    puzzle: Puzzle               # argmax reading
    probs: np.ndarray            # [rows, cols, 5]
    detection: GridDetection

    @property
    def confidence(self) -> np.ndarray:
        return self.probs.max(axis=2)


@dataclass
class ImageSolution:
    reading: Reading
    puzzle: Puzzle                                    # after corrections
    result: SolveResult = None                        # None if nothing worked
    corrections: list = field(default_factory=list)   # [(r, c, read_label, new_label)]
    attempts: int = 0                                 # solver calls

    @property
    def solved(self) -> bool:
        return self.result is not None and self.result.solved


def _label_to_clue(label: int):
    return None if label == 0 else label - 1


def read_puzzle(image, model=None) -> Reading:
    from vision.model import load, predict_proba

    det = detect_grid(image)
    probs = predict_proba(model or load(), det.cells).reshape(det.rows, det.cols, len(CLASSES))
    clues = [[_label_to_clue(int(k)) for k in row] for row in probs.argmax(axis=2)]
    return Reading(Puzzle.from_clues(clues), probs, det)


def _unique_solution(puzzle: Puzzle, timeout: float):
    """Solve and confirm uniqueness. Returns the SolveResult, or None.

    If the uniqueness check runs out of time the solution is still accepted: a
    correct reading must never be "repaired" just because proving it is slow.
    """
    from solvers.csp import count_solutions, solve

    res = solve(puzzle, timeout=timeout)
    if not res.solved:
        return None
    try:
        return res if count_solutions(puzzle, limit=2, timeout=timeout) == 1 else None
    except TimeoutError:
        res.stats["uniqueness"] = "unverified (timeout)"
        return res


def _candidate_changes(probs: np.ndarray, cells: int, alts: int, max_changes: int):
    """Sets of (r, c, label) changes, cheapest first.

    cost of a change = log p(read label) - log p(new label), summed over the set, so
    the sets are tried from most to least likely reading under the CNN.
    """
    rows, cols, _ = probs.shape
    logp = np.log(np.clip(probs, 1e-9, 1))
    read = probs.argmax(axis=2)
    conf = probs.max(axis=2)
    uncertain = [divmod(int(i), cols) for i in np.argsort(conf, axis=None)[:cells]]
    options = []  # (cost, r, c, label)
    for r, c in uncertain:
        for lab in np.argsort(-probs[r, c])[1:alts + 1]:
            options.append((float(logp[r, c, read[r, c]] - logp[r, c, lab]), r, c, int(lab)))
    sets = []
    for k in range(1, max_changes + 1):
        for combo in itertools.combinations(options, k):
            if len({(o[1], o[2]) for o in combo}) == k:  # one change per cell
                sets.append((sum(o[0] for o in combo), combo))
    sets.sort(key=lambda s: s[0])
    return [combo for _, combo in sets]


def solve_image(image, model=None, cells: int = 10, alts: int = 2, max_changes: int = 3,
                max_attempts: int = 300, timeout: float = 10.0) -> ImageSolution:
    """Read the image, then let the solver accept or reject the reading.

    If the CNN's reading has no unique solution, the reading is wrong somewhere: try
    changing up to `max_changes` of the `cells` least-confident cells to one of their
    `alts` next-best labels, most likely combination first, until a reading has
    exactly one solution.
    """
    reading = read_puzzle(image, model)
    out = ImageSolution(reading, reading.puzzle)
    out.attempts = 1
    out.result = _unique_solution(reading.puzzle, timeout)
    if out.result:
        return out

    probs = reading.probs
    base = [list(row) for row in reading.puzzle.clues]
    for combo in _candidate_changes(probs, cells, alts, max_changes)[:max_attempts]:
        clues = [row[:] for row in base]
        for _, r, c, lab in combo:
            clues[r][c] = _label_to_clue(lab)
        out.attempts += 1
        puzzle = Puzzle.from_clues(clues)
        res = _unique_solution(puzzle, timeout)
        if res:
            out.puzzle, out.result = puzzle, res
            out.corrections = [(r, c, CLASSES[int(probs[r, c].argmax())], CLASSES[lab])
                               for _, r, c, lab in combo]
            return out
    out.result = None
    return out


def draw_solution(image, detection: GridDetection, edges, color=(37, 125, 224),
                  corrections=(), width: int = None) -> Image.Image:
    """Draw the loop (and circle corrected cells) on the original image."""
    a = np.array(Image.fromarray(np.asarray(image)).convert("RGB"))
    cell_px = np.linalg.norm(np.subtract(detection.dot_xy(0, 1), detection.dot_xy(0, 0)))
    width = width or max(2, int(cell_px * 0.09))
    for key in edges:
        (r1, c1), (r2, c2) = edge_dots(key)
        p1 = tuple(int(round(v)) for v in detection.dot_xy(r1, c1))
        p2 = tuple(int(round(v)) for v in detection.dot_xy(r2, c2))
        cv2.line(a, p1, p2, color, width, cv2.LINE_AA)
    for r, c, *_ in corrections:
        x, y = detection.to_image([[P / 2 + (c + 0.5) * P, P / 2 + (r + 0.5) * P]])[0]
        cv2.circle(a, (int(x), int(y)), int(cell_px * 0.42), (236, 70, 71), max(2, width // 2), cv2.LINE_AA)
    return Image.fromarray(a)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--out", default="solved.png")
    args = ap.parse_args()

    image = Image.open(args.image).convert("RGB")
    sol = solve_image(image)
    r = sol.reading
    print(f"grid {r.puzzle.rows}x{r.puzzle.cols}, lowest cell confidence {r.confidence.min():.3f}")
    print("CNN reading:\n" + r.puzzle.to_text())
    for row, col, old, new in sol.corrections:
        print(f"corrected cell ({row},{col}): read {old}, solver needs {new}")
    if not sol.solved:
        print(f"no unique solution after {sol.attempts} attempts")
        return
    draw_solution(image, r.detection, sol.result.edges, corrections=sol.corrections).save(args.out)
    print(f"solved after {sol.attempts} solver call(s) -> {args.out}")


if __name__ == "__main__":
    main()

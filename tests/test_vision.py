import random

import numpy as np
import pytest

from core.generate import unique_puzzle
from core.grid import Puzzle
from solvers import csp
from vision.grid_detect import detect_grid
from vision.synth import (CLASSES, heldout_fonts, make_cell_dataset, normalize_cell, render_cell,
                          render_puzzle_image, training_fonts)


def test_fonts_found_and_heldout_is_separate():
    assert training_fonts() and heldout_fonts()
    assert not set(training_fonts()) & set(heldout_fonts()) or len(training_fonts()) <= 3


def test_render_cell_shapes_and_blank_is_empty():
    rng = random.Random(0)
    font = training_fonts()[0]
    for label in range(len(CLASSES)):
        a = render_cell(label, font, rng)
        assert a.shape == (32, 32) and a.dtype == np.float32 and 0 <= a.min() <= a.max() <= 1
    X, y = make_cell_dataset(3, [font])
    assert X.shape == (15, 1, 32, 32) and list(np.bincount(y)) == [3] * 5


def test_normalize_cell():
    paper = np.full((32, 32), 0.9, np.float32)
    assert normalize_cell(paper).max() == 0
    ink = paper.copy()
    ink[10:20, 14:17] = 0.6  # faint stroke still counts
    assert normalize_cell(ink).max() == 1


@pytest.mark.parametrize("style", [{}, {"grid_lines": True}, {"photo": True}])
@pytest.mark.parametrize("cell", [60, 22])
def test_detect_grid_sizes(style, cell):
    for seed, (r, c) in enumerate([(5, 5), (7, 4), (10, 10)]):
        p, _ = unique_puzzle(r, c, seed=seed, easy=True)
        det = detect_grid(render_puzzle_image(p, heldout_fonts()[0], seed=seed, cell=cell, **style))
        assert (det.rows, det.cols) == (r, c)
        assert det.cells.shape == (r * c, 1, 32, 32)
        x, y = det.dot_xy(0, 0)
        assert np.min(np.hypot(det.dots[:, 0] - x, det.dots[:, 1] - y)) < 3


def test_detect_grid_rejects_empty_image():
    with pytest.raises(ValueError):
        detect_grid(np.full((200, 200, 3), 255, np.uint8))


# ------------------------------------------------------------ needs torch + trained model

def _model():
    pytest.importorskip("torch")
    from vision.model import MODEL_PATH, load
    if not MODEL_PATH.exists():
        pytest.skip("no trained model: python -m vision.model train")
    return load()


def test_pipeline_reads_and_solves_photo():
    from vision.pipeline import draw_solution, solve_image

    model = _model()
    p, loop = unique_puzzle(7, 7, seed=11)
    img = render_puzzle_image(p, heldout_fonts()[1], seed=3, cell=40, photo=True)
    sol = solve_image(img, model)
    assert sol.reading.puzzle.clues == p.clues
    assert sol.solved and sol.result.edges == loop and sol.corrections == []
    assert draw_solution(img, sol.reading.detection, loop).size == img.size


def test_solver_repairs_a_misread_cell(monkeypatch):
    from vision import pipeline

    p, loop = unique_puzzle(6, 6, seed=2)
    r, c = next((r, c) for r in range(6) for c in range(6) if p.clues[r][c] is not None)
    wrong = [list(row) for row in p.clues]
    wrong[r][c] = 3 if p.clues[r][c] != 3 else 2
    if csp.count_solutions(wrong) == 1:
        pytest.skip("this corruption happens to stay uniquely solvable")
    probs = np.zeros((6, 6, 5))
    for i in range(6):
        for j in range(6):
            k = wrong[i][j]
            probs[i, j, 0 if k is None else k + 1] = 0.99
            probs[i, j, (1 + (0 if k is None else k + 1)) % 5] = 0.01
    true_label = p.clues[r][c] + 1
    probs[r, c] = 0.02
    probs[r, c, wrong[r][c] + 1], probs[r, c, true_label] = 0.55, 0.40  # unsure, truth is 2nd
    fake = pipeline.Reading(Puzzle.from_clues(wrong), probs, detection=None)
    monkeypatch.setattr(pipeline, "read_puzzle", lambda image, model=None: fake)

    sol = pipeline.solve_image(None)
    assert sol.solved and sol.result.edges == loop
    assert [(rr, cc) for rr, cc, *_ in sol.corrections] == [(r, c)]

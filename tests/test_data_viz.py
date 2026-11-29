import csv
from pathlib import Path

import pytest
from PIL import Image

from core.checker import check_solution, find_loops
from core.generate import random_puzzle, unique_puzzle
from core.grid import cell_edge_keys, load_puzzle
from core.loopy import loopy_difficulty, parse_loopy_id, to_loopy_id
from solvers import csp
from tools import dataset
from viz.animate import animate, animate_loop_cuts, record
from viz.board import save_board

PUZZLES = Path(__file__).parent.parent / "puzzles"


# ------------------------------------------------------------ Loopy IDs

def test_loopy_id_decoding():
    p = parse_loopy_id("3x2t0dh:1a3b2")
    assert p.clues == ((1, None, 3), (None, None, 2))
    assert loopy_difficulty("3x2t0dh:1a3b2") == "hard"
    assert loopy_difficulty("3x2t0:1a3b2") is None


@pytest.mark.parametrize("seed", range(10))
def test_loopy_id_roundtrip(seed):
    p, _ = random_puzzle(9, 12, seed=seed, keep=0.2)  # long blank runs
    assert parse_loopy_id(to_loopy_id(p)).clues == p.clues


def test_loopy_long_blank_run_uses_z():
    p = parse_loopy_id("6x5t0:z3c")
    assert sum(k is None for row in p.clues for k in row) == 29
    assert to_loopy_id(p) == "6x5t0:z3c"


@pytest.mark.parametrize("bad", ["hello", "3x3t1:i", "2x2t0:abc", "2x2t0:4c", "2x2t0:a"])
def test_loopy_rejects_bad_ids(bad):
    with pytest.raises(ValueError):
        parse_loopy_id(bad)


# ------------------------------------------------------------ dataset

def test_easy_puzzles_need_no_branching():
    p, loop = unique_puzzle(6, 6, seed=4, easy=True)
    r = csp.solve(p)
    assert r.nodes == 0 and r.edges == loop


def test_dataset_files_and_index(tmp_path):
    dataset.generate([4], 2, ["easy", "hard"], 0, root=tmp_path)
    dataset.import_loopy(["# comment", "3x2t0dn:1a3b2"], root=tmp_path)
    out = dataset.build_index(tmp_path)
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert {r["file"] for r in rows} == {"4x4/easy_01.txt", "4x4/easy_02.txt", "4x4/hard_01.txt",
                                         "4x4/hard_02.txt", "2x3/loopy_normal_01.txt"}
    meta = dataset.read_metadata(tmp_path / "4x4/hard_01.txt")
    assert meta["difficulty"] == "hard"
    assert parse_loopy_id(meta["loopy"]).clues == load_puzzle(tmp_path / "4x4/hard_01.txt").clues


@pytest.mark.skipif(not (PUZZLES / "index.csv").exists(), reason="dataset not generated")
def test_committed_dataset_is_solvable_and_labelled():
    for row in csv.DictReader((PUZZLES / "index.csv").open(encoding="utf-8")):
        if int(row["rows"]) > 10:
            continue  # keep the test fast
        p = load_puzzle(PUZZLES / row["file"])
        r = csp.solve(p, timeout=30)
        assert r.solved and check_solution(p, r.edges).ok, row["file"]
        assert parse_loopy_id(row["loopy"]).clues == p.clues
        if row["difficulty"] == "easy" and row["source"].startswith("generator"):
            assert r.nodes == 0, row["file"]  # our "easy" = propagation alone; Loopy's is not


# ------------------------------------------------------------ visualisation

def test_save_board(tmp_path):
    p, loop = random_puzzle(4, 5, seed=1)
    out = save_board(p, tmp_path / "b.png", loop, title="test")
    assert Image.open(out).size[0] > 100


def test_animation_and_loop_cuts(tmp_path):
    p, _ = unique_puzzle(4, 4, seed=1)
    traces = [record(p, "dfs"), record(p, "csp", level="prop")]
    assert traces[0].label == "dfs[partial]" and traces[0].events
    out = animate(traces, p, str(tmp_path / "a.gif"), max_frames=15, hold_seconds=0.2)
    assert Image.open(out).n_frames > 1

    two = find_loops(set(cell_edge_keys(0, 0)) | set(cell_edge_keys(2, 2)))
    one = find_loops(csp.solve(p).edges)
    out = animate_loop_cuts(p, [two, one], str(tmp_path / "z3.gif"), seconds_per_step=0.2)
    assert Image.open(out).n_frames >= 2

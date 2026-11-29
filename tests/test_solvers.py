from pathlib import Path

import pytest

from core.checker import check_solution
from core.generate import random_puzzle, unique_puzzle
from core.grid import load_puzzle
from core.result import DECIDE, INFER, SOLVED, TIMEOUT, UNDO, UNSAT
from solvers import csp, dfs, get_solver

CONFIGS = [(lv, h) for lv in csp.LEVELS for h in csp.HEURISTICS]
SAMPLES = sorted((Path(__file__).parent.parent / "puzzles" / "samples").glob("*.txt"))


def assert_valid(puzzle, result):
    assert result.status == SOLVED, result
    check = check_solution(puzzle, result.edges)
    assert check.ok, check.errors


# ------------------------------------------------------------ tiny / edge cases

@pytest.mark.parametrize("text", ["0", "3", "1", "2"])
def test_one_cell_without_answer_is_unsat(text):
    assert dfs.solve(text).status == UNSAT
    for lv, h in CONFIGS:
        assert csp.solve(text, level=lv, heuristic=h).status == UNSAT, (lv, h)


@pytest.mark.parametrize("text", [".", "..\n..", "3.\n.."])
def test_small_puzzles_with_answers(text):
    assert_valid(text, dfs.solve(text))
    assert_valid(text, dfs.solve(text, check="leaf"))
    for lv, h in CONFIGS:
        assert_valid(text, csp.solve(text, level=lv, heuristic=h))


def test_unsat_found_by_propagation_alone():
    r = csp.solve("33\n00")  # 0s forbid the bottom edges the 3s need
    assert r.status == UNSAT and r.nodes == 0


def test_count_solutions():
    assert csp.count_solutions(".", limit=5) == 1
    assert csp.count_solutions("..", limit=10) == 3  # left cell, right cell, both
    assert csp.count_solutions("3..\n.2.\n..1", limit=2) == 2  # the md example is not unique


# ------------------------------------------------------------ random puzzles

@pytest.mark.parametrize("seed", range(15))
@pytest.mark.parametrize("lv,h", CONFIGS)
def test_csp_all_configs_on_random(seed, lv, h):
    p, _ = random_puzzle(5, 6, seed=seed, keep=0.6)
    assert_valid(p, csp.solve(p, level=lv, heuristic=h, timeout=20))


@pytest.mark.parametrize("seed", range(10))
def test_dfs_on_random(seed):
    p, _ = random_puzzle(4, 4, seed=seed, keep=0.7)
    assert_valid(p, dfs.solve(p, timeout=20))


@pytest.mark.parametrize("seed", range(5))
def test_unique_puzzle_finds_the_generated_loop(seed):
    p, loop = unique_puzzle(5, 5, seed=seed)
    assert csp.count_solutions(p) == 1
    assert csp.solve(p).edges == loop
    assert dfs.solve(p).edges == loop


@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.stem)
def test_sample_files(path):
    p = load_puzzle(path)
    assert_valid(p, csp.solve(p, timeout=30))


# ------------------------------------------------------------ search behaviour

def test_propagation_reduces_nodes():
    p, _ = unique_puzzle(6, 6, seed=3)
    nodes = {lv: csp.solve(p, level=lv, heuristic="static").nodes for lv in csp.LEVELS}
    assert nodes["bt"] >= nodes["fc"] >= nodes["prop"] >= nodes["full"]
    assert dfs.solve(p).nodes >= nodes["full"]


def test_limits_give_timeout():
    p, _ = unique_puzzle(7, 7, seed=1)
    assert dfs.solve(p, node_limit=50).status == TIMEOUT
    assert csp.solve(p, level="bt", node_limit=5).status == TIMEOUT


def test_trace_replays_to_solution():
    p, _ = unique_puzzle(5, 5, seed=2)
    for solver in (lambda **kw: dfs.solve(p, **kw), lambda **kw: csp.solve(p, **kw)):
        state, kinds = {}, set()

        def on_step(kind, edge, value):
            kinds.add(kind)
            if kind == UNDO:
                del state[edge]
            else:
                assert edge not in state
                state[edge] = value

        r = solver(on_step=on_step)
        assert frozenset(e for e, v in state.items() if v == 1) == r.edges
        assert DECIDE in kinds
    assert INFER in kinds  # csp deduces edges


def test_registry_and_result_row():
    assert get_solver("csp") is csp.solve and get_solver("dfs") is dfs.solve
    with pytest.raises(KeyError):
        get_solver("nope")
    row = csp.solve("3.\n..").as_row()
    assert row["solver"] == "csp[full,mrv]" and row["status"] == SOLVED and "inferences" in row


def test_bad_options():
    with pytest.raises(ValueError):
        csp.solve(".", level="magic")
    with pytest.raises(ValueError):
        dfs.solve(".", check="never")

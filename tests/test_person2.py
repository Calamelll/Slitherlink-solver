"""Tests for person 2: z3 solver, simulated annealing and the experiment scripts."""
from pathlib import Path

import pytest
import z3

from core.checker import check_solution, find_loops
from core.generate import random_puzzle, unique_puzzle
from core.grid import all_edge_keys, load_puzzle
from core.result import INFER, SOLVED, TIMEOUT, UNDO, UNSAT
from experiments import run as exp_run
from solvers import get_solver, sa, z3_solver

ROOT = Path(__file__).parent.parent
SAMPLES = sorted((ROOT / "puzzles" / "samples").glob("*.txt"))
DATASET = sorted((ROOT / "puzzles").glob("*x*/*.txt"))


def assert_valid(puzzle, result):
    assert result.status == SOLVED, result
    check = check_solution(puzzle, result.edges)
    assert check.ok, check.errors


# ------------------------------------------------------------ z3

@pytest.mark.parametrize("text", ["0", "3", "1", "2", "33\n00"])
def test_z3_unsat(text):
    assert z3_solver.solve(text).status == UNSAT


@pytest.mark.parametrize("text", [".", "..\n..", "3.\n.."])
def test_z3_small(text):
    assert_valid(text, z3_solver.solve(text))


@pytest.mark.parametrize("cut", ["all", "one"])
@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.stem)
def test_z3_samples(path, cut):
    p = load_puzzle(path)
    r = z3_solver.solve(p, cut=cut, timeout=30)
    assert_valid(p, r)
    failed_rounds = r.stats["rounds"] - 1
    if cut == "one":
        assert r.stats["cuts"] == failed_rounds   # one cut per rejected model
    else:
        assert r.stats["cuts"] >= 2 * failed_rounds  # a rejected model has >= 2 loops


@pytest.mark.parametrize("seed", range(5))
def test_z3_unique_puzzles_give_known_loop(seed):
    p, loop = unique_puzzle(6, 6, seed=seed)
    assert z3_solver.solve(p).edges == loop


@pytest.mark.parametrize("seed", range(10))
def test_z3_random_non_unique(seed):
    p, _ = random_puzzle(6, 7, seed=seed, keep=0.4)
    assert_valid(p, z3_solver.solve(p))


def test_loop_cut_is_sound_but_naive_cut_is_not():
    # "." has exactly one answer: the 4 edges around the cell. A sound sub-loop cut
    # must still allow that loop as the *whole* answer; Not(And(loop)) forbids it.
    loop = all_edge_keys(1, 1)
    for naive, expected in ((False, z3.sat), (True, z3.unsat)):
        s, var = z3_solver.build_model(".")
        s.add(z3_solver.loop_cut(var, loop, naive=naive))
        assert s.check() == expected


def test_z3_sub_loop_cut_forbids_two_loops():
    # two separate cells with 3+ clue around them would allow two loops without the cut
    s, var = z3_solver.build_model("...\n...")
    left, right = [("H", 0, 0), ("H", 1, 0), ("V", 0, 0), ("V", 0, 1)], \
                  [("H", 0, 2), ("H", 1, 2), ("V", 0, 2), ("V", 0, 3)]
    s.add(z3.And([var[k] for k in left + right]))
    assert s.check() == z3.sat  # degree/clue constraints alone allow two loops
    s.add(z3_solver.loop_cut(var, left))
    assert s.check() == z3.unsat


def test_z3_trace_replays_to_solution():
    p, _ = unique_puzzle(6, 6, seed=4)
    state, kinds = {}, set()

    def on_step(kind, edge, value):
        kinds.add(kind)
        if kind == UNDO:
            del state[edge]
        else:
            assert edge not in state
            state[edge] = value

    r = z3_solver.solve(p, on_step=on_step, record=True)
    assert frozenset(state) == r.edges
    assert INFER in kinds
    assert len(r.stats["history"]) == r.stats["rounds"]
    assert all(len(find_loops([e for lp in h for e in lp])) == len(h) for h in r.stats["history"])


def test_z3_limits_and_options():
    p = load_puzzle(SAMPLES[0])
    r = z3_solver.solve(p, max_rounds=1)
    assert r.status in (TIMEOUT, SOLVED)
    with pytest.raises(ValueError):
        z3_solver.solve(".", cut="magic")


# ------------------------------------------------------------ simulated annealing

@pytest.mark.parametrize("seed", range(6))
def test_sa_cell_solves_small(seed):
    p, _ = unique_puzzle(4, 4, seed=seed)
    r = sa.solve(p, seed=seed, timeout=20)
    assert_valid(p, r)
    assert r.stats["best_cost"] == 0


def test_sa_trivial_and_edge_move():
    assert_valid(".", sa.solve(".", seed=0, timeout=5))
    assert_valid("3.\n..", sa.solve("3.\n..", move="edge", seed=0, timeout=10))


def test_sa_never_claims_unsat():
    r = sa.solve("0", seed=0, max_steps=2000)
    assert r.status == TIMEOUT and r.edges is None and r.stats["best_cost"] > 0


def test_sa_is_reproducible_with_seed():
    p, _ = unique_puzzle(5, 5, seed=1)
    a, b = sa.solve(p, seed=7, max_steps=3000), sa.solve(p, seed=7, max_steps=3000)
    assert (a.nodes, a.stats["best_cost"], a.stats["accepted"]) == \
           (b.nodes, b.stats["best_cost"], b.stats["accepted"])


def test_sa_trace_replays_to_solution():
    p, _ = unique_puzzle(4, 4, seed=2)
    state = set()

    def on_step(kind, edge, value):
        if kind == UNDO:
            state.remove(edge)
        else:
            assert edge not in state
            state.add(edge)

    r = sa.solve(p, seed=0, on_step=on_step, timeout=20)
    assert r.solved and frozenset(state) == r.edges


def test_sa_bad_options():
    with pytest.raises(ValueError):
        sa.solve(".", move="swap")
    with pytest.raises(ValueError):
        sa.solve(".", cooling=1.5)


# ------------------------------------------------------------ registry / experiments

def test_registry_has_person2_solvers():
    assert get_solver("z3") is z3_solver.solve and get_solver("sa") is sa.solve
    row = z3_solver.solve("3.\n..").as_row()
    assert row["solver"] == "z3[all]" and row["status"] == SOLVED and "rounds" in row


def test_parse_spec():
    assert exp_run.parse_spec("csp:level=prop,node_limit=10") == ("csp", {"level": "prop", "node_limit": 10})
    assert exp_run.parse_spec("sa:beta=2.5,move=edge") == ("sa", {"beta": 2.5, "move": "edge"})
    assert exp_run.parse_spec("z3") == ("z3", {})


def test_known_solution_and_level(tmp_path):
    f = tmp_path / "x.txt"
    f.write_text("# difficulty: hard\n# solution: H,0,0 H,1,0 V,0,0 V,0,1\n.\n", encoding="utf-8")
    assert exp_run.puzzle_level(f) == "hard"
    assert check_solution(load_puzzle(f), exp_run.known_solution(f)).ok


@pytest.mark.parametrize("path", DATASET[::7], ids=lambda p: f"{p.parent.name}/{p.stem}")
def test_z3_on_dataset(path):
    p = load_puzzle(path)
    assert_valid(p, z3_solver.solve(p, timeout=30))


def test_z3_history_feeds_loop_animation(tmp_path):
    from viz.animate import animate_loop_cuts
    p = load_puzzle(SAMPLES[0])
    r = z3_solver.solve(p, record=True)
    out = animate_loop_cuts(p, r.stats["history"], str(tmp_path / "z3.gif"), seconds_per_step=0.2)
    assert Path(out).stat().st_size > 0


def test_run_end_to_end(tmp_path):
    puzzle = tmp_path / "easy_tiny.txt"
    puzzle.write_text("3.\n..\n", encoding="utf-8")
    out = tmp_path / "r.csv"
    exp_run.main(["--puzzles", str(puzzle), "--solvers", "z3", "csp", "sa", "--timeout", "10",
                  "--out", str(out), "--skip"])
    text = out.read_text(encoding="utf-8")
    assert text.count("\n") == 4 and "solved" in text and "easy" in text

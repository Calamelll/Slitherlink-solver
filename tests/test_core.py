import pytest

from core.checker import check_solution, count_components, find_loops, is_solution
from core.generate import random_puzzle
from core.grid import (Puzzle, all_edge_keys, as_puzzle, cell_edge_keys, grid_for,
                       load_puzzle, parse_puzzle, render_ascii)

SQUARE = frozenset(cell_edge_keys(0, 0))  # loop around the single cell (0, 0)


def test_parse_roundtrip():
    p = parse_puzzle("# comment\n3..\n.2.\n\n..1\n")
    assert p.clues == ((3, None, None), (None, 2, None), (None, None, 1))
    assert (p.rows, p.cols) == (3, 3)
    assert parse_puzzle(p.to_text()) == p


def test_parse_ignores_spaces_and_rejects_bad_input():
    assert parse_puzzle("3 . .\n. 2 .").clues == ((3, None, None), (None, 2, None))
    with pytest.raises(ValueError):
        parse_puzzle("34.")
    with pytest.raises(ValueError):
        parse_puzzle("3..\n.2")
    with pytest.raises(ValueError):
        parse_puzzle("")


def test_load_puzzle(tmp_path):
    f = tmp_path / "tiny.txt"
    f.write_text("2.\n.2\n")
    p = load_puzzle(f)
    assert p.name == "tiny" and p.clues == ((2, None), (None, 2))


def test_as_puzzle_accepts_lists_and_text():
    assert as_puzzle([[1, None]]) == as_puzzle("1.")


def test_grid_topology_counts():
    g = grid_for(10, 10)
    assert g.num_edges == 220 == len(all_edge_keys(10, 10))
    assert g.num_vertices == 121 and g.num_cells == 100
    assert sorted(len(es) for es in g.vertex_edges)[:4] == [2, 2, 2, 2]  # corners
    assert all(len(es) == 4 for es in g.cell_edges)
    assert all(len(cs) in (1, 2) for cs in g.edge_cells)
    # every cell edge really borders that cell
    for cid, es in enumerate(g.cell_edges):
        r, c = divmod(cid, g.cols)
        assert {g.keys[e] for e in es} == set(cell_edge_keys(r, c))


def test_find_loops_splits_components():
    other = frozenset(cell_edge_keys(2, 2))
    assert find_loops(SQUARE) == [sorted(SQUARE)]
    loops = find_loops(SQUARE | other)
    assert len(loops) == 2 and set(map(frozenset, loops)) == {SQUARE, other}
    assert find_loops([]) == []
    g = grid_for(3, 3)
    assert count_components(g, [g.index[k] for k in SQUARE | other]) == 2


def test_check_solution_accepts_valid_loop():
    assert is_solution("3", SQUARE) is False  # clue 3 but 4 edges
    assert check_solution(".", SQUARE).ok
    assert check_solution([[None]], SQUARE)


def test_check_solution_reports_each_problem():
    p = Puzzle.from_clues([[None] * 3 for _ in range(3)])
    assert "no edges drawn" in check_solution(p, []).errors
    two = SQUARE | frozenset(cell_edge_keys(2, 2))
    assert any("2 separate" in e for e in check_solution(p, two).errors)
    branch = SQUARE | {("H", 0, 1)}
    assert any("degree 3" in e for e in check_solution(p, branch).errors)
    assert any("outside" in e for e in check_solution(p, {("H", 9, 9)}).errors)
    clued = Puzzle.from_clues([[2, None], [None, None]])
    assert any("clue 2" in e for e in check_solution(clued, SQUARE).errors)


def test_render_ascii():
    out = render_ascii("1", SQUARE)
    assert out == "+---+\n| 1 |\n+---+"
    assert render_ascii(".", crossed={("H", 0, 0)}).splitlines()[0] == "+ x +"


@pytest.mark.parametrize("seed", range(20))
def test_random_puzzle_solution_is_valid(seed):
    p, loop = random_puzzle(6, 5, seed=seed, keep=0.5)
    assert (p.rows, p.cols) == (6, 5)
    assert check_solution(p, loop).ok

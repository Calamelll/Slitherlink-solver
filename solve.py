"""Command line: solve one puzzle file and print the answer.

    python solve.py puzzles/samples/7x7_a.txt
    python solve.py puzzles/samples/5x5_a.txt --solver dfs
    python solve.py puzzles/samples/7x7_a.txt --level prop --heuristic static
    python solve.py puzzles/samples/10x10_s1.txt --solver z3 --cut one
    python solve.py puzzles/samples/7x7_s1.txt --solver sa --seed 1
"""
import argparse
import json

from core.checker import check_solution
from core.grid import load_puzzle, render_ascii
from solvers import get_solver, solver_names


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("puzzle", help="puzzle .txt file")
    ap.add_argument("--solver", default="csp", choices=solver_names())
    ap.add_argument("--timeout", type=float, default=60.0)
    ap.add_argument("--level", choices=["bt", "fc", "prop", "full"], help="csp inference level")
    ap.add_argument("--heuristic", choices=["static", "mrv"], help="csp variable ordering")
    ap.add_argument("--check", choices=["partial", "leaf"], help="dfs checking mode")
    ap.add_argument("--cut", choices=["all", "one", "naive"], help="z3 sub-loop cut")
    ap.add_argument("--move", choices=["cell", "edge"], help="sa neighbourhood")
    ap.add_argument("--seed", type=int, help="sa random seed")
    args = ap.parse_args()

    puzzle = load_puzzle(args.puzzle)
    options = {k: v for k, v in (("level", args.level), ("heuristic", args.heuristic),
                                 ("check", args.check), ("cut", args.cut),
                                 ("move", args.move), ("seed", args.seed)) if v is not None}
    result = get_solver(args.solver)(puzzle, timeout=args.timeout, **options)

    print(render_ascii(puzzle, result.edges or ()))
    print()
    print(json.dumps(result.as_row(), ensure_ascii=False))
    if result.edges is not None:
        check = check_solution(puzzle, result.edges)
        print("check:", "OK" if check else "; ".join(check.errors))


if __name__ == "__main__":
    main()

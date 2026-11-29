"""Show lazy loop elimination round by round (for the 4:30-6:30 part of the video).

    python -m experiments.z3_demo puzzles/samples/10x10_s1.txt
    python -m experiments.z3_demo puzzles/7x7/hard_01.txt --cut one
    python -m experiments.z3_demo puzzles/10x10/hard_01.txt --gif results/anim/z3_10x10.gif

Prints every model z3 returns: the drawn edges, how many separate loops it has, and
which loops get cut before the next call. The last one is the answer.
"""
from __future__ import annotations

import argparse

from core.grid import load_puzzle, render_ascii
from solvers import z3_solver


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("puzzle")
    ap.add_argument("--cut", default="all", choices=z3_solver.CUTS)
    ap.add_argument("--timeout", type=float, default=60.0)
    ap.add_argument("--gif", help="also save an animation (.gif/.mp4) with viz.animate.animate_loop_cuts")
    ap.add_argument("--quiet", action="store_true", help="skip the text boards")
    args = ap.parse_args(argv)

    p = load_puzzle(args.puzzle)
    res = z3_solver.solve(p, cut=args.cut, timeout=args.timeout, record=True)
    for i, loops in enumerate([] if args.quiet else res.stats["history"], 1):
        edges = [e for loop in loops for e in loop]
        sizes = ", ".join(str(len(lp)) for lp in sorted(loops, key=len))
        print(f"=== round {i}: {len(loops)} loop(s), edges per loop: {sizes}")
        print(render_ascii(p, edges))
        if len(loops) > 1:
            n = len(loops) if args.cut != "one" else 1
            print(f"-> add {n} cut(s), ask z3 again\n")
    print(f"\n{res.status} in {res.time:.3f}s · {res.stats['rounds']} z3 calls · "
          f"{res.stats['cuts']} cuts")
    if args.gif and res.stats["history"]:
        from viz.animate import animate_loop_cuts
        print("wrote", animate_loop_cuts(p, res.stats["history"], args.gif))


if __name__ == "__main__":
    main()

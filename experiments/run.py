"""Run solvers on a puzzle set and write one CSV row per (puzzle, solver, repeat).

    python -m experiments.run                                   # default line-up, puzzles/<R>x<C>/
    python -m experiments.run --solvers z3 csp sa --timeout 30
    python -m experiments.run --solvers "csp:level=prop" "z3:cut=one" "sa:move=edge"
    python -m experiments.run --puzzles "puzzles/10x10/hard_*.txt" --out results/hard10.csv
    python -m experiments.run --quick                           # 5x5 + 7x7 only, short timeout

A solver spec is name[:key=value,key=value]; values are parsed as int/float/bool
when possible. Each run happens in a separate process (--jobs N runs N at once;
keep 1 when you want clean timings) and is killed if it overruns its own
timeout by more than --grace seconds, so a stuck solver can't hang the batch.

Columns: puzzle, size, rows, cols, level, clues, spec, solver, repeat, status, correct,
matches_known, time, nodes, backtracks, plus every key of SolveResult.stats.
`correct` = core.checker.check_solution on the returned edges. `matches_known` =
same as an answer stored in the file as `# solution: H,0,1 V,2,3 ...` (blank if none).
"""
from __future__ import annotations

import argparse
import csv
import glob
import multiprocessing as mp
import re
import sys
import time
from pathlib import Path

from core.checker import check_solution
from core.grid import load_puzzle

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_SOLVERS = [
    "dfs",
    "csp:level=bt", "csp:level=fc", "csp:level=prop", "csp:level=full",
    "z3", "z3:cut=one",
    "sa", "sa:move=edge",
]
# SA has no proof of failure, so it gets a shorter budget by default (see --sa-timeout)
FIXED_COLUMNS = ["puzzle", "size", "rows", "cols", "level", "clues", "spec", "solver", "repeat",
                 "status", "correct", "matches_known", "time", "nodes", "backtracks"]


# ---------------------------------------------------------------- helpers

def parse_value(v: str):
    if v.lower() in ("true", "false"):
        return v.lower() == "true"
    for cast in (int, float):
        try:
            return cast(v)
        except ValueError:
            pass
    return v


def parse_spec(spec: str):
    name, _, opts = spec.partition(":")
    options = {}
    for part in filter(None, opts.split(",")):
        k, _, v = part.partition("=")
        options[k.strip()] = parse_value(v.strip())
    return name.strip(), options


def known_solution(path: Path):
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# solution:"):
            return frozenset((d, int(r), int(c)) for d, r, c in
                             (tok.split(",") for tok in line.split(":", 1)[1].split()))
    return None


def puzzle_level(path: Path) -> str:
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# difficulty:"):
            return line.split(":", 1)[1].strip()
    m = re.match(r"(easy|normal|medium|hard|tricky|unreasonable)", path.stem.lower())
    return m.group(1) if m else ""


# ---------------------------------------------------------------- one run (child process)

def _child(path: str, spec: str, timeout: float, repeat: int, queue):
    try:
        queue.put(_run_one(Path(path), spec, timeout, repeat))
    except BaseException as exc:  # report, don't crash the batch
        queue.put({"status": "error", "error": f"{type(exc).__name__}: {exc}"})


def _run_one(path: Path, spec: str, timeout: float, repeat: int) -> dict:
    from solvers import get_solver

    name, options = parse_spec(spec)
    if name == "sa" and "seed" not in options:
        options["seed"] = repeat
    p = load_puzzle(path)
    res = get_solver(name)(p, timeout=timeout, **options)
    row = res.as_row()
    row.pop("history", None)
    if res.edges is not None:
        row["correct"] = check_solution(p, res.edges).ok
        known = known_solution(path)
        row["matches_known"] = "" if known is None else res.edges == known
    else:
        row["correct"], row["matches_known"] = "", ""
    return row


def run_isolated(path: Path, spec: str, timeout: float, repeat: int, grace: float) -> dict:
    ctx = mp.get_context("spawn")
    queue = ctx.Queue()
    proc = ctx.Process(target=_child, args=(str(path), spec, timeout, repeat, queue), daemon=True)
    t = time.perf_counter()
    proc.start()
    try:
        row = queue.get(timeout=timeout + grace)
    except Exception:
        row = {"status": "timeout", "time": round(time.perf_counter() - t, 6), "killed": True}
    proc.join(1)
    if proc.is_alive():
        proc.kill()
    return row


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--puzzles", default=str(ROOT / "puzzles" / "*x*" / "*.txt"),
                    help="glob of puzzle files (quote it)")
    ap.add_argument("--solvers", nargs="+", default=DEFAULT_SOLVERS)
    ap.add_argument("--timeout", type=float, default=60.0)
    ap.add_argument("--sa-timeout", type=float, default=20.0)
    ap.add_argument("--max-size", type=int, default=None,
                    help="skip puzzles with more rows/cols than this")
    ap.add_argument("--skip", nargs="*", default=["dfs@10", "csp:level=bt@10", "csp:level=fc@10"],
                    help="spec@N: skip that solver on grids >= N (they only time out). '--skip' alone = none")
    ap.add_argument("--repeat", type=int, default=1, help="SA uses repeat index as seed")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--grace", type=float, default=15.0)
    ap.add_argument("--quick", action="store_true", help="max-size 7, timeout 10s")
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "results.csv")
    args = ap.parse_args(argv)
    if args.quick:
        args.max_size, args.timeout, args.sa_timeout = 7, 10.0, 10.0

    paths = sorted(Path(p) for p in glob.glob(args.puzzles, recursive=True))
    puzzles = []
    for path in paths:
        p = load_puzzle(path)
        if args.max_size and max(p.rows, p.cols) > args.max_size:
            continue
        clues = sum(k is not None for row in p.clues for k in row)
        puzzles.append((path, p, clues))
    if not puzzles:
        sys.exit(f"no puzzles match {args.puzzles}")
    skip = {}
    for s in args.skip:
        spec, _, n = s.rpartition("@")
        skip[spec] = int(n)

    jobs = []
    for path, p, clues in puzzles:
        for spec in args.solvers:
            if spec in skip and max(p.rows, p.cols) >= skip[spec]:
                continue
            reps = args.repeat if parse_spec(spec)[0] == "sa" else 1
            t = args.sa_timeout if parse_spec(spec)[0] == "sa" else args.timeout
            for rep in range(reps):
                base = {"puzzle": f"{path.parent.name}/{path.stem}", "size": f"{p.rows}x{p.cols}", "rows": p.rows,
                        "cols": p.cols, "level": puzzle_level(path), "clues": clues,
                        "spec": spec, "repeat": rep}
                jobs.append((base, path, spec, t, rep))
    print(f"{len(puzzles)} puzzles, {len(jobs)} runs -> {args.out}", flush=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    rows = []

    def record(base, row):
        full = {**base, **row}
        full.setdefault("solver", base["spec"])
        rows.append(full)
        print(f"[{len(rows):4}/{len(jobs)}] {full['size']:>5} {full['puzzle']:<16} {full['spec']:<16} "
              f"{full.get('status', '?'):<8} {float(full.get('time', 0) or 0):8.3f}s  nodes={full.get('nodes', '')}",
              flush=True)
        if len(rows) % 10 == 0 or len(rows) == len(jobs):
            write_csv(args.out, rows)

    if args.jobs <= 1:
        for base, path, spec, t, rep in jobs:
            record(base, run_isolated(path, spec, t, rep, args.grace))
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(args.jobs) as ex:
            futs = [(base, ex.submit(run_isolated, path, spec, t, rep, args.grace))
                    for base, path, spec, t, rep in jobs]
            for base, f in futs:
                record(base, f.result())
    write_csv(args.out, rows)
    print(f"wrote {args.out}")


def write_csv(path: Path, rows: list):
    extra = sorted({k for r in rows for k in r} - set(FIXED_COLUMNS))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIXED_COLUMNS + extra, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()

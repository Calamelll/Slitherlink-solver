"""Build the benchmark puzzle set and its index.

    python -m tools.dataset generate --sizes 5 7 10 --count 10
    python -m tools.dataset import-loopy ids.txt        # one Loopy game ID per line
    python -m tools.dataset index                       # rebuild puzzles/index.csv

Files go to puzzles/<R>x<C>/<difficulty>_<NN>.txt (imported from Loopy:
loopy_<difficulty>_<NN>.txt) with a metadata header:
    # source: generator seed=... | loopy
    # difficulty: easy | hard | normal | tricky
    # loopy: <game ID, playable in the real Loopy game>
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

from core.generate import unique_puzzle
from core.grid import Puzzle, load_puzzle
from core.loopy import loopy_difficulty, parse_loopy_id, to_loopy_id

ROOT = Path(__file__).resolve().parent.parent / "puzzles"
SKIP_DIRS = {"samples"}  # test fixtures, not benchmark puzzles


def read_metadata(path: Path) -> dict:
    meta = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") and ":" in line:
            key, value = line[1:].split(":", 1)
            meta[key.strip()] = value.strip()
    return meta


def write_puzzle(puzzle: Puzzle, difficulty: str, source: str, root: Path = ROOT,
                 prefix: str = "", loopy_id: str = None) -> Path:
    folder = root / f"{puzzle.rows}x{puzzle.cols}"
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"{prefix}{difficulty}"
    n = len(list(folder.glob(f"{stem}_*.txt"))) + 1
    path = folder / f"{stem}_{n:02d}.txt"
    header = (f"# source: {source}\n# difficulty: {difficulty}\n"
              f"# loopy: {loopy_id or to_loopy_id(puzzle)}\n")
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(header + puzzle.to_text() + "\n")
    return path


def generate(sizes, count, difficulties, seed0, root=ROOT):
    for n in sizes:
        for diff in difficulties:
            for i in range(count):
                seed = seed0 + 1000 * n + i
                t = time.perf_counter()
                puzzle, _ = unique_puzzle(n, n, seed=seed, easy=(diff == "easy"))
                path = write_puzzle(puzzle, diff, f"generator seed={seed}", root)
                print(f"{path.relative_to(root.parent)}  {time.perf_counter() - t:.1f}s", flush=True)


def import_loopy(lines, root=ROOT):
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        puzzle = parse_loopy_id(line)
        path = write_puzzle(puzzle, loopy_difficulty(line) or "unknown", "loopy", root,
                            prefix="loopy_", loopy_id=line)
        print(path.relative_to(root.parent))


def build_index(root=ROOT) -> Path:
    rows = []
    for path in sorted(root.glob("*/*.txt")):
        if path.parent.name in SKIP_DIRS:
            continue
        p, meta = load_puzzle(path), read_metadata(path)
        rows.append({"file": path.relative_to(root).as_posix(), "rows": p.rows, "cols": p.cols,
                     "difficulty": meta.get("difficulty", ""), "source": meta.get("source", ""),
                     "clues": sum(k is not None for row in p.clues for k in row),
                     "loopy": meta.get("loopy", "")})
    out = root / "index.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["file", "rows", "cols", "difficulty", "source",
                                               "clues", "loopy"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"{out}: {len(rows)} puzzles")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--sizes", type=int, nargs="+", default=[5, 7, 10])
    g.add_argument("--count", type=int, default=10)
    g.add_argument("--difficulties", nargs="+", default=["easy", "hard"], choices=["easy", "hard"])
    g.add_argument("--seed", type=int, default=0)
    i = sub.add_parser("import-loopy")
    i.add_argument("file", nargs="?", help="file of game IDs (default: stdin)")
    sub.add_parser("index")
    args = ap.parse_args()

    if args.cmd == "generate":
        generate(args.sizes, args.count, args.difficulties, args.seed)
    elif args.cmd == "import-loopy":
        src = open(args.file, encoding="utf-8") if args.file else sys.stdin
        import_loopy(src)
    if args.cmd in ("generate", "import-loopy", "index"):
        build_index()


if __name__ == "__main__":
    main()

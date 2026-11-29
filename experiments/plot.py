"""Graphs + summary table from experiments/run.py output.

    python -m experiments.plot                         # results/results.csv -> results/*.png
    python -m experiments.plot results/loopy.csv --out results/loopy

Figures
    time_vs_size.png    median time per solver vs grid size (log y); timeouts count as
                        the timeout value, so a flat line at the top = never solved
    nodes.png           median nodes: DFS vs CSP levels (log y), the propagation ablation
    success_rate.png    % of puzzles solved per solver per size
    z3_rounds.png       how many z3 calls (sub-loop rounds) were needed, cut=all vs cut=one
    sa_cost.png         SA: best cost reached on unsolved runs, and why (clues/loops)
summary.md              the same numbers as a markdown table (paste into slides/README)
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

# hue = solver family (DFS / CSP / z3 / SA); CSP levels are a light->dark ramp of one hue
# (ordinal: more inference = darker); a variant of a family is the same hue, dashed.
# Colour follows the solver, never its rank, so every figure uses the same mapping.
FAMILY_STYLE = {
    "dfs": ("#f47230", "-"),
    "csp:level=bt": ("#84b9f3", "-"), "csp:level=fc": ("#519ced", "-"),
    "csp:level=prop": ("#2370cd", "-"), "csp:level=full": ("#0f4a96", "-"), "csp": ("#0f4a96", "-"),
    "z3": ("#00b894", "-"), "z3:cut=one": ("#00b894", "--"), "z3:cut=naive": ("#00b894", ":"),
    "sa": ("#6a4ce2", "-"), "sa:move=edge": ("#6a4ce2", "--"),
}
FALLBACK = ["#f2a600", "#ee7fac", "#008a17", "#ec4647"]
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
ORDER = ["dfs", "csp:level=bt", "csp:level=fc", "csp:level=prop", "csp:level=full", "csp",
         "z3", "z3:cut=one", "z3:cut=naive", "sa", "sa:move=edge"]
LABEL = {"dfs": "DFS", "csp:level=bt": "CSP bt", "csp:level=fc": "CSP fc",
         "csp:level=prop": "CSP prop", "csp:level=full": "CSP full", "csp": "CSP full",
         "z3": "z3 (cut all)", "z3:cut=one": "z3 (cut one)", "z3:cut=naive": "z3 (naive cut)",
         "sa": "SA cell-flip", "sa:move=edge": "SA edge-flip"}


def style():
    plt.rcParams.update({
        "figure.dpi": 130, "savefig.dpi": 160, "font.size": 10,
        "axes.edgecolor": GRID, "axes.labelcolor": INK2, "axes.titlecolor": INK,
        "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True, "grid.color": GRID,
        "grid.linewidth": 0.8, "axes.axisbelow": True, "axes.spines.top": False,
        "axes.spines.right": False, "legend.frameon": False, "legend.labelcolor": INK,
    })


def load(path: Path) -> list:
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["rows"] = int(r["rows"])
        r["time"] = float(r["time"] or 0)
        r["nodes"] = int(r["nodes"]) if r.get("nodes") not in ("", None) else None
        r["ok"] = r["status"] == "solved" and r["correct"] == "True"
    return rows


def specs_in(rows):
    seen = list(dict.fromkeys(r["spec"] for r in rows))
    return sorted(seen, key=lambda s: ORDER.index(s) if s in ORDER else len(ORDER))


def colors(specs):
    """spec -> (colour, linestyle). Unknown specs take the spare slots in order."""
    out, spare = {}, iter(FALLBACK)
    for s in specs:
        out[s] = FAMILY_STYLE.get(s) or (next(spare, "#666666"), "-")
    return out


def bar(ax, x, v, w, style, label=None):
    c, ls = style
    ax.bar(x, v, width=w * 0.9, color=c if ls == "-" else "white", edgecolor=c if ls != "-" else "white",
           hatch="////" if ls != "-" else None, linewidth=1.2 if ls != "-" else 1, label=label)


def by(rows, *keys):
    out = defaultdict(list)
    for r in rows:
        out[tuple(r[k] for k in keys)].append(r)
    return out


def finish(fig, ax, path, legend=True):
    if legend:
        ax.legend(loc="upper left", bbox_to_anchor=(1.0, 1.0))
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    print("wrote", path)


# ---------------------------------------------------------------- figures

def plot_time(rows, specs, col, out):
    sizes = sorted({r["rows"] for r in rows})
    groups = by(rows, "spec", "rows")
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    for s in specs:
        xs, ys = [], []
        for n in sizes:
            g = groups.get((s, n))
            if g:
                xs.append(n)
                ys.append(max(median(r["time"] for r in g), 1e-4))
        if xs:
            ax.plot(xs, ys, marker="o", ms=5, lw=2, color=col[s][0], ls=col[s][1], label=LABEL.get(s, s))
    ax.set_yscale("log")
    ax.set_xticks(sizes, [f"{n}×{n}" for n in sizes])
    ax.set_xlabel("grid size")
    ax.set_ylabel("median time (s, log)")
    ax.set_title("Time to solve vs grid size (timeouts count as the time limit)")
    finish(fig, ax, out / "time_vs_size.png")


def plot_nodes(rows, specs, col, out):
    want = [s for s in specs if s.startswith(("dfs", "csp"))]
    if not want:
        return
    sizes = sorted({r["rows"] for r in rows})
    groups = by(rows, "spec", "rows")
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    w = 0.8 / len(want)
    for i, s in enumerate(want):
        for j, n in enumerate(sizes):
            g = [r for r in groups.get((s, n), []) if r["nodes"] is not None]
            if not g:
                continue
            v = max(median(r["nodes"] for r in g), 1)
            timed_out = sum(not r["ok"] for r in g)
            x = j - 0.4 + w * (i + 0.5)
            bar(ax, x, v, w, col[s], LABEL.get(s, s) if j == 0 else None)
            if timed_out:
                ax.text(x, v * 1.15, f"{timed_out} t/o", ha="center", va="bottom", fontsize=7, color=INK2)
    ax.set_yscale("log")
    ax.set_xticks(range(len(sizes)), [f"{n}×{n}" for n in sizes])
    ax.set_ylabel("median search nodes (log)")
    ax.set_title("Search nodes: DFS vs CSP inference levels  (n t/o = runs that hit the limit;\n"
                 "their bar is the nodes reached before stopping)")
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles, labels, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    finish(fig, ax, out / "nodes.png", legend=False)


def plot_success(rows, specs, col, out):
    sizes = sorted({r["rows"] for r in rows})
    groups = by(rows, "spec", "rows")
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    w = 0.8 / len(specs)
    for i, s in enumerate(specs):
        for j, n in enumerate(sizes):
            g = groups.get((s, n))
            if not g:
                continue
            rate = 100 * sum(r["ok"] for r in g) / len(g)
            bar(ax, j - 0.4 + w * (i + 0.5), max(rate, 0.8), w, col[s], LABEL.get(s, s) if j == 0 else None)
    ax.set_ylim(0, 105)
    ax.set_xticks(range(len(sizes)), [f"{n}×{n}" for n in sizes])
    ax.set_ylabel("% puzzles solved")
    ax.set_title("Success rate within the time limit")
    finish(fig, ax, out / "success_rate.png")


def plot_z3(rows, specs, col, out):
    z = [s for s in specs if s.startswith("z3")]
    if not z:
        return
    sizes = sorted({r["rows"] for r in rows})
    groups = by(rows, "spec", "rows")
    fig, ax = plt.subplots(figsize=(7.5, 4.0))
    w = 0.8 / len(z)
    for i, s in enumerate(z):
        for j, n in enumerate(sizes):
            g = [int(r["rounds"]) for r in groups.get((s, n), []) if r.get("rounds")]
            if not g:
                continue
            x = j - 0.4 + w * (i + 0.5)
            bar(ax, x, median(g), w, col[s], LABEL.get(s, s) if j == 0 else None)
            ax.plot([x, x], [min(g), max(g)], color=INK2, lw=1)
    ax.set_xticks(range(len(sizes)), [f"{n}×{n}" for n in sizes])
    ax.set_ylabel("z3 calls until one loop (median, range)")
    ax.set_title("Lazy loop elimination: rounds needed")
    finish(fig, ax, out / "z3_rounds.png")


def plot_sa(rows, specs, col, out):
    s_specs = [s for s in specs if s.startswith("sa")]
    if not s_specs:
        return
    fig, ax = plt.subplots(figsize=(7.5, 4.0))
    sizes = sorted({r["rows"] for r in rows})
    groups = by(rows, "spec", "rows")
    w = 0.8 / len(s_specs)
    for i, s in enumerate(s_specs):
        for j, n in enumerate(sizes):
            g = [r for r in groups.get((s, n), []) if r.get("best_cost") not in ("", None)]
            if not g:
                continue
            costs = [float(r["best_cost"]) for r in g]
            multi = sum(int(r["best_loops"] or 0) > 1 for r in g)
            x = j - 0.4 + w * (i + 0.5)
            bar(ax, x, median(costs), w, col[s], LABEL.get(s, s) if j == 0 else None)
            ax.plot([x, x], [min(costs), max(costs)], color=INK2, lw=1)
            fails = sum(float(r["best_cost"]) > 0 for r in g)
            ax.text(x, max(costs) + 0.3, f"{fails}/{len(g)} fail" + (f"\n{multi} multi-loop" if multi else ""),
                    ha="center", fontsize=7, color=INK2)
    ax.set_xticks(range(len(sizes)), [f"{n}×{n}" for n in sizes])
    ax.set_ylim(0, ax.get_ylim()[1] * 1.15)
    ax.set_ylabel("best cost reached (0 = solved)")
    ax.set_title("Simulated Annealing: best cost reached (median, range; 0 = solved)")
    finish(fig, ax, out / "sa_cost.png")


def summary(rows, specs, out):
    sizes = sorted({r["rows"] for r in rows})
    groups = by(rows, "spec", "rows")
    lines = ["| solver | " + " | ".join(f"{n}×{n} solved" for n in sizes) + " | "
             + " | ".join(f"{n}×{n} median time*" for n in sizes) + " |",
             "|---|" + "---|" * (2 * len(sizes))]
    for s in specs:
        solved, times = [], []
        for n in sizes:
            g = groups.get((s, n))
            if not g:
                solved.append("–")
                times.append("–")
                continue
            ok = [r for r in g if r["ok"]]
            solved.append(f"{len(ok)}/{len(g)}")
            times.append(f"{median(r['time'] for r in ok):.3f}s" if ok else "timeout")
        lines.append(f"| {LABEL.get(s, s)} | " + " | ".join(solved) + " | " + " | ".join(times) + " |")
    wrong = [r for r in rows if r["status"] == "solved" and r["correct"] != "True"]
    unsat = [r for r in rows if r["status"] == "unsat"]
    lines += ["", "\\* median over solved runs only", "", f"wrong answers: {len(wrong)} · unsat answers: {len(unsat)} "
                  "(every dataset puzzle has exactly one answer, so both should be 0)"]
    text = "\n".join(lines) + "\n"
    (out / "summary.md").write_text(text, encoding="utf-8")
    print(text)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", nargs="?", type=Path, default=ROOT / "results" / "results.csv")
    ap.add_argument("--out", type=Path, default=None, help="folder for figures (default: next to csv)")
    args = ap.parse_args(argv)
    out = args.out or args.csv.parent
    out.mkdir(parents=True, exist_ok=True)
    style()
    rows = load(args.csv)
    specs = specs_in(rows)
    col = colors(specs)
    plot_time(rows, specs, col, out)
    plot_nodes(rows, specs, col, out)
    plot_success(rows, specs, col, out)
    plot_z3(rows, specs, col, out)
    plot_sa(rows, specs, col, out)
    summary(rows, specs, out)


if __name__ == "__main__":
    main()

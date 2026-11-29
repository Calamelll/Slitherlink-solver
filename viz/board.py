"""Draw Slitherlink boards with matplotlib.

    python -m viz.board puzzles/7x7/hard_01.txt --solver csp --out results/board.png

Colors (checked with a colorblind-safety validator; undo is also dashed so it never
relies on color alone):
    decide = blue, infer = aqua, undo = red dashed, final loop = ink, x = known empty
"""
from __future__ import annotations

import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402

from core.grid import PuzzleLike, all_edge_keys, as_puzzle, edge_dots  # noqa: E402

INK = "#191919"
MUTED = "#666666"
SURFACE = "#ffffff"
CROSS = "#9c9c9c"
KIND_COLORS = {"decide": "#257de0", "infer": "#00b894", "undo": "#ec4647", "solved": INK}
# fixed categorical order for coloring separate loops (e.g. z3 sub-loops)
LOOP_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
OTHER = "#9c9c9c"


def _segment(key):
    (r1, c1), (r2, c2) = edge_dots(key)
    return [(c1, r1), (c2, r2)]


def _midpoint(key):
    (r1, c1), (r2, c2) = edge_dots(key)
    return (c1 + c2) / 2, (r1 + r2) / 2


class BoardArtist:
    """A board on an Axes whose edges can be restyled quickly (used per animation frame)."""

    def __init__(self, ax, puzzle: PuzzleLike, title: str = None):
        self.ax, self.p = ax, as_puzzle(puzzle)
        p = self.p
        self.keys = all_edge_keys(p.rows, p.cols)
        self.pos = {k: i for i, k in enumerate(self.keys)}

        ax.set_xlim(-0.6, p.cols + 0.6)
        ax.set_ylim(p.rows + 0.6, -0.6)  # row 0 at the top
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_facecolor(SURFACE)

        # size marks relative to the cell size in points
        fig_w_pt = ax.figure.get_size_inches()[0] * 72 * ax.get_position().width
        cell = fig_w_pt / (p.cols + 1.2)
        self.lw = max(1.5, cell * 0.11)

        self.lines = LineCollection([_segment(k) for k in self.keys], linewidths=0,
                                    capstyle="round", zorder=2)
        ax.add_collection(self.lines)
        self.crosses = ax.scatter([], [], marker="x", s=(cell * 0.18) ** 2,
                                  linewidths=max(0.8, cell * 0.03), zorder=2)
        ax.scatter([c for r in range(p.rows + 1) for c in range(p.cols + 1)],
                   [r for r in range(p.rows + 1) for c in range(p.cols + 1)],
                   s=(cell * 0.09) ** 2, color=INK, zorder=3)
        for r, row in enumerate(p.clues):
            for c, k in enumerate(row):
                if k is not None:
                    ax.text(c + 0.5, r + 0.5, str(k), ha="center", va="center",
                            fontsize=cell * 0.42, color=INK, zorder=1)
        self.title = ax.set_title(title or "", color=INK, fontsize=12, loc="left")

    def show(self, drawn: dict = None, crossed: dict = None, flash=()):
        """drawn / crossed map edge key -> color; flash = edges drawn red dashed (undo)."""
        drawn, crossed = drawn or {}, crossed or {}
        n = len(self.keys)
        colors, widths, styles = [SURFACE] * n, [0.0] * n, ["solid"] * n
        for k, color in drawn.items():
            i = self.pos[k]
            colors[i], widths[i] = color, self.lw
        for k in flash:
            i = self.pos[k]
            colors[i], widths[i], styles[i] = KIND_COLORS["undo"], self.lw * 0.8, (0, (1.5, 1.2))
        self.lines.set_color(colors)
        self.lines.set_linewidths(widths)
        self.lines.set_linestyles(styles)
        if crossed:
            self.crosses.set_offsets([_midpoint(k) for k in crossed])
            self.crosses.set_color(list(crossed.values()))
        else:
            self.crosses.set_offsets([[float("nan"), float("nan")]])

    def show_solution(self, edges, color=INK):
        self.show({k: color for k in edges})

    def show_loops(self, components):
        """Color each loop (list of edge keys) in fixed categorical order; extras are gray."""
        drawn = {}
        for i, comp in enumerate(components):
            color = LOOP_COLORS[i] if i < len(LOOP_COLORS) else OTHER
            drawn.update({k: color for k in comp})
        self.show(drawn)


def figure_for(puzzle: PuzzleLike, panels: int = 1, size: float = 4.5):
    p = as_puzzle(puzzle)
    h = size * (p.rows + 1.2) / (p.cols + 1.2) + 0.6
    fig, axes = plt.subplots(1, panels, figsize=(size * panels, h), facecolor=SURFACE, squeeze=False)
    return fig, list(axes[0])


def save_board(puzzle: PuzzleLike, path, edges=(), title: str = None, loops=None):
    """Save a PNG/SVG/PDF of the puzzle, its solution `edges`, or colored `loops`."""
    fig, (ax,) = figure_for(puzzle)
    board = BoardArtist(ax, puzzle, title)
    if loops is not None:
        board.show_loops(loops)
    else:
        board.show_solution(edges)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return path


def main():
    from core.grid import load_puzzle
    from solvers import get_solver, solver_names

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("puzzle")
    ap.add_argument("--solver", choices=solver_names(), help="solve and draw the answer")
    ap.add_argument("--out", default="board.png")
    args = ap.parse_args()
    p = load_puzzle(args.puzzle)
    edges, title = (), p.name
    if args.solver:
        res = get_solver(args.solver)(p)
        edges, title = res.edges or (), f"{p.name} · {res.solver} · {res.status}"
    print(save_board(p, args.out, edges, title))


if __name__ == "__main__":
    main()

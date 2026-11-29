"""Animate solvers drawing and backtracking, side by side on the same puzzle.

    python -m viz.animate puzzles/7x7/hard_01.txt --solvers dfs csp --out results/dfs_vs_csp.gif
    python -m viz.animate puzzles/7x7/hard_01.txt --solvers csp:level=prop csp:level=full
    python -m viz.animate puzzles/5x5/easy_01.txt --solvers csp --speed 1 --out results/csp.mp4

All panels replay at the same speed (events per frame), so a solver that needs more
steps visibly keeps going after the other has finished. A solver that has not
finished when the video ends is shown as "still searching".
.gif works out of the box; .mp4 needs ffmpeg (pip install imageio-ffmpeg).
"""
from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, field

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import animation  # noqa: E402

from core.grid import PuzzleLike, as_puzzle  # noqa: E402
from core.result import DECIDE, INFER, UNDO, SolveResult  # noqa: E402
from viz.board import INK, KIND_COLORS, MUTED, SURFACE, BoardArtist, figure_for  # noqa: E402


@dataclass
class Trace:
    label: str
    events: list = field(default_factory=list)  # (kind, edge, value)
    result: SolveResult = None


def record(puzzle: PuzzleLike, solver: str = "csp", label: str = None, node_limit: int = 200_000,
           timeout: float = 60.0, **options) -> Trace:
    """Run a solver and keep every on_step event. node_limit keeps DFS traces bounded."""
    from solvers import get_solver

    trace = Trace(label)
    trace.result = get_solver(solver)(as_puzzle(puzzle), timeout=timeout, node_limit=node_limit,
                                      on_step=lambda k, e, v: trace.events.append((k, e, v)),
                                      **options)
    trace.label = label or trace.result.solver
    return trace


class _Replay:
    """Replays a trace step by step and keeps the board state."""

    def __init__(self, trace: Trace):
        self.t, self.i = trace, 0
        self.state = {}  # edge -> (value, kind)
        self.nodes = self.undos = 0

    @property
    def done(self):
        return self.i >= len(self.t.events)

    def advance(self, n):
        flash = set()
        for kind, edge, value in self.t.events[self.i:self.i + n]:
            if kind == UNDO:
                self.state.pop(edge, None)
                self.undos += 1
                flash.add(edge)
            else:
                self.state[edge] = (value, kind)
                flash.discard(edge)
                if kind == DECIDE:
                    self.nodes += 1
        self.i = min(self.i + n, len(self.t.events))
        return flash

    def styles(self, final):
        drawn, crossed = {}, {}
        for edge, (value, kind) in self.state.items():
            if value:
                drawn[edge] = INK if final else KIND_COLORS[kind]
            elif not final:
                crossed[edge] = KIND_COLORS[kind]
        return drawn, crossed


def _status(rep: _Replay, ended: bool) -> str:
    res = rep.t.result
    counts = f"nodes {rep.nodes:,}   undone {rep.undos:,} edges"
    if not rep.done:
        if not ended:
            return counts + "\nsearching…"
        if res.solved:
            return counts + f"\nstill searching… (solves after {res.nodes:,} nodes)"
        return counts + f"\nstill searching… (gave up after {res.nodes:,} nodes)"
    if res.solved:
        return f"nodes {res.nodes:,}   inferred {sum(k == INFER for k, _, _ in rep.t.events):,}\n" \
               f"solved ✓  ({res.time * 1000:.1f} ms real time)"
    if res.status == "timeout":
        return counts + f"\ngave up ({res.stats.get('stopped_by', 'limit')})"
    return counts + "\nno solution"


def animate(traces, puzzle: PuzzleLike, out: str, speed: int = None, max_frames: int = 400,
            fps: int = 20, hold_seconds: float = 2.5, size: float = 4.5) -> str:
    """Render traces side by side to .gif or .mp4. Returns the output path."""
    p = as_puzzle(puzzle)
    lengths = [max(1, len(t.events)) for t in traces]
    if speed is None:  # the shortest trace takes about 3 seconds
        speed = max(1, math.ceil(min(lengths) / (fps * 3)))
    run_frames = min(max_frames, math.ceil(max(lengths) / speed))
    total = run_frames + int(hold_seconds * fps)

    fig, axes = figure_for(p, len(traces), size)
    fig.subplots_adjust(left=0.03, right=0.97, bottom=0.16, top=0.9, wspace=0.08)
    boards = [BoardArtist(ax, p, t.label) for ax, t in zip(axes, traces)]
    texts = [ax.text(0, 1.0, "", transform=ax.transAxes, va="top", ha="left", color=MUTED,
                     fontsize=10, family="monospace") for ax in axes]
    for ax, text in zip(axes, texts):
        text.set_position((0.0, -0.02))
    fig.text(0.01, 0.01, f"speed: {speed:,} step(s)/frame    "
             "blue = decided   aqua = inferred   red dashed = undone   x = empty",
             color=MUTED, fontsize=8)
    replays = [_Replay(t) for t in traces]

    def frame(f):
        ended = f >= run_frames - 1
        for rep, board, text in zip(replays, boards, texts):
            flash = rep.advance(speed) if f < run_frames else set()
            final = rep.done and rep.t.result.solved
            drawn, crossed = rep.styles(final)
            board.show(drawn, crossed, flash=() if final else flash)
            text.set_text(_status(rep, ended))
        return []

    anim = animation.FuncAnimation(fig, frame, frames=total, blit=False)
    anim.save(out, writer=_writer(out, fps), dpi=110,
              savefig_kwargs={"facecolor": SURFACE})
    plt.close(fig)
    return out


def animate_loop_cuts(puzzle: PuzzleLike, iterations, out: str, seconds_per_step: float = 1.2,
                      title: str = "z3 + lazy loop elimination", size: float = 4.5) -> str:
    """For the z3 section: one frame per solver iteration.

    iterations: list of candidate answers, each given as its list of loops
    (core.checker.find_loops(model_edges)). Each loop gets its own color; the last
    iteration should be the single-loop answer.
    """
    p = as_puzzle(puzzle)
    fig, (ax,) = figure_for(p, 1, size)
    fig.subplots_adjust(left=0.03, right=0.97, bottom=0.14, top=0.9)
    board = BoardArtist(ax, p, title)
    text = ax.text(0.0, -0.02, "", transform=ax.transAxes, va="top", color=MUTED,
                   fontsize=10, family="monospace")

    def frame(i):
        loops = iterations[i]
        if len(loops) == 1:
            board.show_solution(loops[0])
            text.set_text(f"iteration {i + 1}: 1 loop → solved ✓")
        else:
            board.show_loops(loops)
            text.set_text(f"iteration {i + 1}: {len(loops)} loops → forbid each, re-solve")
        return []

    fps = 10
    frames = [i for i in range(len(iterations)) for _ in range(max(1, round(seconds_per_step * fps)))]
    anim = animation.FuncAnimation(fig, lambda f: frame(frames[f]), frames=len(frames), blit=False)
    anim.save(out, writer=_writer(out, fps), dpi=110, savefig_kwargs={"facecolor": SURFACE})
    plt.close(fig)
    return out


def _writer(out: str, fps: int):
    if out.lower().endswith(".gif"):
        return animation.PillowWriter(fps=fps)
    try:
        import imageio_ffmpeg
        matplotlib.rcParams["animation.ffmpeg_path"] = imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        pass
    if not animation.FFMpegWriter.isAvailable():
        raise RuntimeError("mp4 needs ffmpeg: pip install imageio-ffmpeg, or save as .gif")
    return animation.FFMpegWriter(fps=fps, bitrate=3000)


def _parse_spec(spec: str):
    """'csp:level=prop,heuristic=static' -> ('csp', {'level': 'prop', 'heuristic': 'static'})"""
    name, _, opts = spec.partition(":")
    options = dict(kv.split("=", 1) for kv in opts.split(",") if kv)
    return name, options


def main():
    from core.grid import load_puzzle

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("puzzle")
    ap.add_argument("--solvers", nargs="+", default=["dfs", "csp"],
                    help="solver specs, e.g. dfs csp csp:level=prop,heuristic=static")
    ap.add_argument("--out", default="animation.gif")
    ap.add_argument("--speed", type=int, help="events per frame (default: auto)")
    ap.add_argument("--max-frames", type=int, default=400)
    ap.add_argument("--fps", type=int, default=20)
    ap.add_argument("--node-limit", type=int, default=200_000)
    args = ap.parse_args()

    p = load_puzzle(args.puzzle)
    traces = []
    for spec in args.solvers:
        name, options = _parse_spec(spec)
        t = record(p, name, node_limit=args.node_limit, **options)
        print(f"{spec}: {t.result.status}, {t.result.nodes:,} nodes, {len(t.events):,} events")
        traces.append(t)
    print(animate(traces, p, args.out, args.speed, args.max_frames, args.fps))


if __name__ == "__main__":
    main()

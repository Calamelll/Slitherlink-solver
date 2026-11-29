"""One figure that walks through the neuro-symbolic pipeline (for the video).

    python -m vision.demo puzzles/7x7/hard_06.txt --cell 22 --out results/vision_demo.png
    python -m vision.demo --image my_photo.jpg --out results/vision_demo.png

Panels: 1 input image · 2 detected dots and cells · 3 what the CNN read (confidence) ·
4 solver answer drawn on the image (red circle = cell the solver corrected)
"""
from __future__ import annotations

import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from viz.board import INK, MUTED, SURFACE  # noqa: E402
from vision.grid_detect import P  # noqa: E402
from vision.pipeline import draw_solution, solve_image  # noqa: E402

LOW_CONF = 0.9


def make_demo(image, out: str, truth=None) -> str:
    sol = solve_image(image)
    rd, det = sol.reading, sol.reading.detection
    fig, axes = plt.subplots(1, 4, figsize=(18, 5.2), facecolor=SURFACE)
    for ax in axes:
        ax.axis("off")

    axes[0].imshow(image)
    axes[0].set_title("1  input image", loc="left", color=INK)

    axes[1].imshow(image)
    axes[1].scatter(det.dots[:, 0], det.dots[:, 1], s=10, color="#257de0")
    for r in range(rd.puzzle.rows):
        for c in range(rd.puzzle.cols):
            box = det.to_image([[P / 2 + (c + dx) * P, P / 2 + (r + dy) * P]
                                for dx, dy in ((.16, .16), (.84, .16), (.84, .84), (.16, .84), (.16, .16))])
            axes[1].plot(box[:, 0], box[:, 1], lw=0.6, color="#00b894")
    axes[1].set_title(f"2  OpenCV: {len(det.dots)} dots → {rd.puzzle.rows}×{rd.puzzle.cols} cells",
                      loc="left", color=INK)

    ax = axes[2]
    R, C = rd.puzzle.rows, rd.puzzle.cols
    ax.set_xlim(-0.2, C + 0.2)
    ax.set_ylim(R + 0.2, -0.2)
    ax.set_aspect("equal")
    conf = rd.confidence
    for r in range(R):
        for c in range(C):
            k = rd.puzzle.clues[r][c]
            low = conf[r, c] < LOW_CONF
            wrong = truth is not None and truth.clues[r][c] != k
            ax.add_patch(plt.Rectangle((c, r), 1, 1, fill=low, color="#f2a600", alpha=0.35 if low else 1,
                                       lw=0))
            ax.add_patch(plt.Rectangle((c, r), 1, 1, fill=False, color="#d9d9d9", lw=0.6))
            label = "·" if k is None else str(k)
            ax.text(c + 0.5, r + 0.45, label, ha="center", va="center", fontsize=12,
                    color="#ec4647" if wrong else INK, weight="bold" if wrong else "normal")
            if low:
                ax.text(c + 0.5, r + 0.85, f"{conf[r, c]:.2f}", ha="center", va="center", fontsize=6,
                        color=MUTED)
    n_low = int((conf < LOW_CONF).sum())
    sub = f"{n_low} cells below {LOW_CONF:.0%} confidence (shaded)"
    if truth is not None:
        sub += f", {sum(a != b for ra, rb in zip(rd.puzzle.clues, truth.clues) for a, b in zip(ra, rb))} wrong (red)"
    ax.set_title("3  CNN reading\n" + sub, loc="left", color=INK, fontsize=10)

    if sol.solved:
        axes[3].imshow(draw_solution(image, det, sol.result.edges, corrections=sol.corrections))
        fixes = ", ".join(f"({r},{c}) {a}→{b}" for r, c, a, b in sol.corrections) or "none needed"
        axes[3].set_title(f"4  symbolic solver: unique loop after {sol.attempts} call(s)\n"
                          f"corrections: {fixes}", loc="left", color=INK, fontsize=10)
    else:
        axes[3].imshow(image)
        axes[3].set_title(f"4  no unique solution after {sol.attempts} attempts", loc="left", color=INK)

    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(out, dpi=130, facecolor=SURFACE, bbox_inches="tight", pad_inches=0.2)
    plt.close(fig)
    return out


def main():
    from core.grid import load_puzzle
    from vision.synth import heldout_fonts, render_puzzle_image

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("puzzle", nargs="?", help="render this puzzle file as a photo")
    ap.add_argument("--image", help="use a real image instead")
    ap.add_argument("--cell", type=int, default=40, help="rendered pixels per cell")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="vision_demo.png")
    args = ap.parse_args()
    truth = None
    if args.image:
        image = np.asarray(Image.open(args.image).convert("RGB"))
    else:
        truth = load_puzzle(args.puzzle)
        image = np.asarray(render_puzzle_image(truth, heldout_fonts()[args.seed % 3], seed=args.seed,
                                               cell=args.cell, photo=True))
    print(make_demo(image, args.out, truth))


if __name__ == "__main__":
    main()

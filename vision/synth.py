"""Synthetic images: single cells for training the CNN, whole puzzles for testing.

No dataset is downloaded: every image is rendered with PIL from system fonts, with
random size, offset, stroke, background, blur and noise. Training uses system fonts;
DejaVu (shipped with matplotlib) is held out so tests measure unseen-font accuracy.
"""
from __future__ import annotations

import os
import random
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from core.grid import Puzzle

CLASSES = ["blank", "0", "1", "2", "3"]  # label index -> meaning
CELL_PX = 32

_FONT_NAMES = ["arial", "arialbd", "calibri", "calibrib", "times", "timesbd", "verdana", "tahoma",
               "segoeui", "segoeuib", "consola", "georgia", "cour", "courbd", "trebuc", "cambria.ttc",
               "candara", "corbel", "constan", "bahnschrift", "framd", "lucon", "ARIALN",
               # common Linux / macOS fonts
               "LiberationSans-Regular", "LiberationSerif-Regular", "LiberationMono-Regular",
               "FreeSans", "FreeSerif", "Ubuntu-R", "NotoSans-Regular", "Helvetica", "Courier"]
_FONT_DIRS = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts", Path("/usr/share/fonts"),
              Path("/Library/Fonts"), Path("/System/Library/Fonts")]


def _dejavu_dir() -> Path:
    import matplotlib
    return Path(matplotlib.__file__).parent / "mpl-data" / "fonts" / "ttf"


def training_fonts() -> list:
    found = []
    for d in _FONT_DIRS:
        if not d.exists():
            continue
        for name in _FONT_NAMES:
            stem = name if "." in name else name + ".tt"
            found += [str(p) for p in d.rglob("*") if p.name.lower().startswith(stem.lower())][:1]
    if not found:  # no system fonts: fall back to the DejaVu family
        found = [str(p) for p in _dejavu_dir().glob("DejaVu*.ttf")]
    return sorted(set(found))


def heldout_fonts() -> list:
    d = _dejavu_dir()
    return [str(d / f) for f in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSerif.ttf")
            if (d / f).exists()]


# ------------------------------------------------------------------ cells

def render_cell(label: int, font_path: str, rng: random.Random, size: int = 64) -> np.ndarray:
    """One cell image (CELL_PX x CELL_PX, float32 0..1, 1 = ink) for class `label`."""
    bg = rng.randint(170, 255)
    img = Image.new("L", (size, size), bg)
    d = ImageDraw.Draw(img)
    ink = rng.randint(0, max(0, bg - 120))

    # clutter that real crops contain: neighbouring dots, loop lines, faint grid lines
    for corner in ((0, 0), (size, 0), (0, size), (size, size)):
        if rng.random() < 0.35:
            r = rng.randint(2, 5)
            d.ellipse([corner[0] - r, corner[1] - r, corner[0] + r, corner[1] + r], fill=ink)
    for side in range(4):
        if rng.random() < 0.2:
            w = rng.randint(1, 5)
            col = rng.choice([ink, rng.randint(bg - 60, bg)])
            o = rng.randint(-w, w // 2)
            xy = [(0, o), (size, o)] if side == 0 else [(0, size - o), (size, size - o)] if side == 1 \
                else [(o, 0), (o, size)] if side == 2 else [(size - o, 0), (size - o, size)]
            d.line(xy, fill=col, width=w)

    if label > 0:
        text = CLASSES[label]
        font = ImageFont.truetype(font_path, rng.randint(int(size * 0.4), int(size * 0.8)))
        x0, y0, x1, y1 = d.textbbox((0, 0), text, font=font)
        cx = size / 2 + rng.uniform(-0.1, 0.1) * size
        cy = size / 2 + rng.uniform(-0.1, 0.1) * size
        d.text((cx - (x0 + x1) / 2, cy - (y0 + y1) / 2), text, font=font, fill=ink,
               stroke_width=rng.choice([0, 0, 0, 1]), stroke_fill=ink)

    img = img.rotate(rng.uniform(-8, 8), fillcolor=bg, resample=Image.BILINEAR)
    if rng.random() < 0.5:
        img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 1.5)))
    if rng.random() < 0.4:  # low-resolution photo: the cell was only a few pixels wide
        small = rng.randint(9, 22)
        img = img.resize((small, small), Image.BILINEAR).resize((size, size), Image.BILINEAR)
    a = np.asarray(img.resize((CELL_PX, CELL_PX), Image.BILINEAR), dtype=np.float32) / 255.0
    a = a + np.random.default_rng(rng.randrange(1 << 30)).normal(0, rng.uniform(0, 0.06), a.shape)
    return normalize_cell(a)


def normalize_cell(gray: np.ndarray) -> np.ndarray:
    """gray 0..1 (1 = white paper) -> 0..1 ink map with the paper level removed."""
    import cv2

    ink = 1.0 - np.clip(np.asarray(gray, dtype=np.float32), 0, 1)
    ink = ink - np.percentile(ink, 20)
    # peak of the smoothed image: pixel noise averages out, even faint strokes survive
    peak = cv2.blur(ink, (3, 3)).max()
    if peak <= 0.06:  # nothing darker than paper noise: blank
        return np.zeros_like(ink, dtype=np.float32)
    return np.clip(ink / peak, 0, 1).astype(np.float32)


def make_cell_dataset(n_per_class: int, fonts: list, seed: int = 0):
    """Return (X float32 [N,1,32,32], y int64 [N])."""
    rng = random.Random(seed)
    X, y = [], []
    for label in range(len(CLASSES)):
        for _ in range(n_per_class):
            X.append(render_cell(label, rng.choice(fonts), rng))
            y.append(label)
    return np.stack(X)[:, None], np.array(y, dtype=np.int64)


# ------------------------------------------------------------------ whole puzzles

def render_puzzle_image(puzzle: Puzzle, font_path: str, seed: int = 0, cell: int = 60,
                        grid_lines: bool = False, photo: bool = False) -> Image.Image:
    """Render a puzzle like a screenshot or (photo=True) like a phone photo."""
    rng = random.Random(seed)
    margin = cell
    W, H = puzzle.cols * cell + 2 * margin, puzzle.rows * cell + 2 * margin
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    if grid_lines:  # Loopy-style faint unknown edges
        for r in range(puzzle.rows + 1):
            d.line([(margin, margin + r * cell), (margin + puzzle.cols * cell, margin + r * cell)], fill=215)
        for c in range(puzzle.cols + 1):
            d.line([(margin + c * cell, margin), (margin + c * cell, margin + puzzle.rows * cell)], fill=215)
    dot = max(2, cell // 14)
    for r in range(puzzle.rows + 1):
        for c in range(puzzle.cols + 1):
            x, y = margin + c * cell, margin + r * cell
            d.ellipse([x - dot, y - dot, x + dot, y + dot], fill=20)
    font = ImageFont.truetype(font_path, int(cell * 0.55))
    for r, row in enumerate(puzzle.clues):
        for c, k in enumerate(row):
            if k is not None:
                cx, cy = margin + (c + 0.5) * cell, margin + (r + 0.5) * cell
                x0, y0, x1, y1 = d.textbbox((0, 0), str(k), font=font)
                d.text((cx - (x0 + x1) / 2, cy - (y0 + y1) / 2), str(k), font=font, fill=20)
    if not photo:
        return img.convert("RGB")

    # phone-photo look: perspective tilt, uneven light, blur, noise
    import cv2

    a = np.asarray(img, dtype=np.float32)
    j = lambda: rng.uniform(-0.06, 0.06)  # noqa: E731
    src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    dst = np.float32([[W * j(), H * j()], [W * (1 + j()), H * j()],
                      [W * (1 + j()), H * (1 + j())], [W * j(), H * (1 + j())]])
    dst -= dst.min(axis=0)
    out_w, out_h = int(dst[:, 0].max()) + 1, int(dst[:, 1].max()) + 1
    a = cv2.warpPerspective(a, cv2.getPerspectiveTransform(src, dst), (out_w, out_h), borderValue=255)
    yy, xx = np.mgrid[0:out_h, 0:out_w]
    light = 0.75 + 0.25 * np.cos((xx / out_w - rng.random()) * 2) * np.cos((yy / out_h - rng.random()) * 2)
    a = a * light
    a = cv2.GaussianBlur(a, (0, 0), rng.uniform(0.6, 1.4))
    a = a + np.random.default_rng(seed).normal(0, 6, a.shape)
    rgb = np.clip(np.stack([a * 0.98, a * 0.96, a * 0.9], axis=-1), 0, 255).astype(np.uint8)
    return Image.fromarray(rgb)


def random_heldout_font(rng: Optional[random.Random] = None) -> str:
    return (rng or random).choice(heldout_fonts())

"""Find the dot grid in a puzzle image, undo perspective, and cut out every cell.

1. threshold the image and keep small, solid, roughly round blobs = dots
2. the four extreme dots are the grid corners -> homography to a flat square
3. cluster dot x / y positions -> number of columns / rows
4. homography to a clean grid with P pixels per cell, crop the inside of each cell
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from vision.synth import CELL_PX, normalize_cell

P = 48          # rectified pixels per cell
INSET = 0.16    # fraction of the cell trimmed on each side (drops dots and loop lines)


@dataclass
class GridDetection:
    rows: int
    cols: int
    H: np.ndarray        # image -> rectified grid coordinates
    cells: np.ndarray    # [rows*cols, 1, CELL_PX, CELL_PX] float32 ink maps, row-major
    dots: np.ndarray     # detected dot centres in the image

    def to_image(self, points) -> np.ndarray:
        """Map rectified grid points (x = c*P + P/2, y = r*P + P/2 style) back to the image."""
        pts = np.asarray(points, dtype=np.float32).reshape(-1, 1, 2)
        return cv2.perspectiveTransform(pts, np.linalg.inv(self.H)).reshape(-1, 2)

    def dot_xy(self, r, c) -> tuple:
        """Image coordinates of grid dot (r, c)."""
        x, y = self.to_image([[P / 2 + c * P, P / 2 + r * P]])[0]
        return float(x), float(y)


def _to_gray(image) -> np.ndarray:
    a = np.asarray(image)
    if a.ndim == 3:
        a = cv2.cvtColor(a[..., :3].astype(np.uint8), cv2.COLOR_RGB2GRAY)
    return a.astype(np.uint8)


def find_dots(gray: np.ndarray) -> np.ndarray:
    block = max(15, (min(gray.shape) // 15) | 1)
    ink = cv2.adaptiveThreshold(cv2.GaussianBlur(gray, (3, 3), 0), 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                cv2.THRESH_BINARY_INV, block, 40)
    n, _, stats, centroids = cv2.connectedComponentsWithStats(ink, connectivity=8)
    keep = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area < 4 or not 0.6 <= w / h <= 1.6 or area / (w * h) < 0.55:
            continue
        keep.append(i)
    if not keep:
        return np.zeros((0, 2), np.float32)
    areas = stats[keep, cv2.CC_STAT_AREA].astype(float)
    med = np.median(areas)  # dots outnumber everything else that is small and solid
    keep = [i for i, a in zip(keep, areas) if med / 2.5 <= a <= med * 2.5]
    return centroids[keep].astype(np.float32)


_S = 1000.0  # size of the flattened square used for lattice fitting


def _on_lattice(v: np.ndarray, n: int) -> np.ndarray:
    step = _S / n
    return np.abs(v - np.round(v / step) * step) < 0.12 * step


def _fit_lattice(flat: np.ndarray, max_n: int = 60) -> tuple:
    """Smallest cols x rows lattice that the dots fill.

    A lattice fits when most dots sit on it AND it is nearly full of dots. Stray
    blobs (small digits that look like dots) sit between lattice lines, so they
    cannot pass the second test at twice the true resolution.
    Returns (cols, rows, inlier mask).
    """
    on_x = {n: _on_lattice(flat[:, 0], n) for n in range(1, max_n)}
    on_y = {n: _on_lattice(flat[:, 1], n) for n in range(1, max_n)}
    xs = [n for n in on_x if on_x[n].mean() >= 0.6]
    ys = [n for n in on_y if on_y[n].mean() >= 0.6]
    for nx, ny in sorted(((x, y) for x in xs for y in ys), key=lambda xy: xy[0] * xy[1]):
        inliers = on_x[nx] & on_y[ny]
        k = inliers.sum()
        if k >= 0.7 * len(flat) and k >= 0.85 * (nx + 1) * (ny + 1):
            return nx, ny, inliers
    raise ValueError("dots do not form a regular grid")


def _corners(dots: np.ndarray) -> np.ndarray:
    s, d = dots.sum(axis=1), dots[:, 0] - dots[:, 1]
    return np.float32([dots[s.argmin()], dots[d.argmax()], dots[s.argmax()], dots[d.argmin()]])


def _flatten(dots, corners):
    flat = cv2.getPerspectiveTransform(corners, np.float32([[0, 0], [_S, 0], [_S, _S], [0, _S]]))
    return cv2.perspectiveTransform(dots.reshape(-1, 1, 2), flat).reshape(-1, 2)


def detect_grid(image) -> GridDetection:
    gray = _to_gray(image)
    dots = find_dots(gray)
    if len(dots) < 4:
        raise ValueError(f"found only {len(dots)} grid dots")

    corners = _corners(dots)
    for _ in range(2):  # fit, drop off-lattice blobs, refit corners on the clean dots
        cols, rows, inliers = _fit_lattice(_flatten(dots, corners))
        dots = dots[inliers]
        corners = _corners(dots)
    if len(dots) < 0.8 * (rows + 1) * (cols + 1):
        raise ValueError(f"{len(dots)} dots do not fill a {rows}x{cols} grid")

    m = P / 2
    target = np.float32([[m, m], [m + cols * P, m], [m + cols * P, m + rows * P], [m, m + rows * P]])
    H = cv2.getPerspectiveTransform(corners, target)
    rect = cv2.warpPerspective(gray, H, (int(cols * P + P), int(rows * P + P)),
                               flags=cv2.INTER_LINEAR, borderValue=255)

    cells = []
    lo, hi = int(P * INSET), int(P * (1 - INSET))
    for r in range(rows):
        for c in range(cols):
            y0, x0 = int(m + r * P), int(m + c * P)
            crop = rect[y0 + lo:y0 + hi, x0 + lo:x0 + hi]
            crop = cv2.resize(crop, (CELL_PX, CELL_PX), interpolation=cv2.INTER_AREA)
            cells.append(normalize_cell(crop.astype(np.float32) / 255.0))
    return GridDetection(rows, cols, H, np.stack(cells)[:, None], dots)

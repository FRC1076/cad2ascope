# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
"""How `render.py` drew triangles through v0.8.0, kept to check that a faster way still draws the same pictures.

`differences()` draws hard cases both ways and names the ones that don't match exactly. tests/test_render.py runs it in
native Python and tests/pyodide_runner.mjs in Pyodide, where integers have 32 bits, so this file needs only numpy and
cad2ascope.
"""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np

from cad2ascope import render

WIDTH, HEIGHT = 300, 240


def rasterize(tri, depth, shade, width, height, zbuf, cbuf) -> None:
    """The old `_rasterize`: tests every pixel of a square around each triangle."""
    if not len(tri):
        return
    lo = np.floor(tri.min(axis=1)).astype(int)
    hi = np.ceil(tri.max(axis=1)).astype(int)
    size = np.maximum(hi - lo, 1).max(axis=1)
    keep = (hi[:, 0] >= 0) & (hi[:, 1] >= 0) & (lo[:, 0] < width) & (lo[:, 1] < height)
    k, lower = 2, 0
    while lower < 256:
        sel = np.flatnonzero(keep & (size > lower) & (size <= k))
        if len(sel):
            ox, oy = np.meshgrid(np.arange(k + 1), np.arange(k + 1), indexing="xy")
            for chunk in np.array_split(sel, len(sel) * (k + 1) ** 2 // 4_000_000 + 1):
                px = lo[chunk, 0, None] + ox.ravel()[None, :]
                py = lo[chunk, 1, None] + oy.ravel()[None, :]
                _fill(tri[chunk], depth[chunk], shade[chunk], px, py, width, height, zbuf, cbuf)
        lower, k = k, k * 2
    for i in np.flatnonzero(keep & (size > 256)):
        x_lo, y_lo = max(lo[i, 0], 0), max(lo[i, 1], 0)
        x_hi, y_hi = min(hi[i, 0], width - 1), min(hi[i, 1], height - 1)
        gx, gy = np.meshgrid(np.arange(x_lo, x_hi + 1), np.arange(y_lo, y_hi + 1), indexing="xy")
        one = slice(i, i + 1)
        _fill(tri[one], depth[one], shade[one], gx.ravel()[None], gy.ravel()[None], width, height, zbuf, cbuf)


def _fill(t, d, c, px, py, width, height, zbuf, cbuf) -> None:
    cx, cy = px + 0.5, py + 0.5
    (x0, y0), (x1, y1), (x2, y2) = (t[:, i, :].T for i in range(3))
    den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
    ok_den = np.abs(den) > 1e-12
    den = np.where(ok_den, den, 1.0)
    w0 = ((y1 - y2)[:, None] * (cx - x2[:, None]) + (x2 - x1)[:, None] * (cy - y2[:, None])) / den[:, None]
    w1 = ((y2 - y0)[:, None] * (cx - x2[:, None]) + (x0 - x2)[:, None] * (cy - y2[:, None])) / den[:, None]
    w2 = 1 - w0 - w1
    inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0) & ok_den[:, None]
    inside &= (px >= 0) & (py >= 0) & (px < width) & (py < height)
    ti, fi = np.nonzero(inside)
    if not len(ti):
        return
    pix = (py[ti, fi] * width + px[ti, fi]).astype(np.int64)
    z = w0[ti, fi] * d[ti, 0] + w1[ti, fi] * d[ti, 1] + w2[ti, fi] * d[ti, 2]
    order = np.lexsort((z, pix))
    pix, z, ti = pix[order], z[order], ti[order]
    first = np.ones(len(pix), dtype=bool)
    first[1:] = pix[1:] != pix[:-1]
    pix, z, ti = pix[first], z[first], ti[first]
    closer = z < zbuf[pix]
    zbuf[pix[closer]] = z[closer]
    cbuf[pix[closer]] = c[ti[closer]]


def cases() -> Iterator[tuple[str, np.ndarray, np.ndarray]]:
    """(name, triangles, depths). Each triangle gets a color of its own, so drawing the wrong one always shows."""
    rng = np.random.default_rng(1076)

    def spread(n, lo, hi):
        return rng.uniform(lo, hi, (n, 3, 2))

    def depths(n):
        return rng.uniform(0, 1, (n, 3))

    # The same depth exactly, so only the drawing order decides.
    one = np.array([[[20.0, 20.0], [70.0, 25.0], [30.0, 75.0]]])
    big = np.array([[[0.0, 0.0], [299.0, 0.0], [0.0, 239.0]]])
    yield "same triangle twice", np.vstack([one, one]), np.ones((2, 3))
    yield "small then big at one depth", np.vstack([one, big]), np.ones((2, 3))
    yield "big then small at one depth", np.vstack([big, one]), np.ones((2, 3))
    yield "every size at one depth", spread(400, 0, 1) * rng.uniform(1, 300, (400, 1, 1)), np.ones((400, 3))
    corners = rng.integers(0, 240, (300, 3, 2)).astype(float)
    yield "whole-number corners and depths", corners, rng.integers(0, 3, (300, 3)).astype(float)
    yield "corners on pixel centers", corners + 0.5, np.repeat(rng.integers(0, 3, (300, 1)), 3, axis=1).astype(float)

    # Slivers, and triangles with no area.
    start, turn = rng.uniform(0, 240, (300, 2)), rng.uniform(0, 2 * np.pi, 300)
    along = np.stack([np.cos(turn), np.sin(turn)], axis=1)
    across = np.stack([-along[:, 1], along[:, 0]], axis=1)
    for wide in (0.1, 1e-6, 0.0):
        tri = np.stack([start, start + along * 200, start + along * 90 + across * wide], axis=1)
        yield f"slivers {wide:g} px wide", tri, depths(300)
    for wide in (1e-3, 1e-9, 1e-12):
        a, b = rng.uniform(0, 200, 300), rng.integers(0, 240, 300) + 0.5
        row = [np.stack([a + d, b + s * wide], axis=1) for d, s in ((0, -1), (90, 1), (40, 0.3))]
        yield f"slivers {wide:g} px wide along a pixel row", np.stack(row, axis=1), depths(300)
        yield f"slivers {wide:g} px wide along a pixel column", np.stack(row, axis=1)[:, :, ::-1], depths(300)
    yield "repeated corner", np.stack([start, start, start + 30], axis=1), depths(300)
    yield "a single point", np.stack([start, start, start], axis=1), depths(300)
    yield "smaller than a pixel", spread(500, 0, 0.7) + rng.uniform(0, 240, (500, 1, 2)), depths(500)

    # Almost no area, exactly through pixel centers: rounding decides which pixels are covered, even past the ends.
    a = rng.integers(0, 200, (2000, 2)) + 0.5
    step, far = rng.integers(-3, 4, (2000, 2)), rng.integers(1, 60, (2000, 1))
    off = rng.choice([0, 1e-14, -1e-14, 1e-13, -1e-13, 1e-12, 1e-11], (2000, 2))
    line = np.stack([a, a + step * far, a + step * np.minimum(far, rng.integers(0, 60, (2000, 1))) + off], axis=1)
    yield "almost no area, through pixel centers", line, depths(2000)

    # Off the picture.
    yield "partly off the picture", spread(300, -250, 500), depths(300)
    yield "mostly off the picture", spread(300, -3000, 3000), depths(300)
    yield "all off the picture", spread(100, 400, 600), depths(100)
    yield "very far off the picture", spread(100, -1e6, 1e6), depths(100)
    yield "no triangles", np.zeros((0, 3, 2)), np.zeros((0, 3))


def draw(method, tri, depth) -> tuple[np.ndarray, np.ndarray]:
    zbuf, cbuf = np.full(WIDTH * HEIGHT, np.inf), np.zeros((WIDTH * HEIGHT, 3))
    shade = np.arange(1.0, 3 * len(tri) + 1).reshape(-1, 3)
    method(tri, depth, shade, WIDTH, HEIGHT, zbuf, cbuf)
    return zbuf, cbuf


def differences() -> list[str]:
    """The cases that `render._rasterize` draws differently, in depth or color, from the old method."""
    out = []
    for name, tri, depth in cases():
        (z_old, c_old), (z_new, c_new) = draw(rasterize, tri, depth), draw(render._rasterize, tri, depth)
        wrong = np.count_nonzero((z_old != z_new) | (c_old != c_new).any(axis=1))
        if wrong:
            out.append(f"{name}: {wrong} pixels")
    return out

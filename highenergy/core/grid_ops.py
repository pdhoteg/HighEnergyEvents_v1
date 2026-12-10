"""Curve interpolation: curves are complex arrays of (x + iy) points."""

from __future__ import annotations

from ..numerics import REAL


def interpolate_value(curve, xpos, default=0.0):
    """Linear interpolation of a curve sorted by x; the end values outside
    it; default if the curve is empty"""
    if curve is None or len(curve) == 0:
        return REAL(default)
    xs = curve.real.astype(REAL)
    ys = curve.imag.astype(REAL)
    x = REAL(xpos)
    n = len(xs)
    i = 0
    while i < n:
        if xs[i] > x:
            break
        i += 1
    if i == 0:
        return ys[0]
    if i == n:
        return ys[-1]
    return ys[i - 1] + (ys[i] - ys[i - 1]) / (xs[i] - xs[i - 1]) * \
        (x - xs[i - 1])

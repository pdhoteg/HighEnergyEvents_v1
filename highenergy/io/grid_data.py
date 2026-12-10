"""Rank and conversion of raw grid-file values.

Types of values:
  Vec       1-D float32 array
  Grid      2-D float32 array (n_rows = nx, n_cols = ny), value (ix, iy)
  Volume    3-D float32 array (nx, ny, nz)
  GridData  list of Volume
  Curve     1-D complex64 array
  CurveList list of Curve
  TableList list of Grid
"""

from __future__ import annotations

import numpy as np
from ..numerics import FILE_FLOAT


def resize(a: np.ndarray, shape) -> np.ndarray:
    """Resized copy: keep the elements that fit, new elements are 0"""
    shape = tuple(int(s) for s in shape)
    if a.shape == shape:
        return a
    out = np.zeros(shape, a.dtype)
    if a.ndim == len(shape) and a.size and out.size:
        sl = tuple(slice(0, min(s, t)) for s, t in zip(a.shape, shape))
        out[sl] = a[sl]
    return out


def rank_used_data(mod):
    """(rank, nx, ny, nz, nw) of a GridData"""
    nw = len(mod)
    nx = ny = nz = 0
    if nw > 0:
        nx, ny, nz = mod[0].shape
    if nx * ny * nz * nw <= 0:
        return 0, nx, ny, nz, nw
    if nw > 1:
        r = 4
    elif nz > 1:
        r = 3
    elif ny > 1:
        r = 2
    elif nx > 1:
        r = 1
    else:
        r = 0
    return r, nx, ny, nz, nw


def convert_value(mod):
    if not mod:
        return None
    if rank_used_data(mod)[0] > 0:
        return None
    return FILE_FLOAT(mod[0][0, 0, 0])


def convert_vec(mod):
    if not mod:
        return None
    r, nx, ny, nz, nw = rank_used_data(mod)
    if r <= 1:
        return mod[0][:, 0, 0].copy()
    return None


def convert_grid(mod):
    if not mod:
        return None
    r, nx, ny, nz, nw = rank_used_data(mod)
    if r <= 2:
        return mod[0][:, :, 0].copy()
    if nz == 1 and ny == 1:
        lay = np.zeros((nx, nw), FILE_FLOAT)
        for i in range(nw):
            lay[:, i] = mod[i][:, 0, 0]
        return lay
    return None


def convert_volume(mod):
    if not mod:
        return None
    r, nx, ny, nz, nw = rank_used_data(mod)
    if r <= 3:
        return mod[0].copy()
    if nz == 1:
        vol = np.zeros((nx, ny, nw), FILE_FLOAT)
        for i in range(nw):
            vol[:, :, i] = mod[i][:, :, 0]
        return vol
    return None



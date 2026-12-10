"""The processes of a run: the high-energy events ([highEnergyEvents]).
Each process holds its settings and what it keeps from one step to the
next; the numerical work is in highenergy.events.
"""

from __future__ import annotations

import sys

from ..core.grid_ops import interpolate_value
from ..events.coastal import CoastalEvents, events_on
from ..numerics import REAL
from ..processes.base import Process, StepTime


def mean_sea_level(curve, begin, end):
    """Mean sea level over a time span (0 without a sea-level curve)"""
    return REAL((interpolate_value(curve, begin, 0.0) +
                 interpolate_value(curve, end, 0.0)) / REAL(2.0))


def make_transport(cfg, state, log=sys.stderr) -> list[Process]:
    """The processes of a run, in the order they run. Raises InputError."""
    out = []
    if events_on(cfg.events):
        out.append(CoastalEvents(cfg, log))
    return out


__all__ = ['StepTime', 'make_transport', 'mean_sea_level']

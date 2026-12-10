"""One run: read the run file, build the initial state, run the time steps
and write the result.

Each time step adds a layer on top of every sediment column and runs the
high-energy events of the step ([highEnergyEvents]: coastal events and
floods). Each step writes TIME, SEALEVEL, SURFACE_<time>, SED and the maps of
the events (HEE_DEPOSIT, HEE_EROSION, HEE_FLOW_DEPTH, HEE_SPEED).
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass

import numpy as np

from ..config import RunConfig, read_run
from ..core.grid_ops import interpolate_value
from ..errors import InputError
from ..io import grid_writer as gw
from ..io.numbers import format_g
from ..io.surface_names import surface_name
from ..numerics import REAL, HUGE
from ..processes.base import StepTime
from .measures import (compute_measures, measure_text, measures_path,
                       read_measure_file, write_measures)
from .processes import make_transport
from .state import ModelState, initial_state

# Environment variable: when set, relative paths of a run file start from
# the folder of the run file instead of the current folder
RUN_RELATIVE = 'HIGHENERGY_RUN_RELATIVE'


def run_folder(infile: str) -> str:
    """The folder relative paths of a run file start from ("" = current)"""
    if os.environ.get(RUN_RELATIVE):
        return os.path.realpath(os.path.dirname(infile) or '.')
    return ''


@dataclass
class Budget:
    name: str
    raised: float = 0.0   # m3
    lowered: float = 0.0  # m3
    used: bool = False


class Simulation:
    def __init__(self, infile, err=sys.stderr, settings=(), measure_file=''):
        """settings: changes of the run file as read ("key=value", see
        config.apply_setting); measure_file: a file of [[measure]] tables,
        whose values at the end of the run are written to measures.csv in
        the folder of the result."""
        self.infile = infile
        self.settings = list(settings)
        self.measure_file = measure_file
        self.measures = []
        self.err = err
        self.ok = True
        self.cfg: RunConfig | None = None
        self.state: ModelState | None = None
        self.transport = []
        self.nsteps = 0
        self.budget: list[Budget] = []
        self.transport_row = []
        self.top_before = None
        self.timelast = REAL(-HUGE)

    @property
    def output(self) -> str:
        """The result file ("" = standard output, or not started)"""
        return self.state.output if self.state is not None else ''

    def say(self, *text):
        print(*text, sep='', file=self.err)

    def run(self) -> bool:
        """Run all steps; False if the run file or initial state is wrong
        (self.ok is False if a step failed)"""
        try:
            self.setup()
        except InputError as e:
            self.say(f'ERROR: {e}')
            self.ok = False
            return False
        self.say('\nRunning...')
        for istep in range(self.nsteps):
            if not self.step(istep):
                self.ok = False
                break
        self.say()
        self.report_budget()
        if self.measures:
            self.write_measure_file()
        return True

    def write_measure_file(self):
        state = self.state
        path = measures_path(state.output)
        sea = interpolate_value(self.cfg.time.sealevel_curve, self.timelast)
        v = compute_measures(self.measures, state.columns, state.top,
                             state.cellside, sea)
        if not write_measures(path, self.measures, v):
            self.say(f"ERROR: cannot write '{path}'")
            return
        self.say(f'\nMeasures ({path}):')
        for m, x in zip(self.measures, v):
            self.say(f'  {m.name:<24} {measure_text(x)}')

    # Set up

    def setup(self):
        """Read the run file, build the initial state and the processes.
        Raises InputError."""
        infile = self.infile
        if not os.path.isfile(infile):
            raise InputError(f"run file '{infile}' not found (paths start "
                             f"from '{os.getcwd()}')")
        if not infile.lower().endswith('.toml'):
            raise InputError(f"run file '{infile}' is not a .toml file "
                             '(see docs/USER_GUIDE.md)')
        folder = run_folder(infile)
        self.say(f"Relative paths are taken from '{folder or os.getcwd()}'")
        self.cfg = cfg = read_run(infile, folder, self.settings)
        for setting in self.settings:
            self.say(f'Setting: {setting}')
        if self.measure_file:
            self.measures = read_measure_file(self.measure_file)
        self.state = state = initial_state(cfg, self.err)
        self.timelast = REAL(state.time)
        g = format_g
        nx, ny = state.top.shape
        t = cfg.time
        self.nsteps = int(REAL(t.step_count) + REAL(0.5))
        cs = state.cellside
        self.say(f'Grid: {nx} x {ny} nodes (west-east x south-north), cell '
                 f'side {g(cs)} m, {g(REAL(nx - 1) * cs)} m x '
                 f'{g(REAL(ny - 1) * cs)} m')
        self.say(f'Time: {self.nsteps} step(s) of {g(t.step_duration)} ka '
                 f'from {g(state.time)} ka to '
                 f'{g(REAL(self.nsteps) * REAL(t.step_duration) + state.time)}'
                 ' ka')
        self.say(f'Sea level: {len(state.sealevel_curve)} curve point(s)')
        self.transport = make_transport(cfg, state, self.err)
        for p in self.transport:
            p.describe()
        names = []
        for p in self.transport:
            n = len(self.budget)
            self.transport_row.append(self.budget_row(p.name))
            if len(self.budget) > n:
                names.append(p.name)
        self.say('Processes:' + (' ' + ', '.join(names) if names else
                                 ' none'))

    def budget_row(self, name) -> int:
        for i, b in enumerate(self.budget):
            if b.name == name:
                return i
        self.budget.append(Budget(name))
        return len(self.budget) - 1

    # Time step

    def step(self, istep) -> bool:
        s = self.state
        dur = REAL(self.cfg.time.step_duration)
        print(f'  step {istep + 1} of {self.nsteps}, time {format_g(s.time)} '
              f'to {format_g(REAL(s.time + dur))} ka', end='\r',
              file=self.err)
        t = StepTime(istep, s.time, dur, REAL(s.time + dur))
        sealevel_end = interpolate_value(self.cfg.time.sealevel_curve, t.end)
        s.columns.add_empty_layer()
        self.top_before = s.top.copy()
        for p in self.transport:
            p.prepare(t, s)
        for i, p in enumerate(self.transport):
            if not p.run(t, s):
                return False
            if not self.after_process(self.transport_row[i], t.step):
                return False
        return self.write_step(sealevel_end)

    def after_process(self, irow, istep) -> bool:
        top = self.state.top
        b = self.budget[irow]
        bad = ~np.isfinite(top.ravel(order='F'))
        if bad.any():
            i = int(np.argmax(bad))
            self.say(f'\nERROR: {b.name} made the surface NaN or infinite in '
                     f'step {istep + 1} at node (ix, iy) = '
                     f'({i % top.shape[0]}, {i // top.shape[0]})')
            return False
        cellarea = float(self.state.cellside) ** 2
        d = top.astype(np.float64) - self.top_before.astype(np.float64)
        b.raised += float(d[d > 0].sum()) * cellarea
        b.lowered -= float(d[d < 0].sum()) * cellarea
        b.used = True
        self.top_before = top.copy()
        return True

    def write_step(self, sealevel_end) -> bool:
        s = self.state
        out = s.output
        if not gw.write_string(out, '', ''):
            self.say(f"\nERROR: cannot write the result file '{out}': does "
                     'its folder exist, and may it be written?')
            return False
        s.time = REAL(s.time + self.cfg.time.step_duration)
        if s.time <= self.timelast:
            self.say(f'\nWARNING: time goes back: {format_g(self.timelast)} '
                     f'to {format_g(s.time)} ka')
        gw.write_float(out, 'TIME', s.time)
        self.timelast = s.time
        gw.write_float(out, 'SEALEVEL', sealevel_end)
        gw.write_grid(out, surface_name(s.time), s.top)
        s.columns.write_sed(out, 'SED')
        for name, m in (('HEE_DEPOSIT', s.hee_deposit),
                        ('HEE_EROSION', s.hee_erosion),
                        ('HEE_FLOW_DEPTH', s.hee_flow_depth),
                        ('HEE_SPEED', s.hee_speed),
                        ('TECTONICS', s.tectonics)):
            if m.size:
                gw.write_grid(out, name, m)
        return True

    def report_budget(self):
        if not any(b.used for b in self.budget):
            return
        self.say('Surface budget of the run (km3; volume by which each '
                 'process raised and lowered the surface):')
        self.say(f'  {"process":<20}{"raised":>12}{"lowered":>12}'
                 f'{"net":>12}')
        for b in self.budget:
            if not b.used:
                continue
            up, down = b.raised * 1e-9, b.lowered * 1e-9
            self.say(f'  {b.name:<20}{up:12.4f}{down:12.4f}'
                     f'{up - down:12.4f}')
        for i, p in enumerate(self.transport):
            if self.budget[self.transport_row[i]].used:
                p.report_totals()

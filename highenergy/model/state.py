"""Model state and the initial state of a run.

The state is the sediment columns, the surface (`top`) and the maps of the
high-energy events. The initial state is built from the bathymetry and the
basement fractions of the run file. The output file starts with a header
and the basement layer.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

import numpy as np

from ..config import RunConfig
from ..core.column_grid import ColumnGrid
from ..core.sediment_column import SedColumn
from ..errors import InputError
from ..io import grid_writer as gw
from ..io.numbers import format_g
from ..io.surface_import import GridGeometry, import_surface
from ..io.surface_names import layer_surface_name
from ..numerics import REAL


def _empty_grid():
    return np.zeros((0, 0), REAL)


@dataclass
class ModelState:
    columns: ColumnGrid
    top: np.ndarray                 # surface (m), (nx, ny)
    cellside: REAL
    time: REAL                      # ka
    sealevel_curve: np.ndarray
    output: str                     # result file ("" = standard output)
    diameters: np.ndarray           # mm, one for each sediment or more
    tectonics: np.ndarray = field(default_factory=_empty_grid)
    # grid origin (m) and rotation (degrees) as written to the result
    xorigin: REAL = REAL(0)
    yorigin: REAL = REAL(0)
    rotation: REAL = REAL(0)
    # sheet laid and shoreface eroded (m), flow depth (m) and speed (m/s) of
    # the events of the step
    hee_deposit: np.ndarray = field(default_factory=_empty_grid)
    hee_erosion: np.ndarray = field(default_factory=_empty_grid)
    hee_flow_depth: np.ndarray = field(default_factory=_empty_grid)
    hee_speed: np.ndarray = field(default_factory=_empty_grid)


@dataclass
class _Header:
    title: str
    diameters: np.ndarray | None
    cellside: REAL
    xorigin: REAL
    yorigin: REAL
    rotation: REAL


def _import_bathymetry(cfg: RunConfig, hdr: _Header, log) -> np.ndarray:
    g = cfg.grid
    geom = GridGeometry()
    geom.xorigin = float(hdr.xorigin)
    geom.yorigin = float(hdr.yorigin)
    geom.cellside = float(hdr.cellside)
    geom.rotation = float(hdr.rotation)
    geom.nx = g.nx
    geom.ny = g.ny
    top = import_surface(cfg.resolve(cfg.bathymetry_file),
                         cfg.bathymetry_z_factor, not g.origin_given, geom,
                         log)
    if top is None:
        raise InputError(f"unable to import '{cfg.bathymetry_file}'")
    hdr.xorigin = REAL(geom.xorigin)
    hdr.yorigin = REAL(geom.yorigin)
    print(file=log)
    return top


def _start_output(path: str, hdr: _Header, log):
    if path:
        print(f"Result file: '{path}'", file=log)
        parent = os.path.dirname(path)
        if parent and not os.path.isdir(parent):
            try:
                os.makedirs(parent, exist_ok=True)
            except OSError:
                raise InputError('cannot create the folder of the result: '
                                 f'"{parent}"')
        gw.clear_file(path)
    gw.write_string(path, 'TITLE', hdr.title)
    gw.write_vec(path, 'SED_DIAMETERS', hdr.diameters)
    gw.write_float(path, 'CELLSIDE', hdr.cellside)
    gw.write_float(path, 'XORIGIN', hdr.xorigin)
    gw.write_float(path, 'YORIGIN', hdr.yorigin)
    gw.write_float(path, 'ROTATION', hdr.rotation)


def initial_state(cfg: RunConfig, log=sys.stderr) -> ModelState:
    """Build the initial state of a run and write it to the output file.
    Raises InputError."""
    SedColumn.reset_sediments()
    columns = ColumnGrid()
    g = cfg.grid
    hdr = _Header(cfg.title or '', cfg.diameters, g.cellside, g.xorigin,
                  g.yorigin, g.rotation)
    if cfg.bathymetry_file:
        top = _import_bathymetry(cfg, hdr, log)
    elif cfg.bathymetry is not None:
        top = np.array(cfg.bathymetry, REAL)
    else:
        top = _empty_grid()
    if cfg.import_notes:
        print('Imported in world coordinates:', file=log)
        for n in cfg.import_notes:
            print(f'  {n}', file=log)
        print(file=log)
    if not top.size:
        raise InputError('the run needs [bathymetry]')
    top = np.array(top, REAL)
    t = cfg.time
    time = REAL(t.start if t.start is not None else 0)
    if t.sealevel is not None or not len(t.sealevel_curve):
        sealevel = REAL(t.sealevel if t.sealevel is not None else 0)
    else:
        sealevel = REAL(t.sealevel_curve[0].imag)
    nx, ny = top.shape
    # Fractions of the basement, one slice per sediment
    sed = np.zeros((0, 0, 0), REAL)
    bf = cfg.base_fractions
    if bf is not None and bf.size:
        if bf.ndim == 1:
            sed = np.array(bf, REAL).reshape(1, 1, -1)
        else:
            sed = np.array(bf, REAL)
    diameters = hdr.diameters
    if diameters is not None and not len(diameters):
        diameters = None
    numsed = sed.shape[2]
    if numsed == 0:
        numsed = len(diameters) if diameters is not None else 0
    if numsed == 0:
        print('WARNING: no base sediment fractions or diameters given; '
              'using 3 sediments in equal parts', file=log)
        numsed = 3
    print(f'Sediments: {numsed}', file=log)
    SedColumn.set_num_sediments(numsed)
    if sed.shape[0] <= 1 and sed.shape[1] <= 1:
        fracs = np.zeros(numsed, REAL)
        for i in range(numsed):
            fracs[i] = sed[0, 0, i] if sed.size else REAL(1.0) / REAL(numsed)
        columns.create_basement(nx, ny, fracs)
    else:
        if sed.shape[:2] != top.shape:
            raise InputError(
                f'the maps of base_fractions have {sed.shape[0]} x '
                f'{sed.shape[1]} nodes, the surface {nx} x {ny}')
        columns.create_basement_map(nx, ny, sed)
    if diameters is not None:
        if len(diameters) < numsed:
            raise InputError(f'{len(diameters)} sediment diameters for '
                             f'{numsed} sediments')
    else:
        diam = REAL(10.0 ** (numsed // 2 - 1))
        d = np.zeros(numsed, REAL)
        for i in range(numsed):
            d[i] = diam
            diam = REAL(diam / REAL(10.0))
        print('WARNING: no sediment diameters given; using (mm): ' +
              ' '.join(format_g(x) for x in d), file=log)
        diameters = d
    hdr.diameters = diameters
    SedColumn.set_sed_trans_from_diam(diameters)
    output = cfg.resolve(cfg.output)
    _start_output(output, hdr, log)
    gw.write_string(output, '', '')
    gw.write_float(output, 'TIME', time)
    gw.write_float(output, 'SEALEVEL', sealevel)
    gw.write_grid(output, layer_surface_name(0, time), top)
    columns.write_sed(output, 'SED')
    print('Initial layers, the basement included: 1', file=log)
    return ModelState(
        columns=columns, top=top.copy(), cellside=REAL(hdr.cellside),
        time=time, sealevel_curve=cfg.time.sealevel_curve, output=output,
        diameters=hdr.diameters, xorigin=REAL(hdr.xorigin),
        yorigin=REAL(hdr.yorigin), rotation=REAL(hdr.rotation))

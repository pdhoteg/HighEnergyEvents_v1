"""Run settings: a TOML run file read into typed settings.

`read_run(path, folder)` checks the run file (unknown keys, wrong types,
grid sizes, `include` files) and returns a `RunConfig`. Numbers are kept as
engine floats (numerics.REAL), curves as complex arrays of (x + iy) points,
maps as (nx, ny) grids indexed (ix, iy) with iy = 0 the south row.

The tables of a run file: title, output, [grid], [bathymetry],
[sediments], [time] and [highEnergyEvents].

Relative paths in a run file start from `folder` ("" = the current folder).
"""

from __future__ import annotations

import io
import os
from dataclasses import dataclass, field

import numpy as np

from .errors import InputError
from .io import toml
from .io.grid_file import GridFile, is_grid_path, read_grid_file
from .io.numbers import parse_int, parse_prefix, same_real
from .io.surface_import import (GridGeometry, read_surface_points,
                                regrid_surface)
from .io.toml import TABLE, TomlError, Value
from .events.settings import EventSettings, read_events
from .numerics import COMPLEX, REAL


def _empty_curve():
    return np.zeros(0, COMPLEX)


# ---------------------------------------------------------------- settings

class GridSettings:
    cellside: REAL = REAL(100.0)
    xorigin: REAL = REAL(0.0)
    yorigin: REAL = REAL(0.0)
    rotation: REAL = REAL(0.0)
    nx: int = 0
    ny: int = 0
    origin_given: bool = False  # xorigin or yorigin given


@dataclass
class TimeSettings:
    start: REAL | None = None
    sealevel: REAL | None = None
    step_duration: REAL = REAL(1.0)
    step_count: REAL = REAL(1.0)
    sealevel_curve: np.ndarray = field(default_factory=_empty_curve)



@dataclass
class RunConfig:
    path: str = ''
    folder: str = ''  # relative paths start here ("" = current folder)
    title: str | None = None
    output: str = ''
    grid: GridSettings = field(default_factory=GridSettings)
    bathymetry: np.ndarray | None = None
    bathymetry_file: str = ''
    bathymetry_z_factor: REAL = REAL(1.0)
    diameters: np.ndarray | None = None
    # one number for each sediment, or one (nx, ny) map for each
    base_fractions: np.ndarray | None = None
    time: TimeSettings = field(default_factory=TimeSettings)
    events: EventSettings = field(default_factory=EventSettings)
    # Maps imported from points (for the log)
    import_notes: list[str] = field(default_factory=list)

    def resolve(self, p: str) -> str:
        """A path of the run file, from the folder relative paths start at"""
        return resolve_path(p, self.folder)


def resolve_path(p: str, folder: str) -> str:
    """Path p relative to folder ("" = current folder), made absolute"""
    if not p or os.path.isabs(p):
        return p
    if not folder:
        return os.path.normpath(os.path.abspath(p))
    return os.path.join(folder, p)

# ------------------------------------------------------------------ reading

# Grid geometry keys and their defaults
_GEOM_DEFAULTS = {'cellside': '100', 'xorigin': '0', 'yorigin': '0',
                  'rotation': '0', 'nx': '', 'ny': ''}


def _copy(v: Value) -> Value:
    c = Value(v.kind, v.file, v.line)
    c.text = v.text
    c.items = list(v.items)
    c.fields = list(v.fields)
    c.table_array = v.table_array
    return c


def _float(text: str) -> REAL:
    return REAL(parse_prefix(text)[0])


def _whole_number(text: str) -> bool:
    n = parse_prefix(text)[1]
    return 0 < n == len(text)


class _Reader:
    def __init__(self, folder):
        self.folder = folder
        self.geom: dict[str, str] = {}  # geometry key -> number text
        self.geom_from: dict[str, str] = {}
        self.points_bathymetry = False  # bathymetry imported from points
        self.fit_origin = False  # its origin from the data
        self.notes: list[str] = []  # imported maps and traces (for the log)

    @staticmethod
    def fail(v, msg=None):
        if msg is None:
            raise InputError(v)
        raise InputError(v.where() + ': ' + msg)

    def path(self, p):
        if os.path.isabs(p) or not self.folder:
            return p
        return os.path.join(self.folder, p)

    def check_keys(self, tab, tname, known):
        for k, v in tab.fields:
            if k not in known:
                self.fail(v, f"unknown key '{k}'" +
                          ('' if not tname else f' in [{tname}]'))

    def merge_includes(self, tab):
        """Add the keys of the tables named by include (keys given in tab
        itself win)"""
        inc = tab.find('include')
        if inc is None:
            return
        if inc.is_string():
            files = [inc]
        elif inc.is_array():
            files = list(inc.items)
        else:
            self.fail(inc, 'include must be a file name or a list of names')
        tab.fields = [(k, v) for k, v in tab.fields if k != 'include']
        for f in files:
            if not f.is_string():
                self.fail(f, 'include must list file names')
            try:
                sub = toml.parse_file(self.path(f.text))
            except TomlError as e:
                self.fail(f, str(e))
            self.merge_includes(sub)
            for sk, sv in sub.fields:
                if tab.find(sk) is None:
                    tab.fields.append((sk, sv))

    def table(self, v, name, known):
        """A copy of table v with its includes merged and its keys checked"""
        if not v.is_table():
            self.fail(v, f'{name} must be a table [{name}]')
        t = _copy(v)
        self.merge_includes(t)
        self.check_keys(t, name, known)
        return t

    # Values

    def number_text(self, v, what) -> str:
        if not v.is_number():
            self.fail(v, f'{what} must be a number, not {v.kind_name()}')
        if not _whole_number(v.text):
            self.fail(v, f'{what}: {v.text} is not a number')
        return v.text

    def number(self, v, what) -> REAL:
        return _float(self.number_text(v, what))

    def string(self, v, what) -> str:
        if not v.is_string():
            self.fail(v, f'{what} must be a string')
        if '"' in v.text:
            self.fail(v, f"{what} must not contain '\"'")
        return v.text

    def vector(self, v, what) -> np.ndarray:
        if not v.is_array() or not v.items:
            self.fail(v, f'{what} must be an array of numbers')
        for x in v.items:
            if not x.is_number():
                self.fail(x, f'{what} must hold numbers only')
        return np.array([self.number(x, what) for x in v.items], REAL)

    def flag(self, v, what) -> bool:
        if not v.is_bool():
            self.fail(v, f'{what} must be true or false')
        return v.text == 'true'

    def single(self, v, name, keys):
        """One table [name], includes merged, keys checked"""
        if not v.is_table() or v.table_array:
            self.fail(v, f'{name} must be one table [{name}]')
        return self.table(v, name, keys)

    def rows(self, v, what) -> list[list[str]]:
        """Rows of number texts of [[...], ...] (or a single row [...])"""
        if not v.is_array() or not v.items:
            self.fail(v, what + ' must be an array of rows, e.g. '
                      '[[0, 1], [10, 2]]')
        rs = list(v.items) if v.items[0].is_array() else [v]
        out = []
        for r in rs:
            if not r.is_array() or not r.items:
                self.fail(r, what + ': every row must be an array of numbers')
            row = []
            for x in r.items:
                if not x.is_number():
                    self.fail(x, what + ': rows must hold numbers only')
                row.append(self.number_text(x, what))
            out.append(row)
        return out

    def rows_or_include(self, v, what):
        if v.is_table():
            inc = v.find('include')
            if inc is None or len(v.fields) != 1 or not inc.is_string():
                self.fail(v, what + ': use rows [[...], ...] or '
                          '{ include = "file.toml" }')
            try:
                sub = toml.parse_file(self.path(inc.text))
            except TomlError as e:
                self.fail(inc, str(e))
            if len(sub.fields) != 1 or not sub.fields[0][1].is_array():
                self.fail(inc, f"'{inc.text}' must hold exactly one key with "
                          'an array, e.g. curve = [[0, 1]]')
            return self.rows(sub.fields[0][1], f'{what} (from {inc.text})'), \
                inc
        return self.rows(v, what), v

    def curve(self, v, what) -> np.ndarray:
        """Curve of [x, y] rows as complex x + iy"""
        rows, at = self.rows_or_include(v, what)
        if any(len(r) != 2 for r in rows):
            self.fail(at, what + ': every row must hold 2 numbers [x, y]')
        cur = np.zeros(len(rows), COMPLEX)
        cur.real = [_float(r[0]) for r in rows]
        cur.imag = [_float(r[1]) for r in rows]
        return cur

    # Maps

    def check_grid_header(self, g: GridFile, adopt: bool):
        """Header values of a grid file must agree with the grid geometry;
        with adopt, values the run does not give are taken from it"""
        for hk in sorted(g.header):
            hv = g.header[hk]
            k = hk.lower()
            if k in ('nx', 'ny'):
                continue
            if k in self.geom:
                have = self.geom[k]
                frm = self.geom_from.get(k, '')
            elif adopt:
                self.geom[k] = hv
                self.geom_from[k] = g.path
                continue
            else:
                have = _GEOM_DEFAULTS[k]
                frm = 'the default'
            if not same_real(have, hv):
                self.fail(f'{g.path}: {hk} = {hv} differs from {hk} = {have}'
                          f' ({frm})')
        for k in ('nx', 'ny'):
            n = g.nx if k == 'nx' else g.ny
            if k in self.geom:
                if parse_int(self.geom[k]) != n:
                    self.fail(f'{g.path}: the grid has {k.upper()} = {n}, the '
                              f'model has {k.upper()} = {self.geom[k]} '
                              f'({self.geom_from.get(k, "")})')
            elif adopt:
                self.geom[k] = str(n)
                self.geom_from[k] = g.path

    def grid_rows(self, v, what, adopt) -> list[str]:
        """Value rows of a map (a .grid file or { values = [[...]] })"""
        if v.is_string():
            try:
                g = read_grid_file(self.path(v.text))
            except InputError as e:
                self.fail(v, str(e))
            g.path = v.text
        elif v.is_table() and v.find('values') is not None and \
                len(v.fields) == 1:
            g = GridFile()
            vals = v.find('values')
            g.rows = [' '.join(r) for r in self.rows(vals, what)]
            g.ny = len(g.rows)
            g.nx = len(vals.items[0].items)
            for r in vals.items:
                if len(r.items) != g.nx:
                    self.fail(r, what + ': all rows must have the same length')
            g.path = v.where()
        else:
            self.fail(v, what + ' must be a .grid file name, '
                      '{ values = [[...], ...] } (rows south to north) or '
                      'points in world coordinates ("points.xyz" or '
                      '{ file = ..., z_factor = ... })')
        self.check_grid_header(g, adopt)
        return g.rows

    def map(self, v, what, adopt=False) -> np.ndarray:
        """A map: "file.grid", { values = [[...], ...] }, or points in world
        coordinates: "points.xyz" (X Y Z, CSV, IRAP) or { file = "...",
        z_factor = -1 }"""
        if v.is_string() and not is_grid_path(v.text):
            return self.import_map(v, v.text, 1.0, what)
        if v.is_table() and v.find('file') is not None:
            f = v.find('file')
            zf = 1.0
            self.check_keys(v, what, {'file', 'z_factor'})
            if not f.is_string():
                self.fail(v, what + ' must be { file = "points.xyz", '
                          'z_factor = ... }')
            z = v.find('z_factor')
            if z is not None:
                zf = float(self.number(z, 'z_factor'))
            if is_grid_path(f.text):
                self.fail(f, what + ': a .grid map is given as "file.grid"; '
                          '{ file = ... } is for points')
            return self.import_map(f, f.text, zf, what)
        return grid_from_rows(self.grid_rows(v, what, adopt))

    # Points and lines in world coordinates

    def placed_grid(self, v, what, needsize) -> GridGeometry:
        """The model grid in world coordinates, for points and lines read
        from interpretation files; with needsize also its number of
        nodes"""
        size = 'nx' in self.geom and 'ny' in self.geom
        if self.points_bathymetry and (self.fit_origin or
                                       (needsize and not size)):
            self.fail(v, what + ': points and lines from a file need the '
                      'grid placed first; the bathymetry is imported from '
                      'points, so give xorigin, yorigin, nx and ny in [grid]')
        if needsize and not size:
            self.fail(v, what + ': points from a file need nx and ny (in '
                      '[grid] or from a .grid bathymetry)')

        def num(k, d):
            return float(_float(self.geom[k])) if k in self.geom else d
        g = GridGeometry()
        g.cellside = num('cellside', 100.0)
        g.xorigin = num('xorigin', 0.0)
        g.yorigin = num('yorigin', 0.0)
        g.rotation = num('rotation', 0.0)
        g.nx = int(num('nx', 0)) if size else 0
        g.ny = int(num('ny', 0)) if size else 0
        return g

    def import_map(self, v, file, zfactor, what) -> np.ndarray:
        """A map from scattered points or an IRAP grid in world
        coordinates, resampled on the model grid"""
        g = self.placed_grid(v, what, True)
        log = io.StringIO()
        pts = read_surface_points(self.path(file), zfactor, log)
        grid = None
        if pts is not None:
            grid = regrid_surface(*pts, g, log)
        if grid is None:
            last = ''
            for line in log.getvalue().split('\n'):
                if 'ERROR' in line:
                    last = line
            self.fail(v, what + ': ' + (last if last else
                                        f"cannot import '{file}'"))
        self.notes.append(f"{what} map from '{file}' ({len(pts[0])} points)")
        for line in log.getvalue().split('\n'):
            if 'WARNING' in line:
                self.notes.append(f'  {what}: {line}')
        return grid

def grid_from_rows(rows: list[str]) -> np.ndarray:
    """(nx, ny) float32 grid of value rows, south row first"""
    return np.array([[_float(t) for t in r.split()] for r in rows],
                    REAL).T.copy()


# Process groups: TOML table name, settings class, keys (the first one is
def _read_bathymetry(r: _Reader, root: Value, cfg: RunConfig):
    v = root.find('bathymetry')
    if v is None:
        return
    b = r.table(v, 'bathymetry', {'file', 'values', 'plane', 'z_factor'})
    if sum(b.find(k) is not None for k in ('file', 'values', 'plane')) != 1:
        r.fail(b, '[bathymetry] needs exactly one of file, values, plane')
    v = b.find('z_factor')
    if v is not None:
        cfg.bathymetry_z_factor = r.number(v, 'z_factor')
        if b.find('file') is None or is_grid_path(b.find('file').text):
            r.fail(v, 'z_factor applies to imported X Y Z, .evg or IRAP '
                   'files only')
    if b.find('file') is not None:
        v = b.find('file')
        if not v.is_string():
            r.fail(v, 'file must be a file name')
        if is_grid_path(v.text):
            cfg.bathymetry = r.map(v, 'bathymetry', adopt=True)
        else:
            cfg.bathymetry_file = r.string(v, 'file')
            r.points_bathymetry = True
            r.fit_origin = 'xorigin' not in r.geom and 'yorigin' not in r.geom
    elif b.find('values') is not None:
        v = b.find('values')
        t = Value(TABLE, v.file, v.line)
        t.fields.append(('values', v))
        cfg.bathymetry = r.map(t, 'bathymetry values', adopt=True)
    else:
        p = b.find('plane')
        usage = ('plane must be { z0 = ..., slope_x = ..., slope_y = ... } '
                 '(m, m/m along the grid axes)')
        if not p.is_table():
            r.fail(p, usage)
        r.check_keys(p, 'bathymetry plane', {'z0', 'slope_x', 'slope_y'})
        if p.find('z0') is None:
            r.fail(p, usage)
        for k in ('nx', 'ny', 'cellside'):
            if k not in r.geom:
                r.fail(p, f'plane needs {k} in [grid]')
        z0 = parse_prefix(r.number_text(p.find('z0'), 'z0'))[0]
        sx = sy = 0.0
        if p.find('slope_x') is not None:
            sx = parse_prefix(r.number_text(p.find('slope_x'), 'slope_x'))[0]
        if p.find('slope_y') is not None:
            sy = parse_prefix(r.number_text(p.find('slope_y'), 'slope_y'))[0]
        cs = parse_prefix(r.geom['cellside'])[0]
        nx = parse_int(r.geom['nx'])
        ny = parse_int(r.geom['ny'])
        if nx < 1 or ny < 1:
            r.fail(p, 'plane needs nx and ny of 1 or more')
        # Values rounded to 9 significant digits, as a map file holds them
        cfg.bathymetry = grid_from_rows([
            ' '.join('%.9g' % (z0 + sx * ix * cs + sy * iy * cs)
                     for ix in range(nx)) for iy in range(ny)])


def _trim(s: str) -> str:
    return s.strip(' \t\r')


def apply_setting(root: Value, setting: str):
    """Change one value of a TOML table: setting is "path=value", the path a
    key with its tables and array elements, e.g. "output", "tide.range",
    "dispersion[1].factor", "time.sealevel_curve[2][2]" (elements counted
    from 1), the value TOML ("0.5", "'out/r.gridb'", "[1, 2]"). The key may
    be new in an existing table; the tables and elements on the way must
    exist. Raises InputError."""
    eq = setting.find('=')
    path = _trim(setting[:eq]) if eq >= 0 else _trim(setting)
    if eq < 0 or not path:
        raise InputError(f"setting '{setting}' is not path=value")
    where = f"setting '{setting}'"
    try:
        parsed = toml.parse_text('v = ' + setting[eq + 1:], where)
    except TomlError as e:
        raise InputError(str(e))
    if len(parsed.fields) != 1:
        raise InputError(where + ': not one TOML value')
    value = parsed.fields[0][1]
    cur = root
    pos = 0
    while True:
        end = path.find('.', pos)
        part = path[pos:] if end < 0 else path[pos:end]
        br = part.find('[')
        name = _trim(part if br < 0 else part[:br])
        if not name or not cur.is_table():
            raise InputError(f"{where}: '{path[:pos + len(part)]}' does not "
                             'name a key of a table')
        last = end < 0
        nxt = cur.find(name)
        if nxt is None:
            if not last or br >= 0:
                raise InputError(f"{where}: no '{name}' in the run file")
            nxt = Value()
            cur.fields.append((name, nxt))
        while br >= 0:
            cl = part.find(']', br)
            num = '' if cl < 0 else part[br + 1:cl]
            k = int(num) if num.isdigit() or (num[:1] in '+-' and
                                                num[1:].isdigit()) else None
            if k is None or k < 1 or not nxt.is_array() or \
                    k > len(nxt.items):
                there = (f'{len(nxt.items)} there, counted from 1'
                         if nxt.is_array() else 'not an array')
                raise InputError(f"{where}: '{part if cl < 0 else part[:cl + 1]}"
                                 f"': no element [{num}] ({there})")
            nxt = nxt.items[k - 1]
            br = part.find('[', cl)
        if last:
            value.file = where
            value.line = 1
            # Replace in place: the parent holds this object
            for a in Value.__slots__:
                setattr(nxt, a, getattr(value, a))
            return
        cur = nxt
        pos = end + 1


def read_run(path: str, folder: str = '', settings=()) -> RunConfig:
    """Read and check a run file; each of settings ("key=value", see
    apply_setting) changes it as read, before it is checked. Raises
    InputError."""
    try:
        root = toml.parse_file(path)
    except TomlError as e:
        raise InputError(str(e))
    for setting in settings:
        apply_setting(root, setting)
    try:
        return _read_run(root, path, folder)
    except TomlError as e:
        raise InputError(str(e))


def _read_run(root: Value, path: str, folder: str) -> RunConfig:
    r = _Reader(folder)
    cfg = RunConfig(path=path, folder=folder)
    r.merge_includes(root)
    r.check_keys(root, '', {'title', 'output', 'grid', 'bathymetry',
                            'sediments', 'time', 'highEnergyEvents'})

    for key in ('title', 'output'):
        v = root.find(key)
        if v is not None:
            setattr(cfg, key, r.string(v, key))

    # Sediments
    sed = Value(TABLE)
    v = root.find('sediments')
    if v is not None:
        sed = r.table(v, 'sediments', {'diameters', 'base_fractions'})
        v = sed.find('diameters')
        if v is not None:
            cfg.diameters = r.vector(v, 'diameters')

    # Grid geometry
    v = root.find('grid')
    if v is not None:
        grid = r.table(v, 'grid', set(_GEOM_DEFAULTS))
        for k in _GEOM_DEFAULTS:
            gv = grid.find(k)
            if gv is not None:
                r.geom[k] = r.number_text(gv, k)
                r.geom_from[k] = f'[grid] in {gv.file}'

    _read_bathymetry(r, root, cfg)

    g = cfg.grid
    for k in ('cellside', 'xorigin', 'yorigin', 'rotation'):
        if k in r.geom:
            setattr(g, k, _float(r.geom[k]))
    if cfg.bathymetry_file:
        g.nx = int(_float(r.geom['nx'])) if 'nx' in r.geom else 0
        g.ny = int(_float(r.geom['ny'])) if 'ny' in r.geom else 0
    g.origin_given = 'xorigin' in r.geom or 'yorigin' in r.geom

    # Basement sediment fractions: numbers or maps
    v = sed.find('base_fractions')
    if v is not None:
        if not v.is_array() or not v.items:
            r.fail(v, 'base_fractions must be an array (a number or a '
                   '.grid file for each sediment)')
        if all(x.is_number() for x in v.items):
            cfg.base_fractions = np.array(
                [r.number(x, 'base_fractions') for x in v.items], REAL)
        elif any(x.is_number() for x in v.items):
            r.fail(v, 'base_fractions must be all numbers or all maps')
        else:
            cfg.base_fractions = np.stack(
                [r.map(x, 'base_fractions') for x in v.items], axis=2)

    # Time and sea level
    v = root.find('time')
    if v is not None:
        t = r.table(v, 'time', {'start', 'sealevel', 'step_duration',
                                'step_count', 'sealevel_curve'})
        ts = cfg.time
        for k in ('start', 'sealevel', 'step_duration', 'step_count'):
            if t.find(k) is not None:
                setattr(ts, k, r.number(t.find(k), k))
        if t.find('sealevel_curve') is not None:
            ts.sealevel_curve = r.curve(t.find('sealevel_curve'),
                                        'sealevel_curve')

    read_events(r, root, cfg)
    cfg.import_notes = r.notes
    return cfg

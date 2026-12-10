# HighEnergyEvents user guide

| File | Use |
|---|---|
| `.toml` | run file (input), curve files, inverse and ensemble files |
| `.grid` | maps (input) and results (output), text |
| `.gridb` | results and maps, binary (32-bit floats) |
| `.csv` | measures, ensembles, inverse calculations and preservation (output) |

## 1. Run file (`.toml`)

A run is described in a TOML file. Example (`examples/62_tsunami_sand_sheet/run.toml`):

```toml
title = "Tsunami sand sheets on a beach and coastal plain"
output = "examples/62_tsunami_sand_sheet/output/result.gridb"

[grid]
cellside = 10  # m

[bathymetry]
file = "examples/62_tsunami_sand_sheet/maps/bathymetry.grid"

[sediments]
diameters = [1, 0.5, 0.25, 0.125]  # mm
base_fractions = [0.15, 0.4, 0.3, 0.15]

[time]
start = 0
step_duration = 1  # ka
step_count = 3  # 3 ka in all
sealevel = 0  # m
sealevel_curve = [[0, 0]]  # constant

[highEnergyEvents]
event_times = [0.5, 1.5, 2.5]  # ka
shore_flow_depth = 4.85  # m above sea level at the shore
froude_number = 0.9
inundation_distance = 580  # m, run-up limit
runup_height = 4.85  # m above sea level at the limit
source_depth = 30  # m, shoreface eroded to this depth
source_thickness = 0.012  # m per event
settling = "dietrich"
```

### TOML syntax

Comments `#`; strings `"..."` (escapes `\n \t \" \\`) or `'...'`; integers and
decimals (exponent and `_` separators allowed); `true`/`false`; arrays (may span
lines, trailing comma allowed); inline tables `{ k = v, ... }`; tables `[name]`
and arrays of tables `[[name]]`, also with dotted names (`[a.b]`, `[[a.b]]`:
table `b` inside table `a`). Dotted keys, dates, multi-line strings, `inf`
and `nan` are not supported. A key given twice is an error.

### Keys

| Key | Meaning |
|---|---|
| `title` | run title, written to the result |
| `output` | result file, `.grid` (text) or `.gridb` (binary); the folder is created |
| `include` | a file name or a list of TOML files merged into this one (keys already present win); also allowed inside a table |
| `[grid]` `cellside`, `xorigin`, `yorigin`, `rotation` | cell size (m), world position of node (0, 0) (m), rotation (degrees clockwise) |
| `[grid]` `nx`, `ny` | grid size; needed for a `plane` bathymetry, checked against the maps otherwise |
| `[bathymetry]` `file` | a `.grid` map, or a file to import (X Y Z points, `.evg`, IRAP grid; see section 3) |
| `[bathymetry]` `z_factor` | z multiplier for an imported file (−1 for depths positive down) |
| `[bathymetry]` `values` | rows `[[z, z, ...], ...]`, south row first |
| `[bathymetry]` `plane` | `{ z0 = , slope_x = , slope_y = }`: z = z0 + slope_x·x + slope_y·y (slopes in m/m) |
| `[sediments]` `diameters` | grain diameter of each sediment type (mm) |
| `[sediments]` `base_fractions` | basement fraction of each type: a number or a `.grid` map each |
| `[time]` `start` | start time (ka, default 0) |
| `[time]` `step_duration`, `step_count` | step length (ka) and number of steps |
| `[time]` `sealevel`, `sealevel_curve` | initial sea level (m) and sea level through time (time ka, level m) |
| `[highEnergyEvents]` and `[[highEnergyEvents.flood]]` | tsunami and storm-surge sand sheets laid from the shoreface over the land, and inland extreme or outburst floods (section 4) |

- **Curves and tables** (`*_curve`, `event_times`, ...): rows
  `[[a, b], [c, d], ...]`, or `{ include = "file.toml" }`, a TOML file holding
  one array key (`examples/*/curves/*.toml` use `curve = [...]`). Curves are
  interpolated linearly and hold their first or last value outside their range.
- **Maps** (`[bathymetry] file`, `base_fractions` entries): a `.grid` file,
  `{ values = [[...], ...] }`, or points in world coordinates (an
  interpreted horizon: X Y Z, CSV or IRAP, resampled on the grid; section
  3): `"top_reservoir.xyz"` or `{ file = "top.xyz", z_factor = -1 }` for
  depths positive down. All maps must have the size of the bathymetry.
- **Paths** are relative to the current folder (the run folder), or to the run
  file's folder when the environment variable `HIGHENERGY_RUN_RELATIVE` is set.
- **Checks.** The run stops with `file:line` and a message on an unknown key,
  a wrong type or value name, several bathymetry sources,
  maps of the wrong size, or `.grid` header values that disagree with `[grid]`.


## 2. Maps (`.grid`)

One map per file: an optional header, then `NAME =` and NY rows of NX values,
south row first, values west to east. `!` starts a comment.

```
NX = 35
NY = 35
CELLSIDE = 100          ! optional header: NX, NY, CELLSIDE,
XORIGIN = 0             !   XORIGIN, YORIGIN, ROTATION
BATHYMETRY =
 -40.71 -40.81 ...      ! row iy = 0 (south), 35 values
 -40.30 -40.32 ...
 ...
```

- `NX`/`NY` must match the data.
- For the bathymetry map, a header value that `[grid]` does not give is taken
  from the header; a value `[grid]` does give must be equal. Other maps must
  agree with the grid.
- The name (`BATHYMETRY`, ...) is informative: the TOML key says
  what the map is.
- A map may also be a `.gridb` file holding one grid.

The grid has nx (west–east) × ny (south–north) nodes; node (ix, iy) is at
x = ix·cellside, y = iy·cellside in model coordinates.

## 3. Surfaces

**Names.** The first surface of a result is `BATHYMETRY`; the surface at the
end of each step is `SURFACE_<time>`, time in ka:

| Time (ka) | Name |
|---|---|
| −45955 | `SURFACE_N45955` |
| 0 | `SURFACE_0` |
| +100 | `SURFACE_P100` |
| +12.5 | `SURFACE_P12p5` (`p` = decimal point) |

**Forecasting.** Time runs forward: a run from `start` ends at
`start + step_count·step_duration`, and future (positive) times are allowed.
Time curves are not extrapolated, so a forecast needs curve points for the
future.

**Import.** Instead of a `.grid` map, `[bathymetry] file` can name a file in
world (e.g. UTM) coordinates:

- an IRAP classic ASCII grid (first number `-996`): the defined nodes (null
  9999900), with the IRAP rotation applied;
- otherwise X Y Z text (also EarthVision `.evg`): the first three numbers of
  each line, separated by blanks, tabs, commas or semicolons; lines starting
  with `#` or `!` and header lines are skipped; |z| ≥ 9999900 is null.

Node (ix, iy) is at x = XORIGIN + (ix·cos r + iy·sin r)·CELLSIDE,
y = YORIGIN + (−ix·sin r + iy·cos r)·CELLSIDE, r = rotation clockwise. Without
`xorigin`/`yorigin` the origin is the lowest grid corner of the data; without
`nx`/`ny` the grid covers the data. The points are resampled by linear
interpolation in their Delaunay triangulation (exact integer geometry, so the
result is the same on every platform). Nodes outside the data take the value
of the nearest point; the log gives their count.

## 4. High-energy events

`[highEnergyEvents]` lays event deposits in the run at given times:
coastal events (tsunamis, storm surges) that carry sand from the shoreface
over the land, and inland floods (`[[highEnergyEvents.flood]]`) routed down
the surface. Without the table nothing changes.

**Coastal events.** At each event time:
1. *Flow over the land.* The water surface stands `shore_flow_depth` above
   sea level at the shore and changes linearly to `runup_height` above sea
   level (default 0) at `inundation_distance` (distance over the land from
   the sea, 8 neighbours, through wet cells only); beyond it the land is
   dry. With a measured run-up height and distance the surface reaches
   the ground at the run-up limit. Flow depth h = surface - ground;
   speed U = `froude_number` sqrt(g h).
2. *Source.* The shoreface (sea cells no deeper than `source_depth`) loses
   `source_thickness` of its top sediment.
3. *Advection and settling* (after Moore et al. 2007). The water over each
   wet cell came from the shore along the shortest path, carrying the load
   at one concentration (load / water volume on the land). Crossing a cell
   over a length ds, grain class i loses the share
   1 - exp(-w_i ds / (U h)) to the bed (w_i the settling velocity of
   Dietrich 1982 or Ferguson and Church 2004); the rest settles on its own
   cell when the flow stops. All the load is laid down: the sheet thins
   landward, coarse classes stay close to the shore.

```toml
[highEnergyEvents]
event_times = [0.5, 1.5]         # ka; or recurrence (ka) and first_event (ka)
shore_flow_depth = 4.85          # m above sea level at the shore (default 5)
froude_number = 0.9              # default 0.9
inundation_distance = 580.0      # m, run-up limit (default 600)
runup_height = 4.85              # m above sea level at the limit (default 0)
source_depth = 30.0              # m, shoreface eroded to this depth (default 10)
source_thickness = 0.012         # m per event (default 0.1)
grain_density = 2650.0           # kg/m3
settling = "dietrich"            # or "ferguson_church"
```

**Inland floods.** Each `[[highEnergyEvents.flood]]` sends `peak_discharge`
in at (x, y) for `duration` hours and routes it down the surface with the
sheet-flow scheme (depressions filled, 8 neighbours). Each cell
erodes or lays down towards the capacity
`transport_factor` x Q x S x duration / cell area (m; Q discharge, S
slope); fine classes go into the sea as a plume of `plume_length`. Flow
depth and speed along the path come from Manning's equation in a
rectangular channel of `channel_width`, Q = w h R^(2/3) S^(1/2) / n, the
slope at least 1e-4.

With `transport = "engelund_hansen"` the factor is not given but computed
from the Engelund and Hansen (1967) total load, q_s = 0.05 U^2
(d / (g (s - 1)))^(1/2) theta^(3/2) with theta = h S / ((s - 1) d), at the
Manning depth and speed of `peak_discharge` in the channel, the mean slope
of the steepest descent from the entry and `grain_size` (mm; 0: the median
of the bed at the entry); the log gives the factor. With `keep_slope =
true` an increment of the flood never cuts a cell more than half its drop
to the cells its water goes to, nor lays more than half the rise to its
lowest higher neighbour, and the flood is resolved in up to 200000
increments (otherwise 500). Without it a large factor cuts a pit at the
entry that holds the water, and the volumes eroded then fall as the factor
rises; use it with `engelund_hansen`. Both are off by default.

```toml
[highEnergyEvents]

[[highEnergyEvents.flood]]
times = [0.5]                    # ka; or recurrence and first_event
x = 112.5                        # m, where the flood enters the grid
y = 387.5
peak_discharge = 5340.0          # m3/s
duration = 2.0                   # hours (default 6)
transport_factor = 0.1           # default 0
plume_length = 2000.0            # m (default 2000)
channel_width = 66.0             # m (default 50)
roughness = 0.05                 # Manning n (default 0.04)
transport = "factor"             # or "engelund_hansen" (default "factor")
grain_size = 0.0                 # mm, for engelund_hansen (0: bed median)
keep_slope = false               # default false
```

**Water surface.** `flow_surface = "linear"` (default) is the surface
above. With `"friction"` the surface falls along the flow by the Manning
friction slope Fr^2 g n^2 / h^(1/3) of `land_roughness` (0: fitted so the
flow reaches `inundation_distance`); inundation and run-up are then
results. With `land_erosion = true` the flow takes sand from the land where
it carries less than it can hold in suspension (Smith and McLean 1977
reference concentration).

**Wave solver (experimental).** `flow_surface = "wave"` computes each event
as a train of `wave_count` sine waves (crest first) of `wave_height` (m;
0: fitted at the first event so the flow reaches `inundation_distance`,
then kept) and `wave_period` (s) entering at the seaward end of a profile
along the distance from the sea and running up and back down it (1D
shallow-water equations, HLL fluxes with hydrostatic reconstruction,
implicit Manning friction). The profile is the model's own sea floor down
to `source_depth`; with `shelf_distance` and `shelf_depth` (m seaward of
the shoreline, m deep; for example cut from GEBCO) a measured shelf is
joined beyond it, where it is as deep as the model's seaward edge, in
bins widening from the cell side by 5 % each to 10 m; the wave then
enters at the shelf edge and steepens over the shelf, and the run lasts
the wave train plus its travel time across the shelf. Friction: Manning n
`land_roughness` (default 0.03) on land, `beach_roughness` (0: the same)
on the sea floor and the beach band. The sand is exchanged with the bed
against the capacity of the flow, `wave_capacity`:
- `"suspension"` (default): Smith and McLean (1977), as the sand-sheet
  inversion;
- `"engelund_hansen"`: the Engelund and Hansen (1967) total load;
- `"pickup"`: Takahashi et al. (2000): bed load a (theta - theta_c)^1.5
  (R g d^3)^(1/2) and pickup b (theta - theta_c)^2 (R g d)^(1/2) against
  settling, with a, b and the critical friction velocity of Takahashi et
  al. (2011) for 0.166, 0.267 and 0.394 mm (Sugawara et al. 2014, table 1;
  interpolated in log grain size and held at the end values outside that
  range, an assumption), the suspended load capped at `saturation`
  (default 0.02) and bed load cut by `slope_effect` (default 5) x the bed
  slope along the flow.

The bed shear that moves sand comes from the Manning n of the ground
(as in published tsunami sediment models); `bed_roughness = 0.03` takes
it from a sand bed instead (the drag of plants and buildings slows the
flow but moves no sand). The two bound the real case: plants also shed
turbulence that keeps sand in suspension. Sand comes from the shoreface
and from land within `beach_width` m of the shore; land beyond only
receives sand unless `land_erosion` is set. With `bed_feedback = true`
the bed changes the flow as it is eroded and built up during the event.

```toml
[highEnergyEvents]
event_times = [0.5]
inundation_distance = 420.0
source_depth = 30.0
flow_surface = "wave"
wave_capacity = "pickup"
wave_height = 0.0                # m (0: fitted to inundation_distance)
wave_period = 1200.0             # s (default 1200)
wave_count = 1                   # default 1
land_roughness = 0.05            # Manning n (0: 0.03)
beach_roughness = 0.03           # sea floor and beach band (0: land's)
beach_width = 25.0               # m (default 0)
bed_feedback = true
shelf_distance = [0, 500, 1000]  # m seaward of the shoreline ...
shelf_depth = [8.0, 9.2, 10.7]   # ... and m deep, out to the shelf edge
```

*Tests against the 2004 Indian Ocean tsunami.* The solver was run with
natural settings only: the measured shelf (GEBCO 2020, 15 arc seconds),
the observed range of periods of the 2004 tsunami (1200 to 2400 s; 1200
s fits best everywhere), one wave per event (the examples have one event
per observed wave), saturation 0.02 and slope effect 5 (Sugawara et al.
2014 reference values), sand-bed n 0.03 on the sea floor and the beach,
land n 0.03 to 0.12 (from land use, checked against measured flow depth
where there is one) and a 25 or 50 m beach band (field reports). Only the
wave height is fitted, to the measured inundation; nothing is fitted to
the deposits. Results with the best of these settings (1200 s, land n
0.05, 25 m band; in brackets with `bed_roughness = 0.03`):

- Thailand (Khao Lak, Szczucinski 2012; three groups of transects by
  run-up, below 3 m, 3 to 6 m and above 6 m). Inputs measured:
  inundation and run-up of each group, thickest sheet, distance of the
  10 cm limit, the shelf (GEBCO along 8.75 N). Assumed: a plain of
  uniform slope per group, the same shelf for all groups, the shoreface
  and grain mix of example 62. Result: thickest 8, 15 and 39 cm (6-17,
  6-12, 8-25) against 7, 42 and 52 cm, 10 cm limit none, 542 and 412 m
  against none, 410 and 580 m: two of the three thickest sheets within a
  factor 2, the limits within about a third; as close as the best of a
  scan outside the natural ranges (periods of 300-600 s, 3-5 waves per
  event). Forcing not modelled: in Thailand the 2004 tsunami came in
  trough first (the sea drew back before the first wave), the model's
  wave crest first.
- Kalpakkam (example 66, Srinivasalu et al. 2007). Inputs measured: the
  ground profile, inundation 420 m, run-up 4.2 m, sheet thickness along
  the transect (36, 28, 12, 6 and 2 cm at 50 to 400 m, 54 m3 per m of
  coast), the shelf (GEBCO along 12.53 N). Assumed: shoreface 1:60 to 30
  m (GEBCO does not resolve the first kilometres), grain mix of example
  62. Flow: 2.8 m/s at the shore and 2.3 m/s 100 m inland (no measured
  speed on this transect). Result: 3 m3/m on land (4-5), under 1 cm
  (under 2) at every point: about 15 times too little. Not reproducible
  with these inputs: (1) the digitised ground is 3.4 m high at the
  measured inundation limit against the 4.2 m run-up reported, so a 1D
  flow that stops at 420 m is weaker than the real one; a survey that
  gives both on one profile is needed; (2) the nearshore (0 to 2 km,
  0-30 m deep) is not measured and sets how the wave steepens and how
  much sand it picks up; (3) no wave record at the site (the water level
  or arrival time at the coast, or a nearby tide gauge, would fix the
  height and shape of the wave instead of fitting it); (4) the 1D flow
  cannot concentrate into channels or around the dunes and buildings.
- Ranganathapuram (example 62, Bahlburg and Weiss 2007). Inputs measured:
  inundation 580 m, run-up 4.85 m, flow at least 3.5 m deep, sheet 21,
  12, 10 and 9 cm at 120, 160, 177 and 207 m of coarse and medium sand
  without landward fining. Assumed: the position of the site (not
  confirmed here), so the shelf is the Kalpakkam one; a plain of uniform
  slope 1:120 and a shoreface 1:60. Flow: 3.5, 3.2 and 2.9 m deep and
  2.8-2.5 m/s at 120, 160 and 207 m with land n 0.05; 4.0, 3.6 and 3.3 m
  and 2.5-2.2 m/s with n 0.08 (measured: at least 3.5 m deep; published
  inversions 2.5 to 5 m/s). Result: 2.0, 2.0, 1.6 and 1.3 cm (1.9-3.4,
  even along the transect as measured): 5 to 10 times too little. The
  flow is in the measured range of depth but at the low end of the
  inverted speeds, and at those speeds the pickup holds mostly fine
  sand, while the sheet is coarse and medium. Needed: the site's
  position and shelf, its nearshore bathymetry and ground profile, and a
  wave record (as for Kalpakkam).

A trace of one wave at Ranganathapuram shows where the sand goes: the
inflow carries up to 6 m3 per m of coast over the land, the backwash
takes most of it back and lays it on the shoreface 100 to 1000 m out.
Hindered settling (Richardson and Zaki 1954), leaving the 1 mm class out
of the pickup and a steeper beach face (1:15 to 3 m) did not change the
sheet. A scan outside the natural ranges (periods of 300 and 600 s, 3 to
5 waves per event, saturation 0.04) fits some sites better but describes
a different wave and is a sensitivity test only. Use `"linear"` or
`"friction"` for calibrated results.

*Uncertain inputs: run the wave solver as an ensemble.* In these tests
the misfit comes mostly from inputs that were not measured at the sites:
- where the inputs are measured best (Thailand) the natural settings come
  within a factor 2 of the sheet;
- where the flow was measured (Ranganathapuram) the flow depth is
  reproduced;
- in Thailand the measured sheets lie inside the spread of the natural
  inputs; in India they lie inside it only with waves the 2004 records
  do not show (several short waves of 300-600 s per event), so there an
  input that was not varied (the nearshore, the ground profile, the shape
  of the wave) or the limits below must explain the rest;
- the sheet is the small remainder of a large inflow less the backwash
  (about 6 m3 per m of coast in, under 3 left at Ranganathapuram), so a
  small change of the flow changes it a lot.

One run is therefore not a prediction of a sheet. Fix the inputs that are
measured, give the others their published ranges, run an ensemble
(`--ensemble`, section 6) and compare the measured sheet with the spread
of the members.

| Input | At the test sites | Range to give | Effect in the tests |
|---|---|---|---|
| `wave_period` | no wave record | 1200-2400 s (2004 tsunami) | 1200 to 2400 s: about 3 times less sand (Kalpakkam 3.2 to 1.1 m3/m, Thailand thickest 29 to 11 cm, means over the other inputs) |
| number and shape of the waves (`wave_count`, events) | accounts of several waves (three at Kalpakkam); no record | the observed number of waves | 1 to 5 waves per event (scan without the shelf): Kalpakkam 10 to 53 m3/m, Ranganathapuram 2 to 21 cm, Thailand thickest 18 to 68 cm |
| inundation and run-up (`wave_height = 0` fits the height to them) | measured, at Kalpakkam not on the same profile as the ground | the field values and the ground of the same survey | the ground 3.4 m high at the limit against 4.2 m run-up: weaker flow, about 15 times too little sand |
| shelf and nearshore (`shelf_distance`, `shelf_depth`, shoreface) | GEBCO 2020; 0-2 km (0-30 m deep) not measured, a 1:60 shoreface assumed | a survey or chart of the nearshore; otherwise a range of nearshore depths | the GEBCO shelf added: about 2 times more sand (Kalpakkam 1.4 to 3.2 m3/m at 1200 s, Thailand thickest at most 24 to 49 cm) |
| `land_roughness` | from land use; checked against the flow depth at Ranganathapuram | 0.03-0.12 (land use) | 0.03 to 0.08: Thailand thickest 10 to 26 cm (means), Kalpakkam 1.8 to 2.1 m3/m |
| `bed_roughness` | not measurable | 0 and 0.03 (the two bounds) | 0.03: India 1.2 to 1.7 times more sand, Thailand thickest 8, 15, 39 cm becomes 6-17, 6-12, 8-25 |
| `beach_width` | field reports | 25-50 m | 25 to 50 m: up to 1.3 times more sand with the shelf |
| `saturation` | not measurable | 0.02 (reference value); higher only as a test | 0.02 to 0.04: about 1.5 times more sand |
| grain mix and thickness of the source | assumed (example 62) | samples of the beach and shoreface | not tested |

Two limits are in the code, not in the inputs, and no range of inputs
removes them: the flow is 1D (it cannot concentrate into channels or
around dunes and buildings, or spread sideways), and the wave is a train
of sine waves, crest first (no leading trough, as in Thailand in 2004, and
no short waves riding on the long one). A member that matches the sheet
checks the model only when all its inputs lie in their measured or
published ranges; no single set of inputs fitted the three sites together,
so each site needs its own measured inputs. A site where the measured
sheet lies outside the spread of the members points to a missing input or
to these limits. Example: Kalpakkam with the GEBCO shelf, the period, the
land roughness and the depth of the first shelf point uncertain:

```toml
run = "kalpakkam/run.toml"        # flow_surface = "wave", shelf_* given
output = "kalpakkam/ensemble"
method = "latin_hypercube"         # or "morris" to rank the inputs
members = 40
seed = 66

[[parameter]]
key = "highEnergyEvents.wave_period"
min = 1200
max = 2400

[[parameter]]
key = "highEnergyEvents.land_roughness"
min = 0.03
max = 0.08
scale = "log"

[[parameter]]
key = "highEnergyEvents.shelf_depth[1]"  # m, depth at the shoreline end
min = 4
max = 12

[[measure]]
name = "land_volume_km3"           # sand on the land
kind = "volume"
x = [1800, 2250]

[[measure]]
name = "sheet_50_100m"             # sheet 50-100 m inland, m
kind = "thickness"
x = [1850, 1900]
```

With 6 members (about 3 minutes each, three at a time) the sand on land
ranged from 0.2 to 2.5 m3 per m of coast and the sheet 50-100 m inland
from 0.01 to 0.5 cm, set mostly by the period (rank correlation -1) and
the land roughness (0.7), against 54 m3/m and 28-36 cm measured: the
measured sheet lies outside the spread, so at Kalpakkam the period,
roughness and nearshore depth do not explain the misfit.

Coastal keys and floods can be given together. The event deposits go into
the top layer of the step. Maps per step: `HEE_DEPOSIT` and `HEE_EROSION`
(m, all events of the step), `HEE_FLOW_DEPTH` and `HEE_SPEED` (m, m/s,
largest of the events of the step). The log gives the volumes taken from
the shoreface and laid on land, and for floods the volumes eroded, brought
to the sea and carried over the grid edge.

**Inverse calculations.** `python -m highenergy.events in.toml
[out.csv]` works outside a run: flow speed (and depth for given Froude
numbers) to move boulders (`[[boulder]]`: Nandasena et al. 2011 sliding,
rolling and lifting, Nott 2003 for comparison, ranges of lift
(after Cox et al. 2020) and friction coefficients (`lift_range`,
`friction_range`), and with `case_table = true` a second file
`<out>_cases.csv` with every threshold for each boulder and case), flow speed from a sand sheet
(`[[sheet]]`: Jaffe and Gelfenbaum 2007) from the largest grain moved
and the reach of the fine grains (`[[advection]]`: Moore et al. 2007),
and the Manning speed of a flood section (`[[channel]]`: from a hydraulic
radius, or the depth from a discharge and width). The
keys are listed at the top of `highenergy/events/__main__.py`; a
boulder may carry its own `drag` coefficient. Inputs with published values:
`examples/62_tsunami_sand_sheet/inverse.toml` and the field case
`case_studies/eastern_samar_boulders/inverse.toml` (Typhoon Haiyan
boulders, May et al. 2015), `case_studies/chamoli_boulders/inverse.toml`
(Chamoli 2021: a 20 m boulder and a flood section).
`validation/high_energy_benchmarks.py` checks the equations against the
published values. It writes them to `validation/output/`:
- `high_energy_benchmarks.csv`: published and module values of the named
  checks;
- `nandasena2011_appendix_a.csv`: the 244 boulders.

Examples: `62_tsunami_sand_sheet`, `63_outburst_flood_fan`,
`64_storm_washover_reworking`, `65_tsunami_sensitivity_ensemble`,
`66_kalpakkam_tsunami_sheet`. Field case of the coastal event:
`case_studies/sendai_plain` (2011 tsunami, six transects, Abe et al. 2012).

**Preservation.** `python -m highenergy.events.preservation
run.toml [--mixing 0.02 0.05 0.10] [--erosion 0] [--row N] [--csv out.csv]`
reads a finished run (input and result, both unchanged). It treats the sheet
as kept where it is at least the soil-mixing depth plus the erosion thick
(Szczuciński 2012), and gives for every mixing depth:
- the furthest distance from the sea with such a sheet (m and % of
  `inundation_distance`);
- the % of the sheet area and volume kept.

Distance is measured over the land, as the coastal events measure it. Field
case: `case_studies/thailand_preservation` (2004 tsunami, three run-up groups).

## 5. Results (`.grid`, `.gridb`)

```
TITLE = "..."
SED_DIAMETERS =  1 0.5 0.25 0.125
CELLSIDE = 10
XORIGIN = 0
YORIGIN = 0
ROTATION = 0
                                ! blank line before each time step
TIME = 0                        ! initial state
SEALEVEL = 0
BATHYMETRY =
  <ny rows of nx values>
SED1 =
  <ny rows of nx values, 3 decimals>
SED2 = ...
HEE_DEPOSIT, HEE_EROSION, HEE_FLOW_DEPTH, HEE_SPEED  ! 0

TIME = 1                        ! then once per step
SEALEVEL = ...
SURFACE_P1 = ...
SED1 = ... SEDn = ...
HEE_DEPOSIT, HEE_EROSION, HEE_FLOW_DEPTH, HEE_SPEED  ! (m, m, m, m/s)
```

- One block per time step; block k is layer k of the stratigraphy. The surface
  is the surface at the end of the step; `SEDi` is the fraction of sediment
  type i in the deposit of that step.
- Grids are written as ny rows, south row first.
- `HEE_DEPOSIT` and `HEE_EROSION` hold all events of the step,
  `HEE_FLOW_DEPTH` and `HEE_SPEED` the largest of them (section 4).

### Binary results (`.gridb`)

The same keywords and values as the text result, each value a 32-bit float,
so nothing is rounded and the file is smaller. A `.gridb` result can be used
wherever a `.grid` result can (maps, the preservation tool).
`highenergy.io.gridb.gridb_to_text` turns it into text.

Layout, little-endian:

| Part | Contents |
|---|---|
| header | 8 bytes `SEDGRIDB`, uint32 version (1) |
| record | uint8 kind, uint16 keyword length, keyword bytes, then the data |
| kind 0 | blank line (separates time steps) |
| kind 1 | number: float32 |
| kind 2 | vector: uint32 n, n float32 |
| kind 3 | grid: uint32 nx, ny, then ny rows of nx float32 (south row first) |
| kind 4 | grids: uint8 as-column, uint32 nx, ny, nz, then nz grids |
| kind 5 | raw data: uint32 nw, then nw times (nx, ny, nz and nz grids) |
| kind 6 | curve: uint32 n, n pairs (x, y) float32 |
| kind 7 | string: uint32 length, bytes |
| kind 8 | strings: uint8 as-column, uint32 count, count times (uint32 length, bytes) |
| kind 9 | rows of numbers: uint32 lines, each (uint32 n, n float32) |
| kind 10 | text line: uint32 length, bytes |

## 6. Command line, measures, ensembles and calibration

```
python -m highenergy [--set key=value ...] [--measures file.toml] run.toml [run2.toml ...]
python -m highenergy --ensemble ensemble.toml
```

**`--set key=value`** changes one value of the run files as they are read,
before they are checked; it can be given any number of times. The key is
the path of the value in the run file: table names and keys separated by
`.`, and elements of arrays and of `[[...]]` tables counted from 1 in
brackets. The value is written as in TOML:

| Setting | Changes |
|---|---|
| `output='runs/a/result.gridb'` | the result file (a TOML literal string: no escapes, also for Windows paths) |
| `highEnergyEvents.froude_number=1.2` | `froude_number` in `[highEnergyEvents]` |
| `highEnergyEvents.flood[1].peak_discharge=5000` | `peak_discharge` of the first `[[highEnergyEvents.flood]]` table |
| `highEnergyEvents.event_times[2]=1.6` | the second event time |
| `time.sealevel_curve[2][2]=-20` | the level of the second point of the sea-level curve |

A key may be new in a table that exists (it is then checked like any key);
tables and elements on the way must exist. The settings are listed at the
start of the run's log.

**`--measures file.toml`** reads the `[[measure]]` tables of the file (other
keys are ignored) and writes their values at the end of each run to
`measures.csv` in the folder of the result (`measure,value` lines; `nan`
where there is nothing to measure):

| Key | Value |
|---|---|
| `name` | name of the measure (no spaces, commas or quotes) |
| `kind` | `thickness` (mean thickness of the deposit over the region, m), `volume` (km3), `fraction` (part of the deposit made of the sediments listed), `net_to_gross` (part of the deposit in layers in which the sediments listed make at least `cutoff`), `elevation` (mean surface, m), `shoreline` (mean distance of the shoreline from the grid origin, km), `thickness_misfit` (root mean square, m, of the deposit thickness of the sediments listed less the map `map`: an observed isopach), `surface_misfit` (root mean square, m, of the surface at the end less the map `map`: an observed horizon) |
| `sediments` | sediments counted (from 1; default all) |
| `cutoff` | `net_to_gross`: least part of the sediments listed in a net layer (default 0.5) |
| `from` | `shoreline`: the land side, `"west"` (default), `"east"`, `"south"` or `"north"`; along each row (or column) of the region the shoreline is the first node below sea level coming from that side, and the measure is the mean over the rows that have one |
| `map` | `thickness_misfit`, `surface_misfit`: the map file (`.grid` or `.gridb`, the size of the grid; a map of another size gives `nan`); its path follows the rule of run files |
| `x`, `y` | region, in m from the grid origin: a number (the nearest row or column of nodes) or `[min, max]`; the whole grid when not given |

The deposit is everything above the basement at the end of the run, after the
events; the sea level is the one
at the end.

**`--ensemble ensemble.toml`** runs a base run file many times, each member
with some of its values changed, collects the measures of every member and
says which values the measures depend on most. Example
(`examples/65_tsunami_sensitivity_ensemble/ensemble.toml`):

```toml
run = "examples/65_tsunami_sensitivity_ensemble/run.toml"
output = "examples/65_tsunami_sensitivity_ensemble/output/ensemble"
method = "morris"  # elementary effects
trajectories = 8  # 8 x (4 + 1) = 40 members
levels = 4
seed = 65
threads = 4

[[parameter]]
key = "highEnergyEvents.froude_number"
min = 0.5
max = 1.5

[[parameter]]
key = "highEnergyEvents.shore_flow_depth"  # m
min = 3
max = 6

[[parameter]]
key = "highEnergyEvents.inundation_distance"  # m
min = 300
max = 700

[[parameter]]
key = "highEnergyEvents.source_thickness"  # m per event
min = 0.006
max = 0.024

[[measure]]
name = "near_sheet_m"  # mean sheet thickness 0-100 m inland
kind = "thickness"
x = [1800, 1900]  # the shore is at 1.8 km

[[measure]]
name = "far_sheet_m"  # mean sheet thickness 300-400 m inland
kind = "thickness"
x = [2100, 2200]

[[measure]]
name = "land_volume_km3"  # sand on the land
kind = "volume"
x = [1800, 2500]

[[measure]]
name = "far_coarse_fraction"  # coarse and medium sand 300-400 m inland
kind = "fraction"
sediments = [1, 2]
x = [2100, 2200]
```

| Key | Value |
|---|---|
| `run` | base run file |
| `output` | folder of the members (made if needed) |
| `method` | `latin_hypercube` (default), `grid`, `morris`, `list` or `calibrate` (below) |
| `members` | `latin_hypercube`: number of members (at least 2) |
| `levels` | `grid`: values per parameter (default 3; a `[[parameter]]` may give its own); `morris`: values per parameter on the Morris grid (default 4) |
| `trajectories` | `morris`: number of trajectories (default 10) |
| `seed` | seed of the random numbers (default 1): the same seed gives the same members on every computer |
| `threads` | members run at a time (default 0: one per processor core) |
| `keep_results` | keep the result of each member (default false: only its log and measures) |
| `max_runs` | `calibrate`: most members (default 100) |
| `tolerance` | `calibrate`: stop when the simplex is smaller than this part of each range (default 0.01) |
| `initial_step` | `calibrate`: the first steps from the start, as a part of each range (default 0.25) |
| `[[parameter]]` | `key` (a path as for `--set`), `min` and `max` (all methods but `list`), `scale` (`"linear"`, default, or `"log"`: values spread evenly in log10, `min` > 0), `levels` (`grid`), `values` (`list`), `start` (`calibrate`: the first guess, default the middle of the range) |
| `[[measure]]` | as for `--measures` (at least one) |
| `[[target]]` | `calibrate` (at least one): `measure` (a name of the `[[measure]]` tables), `value` (observed) and `sigma` (its uncertainty, default 1) |

Methods:

- `latin_hypercube`: each parameter's range is cut into `members` equal
  parts with one value in each, and the parts of the parameters are
  paired at random. Sensitivity: the Spearman rank correlation of each
  measure with each parameter (−1 to 1).
- `grid`: every combination of `levels` values per parameter, from `min` to
  `max` (the last parameter changing fastest). Sensitivity as above.
- `morris`: Morris elementary effects. Each trajectory starts at a random
  point of a grid of `levels` values per parameter and changes one
  parameter at a time, in random order, by `levels / (2 (levels − 1))` of
  its range (2/3 for 4 levels); `trajectories × (parameters + 1)` members.
  The elementary effect of a step is the change of the measure divided by
  the change of the parameter as a part of its range. Sensitivity:
  `mu_star` (mean of the absolute effects: how much the measure depends on
  the parameter), `mu` (mean effect, with its sign) and `sigma` (their
  standard deviation: large when the effect depends on the other
  parameters or is not linear), in measure units per whole range.
- `list`: the members take the `values` of the parameters in turn (every
  parameter gives as many). No sensitivity.
- `calibrate`: a Nelder–Mead simplex search for the values that fit the
  targets best. The misfit of a member is the mean over the targets of
  `((measure − value) / sigma)²` (10^30 for a failed member or a `nan`
  measure). The search works with each range scaled to [0, 1] (`log`
  parameters in log10) and stays in it. The first simplex is the start and
  one point `initial_step` away along each parameter. Each iteration then
  runs the reflection, expansion, outside and inside contraction of the
  worst point at once and keeps the one the Nelder–Mead rules take (a
  shrink runs the other points again); a point already run is not run
  again. Because all four run, the search takes the same path at any
  number of `threads`. It stops when every point of the simplex is
  within `tolerance` of the best, or when the next iteration would pass
  `max_runs`. For a misfit map (`thickness_misfit`, `surface_misfit`) the
  target is `value = 0`, with `sigma` the misfit the model can be
  expected to reach.

The values are written with six significant digits and the members run
with exactly those. A parameter that must be a whole number (e.g.
`time.step_count`) is used as the run file uses it (step counts are
rounded to the nearest).

Each member runs as its own `python -m highenergy` process (the program that runs the
ensemble), with `--set` for its values and its result, and `--measures`
with the ensemble file: `output/member_001/` holds its `run.log` and
`measures.csv` (and `result.gridb` with `keep_results`). Paths in the
ensemble file follow the rule of run files (the current folder, or the
ensemble file's folder with `HIGHENERGY_RUN_RELATIVE`); the base run file reads
its own paths as when it runs alone. The base run file is checked with the
values of the first member before any member runs. A failed member is
marked `failed` in `members.csv` and left out of the sensitivity.

Outputs in the `output` folder:

| File | Contents |
|---|---|
| `members.csv` | `member,status,<parameter keys>,<measure names>`: one line per member, its values and measures |
| `sensitivity.csv` | `morris`: `measure,parameter,mu_star,mu,sigma,rank`; `latin_hypercube` and `grid`: `measure,parameter,spearman,rank`; rank 1 is the parameter the measure depends on most |
| `members.csv` (`calibrate`) | `member,status,stage,<parameter keys>,<measure names>,misfit`, in the order run; `stage` is `start`, `reflect`, `expand`, `contract_out`, `contract_in` or `shrink` |
| `best.csv` (`calibrate`) | `kind,name,value,observed,sigma`: the best member (`member`), its misfit (`misfit`), values (`parameter`) and measures (`measure`, with the observed value and sigma of the targets) |

The log of the ensemble lists, for each measure, the parameters from the
most to the least influential; calibrating, the best misfit of each
iteration, the fit of the best member to each target and the command
that runs it.

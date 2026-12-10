# HighEnergyEvents

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25068897.svg)](https://doi.org/10.5281/zenodo.25068897)

HighEnergyEvents models the deposits of high-energy events on a gridded
surface:

- **Coastal events** (tsunamis, storm surges): sand is taken from the
  shoreface, carried over the land and laid down as a sheet that thins
  landward (advection and settling after Moore et al. 2007). The water
  surface is either a linear profile from the shore to the run-up limit,
  or an experimental 1D shallow-water wave solver.
- **Inland floods** (extreme and outburst floods): the flood is routed down
  the surface, erodes and deposits towards a transport capacity (a factor,
  or the Engelund and Hansen 1967 total load), and sends fine sediment into
  the sea or a lake as a plume.

It also includes tools that work outside a run:

- **Inverse calculations**: the flow speed needed to move boulders
  (Nandasena et al. 2011, Nott 2003), the flow speed from a sand sheet
  (Jaffe and Gelfenbaum 2007), the reach of fine grains (Moore et al. 2007)
  and the Manning flow of a flood section.
- **Preservation**: how much of a sheet survives soil mixing and erosion
  (Szczuciński 2012).
- **Ensembles and calibration**: Latin hypercube, grid, Morris and list
  ensembles, and Nelder–Mead calibration. Event inputs are rarely known
  well, so ensembles are the normal way to use the program (see
  `docs/USER_GUIDE.md`, section 4).

## Install

Python 3.10 or later, with numpy and numba:

```
pip install -r requirements.txt
```

or install the package (this also gives a `highenergy` command):

```
pip install .
```

## Run

From this folder:

```
python -m highenergy examples/62_tsunami_sand_sheet/run.toml
python -m highenergy --ensemble examples/65_tsunami_sensitivity_ensemble/ensemble.toml
python -m highenergy.events examples/62_tsunami_sand_sheet/inverse.toml out.csv
python -m highenergy.events.preservation examples/66_kalpakkam_tsunami_sheet/run.toml --mixing 0.02 0.05 0.10
```

A run writes a result file (`.grid` text or `.gridb` binary) holding the
surface, the grain fractions of each layer and the event maps
(`HEE_DEPOSIT`, `HEE_EROSION`, `HEE_FLOW_DEPTH`, `HEE_SPEED`). The log
gives the volumes taken from the shoreface and laid on land. Every input
key, output and tool is described in [docs/USER_GUIDE.md](docs/USER_GUIDE.md).

## Contents

| Folder | Contents |
|---|---|
| `highenergy/` | the program: `events/` (event physics, wave solver, inverse and preservation tools), `model/` (run, ensembles, measures), `io/`, `core/`, `processes/` (flood routing) |
| `docs/` | user guide |
| `examples/` | five runs with their results and a `NOTE.md` each (setting, nearest analog, what to check) |
| `case_studies/` | field cases with published data |
| `validation/` | checks of the equations against published values, and the 244 boulders of Nandasena et al. (2011) |

### Examples

| Example | Event |
|---|---|
| `62_tsunami_sand_sheet` | tsunami sand sheets on a beach and coastal plain (2004, Tamil Nadu) |
| `63_outburst_flood_fan` | glacial lake outburst flood: valley cut and fan delta (2023, Sikkim) |
| `64_storm_washover_reworking` | storm washover sheets reworked by a rising sea |
| `65_tsunami_sensitivity_ensemble` | Morris sensitivity ensemble of a tsunami sand sheet |
| `66_kalpakkam_tsunami_sheet` | tsunami sheet on a measured coastal profile (2004, Kalpakkam) |

### Case studies

| Case | Data |
|---|---|
| `sendai_plain` | 2011 Tohoku-oki tsunami, six transects (Abe et al. 2012) |
| `thailand_preservation` | 2004 tsunami, Andaman Sea coast of Thailand: what survives (Szczuciński 2012) |
| `eastern_samar_boulders` | Typhoon Haiyan 2013 boulders (May et al. 2015) |
| `chamoli_boulders` | Chamoli 2021 debris flow: a 20 m boulder and a flood section |

Run the checks with:

```
python validation/high_energy_benchmarks.py
python case_studies/sendai_plain/run_sendai.py
python case_studies/thailand_preservation/run_thailand.py
```

## Limits

- The wave solver is experimental: the flow is 1D along each row, and the
  waves are sine waves that arrive crest first.
- Results depend strongly on inputs that are seldom measured (wave
  period, shelf depth, roughness, sediment source). Run ensembles over
  their likely ranges and compare the field data with the spread, not with
  one run.

## Citation

Cite the software with its Zenodo DOI: [10.5281/zenodo.25068897](https://doi.org/10.5281/zenodo.25068897)
(all versions; version 1.0.3 is [10.5281/zenodo.25070176](https://doi.org/10.5281/zenodo.25070176)).

## Licence

GNU General Public License v3 (see `LICENSE`).

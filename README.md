# EUDR plot check: Indonesia

A reproducible, plot-level deforestation check built on Google Earth Engine and Python. For each farm or sourcing plot it answers the core EUDR question: **was this land forest on 31 December 2020, and has that forest been cleared or degraded since?**

It combines one forest baseline with two independent change datasets, runs geometry QA before anything is analysed, and flags the plots where the datasets disagree, since that is where manual review matters most.

> The plots in `data/sample_plots.geojson` are **synthetic shapes** placed in regions of Indonesia where forest change is widely studied (Riau, Jambi, West and Central Kalimantan, South Papua). They are not real farms or suppliers.

## What it does

```
GeoJSON plots ──► 1. Geometry QA (local) ──► 2. Indicators (Earth Engine) ──► 3. Status per plot ──► CSV, GeoJSON, map, summary
```

1. **Geometry QA** (`plotcheck/qa.py`, runs without Earth Engine)
   - repairs invalid polygons (for example self-intersections) and records what was fixed
   - excludes plots outside Indonesia, with a hint when lat/lon look swapped
   - excludes slivers (< 0.01 ha), point geometries and duplicate plot IDs
   - flags overlapping plots using a spatial index
   - computes plot area geodesically on the WGS84 ellipsoid (`pyproj.Geod`), so there is no projection distortion
2. **Indicators** (`plotcheck/analysis.py`), summed per plot in hectares with `ee.Image.pixelArea()`:

   | Indicator | Source |
   |---|---|
   | `forest2020_ha` | JRC GFC2020 forest (`Map == 1`) |
   | `hansen_loss_post_cutoff_ha` | Hansen tree cover loss in 2021 or later |
   | `hansen_loss_in_forest2020_ha` | the same loss, inside GFC2020 forest |
   | `tmf_forest2020_ha` | JRC TMF undisturbed or degraded moist forest in Dec 2020 |
   | `tmf_deforested_post_cutoff_ha` | TMF 2020 forest classed as deforested in any year 2021 onwards |
   | `tmf_degraded_post_cutoff_ha` | TMF undisturbed 2020 forest classed as degraded later (not deforested) |
   | `first_loss_year` | earliest Hansen loss year inside 2020 forest |

3. **Status** (`plotcheck/report.py`)

   | Status | Rule | Risk |
   |---|---|---|
   | `deforestation_detected` | Hansen loss in 2020 forest or TMF deforestation ≥ 0.05 ha | high |
   | `degradation_detected` | TMF degradation ≥ 0.05 ha | medium |
   | `forest_no_change` | forest in 2020, no change above threshold | low |
   | `no_forest_2020` | no 2020 forest in either baseline | low |

   Notes are added when only one dataset shows deforestation, when GFC2020 and TMF disagree on the 2020 baseline, and when tree cover loss falls outside 2020 forest (in Indonesia this is often a plantation harvest cycle rather than deforestation).

## Reference data

| Dataset | Earth Engine ID | Why it is used |
|---|---|---|
| EC JRC Global map of forest cover 2020, V4 | `JRC/GFC2020/V4` | Forest baseline at the EUDR cut-off, 10 m. Published for the EU Observatory; not legally binding, so it is cross-checked with TMF. |
| Hansen / UMD / GLAD Global Forest Change 2000–2025, v1.13 | `UMD/hansen/global_forest_change_2025_v1_13` | Annual stand-replacing tree cover loss, ~30 m. Catches all loss, including plantation harvests, so it is masked to 2020 forest. |
| EC JRC Tropical Moist Forest annual change, v1_2025 | `projects/JRC/TMF/v1_2025/AnnualChanges` | Separates deforestation from degradation in humid tropical forest, 30 m. Covers moist forest only. |

All IDs and thresholds live in `plotcheck/config.py` with a dated log, so moving to a new dataset version is a one-line change and every output states which versions it used.

Citations:
- Bourgoin, C. et al. (2026). *Global map of forest cover 2020 – version 4*. European Commission, Joint Research Centre. doi:10.2905/JRC.3KATEH8
- Hansen, M. C. et al. (2013). High-Resolution Global Maps of 21st-Century Forest Cover Change. *Science* 342, 850–853. doi:10.1126/science.1244693
- Vancutsem, C. et al. (2021). Long-term (1990–2019) monitoring of forest cover changes in the humid tropics. *Science Advances* 7(10). Source: EC JRC.

## Coordinate systems and resolution

- Input is GeoJSON in WGS84 (RFC 7946). A file declaring a projected CRS is rejected so it can be reprojected first, rather than silently misread.
- Plot areas are geodesic. In Earth Engine, hectares come from `ee.Image.pixelArea()`, which is also geodesic, so the reduction CRS does not bias the result.
- Reductions run at 10 m (the GFC2020 resolution). The ~30 m Hansen and TMF layers are sampled with nearest neighbour, so plots under about 1 ha carry edge uncertainty; the 0.05 ha threshold absorbs most single-pixel edge effects.

## Run it

```bash
pip install -r requirements.txt
earthengine authenticate                    # first time only
python run_check.py --plots data/sample_plots.geojson --project YOUR-EE-PROJECT
```

Geometry QA alone needs no Earth Engine account:

```bash
python run_check.py --plots data/sample_plots.geojson --qa-only
```

Outputs go to `outputs/`: `qa_report.csv`, `results.csv`, `results.geojson`, `map.html` (plots coloured by status on satellite imagery) and `summary.md`.

The notebook `notebooks/indonesia_plot_check.ipynb` walks through the same steps with an interactive map of the reference layers.

## Example run (19 December 2026)

Full outputs of a run on the sample plots are in [`examples/2026-12-19/`](examples/2026-12-19/): `results.csv`, `results.geojson`, `qa_report.csv`, `summary.md` and the interactive `map.html`.

![Overview map and one panel per plot, coloured by status](docs/results_2026-12-19.png)

Geometry QA passed 11 of the 15 submitted plots. It excluded one with swapped lat/lon, one sliver, one point and one duplicate ID, repaired a self-intersecting polygon (Q01) and flagged the overlap between P05 and Q05.

| Plot | Status | Area (ha) | 2020 forest, GFC2020 (ha) | Loss in 2020 forest after 2020: Hansen / TMF (ha) | Note |
|---|---|---:|---:|---:|---|
| P01 | deforestation detected | 10.0 | 9.9 | 1.01 / 0 | only Hansen; first loss 2023 |
| P02 | deforestation detected | 3.5 | 0 | 0 / 0.18 | only TMF; baselines disagree |
| P04 | deforestation detected | 7.1 | 1.3 | 0.08 / 0.01 | only Hansen; first loss 2024 |
| P03 | forest, no change | 16.7 | 0 | 0 / 0 | TMF maps 0.77 ha of 2020 forest |
| P05, P07, P09, Q05 | forest, no change | 1.7 to 20.8 | 99 to 100% of plot | 0 / 0 | |
| P06, P08, Q01 | no forest in 2020 | 5.5 to 13.3 | 0 | 0 / 0 | Q01: 0.42 ha loss outside 2020 forest |

What the run shows:
- All three flagged plots are flagged by one dataset only. That is the pattern the check is built to surface: these are the plots that need a look at recent imagery before anyone draws a conclusion.
- P04's loss (0.08 ha) sits just above the 0.05 ha threshold, so it may be edge noise on a ~30 m product.
- GFC2020 and TMF disagree on the 2020 baseline for P02 and P03, which is why the check never relies on a single forest map.
- Tree cover loss outside 2020 forest (P02, Q01) is reported but not counted as deforestation; in Indonesia it is often a plantation harvest.

The figure is made with `python scripts/make_readme_figure.py examples/2026-12-19/results.geojson docs/results_2026-12-19.png` (needs `matplotlib`).

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

GitHub Actions runs the tests and the QA step on every push. The Earth Engine calls are covered by a test that fakes Earth Engine and checks how results are merged.

## Limitations and next steps

- This is a screening result, not a compliance decision. Flagged plots need an imagery and document check.
- No near-real-time alerts yet. Adding RADD or GLAD-S2 alerts would catch clearing that the annual products have not picked up.
- Land use is not assessed. The EUDR counts conversion to agricultural use; ESA WorldCover or commodity maps (oil palm, pulpwood) would help separate plantation rotation from new conversion.
- National data such as Indonesia's forest area status (Kawasan Hutan) and peatland maps would add legality context.
- `getInfo()` suits up to a few thousand plots; larger runs should export with `Export.table`.

## Project layout

```
plotcheck/
  config.py      dataset IDs, versions, thresholds
  qa.py          geometry QA/QC (local)
  analysis.py    Earth Engine indicators
  report.py      status rules and output writers
run_check.py     command-line entry point
notebooks/       step-by-step walkthrough
scripts/         sample plots and the README figure
examples/        dated outputs of real runs
docs/            README figure
tests/           pytest suite
```

## Author

Bayu Nanda Prasetio, forester and geospatial analyst working on EUDR due diligence in Indonesia. [LinkedIn](https://www.linkedin.com/in/bnprasetio)

MIT licence.

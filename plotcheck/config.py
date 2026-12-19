"""All reference datasets and thresholds live here, so a dataset update is a one-line change.

When a new version of a dataset is published in the Earth Engine catalog, update the ID
below, record it in DATASET_LOG and re-run the check. Results are tagged with the IDs used.
"""

# --- EUDR cut-off -------------------------------------------------------------------------
CUTOFF_YEAR = 2020  # EUDR cut-off date is 31 December 2020; loss from 2021 onwards counts.

# --- Reference datasets (Earth Engine catalog IDs) ---------------------------------------
# EC JRC global map of forest cover 2020, V4. Image, band "Map", 1 = forest, 10 m.
GFC2020_ID = "JRC/GFC2020/V4"

# Hansen / UMD / GLAD Global Forest Change 2000-2025, v1.13. Image, ~30 m.
# lossyear is encoded 1-25 for 2001-2025.
HANSEN_ID = "UMD/hansen/global_forest_change_2025_v1_13"
HANSEN_LAST_YEAR = 2025

# EC JRC Tropical Moist Forest annual change, v1_2025. ImageCollection split by continent
# (mosaic it). Bands "Dec1990" ... "Dec2025". Classes: 1 undisturbed TMF, 2 degraded TMF,
# 3 deforested, 4 regrowth, 5 water, 6 other land cover.
TMF_ID = "projects/JRC/TMF/v1_2025/AnnualChanges"
TMF_LAST_YEAR = 2025

DATASET_LOG = [
    # (date checked, dataset, ID)
    ("2026-12-19", "JRC GFC2020", GFC2020_ID),
    ("2026-12-19", "Hansen GFC", HANSEN_ID),
    ("2026-12-19", "JRC TMF", TMF_ID),
]

# --- Processing ---------------------------------------------------------------------------
# Plots are small, so reduce at the finest reference resolution (GFC2020, 10 m). Area is
# taken from ee.Image.pixelArea(), which is geodesic, so the CRS of the reduction does not
# bias the hectares.
REDUCE_SCALE_M = 10
TILE_SCALE = 4

# --- Plot QA ------------------------------------------------------------------------------
# Rough bounding box of Indonesia (lon_min, lat_min, lon_max, lat_max). Plots outside it are
# usually lat/lon swapped or in the wrong CRS.
AOI_BBOX = (94.5, -11.5, 141.5, 6.5)
MIN_PLOT_HA = 0.01  # smaller than this is treated as a sliver / digitising error
OVERLAP_FLAG_FRACTION = 0.01  # flag plot pairs overlapping > 1% of the smaller plot

# --- Classification thresholds ------------------------------------------------------------
MIN_FOREST_2020_HA = 0.05  # less forest than this in 2020 -> "no forest in 2020"
MIN_CHANGE_HA = 0.05  # less change than this is treated as edge noise

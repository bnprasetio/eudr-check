"""Earth Engine part: per-plot forest 2020 baseline and post-cut-off change.

Indicators (all in hectares, summed over each plot with ee.Image.pixelArea()):

forest2020_ha                    JRC GFC2020 forest (Map == 1)
hansen_loss_post_cutoff_ha       Hansen tree cover loss in 2021 or later, anywhere in the plot
hansen_loss_in_forest2020_ha     ... of which inside GFC2020 forest
tmf_forest2020_ha                JRC TMF undisturbed or degraded moist forest in Dec 2020
tmf_deforested_post_cutoff_ha    TMF forest in 2020 that is "deforested" in any year 2021+
tmf_degraded_post_cutoff_ha      TMF undisturbed forest in 2020 that becomes "degraded" in any
                                 year 2021+ (and is not later deforested)
first_loss_year                  earliest Hansen loss year inside GFC2020 forest, if any

Using two independent change datasets is deliberate: Hansen catches all stand-replacing
loss, including plantation harvests, while TMF separates deforestation from degradation in
moist tropical forest. Where they disagree, the plot is flagged for an imagery check.
"""

from __future__ import annotations

import ee

from . import config


def _post_cutoff_years(last_year: int) -> list[int]:
    return list(range(config.CUTOFF_YEAR + 1, last_year + 1))


def build_indicators() -> tuple[ee.Image, ee.Image]:
    """Return (area_stack, first_loss_year). area_stack bands are hectares per pixel."""
    # Baseline: JRC GFC2020 forest mask
    forest2020 = ee.Image(config.GFC2020_ID).select("Map").eq(1).unmask(0)

    # Hansen tree cover loss after the cut-off (lossyear 21 = 2021)
    lossyear = ee.Image(config.HANSEN_ID).select("lossyear")  # masked where no loss
    first_code = config.CUTOFF_YEAR - 2000 + 1
    hansen_loss = lossyear.gte(first_code).unmask(0)
    hansen_loss_forest = hansen_loss.And(forest2020)

    # JRC TMF annual change classes
    tmf = ee.ImageCollection(config.TMF_ID).mosaic()
    tmf2020 = tmf.select(f"Dec{config.CUTOFF_YEAR}")
    tmf_forest2020 = tmf2020.eq(1).Or(tmf2020.eq(2))
    deforested_any = ee.Image(0)
    degraded_any = ee.Image(0)
    for year in _post_cutoff_years(config.TMF_LAST_YEAR):
        band = tmf.select(f"Dec{year}")
        deforested_any = deforested_any.Or(band.eq(3))
        degraded_any = degraded_any.Or(band.eq(2))
    tmf_deforested = deforested_any.And(tmf_forest2020).unmask(0)
    tmf_degraded = degraded_any.And(tmf2020.eq(1)).And(deforested_any.Not()).unmask(0)

    hectares = ee.Image.pixelArea().divide(10_000)
    area_stack = ee.Image.cat(
        [
            forest2020.rename("forest2020_ha"),
            hansen_loss.rename("hansen_loss_post_cutoff_ha"),
            hansen_loss_forest.rename("hansen_loss_in_forest2020_ha"),
            tmf_forest2020.unmask(0).rename("tmf_forest2020_ha"),
            tmf_deforested.rename("tmf_deforested_post_cutoff_ha"),
            tmf_degraded.rename("tmf_degraded_post_cutoff_ha"),
        ]
    ).multiply(hectares)

    first_loss_year = lossyear.updateMask(hansen_loss_forest).add(2000).rename("first_loss_year")
    return area_stack, first_loss_year


def to_ee_collection(clean_fc: dict) -> ee.FeatureCollection:
    """Turn the QA'd GeoJSON into an ee.FeatureCollection keyed by plot_id."""
    features = [
        ee.Feature(ee.Geometry(f["geometry"]), {"plot_id": f["properties"]["plot_id"]})
        for f in clean_fc["features"]
    ]
    return ee.FeatureCollection(features)


def run(clean_fc: dict) -> dict[str, dict]:
    """Compute indicators for every plot. Returns {plot_id: {indicator: value}}.

    Call ee.Initialize(project=...) before this. Suitable for up to a few thousand small
    plots; for more, switch getInfo() to Export.table.toDrive / toCloudStorage.
    """
    plots = to_ee_collection(clean_fc)
    area_stack, first_loss_year = build_indicators()

    sums = area_stack.reduceRegions(
        collection=plots,
        reducer=ee.Reducer.sum(),
        scale=config.REDUCE_SCALE_M,
        tileScale=config.TILE_SCALE,
    )
    firsts = first_loss_year.reduceRegions(
        collection=plots,
        reducer=ee.Reducer.min(),
        scale=config.REDUCE_SCALE_M,
        tileScale=config.TILE_SCALE,
    )

    out: dict[str, dict] = {}
    for feat in sums.getInfo()["features"]:
        props = feat["properties"]
        pid = props.pop("plot_id")
        out[pid] = {k: float(v or 0.0) for k, v in props.items()}
    for feat in firsts.getInfo()["features"]:
        props = feat["properties"]
        year = props.get("min")
        out[props["plot_id"]]["first_loss_year"] = int(year) if year is not None else None
    return out


def visual_layers() -> list[tuple[str, ee.Image, dict]]:
    """Layers for an interactive map (notebook)."""
    area_stack, _ = build_indicators()
    return [
        ("JRC GFC2020 forest", ee.Image(config.GFC2020_ID).select("Map").selfMask(), {"palette": ["4d9221"]}),
        (
            "Hansen loss 2021+ in 2020 forest",
            area_stack.select("hansen_loss_in_forest2020_ha").gt(0).selfMask(),
            {"palette": ["e31a1c"]},
        ),
        (
            "TMF deforested 2021+",
            area_stack.select("tmf_deforested_post_cutoff_ha").gt(0).selfMask(),
            {"palette": ["ff7f00"]},
        ),
        (
            "TMF degraded 2021+",
            area_stack.select("tmf_degraded_post_cutoff_ha").gt(0).selfMask(),
            {"palette": ["ffd92f"]},
        ),
    ]

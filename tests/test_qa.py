import json
from pathlib import Path

import pytest
from shapely.geometry import box

from plotcheck import qa

DATA = Path(__file__).resolve().parents[1] / "data" / "sample_plots.geojson"


def test_geodesic_area_one_hectare_near_equator():
    d = 100 / 111_320  # ~100 m in degrees at the equator
    assert qa.geodesic_area_ha(box(110.0, 0.0, 110.0 + d, 0.0 + d)) == pytest.approx(1.0, rel=0.01)


def test_sample_plots_statuses():
    all_results = qa.check_collection(qa.load_geojson(DATA))
    results = {r.plot_id: r for r in all_results if r.status != "duplicate_id"}
    assert results["P01"].status == "ok"
    assert results["Q01"].status == "repaired"
    assert results["Q02"].status == "outside_aoi"
    assert "lat/lon" in results["Q02"].notes[0]
    assert results["Q03"].status == "sliver"
    assert results["Q04"].status == "point"
    assert any(n.startswith("overlaps Q05") for n in results["P05"].notes)
    assert any(n.startswith("overlaps P05") for n in results["Q05"].notes)
    p04 = [r for r in all_results if r.plot_id == "P04"]
    assert [r.status for r in p04] == ["ok", "duplicate_id"]


def test_rejects_projected_crs():
    fc = {"type": "FeatureCollection", "crs": {"type": "name", "properties": {"name": "EPSG:32748"}}, "features": []}
    with pytest.raises(ValueError):
        qa.check_collection(fc)


def test_clean_collection_only_has_analysable_plots():
    results = qa.check_collection(qa.load_geojson(DATA))
    clean = qa.to_feature_collection(results)
    assert len(clean["features"]) == sum(r.analysable for r in results)
    json.dumps(clean)  # serialisable for Earth Engine

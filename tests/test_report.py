from plotcheck import qa, report
from plotcheck.qa import PlotQA
from shapely.geometry import box


def ind(**kw):
    base = dict(forest2020_ha=0, hansen_loss_post_cutoff_ha=0, hansen_loss_in_forest2020_ha=0,
                tmf_forest2020_ha=0, tmf_deforested_post_cutoff_ha=0, tmf_degraded_post_cutoff_ha=0)
    base.update(kw)
    return base


def test_deforestation_agreeing_datasets():
    c = report.classify(ind(forest2020_ha=8, tmf_forest2020_ha=8, hansen_loss_in_forest2020_ha=2,
                            hansen_loss_post_cutoff_ha=2, tmf_deforested_post_cutoff_ha=1.8), 10)
    assert c["status"] == "deforestation_detected" and c["risk"] == "high"
    assert c["notes"] == []
    assert c["forest2020_pct"] == 80.0


def test_deforestation_only_one_dataset_flags_disagreement():
    c = report.classify(ind(forest2020_ha=8, tmf_forest2020_ha=8, hansen_loss_in_forest2020_ha=1,
                            hansen_loss_post_cutoff_ha=1), 10)
    assert c["status"] == "deforestation_detected"
    assert any("only Hansen" in n for n in c["notes"])


def test_degradation():
    c = report.classify(ind(forest2020_ha=5, tmf_forest2020_ha=5, tmf_degraded_post_cutoff_ha=0.5), 5)
    assert c["status"] == "degradation_detected" and c["risk"] == "medium"


def test_no_forest_with_plantation_harvest_note():
    c = report.classify(ind(hansen_loss_post_cutoff_ha=3), 10)
    assert c["status"] == "no_forest_2020"
    assert any("plantation" in n for n in c["notes"])


def test_forest_no_change_and_edge_noise_ignored():
    c = report.classify(ind(forest2020_ha=10, tmf_forest2020_ha=10, hansen_loss_in_forest2020_ha=0.01,
                            hansen_loss_post_cutoff_ha=0.01), 10)
    assert c["status"] == "forest_no_change"


def test_writers(tmp_path):
    g = box(110.0, -1.0, 110.003, -0.997)
    results = [PlotQA("A1", "ok", area_ha=qa.geodesic_area_ha(g), geometry=g), PlotQA("B1", "sliver", area_ha=0.001)]
    rows = report.build_rows(results, {"A1": ind(forest2020_ha=5, tmf_forest2020_ha=5) | {"first_loss_year": None}})
    report.write_qa_csv(results, tmp_path / "qa.csv")
    report.write_results_csv(rows, tmp_path / "r.csv")
    report.write_results_geojson(rows, results, tmp_path / "r.geojson")
    report.write_map(rows, results, tmp_path / "m.html")
    report.write_summary(rows, results, tmp_path / "s.md")
    assert "forest_no_change" in (tmp_path / "r.csv").read_text()
    assert (tmp_path / "m.html").stat().st_size > 1000
    assert "analysed: 1" in (tmp_path / "s.md").read_text()

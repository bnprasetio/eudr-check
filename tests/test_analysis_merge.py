"""Checks how analysis.run() merges Earth Engine outputs, with Earth Engine itself faked."""

from plotcheck import analysis


class FakeFC:
    def __init__(self, features):
        self._features = features

    def getInfo(self):
        return {"features": [{"properties": dict(p)} for p in self._features]}


class FakeImage:
    def __init__(self, features):
        self._features = features

    def reduceRegions(self, **_kwargs):
        return FakeFC(self._features)


def test_run_merges_sums_and_first_loss_year(monkeypatch):
    sums = [
        {"plot_id": "A", "forest2020_ha": 4.2, "hansen_loss_in_forest2020_ha": 1.1},
        {"plot_id": "B", "forest2020_ha": None, "hansen_loss_in_forest2020_ha": 0},
    ]
    firsts = [{"plot_id": "A", "min": 2022}, {"plot_id": "B"}]
    monkeypatch.setattr(analysis, "to_ee_collection", lambda fc: None)
    monkeypatch.setattr(analysis, "build_indicators", lambda: (FakeImage(sums), FakeImage(firsts)))
    monkeypatch.setattr(analysis.ee, "Reducer", type("R", (), {"sum": staticmethod(lambda: None), "min": staticmethod(lambda: None)}))
    out = analysis.run({"features": []})
    assert out["A"] == {"forest2020_ha": 4.2, "hansen_loss_in_forest2020_ha": 1.1, "first_loss_year": 2022}
    assert out["B"]["forest2020_ha"] == 0.0 and out["B"]["first_loss_year"] is None


def test_post_cutoff_years():
    assert analysis._post_cutoff_years(2025) == [2021, 2022, 2023, 2024, 2025]

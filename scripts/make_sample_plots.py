"""Generate data/sample_plots.geojson: synthetic test plots, NOT real farms or suppliers.

Plot shapes are placed in regions of Indonesia where forest change is commonly studied
(Riau, Jambi, West and Central Kalimantan, South Papua) so that the check returns a mix of
results. A few deliberately broken geometries exercise the QA step.
"""

import json
import math
from pathlib import Path

M_PER_DEG = 111_320.0


def irregular_plot(lon, lat, area_ha, sides=7, wobble=0.25, seed=1):
    """A roughly circular polygon of about area_ha around (lon, lat)."""
    r = math.sqrt(area_ha * 10_000 / math.pi)
    coords = []
    for i in range(sides):
        a = 2 * math.pi * i / sides
        k = 1 + wobble * math.sin(seed * 3.1 + i * 1.7)
        dx = r * k * math.cos(a) / (M_PER_DEG * math.cos(math.radians(lat)))
        dy = r * k * math.sin(a) / M_PER_DEG
        coords.append([round(lon + dx, 6), round(lat + dy, 6)])
    coords.append(coords[0])
    return {"type": "Polygon", "coordinates": [coords]}


PLOTS = [
    # plot_id, province, lon, lat, area_ha
    ("P01", "Riau", 101.95, -0.20, 12),
    ("P02", "Riau", 101.99, -0.17, 4),
    ("P03", "Riau", 102.25, 0.25, 20),
    ("P04", "Jambi", 103.05, -1.70, 8),
    ("P05", "Jambi", 102.80, -1.95, 2.5),
    ("P06", "West Kalimantan", 110.40, -1.90, 15),
    ("P07", "West Kalimantan", 110.10, -1.55, 6),
    ("P08", "Central Kalimantan", 113.90, -2.20, 10),
    ("P09", "South Papua", 140.40, -7.60, 25),
]


def feature(pid, geom, **props):
    return {"type": "Feature", "properties": {"plot_id": pid, "source": "synthetic test plot", **props}, "geometry": geom}


def main():
    feats = [feature(pid, irregular_plot(lon, lat, ha, seed=i + 1), province=prov) for i, (pid, prov, lon, lat, ha) in enumerate(PLOTS)]

    # --- deliberately broken plots for the QA step ---
    d = 0.003
    lon, lat = 110.45, -1.95
    bowtie = [[lon, lat], [lon + d, lat + d], [lon + d, lat], [lon, lat + d], [lon, lat]]
    feats.append(feature("Q01", {"type": "Polygon", "coordinates": [bowtie]}, province="West Kalimantan", qa_case="self-intersecting"))

    swapped = irregular_plot(103.05, -1.75, 5)
    swapped["coordinates"] = [[[y, x] for x, y in swapped["coordinates"][0]]]
    feats.append(feature("Q02", swapped, province="Jambi", qa_case="lat/lon swapped"))

    feats.append(feature("Q03", irregular_plot(102.0, -0.25, 0.003), province="Riau", qa_case="sliver"))
    feats.append(feature("Q04", {"type": "Point", "coordinates": [113.95, -2.25]}, province="Central Kalimantan", qa_case="point"))
    feats.append(feature("Q05", irregular_plot(102.8005, -1.9502, 2.0), province="Jambi", qa_case="overlaps P05"))
    feats.append(feature("P04", irregular_plot(103.30, -1.40, 3.0), province="Jambi", qa_case="duplicate plot_id"))

    out = Path(__file__).resolve().parents[1] / "data" / "sample_plots.geojson"
    out.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, indent=1), encoding="utf-8")
    print(f"wrote {len(feats)} plots to {out}")


if __name__ == "__main__":
    main()

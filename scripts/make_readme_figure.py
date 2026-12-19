"""Static figure for the README from a results.geojson.

    pip install matplotlib
    python scripts/make_readme_figure.py examples/2026-12-19/results.geojson docs/results_2026-12-19.png

Top: overview map of Indonesia with every analysed plot. Below: one zoomed panel per plot,
coloured by status, with the key numbers. Country outlines come from Natural Earth (public
domain) and are downloaded once to a cache folder.
"""

from __future__ import annotations

import json
import math
import sys
import urllib.request
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.patches import Polygon as MplPolygon

ROOT = Path(__file__).resolve().parents[1]
NE_URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_countries.geojson"
NE_CACHE = ROOT / ".cache" / "ne_50m_admin_0_countries.geojson"
BBOX = (94.5, -11.5, 141.5, 6.5)

# Status colours (critical / serious / good, gray for "no forest"); always paired with a text
# label, and deforestation also gets a hatch, so colour never carries the meaning alone.
STYLE = {
    "deforestation_detected": dict(color="#dc3c3d", hatch="////", label="Deforestation after 2020"),
    "degradation_detected": dict(color="#f18a59", hatch="....", label="Degradation after 2020"),
    "forest_no_change": dict(color="#0aac23", hatch=None, label="Forest in 2020, no change"),
    "no_forest_2020": dict(color="#8c8c8c", hatch=None, label="No forest in 2020"),
}
INK, INK2, LAND = "#222222", "#5c5c5c", "#e6e6e6"


def rings(geom):
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    return [p[0] for p in polys]


def load_land():
    if not NE_CACHE.exists():
        NE_CACHE.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(NE_URL, NE_CACHE)
    fc = json.loads(NE_CACHE.read_text(encoding="utf-8"))
    out = []
    for f in fc["features"]:
        for ring in rings(f["geometry"]):
            xs = [p[0] for p in ring]
            ys = [p[1] for p in ring]
            if max(xs) < BBOX[0] - 5 or min(xs) > BBOX[2] + 5 or max(ys) < BBOX[1] - 5 or min(ys) > BBOX[3] + 5:
                continue
            out.append(ring)
    return out


def provinces():
    fc = json.loads((ROOT / "data" / "sample_plots.geojson").read_text(encoding="utf-8"))
    names = {}
    for f in fc["features"]:
        names.setdefault(f["properties"]["plot_id"], f["properties"].get("province", ""))
    return names


def centroid(ring):
    xs, ys = [p[0] for p in ring[:-1]], [p[1] for p in ring[:-1]]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def fmt(v, nd=2):
    return "0" if not v else f"{v:.{nd}f}"


def main(src: str, dst: str) -> None:
    feats = json.loads(Path(src).read_text(encoding="utf-8"))["features"]
    prov = provinces()
    land = load_land()
    run_date = Path(src).parent.name

    n = len(feats)
    ncols = 4
    nrows = math.ceil((n + 1) / ncols)
    fig = plt.figure(figsize=(12, 5.0 + 3.3 * nrows), dpi=150)
    outer = fig.add_gridspec(2, 1, height_ratios=[5.0, 3.3 * nrows], hspace=0.08)
    pgs = outer[1].subgridspec(nrows, ncols, hspace=0.85, wspace=0.12)

    # --- overview ---------------------------------------------------------------------------
    ax = fig.add_subplot(outer[0])
    for ring in land:
        ax.add_patch(MplPolygon(ring, closed=True, facecolor=LAND, edgecolor="#bdbdbd", linewidth=0.4))
    pts = []
    for f in feats:
        x, y = centroid(rings(f["geometry"])[0])
        st = STYLE[f["properties"]["status"]]
        ax.scatter([x], [y], s=70, color=st["color"], edgecolor="white", linewidth=2, zorder=3)
        pts.append((x, y, f["properties"]["plot_id"]))
    # one label per cluster of nearby plots
    used, anchors = set(), []
    order = sorted(range(len(pts)), key=lambda j: pts[j][0])
    for i in order:
        x, y, pid = pts[i]
        if i in used:
            continue
        group = [j for j, (x2, y2, _) in enumerate(pts) if j not in used and abs(x2 - x) < 0.6 and abs(y2 - y) < 0.6]
        used.update(group)
        crowded = any(0 < x - ax0 < 4.5 and abs(y - ay0) < 1.5 for ax0, ay0 in anchors)
        anchors.append((x, y))
        ax.annotate(", ".join(pts[j][2] for j in group), (x, y), xytext=(7, -14 if crowded else 6),
                    textcoords="offset points", fontsize=8.5, color=INK, zorder=4)
    ax.set_xlim(BBOX[0], BBOX[2])
    ax.set_ylim(BBOX[1], BBOX[3])
    ax.set_aspect(1.0)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#d0d0d0")
    ax.set_title(f"Plot-level deforestation check, synthetic sample plots in Indonesia (run {run_date})",
                 loc="left", fontsize=12.5, color=INK, pad=8)

    # --- per-plot panels --------------------------------------------------------------------
    for k, f in enumerate(feats):
        p = f["properties"]
        st = STYLE[p["status"]]
        a = fig.add_subplot(pgs[k // ncols, k % ncols])
        rs = rings(f["geometry"])
        allx = [q[0] for r in rs for q in r]
        ally = [q[1] for r in rs for q in r]
        cx, cy = (min(allx) + max(allx)) / 2, (min(ally) + max(ally)) / 2
        kx = math.cos(math.radians(cy))
        half = max((max(allx) - min(allx)) * kx, max(ally) - min(ally)) * 0.68  # in "north" degrees
        for r in rs:
            a.add_patch(MplPolygon(r, closed=True, facecolor=st["color"], alpha=0.25, edgecolor="none"))
            a.add_patch(MplPolygon(r, closed=True, facecolor="none", edgecolor=st["color"], linewidth=2,
                                   hatch=st["hatch"]))
        a.set_xlim(cx - half / kx, cx + half / kx)
        a.set_ylim(cy - half, cy + half * 1.12)
        a.set_aspect(1 / kx)
        a.set_xticks([])
        a.set_yticks([])
        for s in a.spines.values():
            s.set_color("#d0d0d0")
        a.set_title(f"{p['plot_id']}  {prov.get(p['plot_id'], '')}", loc="left", fontsize=9.5, color=INK, pad=3)
        lines = [st["label"],
                 f"{p['area_ha']:.1f} ha, forest 2020: {fmt(p['forest2020_ha'], 1)} ha",
                 f"Loss 2021+: Hansen {fmt(p['hansen_loss_in_forest2020_ha'])}, TMF {fmt(p['tmf_deforested_post_cutoff_ha'])} ha"]
        if p.get("first_loss_year"):
            lines.append(f"First loss year: {p['first_loss_year']}")
        if "only " in (p.get("notes") or "") or "baseline disagreement" in (p.get("notes") or ""):
            lines.append("Datasets disagree: check imagery")
        a.text(0.0, -0.04, "\n".join(lines), transform=a.transAxes, fontsize=7.6, color=INK2, va="top",
               linespacing=1.4)
        # 100 m scale bar
        m_per_deg = 111_320 * math.cos(math.radians(cy))
        x0, y0 = cx + half / kx - 100 / m_per_deg - half * 0.08 / kx, cy + half * 0.98
        a.plot([x0, x0 + 100 / m_per_deg], [y0, y0], color=INK2, linewidth=1.5)
        a.text(x0 + 50 / m_per_deg, y0 + half * 0.03, "100 m", fontsize=6.5, color=INK2, ha="center", va="bottom")

    # --- legend panel -----------------------------------------------------------------------
    la = fig.add_subplot(pgs[n // ncols, n % ncols])
    la.axis("off")
    handles = [Patch(facecolor=s["color"] + "40", edgecolor=s["color"], linewidth=2, hatch=s["hatch"], label=s["label"])
               for s in STYLE.values()]
    la.legend(handles=handles, loc="upper left", frameon=False, fontsize=8.2, labelcolor=INK)
    la.text(0, 0.02,
            "Loss = 2020 forest lost after the EUDR cut-off.\n"
            "Data: EC JRC GFC2020 V4, Hansen GFC v1.13,\nEC JRC TMF v1_2025. Outlines: Natural Earth.\n"
            "Plots are synthetic, not real farms.",
            transform=la.transAxes, fontsize=7, color=INK2, va="bottom", linespacing=1.35)

    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(dst, bbox_inches="tight", facecolor="white")
    print(f"wrote {dst}")


if __name__ == "__main__":
    main(*sys.argv[1:3])

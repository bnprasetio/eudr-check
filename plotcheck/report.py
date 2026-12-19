"""Turn indicators into a per-plot status and write CSV, GeoJSON, an HTML map and a summary."""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import date
from pathlib import Path

from shapely.geometry import mapping

from . import config
from .qa import PlotQA

STATUS_RISK = {
    "deforestation_detected": "high",
    "degradation_detected": "medium",
    "forest_no_change": "low",
    "no_forest_2020": "low",
}
STATUS_COLOUR = {
    "deforestation_detected": "#d7191c",
    "degradation_detected": "#fdae61",
    "forest_no_change": "#1a9641",
    "no_forest_2020": "#a6a6a6",
}

FIELDS = [
    "plot_id", "status", "risk", "area_ha",
    "forest2020_ha", "forest2020_pct",
    "hansen_loss_post_cutoff_ha", "hansen_loss_in_forest2020_ha",
    "tmf_forest2020_ha", "tmf_deforested_post_cutoff_ha", "tmf_degraded_post_cutoff_ha",
    "first_loss_year", "notes",
]


def classify(ind: dict, area_ha: float) -> dict:
    """Classify one plot from its indicator values (hectares)."""
    m = config.MIN_CHANGE_HA
    hansen_forest = ind.get("hansen_loss_in_forest2020_ha", 0.0)
    hansen_all = ind.get("hansen_loss_post_cutoff_ha", 0.0)
    tmf_def = ind.get("tmf_deforested_post_cutoff_ha", 0.0)
    tmf_deg = ind.get("tmf_degraded_post_cutoff_ha", 0.0)
    forest = ind.get("forest2020_ha", 0.0)
    tmf_forest = ind.get("tmf_forest2020_ha", 0.0)

    notes = []
    if max(hansen_forest, tmf_def) >= m:
        status = "deforestation_detected"
        if (hansen_forest >= m) != (tmf_def >= m):
            source = "Hansen" if hansen_forest >= m else "TMF"
            notes.append(f"only {source} shows deforestation: check recent imagery")
    elif tmf_deg >= m:
        status = "degradation_detected"
    elif forest < config.MIN_FOREST_2020_HA and tmf_forest < config.MIN_FOREST_2020_HA:
        status = "no_forest_2020"
    else:
        status = "forest_no_change"

    if forest < config.MIN_FOREST_2020_HA <= tmf_forest:
        notes.append("TMF maps 2020 forest that GFC2020 does not: baseline disagreement")
    if hansen_all - hansen_forest >= m:
        notes.append("tree cover loss 2021+ outside GFC2020 forest (often plantation harvest)")

    return {
        "status": status,
        "risk": STATUS_RISK[status],
        "forest2020_pct": round(min(100.0, 100 * forest / area_ha), 1) if area_ha else None,
        "notes": notes,
    }


def build_rows(qa_results: list[PlotQA], indicators: dict[str, dict]) -> list[dict]:
    rows = []
    for r in qa_results:
        if not r.analysable:
            continue
        ind = indicators.get(r.plot_id, {})
        c = classify(ind, r.area_ha)
        row = {"plot_id": r.plot_id, "area_ha": r.area_ha, **{k: v for k, v in ind.items()}, **c}
        row["notes"] = "; ".join(r.notes + c["notes"])
        for k in FIELDS:
            if isinstance(row.get(k), float):
                row[k] = round(row[k], 3)
        rows.append(row)
    return rows


def write_qa_csv(qa_results: list[PlotQA], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["plot_id", "qa_status", "area_ha", "analysed", "notes"])
        for r in qa_results:
            w.writerow([r.plot_id, r.status, r.area_ha, r.analysable, "; ".join(r.notes)])


def write_results_csv(rows: list[dict], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def write_results_geojson(rows: list[dict], qa_results: list[PlotQA], path: Path) -> None:
    geoms = {r.plot_id: r.geometry for r in qa_results if r.analysable}
    fc = {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "properties": {k: row.get(k) for k in FIELDS}, "geometry": mapping(geoms[row["plot_id"]])}
            for row in rows
        ],
    }
    path.write_text(json.dumps(fc, indent=1), encoding="utf-8")


def write_map(rows: list[dict], qa_results: list[PlotQA], path: Path) -> None:
    import folium

    geoms = {r.plot_id: r.geometry for r in qa_results if r.analysable}
    if not rows:
        return
    m = folium.Map(tiles="Esri.WorldImagery", control_scale=True)
    for row in rows:
        colour = STATUS_COLOUR[row["status"]]
        popup = "<br>".join(f"<b>{k}</b>: {row.get(k)}" for k in FIELDS if row.get(k) not in (None, ""))
        folium.GeoJson(
            mapping(geoms[row["plot_id"]]),
            style_function=lambda _f, c=colour: {"color": c, "weight": 2, "fillOpacity": 0.35},
            tooltip=f"{row['plot_id']}: {row['status']}",
            popup=folium.Popup(popup, max_width=350),
        ).add_to(m)
    minx = min(g.bounds[0] for g in geoms.values())
    miny = min(g.bounds[1] for g in geoms.values())
    maxx = max(g.bounds[2] for g in geoms.values())
    maxy = max(g.bounds[3] for g in geoms.values())
    m.fit_bounds([[miny, minx], [maxy, maxx]])
    m.save(str(path))


def write_summary(rows: list[dict], qa_results: list[PlotQA], path: Path) -> None:
    qa_counts = Counter(r.status for r in qa_results)
    status_counts = Counter(r["status"] for r in rows)
    lines = [
        f"# Plot check summary ({date.today().isoformat()})",
        "",
        f"Plots submitted: {len(qa_results)}; analysed: {len(rows)}",
        "",
        "## Geometry QA",
        *[f"- {k}: {v}" for k, v in sorted(qa_counts.items())],
        "",
        "## Results",
        *[f"- {k} ({STATUS_RISK[k]} risk): {v}" for k, v in sorted(status_counts.items())],
        "",
        "## Reference data",
        f"- Forest baseline: `{config.GFC2020_ID}`",
        f"- Tree cover loss: `{config.HANSEN_ID}`",
        f"- Tropical moist forest change: `{config.TMF_ID}`",
        f"- Cut-off: 31 December {config.CUTOFF_YEAR}; change threshold {config.MIN_CHANGE_HA} ha",
        "",
        "Screening result only, not a legal compliance decision. Flagged plots need an imagery and document check.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

"""Plot geometry QA/QC that runs locally, before anything is sent to Earth Engine.

Input is a GeoJSON FeatureCollection in WGS84 (RFC 7946). Every plot gets a status:

- ok               valid polygon, inside the AOI, plausible size
- repaired         was invalid (e.g. self-intersecting) and was fixed with make_valid
- sliver           smaller than MIN_PLOT_HA; excluded
- outside_aoi      outside Indonesia; excluded (hint if lon/lat look swapped)
- point            point geometry; excluded from area statistics (needs a polygon)
- no_geometry      missing or empty geometry; excluded
- unsupported      any other geometry type; excluded
- duplicate_id     same plot_id as an earlier plot; the first one is kept, later ones excluded

Overlapping plot pairs are reported as warnings, not exclusions.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from pyproj import Geod
from shapely.geometry import mapping, shape
from shapely.strtree import STRtree
from shapely.validation import explain_validity, make_valid

from . import config

GEOD = Geod(ellps="WGS84")
ANALYSABLE = {"ok", "repaired"}


@dataclass
class PlotQA:
    plot_id: str
    status: str
    area_ha: float | None = None
    notes: list[str] = field(default_factory=list)
    geometry: object | None = None  # shapely geometry, cleaned

    @property
    def analysable(self) -> bool:
        return self.status in ANALYSABLE


def geodesic_area_ha(geom) -> float:
    """Area on the WGS84 ellipsoid, in hectares (no projection distortion)."""
    area_m2, _ = GEOD.geometry_area_perimeter(geom)
    return abs(area_m2) / 10_000


def _in_bbox(geom, bbox) -> bool:
    minx, miny, maxx, maxy = geom.bounds
    return minx >= bbox[0] and miny >= bbox[1] and maxx <= bbox[2] and maxy <= bbox[3]


def _swapped_in_bbox(geom, bbox) -> bool:
    minx, miny, maxx, maxy = geom.bounds
    return miny >= bbox[0] and minx >= bbox[1] and maxy <= bbox[2] and maxx <= bbox[3]


def _polygonal_part(geom):
    """make_valid can return a GeometryCollection; keep only the polygon parts."""
    if geom.geom_type in ("Polygon", "MultiPolygon"):
        return geom
    polys = [g for g in getattr(geom, "geoms", []) if g.geom_type in ("Polygon", "MultiPolygon")]
    if not polys:
        return None
    from shapely.ops import unary_union

    return unary_union(polys)


def check_feature(feature: dict, index: int) -> PlotQA:
    props = feature.get("properties") or {}
    plot_id = str(props.get("plot_id", feature.get("id", f"plot_{index:04d}")))
    geom_json = feature.get("geometry")
    if not geom_json:
        return PlotQA(plot_id, "no_geometry", notes=["missing geometry"])
    geom = shape(geom_json)
    if geom.is_empty:
        return PlotQA(plot_id, "no_geometry", notes=["empty geometry"])
    if geom.geom_type in ("Point", "MultiPoint"):
        return PlotQA(
            plot_id,
            "point",
            notes=["point geometry: allowed by EUDR only for plots under 4 ha; supply a polygon for area statistics"],
        )
    if geom.geom_type not in ("Polygon", "MultiPolygon"):
        return PlotQA(plot_id, "unsupported", notes=[f"geometry type {geom.geom_type}"])

    if not _in_bbox(geom, config.AOI_BBOX):
        note = "outside the Indonesia bounding box"
        if _swapped_in_bbox(geom, config.AOI_BBOX):
            note += "; coordinates look like lat/lon instead of lon/lat"
        return PlotQA(plot_id, "outside_aoi", notes=[note])

    status, notes = "ok", []
    if not geom.is_valid:
        reason = explain_validity(geom)
        fixed = _polygonal_part(make_valid(geom))
        if fixed is None or fixed.is_empty:
            return PlotQA(plot_id, "unsupported", notes=[f"invalid and not repairable: {reason}"])
        geom, status = fixed, "repaired"
        notes.append(f"repaired invalid geometry ({reason})")

    area = geodesic_area_ha(geom)
    if area < config.MIN_PLOT_HA:
        return PlotQA(plot_id, "sliver", area_ha=round(area, 4), notes=[f"area {area:.4f} ha below {config.MIN_PLOT_HA} ha"])
    return PlotQA(plot_id, status, area_ha=round(area, 4), notes=notes, geometry=geom)


def check_collection(fc: dict) -> list[PlotQA]:
    crs = (fc.get("crs") or {}).get("properties", {}).get("name", "")
    if crs and not any(tag in crs for tag in ("CRS84", "4326")):
        raise ValueError(f"Expected WGS84 GeoJSON (RFC 7946), got CRS {crs!r}; reproject first.")

    results = [check_feature(f, i) for i, f in enumerate(fc.get("features", []))]

    # Duplicate IDs: keep the first, exclude the rest (results are keyed by plot_id)
    seen: set[str] = set()
    for r in results:
        if r.plot_id in seen:
            r.status = "duplicate_id"
            r.notes.append("plot_id already used by an earlier plot; excluded")
        seen.add(r.plot_id)

    # Overlapping plots (spatial index, then exact check)
    good = [r for r in results if r.analysable]
    if len(good) > 1:
        tree = STRtree([r.geometry for r in good])
        for i, r in enumerate(good):
            for j in tree.query(r.geometry):
                j = int(j)
                if j <= i:
                    continue
                other = good[j]
                inter = r.geometry.intersection(other.geometry)
                if inter.is_empty:
                    continue
                inter_ha = geodesic_area_ha(inter)
                smaller = min(r.area_ha, other.area_ha)
                if inter_ha > config.OVERLAP_FLAG_FRACTION * smaller:
                    msg = f"overlaps {{}} by {inter_ha:.2f} ha"
                    r.notes.append(msg.format(other.plot_id))
                    other.notes.append(msg.format(r.plot_id))
    return results


def load_geojson(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        fc = json.load(fh)
    if fc.get("type") != "FeatureCollection":
        raise ValueError("Input must be a GeoJSON FeatureCollection")
    return fc


def to_feature_collection(results: list[PlotQA]) -> dict:
    """Clean, analysable plots as GeoJSON, ready to send to Earth Engine."""
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"plot_id": r.plot_id, "area_ha": r.area_ha},
                "geometry": mapping(r.geometry),
            }
            for r in results
            if r.analysable
        ],
    }

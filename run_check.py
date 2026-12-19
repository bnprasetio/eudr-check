"""Run the plot check end to end.

    python run_check.py --plots data/sample_plots.geojson --project YOUR_EE_PROJECT
    python run_check.py --plots data/sample_plots.geojson --qa-only   # no Earth Engine needed
"""

from __future__ import annotations

import argparse
from pathlib import Path

from plotcheck import qa, report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plots", default="data/sample_plots.geojson", help="GeoJSON FeatureCollection in WGS84")
    ap.add_argument("--out", default="outputs", help="output folder")
    ap.add_argument("--project", help="Google Cloud project registered for Earth Engine")
    ap.add_argument("--qa-only", action="store_true", help="only run the local geometry QA")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    results = qa.check_collection(qa.load_geojson(args.plots))
    report.write_qa_csv(results, out / "qa_report.csv")
    n_ok = sum(r.analysable for r in results)
    print(f"Geometry QA: {n_ok} of {len(results)} plots can be analysed -> {out / 'qa_report.csv'}")
    for r in results:
        if r.notes:
            print(f"  {r.plot_id:<6} {r.status:<12} {'; '.join(r.notes)}")
    if args.qa_only:
        return

    import ee

    from plotcheck import analysis

    ee.Initialize(project=args.project)
    indicators = analysis.run(qa.to_feature_collection(results))
    rows = report.build_rows(results, indicators)
    report.write_results_csv(rows, out / "results.csv")
    report.write_results_geojson(rows, results, out / "results.geojson")
    report.write_map(rows, results, out / "map.html")
    report.write_summary(rows, results, out / "summary.md")
    print(f"Results for {len(rows)} plots written to {out}/ (results.csv, results.geojson, map.html, summary.md)")


if __name__ == "__main__":
    main()

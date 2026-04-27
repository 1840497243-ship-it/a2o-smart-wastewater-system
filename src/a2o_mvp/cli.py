from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from .config import REPO_ROOT, load_config, validate_config
from .dashboard import build_dashboard_model, export_dashboard_html, export_dashboard_json
from .data_quality import evaluate_data_quality
from .diagnostics import evaluate_diagnostics
from .kpi_engine import evaluate_kpis
from .peer_compare import compare_parallel_units
from .pilot_review import build_pilot_review, review_summary
from .sample_data import generate_demo_records
from .tag_inventory import build_minimum_tag_inventory, inventory_gap_report, inventory_summary
from .topology import build_topology


def main() -> None:
    parser = argparse.ArgumentParser(description="A2O smart wastewater MVP toolkit")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("validate-config", help="Validate YAML configuration files")
    subparsers.add_parser("topology", help="Print topology coverage report")
    subparsers.add_parser("tag-inventory", help="Print minimum MVP tag inventory summary")

    demo = subparsers.add_parser("export-demo", help="Run the full demo pipeline and export dashboard files")
    demo.add_argument("--output-dir", default="outputs", help="Directory for dashboard.json/html")

    args = parser.parse_args()
    config = load_config(REPO_ROOT)
    topology = build_topology(config.object_model)
    tags = build_minimum_tag_inventory(config.data_contracts, topology)

    if args.command == "validate-config":
        errors = validate_config(config)
        print(json.dumps({"valid": not errors, "errors": errors}, ensure_ascii=False, indent=2))
        return

    if args.command == "topology":
        print(json.dumps(topology.coverage_report(), ensure_ascii=False, indent=2))
        return

    if args.command == "tag-inventory":
        summary = inventory_summary(tags)
        summary["gap_report_if_no_site_tags_loaded"] = inventory_gap_report(tags, set())
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return

    if args.command == "export-demo":
        output_dir = Path(args.output_dir)
        records = generate_demo_records(topology, tags)
        quality_issues = evaluate_data_quality(records, tags)
        kpis = evaluate_kpis(records, topology, config.kpi_catalog)
        peer_comparisons = compare_parallel_units(kpis, topology)
        incidents = evaluate_diagnostics(
            kpis,
            quality_issues,
            peer_comparisons,
            config.diagnostic_rules,
        )
        dashboard = build_dashboard_model(
            topology,
            tags,
            quality_issues,
            kpis,
            peer_comparisons,
            incidents,
        )
        review = build_pilot_review(quality_issues, incidents, peer_comparisons, dashboard)
        dashboard["pilot_review"] = asdict(review)

        json_path = export_dashboard_json(dashboard, output_dir / "dashboard.json")
        html_path = export_dashboard_html(dashboard, output_dir / "dashboard.html")
        review_path = output_dir / "pilot-review.json"
        review_path.write_text(
            json.dumps(review_summary(review), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(
            json.dumps(
                {
                    "dashboard_json": str(json_path),
                    "dashboard_html": str(html_path),
                    "pilot_review": str(review_path),
                    "incident_count": len(incidents),
                    "peer_comparison_count": len(peer_comparisons),
                    "quality_issue_count": len(quality_issues),
                },
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()

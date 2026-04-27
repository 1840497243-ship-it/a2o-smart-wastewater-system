from __future__ import annotations

import html
import json
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from .data_quality import quality_summary
from .diagnostics import incident_summary
from .kpi_engine import kpi_summary
from .models import Incident, KpiResult, PeerComparison, PilotReview, QualityIssue, TagDefinition
from .peer_compare import peer_summary
from .tag_inventory import inventory_summary, tags_as_dicts
from .topology import Topology


def build_dashboard_model(
    topology: Topology,
    tags: list[TagDefinition],
    quality_issues: list[QualityIssue],
    kpis: list[KpiResult],
    peer_comparisons: list[PeerComparison],
    incidents: list[Incident],
    pilot_review: PilotReview | None = None,
) -> dict[str, Any]:
    critical_incidents = [item for item in incidents if item.severity == "high"]
    return {
        "plant_cockpit": {
            "plant": asdict(topology.plant),
            "topology": topology.coverage_report(),
            "kpi_summary": kpi_summary(kpis),
            "incident_summary": incident_summary(incidents),
            "current_risk_level": "high" if critical_incidents else "medium" if incidents else "low",
        },
        "data_quality_dashboard": {
            "inventory": inventory_summary(tags),
            "quality": quality_summary(quality_issues, len(tags)),
            "issues": [_to_dict(issue) for issue in quality_issues[:50]],
        },
        "slice_dashboard": {
            "zone_heatmap": _zone_heatmap(topology, kpis),
            "zone_kpis": [_to_dict(kpi) for kpi in kpis if kpi.level == "zone_slice"],
        },
        "peer_comparison_dashboard": {
            "summary": peer_summary(peer_comparisons),
            "comparisons": [_to_dict(item) for item in peer_comparisons],
        },
        "operation_advice_sheet": {
            "open_incidents": [_to_dict(item) for item in incidents],
            "recommended_actions": _recommended_actions(incidents),
        },
        "pilot_review": _to_dict(pilot_review) if pilot_review else None,
        "tag_register": tags_as_dicts(tags),
    }


def export_dashboard_json(model: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(model, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return path


def export_dashboard_html(model: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    html_text = _render_html(model)
    path.write_text(html_text, encoding="utf-8")
    return path


def _zone_heatmap(topology: Topology, kpis: list[KpiResult]) -> list[dict[str, Any]]:
    statuses = {"critical": 3, "warning": 2, "unknown": 1, "ok": 0}
    rows: list[dict[str, Any]] = []
    for zone in topology.zone_slices.values():
        zone_kpis = [kpi for kpi in kpis if kpi.zone_id == zone.zone_id]
        worst = max(zone_kpis, key=lambda kpi: statuses.get(kpi.status, 0), default=None)
        rows.append(
            {
                "unit_id": zone.unit_id,
                "zone_id": zone.zone_id,
                "zone_type": zone.zone_type,
                "status": worst.status if worst else "unknown",
                "worst_kpi": worst.kpi_id if worst else None,
                "worst_value": worst.value if worst else None,
            }
        )
    return sorted(rows, key=lambda item: (item["unit_id"], item["zone_id"]))


def _recommended_actions(incidents: list[Incident]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for incident in incidents:
        for action in incident.suggested_actions:
            rows.append(
                {
                    "priority": incident.severity,
                    "action": action,
                    "rule_id": incident.rule_id,
                    "unit_id": incident.unit_id,
                    "zone_id": incident.zone_id,
                    "basis": incident.diagnosis,
                    "requires_operator_confirmation": True,
                }
            )
    return rows


def _render_html(model: dict[str, Any]) -> str:
    cockpit = model["plant_cockpit"]
    quality = model["data_quality_dashboard"]["quality"]
    peer = model["peer_comparison_dashboard"]["summary"]
    actions = model["operation_advice_sheet"]["recommended_actions"]
    heatmap = model["slice_dashboard"]["zone_heatmap"]
    incidents = model["operation_advice_sheet"]["open_incidents"]
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>A2O智慧化MVP看板</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 24px; color: #1f2933; }}
    section {{ margin-bottom: 28px; }}
    table {{ border-collapse: collapse; width: 100%; margin-top: 8px; }}
    th, td {{ border: 1px solid #d9e2ec; padding: 8px; text-align: left; }}
    th {{ background: #f0f4f8; }}
    .metric {{ display: inline-block; margin-right: 16px; padding: 10px 12px; background: #f7fafc; border: 1px solid #d9e2ec; }}
    .critical, .high {{ color: #b42318; font-weight: bold; }}
    .warning, .medium {{ color: #b54708; font-weight: bold; }}
    .ok, .low {{ color: #027a48; font-weight: bold; }}
  </style>
</head>
<body>
  <h1>A2O智慧化MVP看板</h1>
  <section>
    <h2>全厂驾驶舱</h2>
    <div class="metric">风险等级: <span class="{cockpit["current_risk_level"]}">{cockpit["current_risk_level"]}</span></div>
    <div class="metric">KPI数量: {cockpit["kpi_summary"]["kpi_count"]}</div>
    <div class="metric">事件数量: {cockpit["incident_summary"]["incident_count"]}</div>
    <div class="metric">切片数量: {cockpit["topology"]["zone_slice_count"]}</div>
  </section>
  <section>
    <h2>数据质量</h2>
    <div class="metric">预计有效率: {quality["estimated_valid_pct"]}%</div>
    <div class="metric">质量问题: {quality["quality_issue_count"]}</div>
  </section>
  <section>
    <h2>平行单元对比</h2>
    <div class="metric">对比项: {peer["comparison_count"]}</div>
    <div class="metric">偏差告警: {peer["warning_or_critical_count"]}</div>
  </section>
  <section>
    <h2>池段切片热力图</h2>
    {_table(["unit_id", "zone_id", "zone_type", "status", "worst_kpi", "worst_value"], heatmap)}
  </section>
  <section>
    <h2>运行建议单</h2>
    {_table(["priority", "action", "rule_id", "unit_id", "zone_id", "basis"], actions)}
  </section>
  <section>
    <h2>当前事件</h2>
    {_table(["severity", "rule_id", "unit_id", "zone_id", "diagnosis"], incidents)}
  </section>
</body>
</html>
"""


def _table(columns: list[str], rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "<p>暂无数据</p>"
    header = "".join(f"<th>{html.escape(column)}</th>" for column in columns)
    body_rows = []
    for row in rows:
        body_rows.append(
            "<tr>"
            + "".join(
                f"<td class=\"{html.escape(str(row.get(column, '')))}\">{html.escape(str(row.get(column, '')))}</td>"
                for column in columns
            )
            + "</tr>"
        )
    return f"<table><thead><tr>{header}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>"


def _to_dict(value: Any) -> Any:
    if value is None:
        return None
    if is_dataclass(value):
        return asdict(value)
    return value

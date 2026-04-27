from __future__ import annotations

from datetime import datetime
from typing import Any

from .models import Incident, KpiResult, PeerComparison, QualityIssue


def evaluate_diagnostics(
    kpis: list[KpiResult],
    quality_issues: list[QualityIssue],
    peer_comparisons: list[PeerComparison],
    rule_catalog: dict[str, Any],
    *,
    now: datetime | None = None,
) -> list[Incident]:
    now = now or max((kpi.time_bucket for kpi in kpis), default=datetime.utcnow())
    rules = {rule["id"]: rule for rule in rule_catalog.get("rules", [])}
    incidents: list[Incident] = []

    incidents.extend(_quality_incidents(quality_issues, rules, now))
    incidents.extend(_kpi_incidents(kpis, rules, now))
    incidents.extend(_peer_incidents(peer_comparisons, rules, now))

    return sorted(
        incidents,
        key=lambda item: (_severity_rank(item.severity), item.rule_id, item.unit_id or "", item.zone_id or ""),
    )


def incident_summary(incidents: list[Incident]) -> dict[str, Any]:
    by_severity: dict[str, int] = {}
    by_rule: dict[str, int] = {}
    for incident in incidents:
        by_severity[incident.severity] = by_severity.get(incident.severity, 0) + 1
        by_rule[incident.rule_id] = by_rule.get(incident.rule_id, 0) + 1
    return {
        "incident_count": len(incidents),
        "by_severity": by_severity,
        "by_rule": by_rule,
        "top_actions": _top_actions(incidents),
    }


def _quality_incidents(
    issues: list[QualityIssue],
    rules: dict[str, dict[str, Any]],
    now: datetime,
) -> list[Incident]:
    incidents: list[Incident] = []
    for issue in issues:
        rule_id = "dq_sensor_frozen" if issue.rule_id == "dq_frozen" else issue.rule_id
        rule = rules.get(rule_id, {})
        incidents.append(
            Incident(
                incident_id=f"{rule_id}:{issue.tag_code}:{issue.timestamp.isoformat()}",
                rule_id=rule_id,
                severity=issue.severity,
                diagnosis=rule.get("diagnosis", issue.message),
                plant_id=issue.plant_id,
                stage_id=issue.stage_id,
                unit_id=issue.unit_id,
                zone_id=issue.zone_id,
                start_time=issue.timestamp,
                end_time=now,
                suggested_actions=rule.get("suggested_actions", ["核查数据质量"]),
                confidence_score=0.9,
                evidence_summary={
                    "signal_code": issue.signal_code,
                    "tag_code": issue.tag_code,
                    "message": issue.message,
                    **issue.evidence,
                },
            )
        )
    return incidents


def _kpi_incidents(
    kpis: list[KpiResult],
    rules: dict[str, dict[str, Any]],
    now: datetime,
) -> list[Incident]:
    incidents: list[Incident] = []
    for kpi in kpis:
        if kpi.status not in {"warning", "critical"}:
            continue
        rule_id = _rule_for_kpi(kpi)
        if not rule_id:
            continue
        rule = rules.get(rule_id, {})
        incidents.append(
            Incident(
                incident_id=f"{rule_id}:{kpi.unit_id or 'plant'}:{kpi.zone_id or 'all'}:{kpi.time_bucket.isoformat()}",
                rule_id=rule_id,
                severity=rule.get("severity", "medium" if kpi.status == "warning" else "high"),
                diagnosis=rule.get("diagnosis", f"{kpi.name}异常"),
                plant_id=kpi.plant_id,
                stage_id=kpi.stage_id,
                unit_id=kpi.unit_id,
                zone_id=kpi.zone_id,
                start_time=kpi.time_bucket,
                end_time=now,
                likely_causes=rule.get("likely_causes", []),
                suggested_actions=rule.get("suggested_actions", []),
                confidence_score=0.75 if kpi.status == "warning" else 0.85,
                evidence_summary={
                    "kpi_id": kpi.kpi_id,
                    "kpi_name": kpi.name,
                    "value": kpi.value,
                    "unit": kpi.unit,
                    "status": kpi.status,
                    **kpi.evidence,
                },
            )
        )
    return incidents


def _peer_incidents(
    comparisons: list[PeerComparison],
    rules: dict[str, dict[str, Any]],
    now: datetime,
) -> list[Incident]:
    incidents: list[Incident] = []
    for comparison in comparisons:
        if comparison.status not in {"warning", "critical"}:
            continue
        rule_id = (
            "blower_energy_high_peer"
            if comparison.metric == "unit_energy_intensity" and comparison.deviation_ratio > 0
            else "unit_quality_worse_than_peer"
        )
        rule = rules.get(rule_id, {})
        incidents.append(
            Incident(
                incident_id=f"{rule_id}:{comparison.unit_id}:{comparison.metric}:{now.isoformat()}",
                rule_id=rule_id,
                severity=rule.get("severity", "medium"),
                diagnosis=rule.get("diagnosis", "平行单元同工况偏差异常"),
                plant_id=comparison.plant_id,
                stage_id=comparison.stage_id,
                unit_id=comparison.unit_id,
                start_time=now,
                end_time=now,
                likely_causes=rule.get("likely_causes", []),
                suggested_actions=rule.get("suggested_actions", []),
                confidence_score=0.7,
                evidence_summary={
                    "metric": comparison.metric,
                    "value": comparison.value,
                    "peer_average": comparison.peer_average,
                    "deviation_ratio": comparison.deviation_ratio,
                    "scenario_label": comparison.scenario_label,
                },
            )
        )
    return incidents


def _rule_for_kpi(kpi: KpiResult) -> str | None:
    if kpi.kpi_id == "plant_effluent_compliance_rate":
        evidence = kpi.evidence
        if evidence.get("effluent_nh4_n") and evidence["effluent_nh4_n"] > 5:
            return "oxic_under_aeration"
        if evidence.get("effluent_tn") and evidence["effluent_tn"] > 15:
            return "anoxic_carbon_limitation"
    if kpi.kpi_id == "anaerobic_do_guard":
        return "anaerobic_oxygen_intrusion"
    if kpi.kpi_id == "anaerobic_orp_window":
        return "anaerobic_low_phosphorus_release"
    if kpi.kpi_id == "anoxic_do_guard":
        return "anoxic_do_carryover"
    if kpi.kpi_id == "internal_recycle_ratio":
        if kpi.value is not None and kpi.value > 3:
            return "anoxic_internal_recycle_high"
        if kpi.value is not None and kpi.value < 1:
            return "anoxic_internal_recycle_low"
    if kpi.kpi_id == "oxic_do_profile_balance":
        if kpi.value is not None and kpi.value < 1.5:
            return "oxic_under_aeration"
        if kpi.value is not None and kpi.value > 3:
            return "oxic_over_aeration"
    if kpi.kpi_id == "ammonia_oxidation_margin":
        return "oxic_under_aeration"
    if kpi.kpi_id == "ras_ratio" and kpi.value is not None and kpi.value < 0.5:
        return "return_sludge_low"
    if kpi.kpi_id == "unit_energy_intensity":
        return "blower_energy_high_peer"
    return None


def _severity_rank(severity: str) -> int:
    return {"high": 0, "medium": 1, "low": 2}.get(severity, 3)


def _top_actions(incidents: list[Incident]) -> list[str]:
    counts: dict[str, int] = {}
    for incident in incidents:
        for action in incident.suggested_actions:
            counts[action] = counts.get(action, 0) + 1
    return [
        action
        for action, _ in sorted(counts.items(), key=lambda item: item[1], reverse=True)[:5]
    ]

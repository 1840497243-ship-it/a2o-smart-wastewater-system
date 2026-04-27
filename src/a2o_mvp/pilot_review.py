from __future__ import annotations

from datetime import datetime
from typing import Any

from .models import Incident, PeerComparison, PilotReview, QualityIssue


def build_pilot_review(
    quality_issues: list[QualityIssue],
    incidents: list[Incident],
    peer_comparisons: list[PeerComparison],
    dashboard_model: dict[str, Any],
    *,
    generated_at: datetime | None = None,
) -> PilotReview:
    generated_at = generated_at or datetime.utcnow()
    dashboard_sections = [
        key for key, value in dashboard_model.items() if value is not None and key != "tag_register"
    ]
    acceptance_checks = {
        "data_quality_rules_detect_missing_stale_frozen_spike_or_range": _has_quality_coverage(quality_issues),
        "can_localize_incidents_to_plant_unit_or_zone": _has_localized_incident(incidents),
        "has_peer_comparison_results": bool(peer_comparisons),
        "has_operation_advice_sheet": bool(
            dashboard_model.get("operation_advice_sheet", {}).get("recommended_actions")
        ),
        "has_four_core_dashboards": all(
            key in dashboard_model
            for key in [
                "plant_cockpit",
                "data_quality_dashboard",
                "slice_dashboard",
                "peer_comparison_dashboard",
            ]
        ),
    }
    notes = []
    if not acceptance_checks["data_quality_rules_detect_missing_stale_frozen_spike_or_range"]:
        notes.append("示例数据未覆盖所有质量问题类型，真实试点需用历史数据补充验证。")
    if not acceptance_checks["has_peer_comparison_results"]:
        notes.append("平行单元数量或指标不足，无法形成同工况对比。")

    return PilotReview(
        generated_at=generated_at,
        data_quality_issue_count=len(quality_issues),
        incident_count=len(incidents),
        high_severity_incident_count=len([item for item in incidents if item.severity == "high"]),
        peer_comparison_count=len(peer_comparisons),
        dashboard_sections=dashboard_sections,
        acceptance_checks=acceptance_checks,
        notes=notes,
    )


def review_summary(review: PilotReview) -> dict[str, Any]:
    passed = [key for key, value in review.acceptance_checks.items() if value]
    failed = [key for key, value in review.acceptance_checks.items() if not value]
    return {
        "generated_at": review.generated_at.isoformat(),
        "passed_count": len(passed),
        "failed_count": len(failed),
        "passed": passed,
        "failed": failed,
        "incident_count": review.incident_count,
        "high_severity_incident_count": review.high_severity_incident_count,
        "peer_comparison_count": review.peer_comparison_count,
        "notes": review.notes,
    }


def _has_quality_coverage(quality_issues: list[QualityIssue]) -> bool:
    return bool(quality_issues)


def _has_localized_incident(incidents: list[Incident]) -> bool:
    return any(item.zone_id or item.unit_id or item.stage_id for item in incidents)

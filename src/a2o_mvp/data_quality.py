from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterable

from .models import MeasurementRecord, QualityIssue, TagDefinition
from .signals import group_by_tag


def evaluate_data_quality(
    records: Iterable[MeasurementRecord],
    expected_tags: list[TagDefinition],
    *,
    now: datetime | None = None,
) -> list[QualityIssue]:
    record_list = list(records)
    now = now or max((record.timestamp for record in record_list), default=datetime.utcnow())
    issues: list[QualityIssue] = []
    grouped = group_by_tag(record_list)

    for tag in expected_tags:
        history = grouped.get(tag.tag_code, [])
        if not history:
            issues.append(_issue("dq_missing", "high", "测点缺失", tag, now, {}))
            continue

        latest = history[-1]
        if latest.quality_flag in {"missing", "invalid"}:
            issues.append(
                _issue(
                    "dq_missing",
                    "high",
                    "测点质量标记为缺失或无效",
                    tag,
                    latest.timestamp,
                    {"quality_flag": latest.quality_flag},
                )
            )

        stale_after = _duration_to_timedelta(tag.collection_frequency) * 3
        if now - latest.timestamp > stale_after:
            issues.append(
                _issue(
                    "dq_stale",
                    "high",
                    "测点超过允许时间未更新",
                    tag,
                    now,
                    {"latest_timestamp": latest.timestamp.isoformat(), "stale_after": str(stale_after)},
                )
            )

        if isinstance(latest.value, (int, float)):
            value = float(latest.value)
            if tag.low_limit is not None and value < tag.low_limit:
                issues.append(
                    _issue(
                        "dq_out_of_range",
                        "high",
                        "测点低于工程下限",
                        tag,
                        latest.timestamp,
                        {"value": value, "low_limit": tag.low_limit},
                    )
                )
            if tag.high_limit is not None and value > tag.high_limit:
                issues.append(
                    _issue(
                        "dq_out_of_range",
                        "high",
                        "测点高于工程上限",
                        tag,
                        latest.timestamp,
                        {"value": value, "high_limit": tag.high_limit},
                    )
                )

        if _is_frozen(history):
            issues.append(
                _issue(
                    "dq_frozen",
                    "high",
                    "测点连续多个周期不变化，疑似卡值",
                    tag,
                    latest.timestamp,
                    {"sample_count": min(len(history), 4), "value": latest.value},
                )
            )

        spike = _spike_evidence(history)
        if spike:
            issues.append(
                _issue("dq_spike", "medium", "测点突变超过经验阈值", tag, latest.timestamp, spike)
            )

    return issues


def quality_summary(issues: list[QualityIssue], expected_count: int) -> dict[str, object]:
    by_rule: dict[str, int] = {}
    by_severity: dict[str, int] = {}
    for issue in issues:
        by_rule[issue.rule_id] = by_rule.get(issue.rule_id, 0) + 1
        by_severity[issue.severity] = by_severity.get(issue.severity, 0) + 1
    valid_count = max(expected_count - len({issue.tag_code for issue in issues if issue.tag_code}), 0)
    return {
        "expected_tag_count": expected_count,
        "quality_issue_count": len(issues),
        "estimated_valid_tag_count": valid_count,
        "estimated_valid_pct": round(valid_count / expected_count * 100, 2) if expected_count else 0,
        "by_rule": by_rule,
        "by_severity": by_severity,
    }


def _issue(
    rule_id: str,
    severity: str,
    message: str,
    tag: TagDefinition,
    timestamp: datetime,
    evidence: dict[str, object],
) -> QualityIssue:
    return QualityIssue(
        issue_id=f"{rule_id}:{tag.tag_code}:{timestamp.isoformat()}",
        rule_id=rule_id,
        severity=severity,
        message=message,
        plant_id=tag.plant_id,
        signal_code=tag.signal_code,
        timestamp=timestamp,
        tag_code=tag.tag_code,
        stage_id=tag.stage_id,
        unit_id=tag.unit_id,
        zone_id=tag.zone_id,
        evidence=evidence,
    )


def _duration_to_timedelta(value: str) -> timedelta:
    value = value.strip().lower()
    if value.endswith("m"):
        return timedelta(minutes=int(value[:-1]))
    if value.endswith("h"):
        return timedelta(hours=int(value[:-1]))
    if value.endswith("d"):
        return timedelta(days=int(value[:-1]))
    return timedelta(minutes=1)


def _is_frozen(history: list[MeasurementRecord]) -> bool:
    numeric = [record for record in history[-4:] if isinstance(record.value, (int, float))]
    if len(numeric) < 4:
        return False
    return len({round(float(record.value), 4) for record in numeric}) == 1


def _spike_evidence(history: list[MeasurementRecord]) -> dict[str, object] | None:
    numeric = [record for record in history[-3:] if isinstance(record.value, (int, float))]
    if len(numeric) < 3:
        return None
    previous = float(numeric[-2].value)
    current = float(numeric[-1].value)
    if abs(previous) < 1e-9:
        return None
    change_ratio = abs(current - previous) / abs(previous)
    if change_ratio > 0.75:
        return {"previous": previous, "current": current, "change_ratio": round(change_ratio, 3)}
    return None

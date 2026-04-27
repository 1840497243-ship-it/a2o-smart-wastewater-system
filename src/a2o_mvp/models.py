from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal


ObjectLevel = Literal["plant", "process_stage", "parallel_unit", "zone_slice"]
QualityFlag = Literal["valid", "estimated", "stale", "missing", "invalid"]
ResultStatus = Literal["ok", "warning", "critical", "unknown"]


@dataclass(frozen=True)
class Plant:
    plant_id: str
    plant_name: str
    design_capacity_m3d: float
    effluent_standard: str
    timezone: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ProcessStage:
    stage_id: str
    plant_id: str
    stage_name: str
    stage_type: str
    sequence_no: int


@dataclass(frozen=True)
class ParallelUnit:
    unit_id: str
    plant_id: str
    stage_id: str
    unit_name: str
    design_flow_share_pct: float
    enabled: bool = True
    unit_group: str | None = None


@dataclass(frozen=True)
class ZoneSlice:
    zone_id: str
    plant_id: str
    stage_id: str
    unit_id: str
    zone_name: str
    zone_type: str
    sequence_no: int
    active_volume_m3: float
    design_hydraulic_retention_h: float | None = None
    aeration_control_group: str | None = None
    mixer_group: str | None = None


@dataclass(frozen=True)
class TagDefinition:
    tag_code: str
    chinese_name: str
    english_name: str
    source_domain: str
    plant_id: str
    signal_code: str
    engineering_unit: str
    collection_frequency: str
    data_type: str = "float"
    aggregation_class: str = "analog_continuous"
    stage_id: str | None = None
    unit_id: str | None = None
    zone_id: str | None = None
    equipment_id: str | None = None
    low_limit: float | None = None
    high_limit: float | None = None
    owner_team: str = "operations"


@dataclass(frozen=True)
class MeasurementRecord:
    timestamp: datetime
    plant_id: str
    source_domain: str
    signal_code: str
    value: float | str | bool | None
    quality_flag: QualityFlag = "valid"
    tag_code: str | None = None
    stage_id: str | None = None
    unit_id: str | None = None
    zone_id: str | None = None
    equipment_id: str | None = None
    sample_method: str | None = None
    batch_id: str | None = None
    source_system: str | None = None


@dataclass(frozen=True)
class QualityIssue:
    issue_id: str
    rule_id: str
    severity: str
    message: str
    plant_id: str
    signal_code: str
    timestamp: datetime
    tag_code: str | None = None
    stage_id: str | None = None
    unit_id: str | None = None
    zone_id: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class KpiResult:
    kpi_id: str
    name: str
    level: ObjectLevel
    status: ResultStatus
    value: float | None
    unit: str
    plant_id: str
    time_bucket: datetime
    stage_id: str | None = None
    unit_id: str | None = None
    zone_id: str | None = None
    zone_type: str | None = None
    formula: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Incident:
    incident_id: str
    rule_id: str
    severity: str
    diagnosis: str
    plant_id: str
    start_time: datetime
    end_time: datetime | None = None
    stage_id: str | None = None
    unit_id: str | None = None
    zone_id: str | None = None
    likely_causes: list[str] = field(default_factory=list)
    suggested_actions: list[str] = field(default_factory=list)
    confidence_score: float = 0.8
    evidence_summary: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PeerComparison:
    unit_id: str
    plant_id: str
    stage_id: str
    metric: str
    value: float
    peer_average: float
    deviation_ratio: float
    status: ResultStatus
    scenario_label: str = "same_day"
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PilotReview:
    generated_at: datetime
    data_quality_issue_count: int
    incident_count: int
    high_severity_incident_count: int
    peer_comparison_count: int
    dashboard_sections: list[str]
    acceptance_checks: dict[str, bool]
    notes: list[str] = field(default_factory=list)

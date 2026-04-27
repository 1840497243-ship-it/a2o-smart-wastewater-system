from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable

from .models import KpiResult, MeasurementRecord, ParallelUnit, ResultStatus, ZoneSlice
from .signals import latest_numeric, latest_timestamp
from .topology import Topology


def evaluate_kpis(
    records: Iterable[MeasurementRecord],
    topology: Topology,
    kpi_catalog: dict[str, Any],
    *,
    time_bucket: datetime | None = None,
) -> list[KpiResult]:
    record_list = list(records)
    bucket = time_bucket or latest_timestamp(record_list) or datetime.utcnow()
    results: list[KpiResult] = []

    results.extend(_plant_kpis(record_list, topology, bucket))
    results.extend(_unit_kpis(record_list, topology, bucket))
    results.extend(_zone_kpis(record_list, topology, bucket))

    catalog_by_id = {item["id"]: item for item in kpi_catalog.get("kpis", [])}
    return [_enrich_from_catalog(result, catalog_by_id) for result in results]


def kpi_summary(results: list[KpiResult]) -> dict[str, Any]:
    by_status: dict[str, int] = {}
    by_level: dict[str, int] = {}
    for result in results:
        by_status[result.status] = by_status.get(result.status, 0) + 1
        by_level[result.level] = by_level.get(result.level, 0) + 1
    return {
        "kpi_count": len(results),
        "by_status": by_status,
        "by_level": by_level,
        "critical_kpis": [
            result.kpi_id
            for result in results
            if result.status == "critical"
        ],
    }


def _plant_kpis(
    records: list[MeasurementRecord],
    topology: Topology,
    bucket: datetime,
) -> list[KpiResult]:
    plant_id = topology.plant.plant_id
    influent_flow = latest_numeric(records, "influent_flow", plant_id=plant_id)
    effluent_flow = latest_numeric(records, "effluent_flow", plant_id=plant_id)
    effluent_nh4 = latest_numeric(records, "effluent_nh4_n", plant_id=plant_id)
    effluent_tn = latest_numeric(records, "effluent_tn", plant_id=plant_id)

    results = [
        KpiResult(
            kpi_id="plant_influent_flow",
            name="全厂进水流量",
            level="plant",
            status="unknown" if influent_flow is None else "ok",
            value=influent_flow,
            unit="m3/h",
            plant_id=plant_id,
            time_bucket=bucket,
        ),
        KpiResult(
            kpi_id="plant_effluent_compliance_rate",
            name="全厂达标代理评分",
            level="plant",
            status=_compliance_status(effluent_nh4, effluent_tn),
            value=_compliance_score(effluent_nh4, effluent_tn),
            unit="score",
            plant_id=plant_id,
            time_bucket=bucket,
            evidence={"effluent_nh4_n": effluent_nh4, "effluent_tn": effluent_tn},
        ),
    ]

    total_power = sum(
        float(record.value)
        for record in records
        if record.signal_code == "blower_power_kw" and isinstance(record.value, (int, float))
    )
    if effluent_flow and effluent_flow > 0:
        results.append(
            KpiResult(
                kpi_id="plant_specific_energy",
                name="单位水量电耗代理",
                level="plant",
                status="warning" if total_power / effluent_flow > 0.45 else "ok",
                value=round(total_power / effluent_flow, 4),
                unit="kWh_per_m3_proxy",
                plant_id=plant_id,
                time_bucket=bucket,
                formula="sum(blower_power_kw) / effluent_flow",
            )
        )

    return results


def _unit_kpis(
    records: list[MeasurementRecord],
    topology: Topology,
    bucket: datetime,
) -> list[KpiResult]:
    results: list[KpiResult] = []
    flow_by_unit = {
        unit.unit_id: _unit_flow(records, topology, unit)
        for unit in topology.parallel_units.values()
        if unit.enabled
    }
    valid_flows = [value for value in flow_by_unit.values() if value is not None]
    peer_average_flow = sum(valid_flows) / len(valid_flows) if valid_flows else None

    for unit in topology.parallel_units.values():
        if not unit.enabled:
            continue
        unit_flow = flow_by_unit.get(unit.unit_id)
        power = latest_numeric(records, "blower_power_kw", unit_id=unit.unit_id)
        if unit_flow and peer_average_flow:
            balance_value = unit_flow / peer_average_flow
            results.append(
                KpiResult(
                    kpi_id="unit_load_balance_index",
                    name="平行单元负荷均衡指数",
                    level="parallel_unit",
                    status=_range_status(balance_value, 0.85, 1.15, 0.7, 1.3),
                    value=round(balance_value, 3),
                    unit="ratio",
                    plant_id=topology.plant.plant_id,
                    stage_id=unit.stage_id,
                    unit_id=unit.unit_id,
                    time_bucket=bucket,
                    formula="unit_flow / peer_group_average_flow",
                    evidence={"unit_flow": unit_flow, "peer_average_flow": peer_average_flow},
                )
            )
        if power is not None and unit_flow and unit_flow > 0:
            energy_value = power / unit_flow
            results.append(
                KpiResult(
                    kpi_id="unit_energy_intensity",
                    name="平行单元单位水量电耗",
                    level="parallel_unit",
                    status="warning" if energy_value > 0.45 else "ok",
                    value=round(energy_value, 4),
                    unit="kWh_per_m3_proxy",
                    plant_id=topology.plant.plant_id,
                    stage_id=unit.stage_id,
                    unit_id=unit.unit_id,
                    time_bucket=bucket,
                    formula="blower_power_kw / unit_flow",
                    evidence={"blower_power_kw": power, "unit_flow": unit_flow},
                )
            )

        ras_flow = latest_numeric(records, "ras_flow", unit_id=unit.unit_id)
        if ras_flow is not None and unit_flow and unit_flow > 0:
            ras_ratio = ras_flow / unit_flow
            results.append(
                KpiResult(
                    kpi_id="ras_ratio",
                    name="回流污泥比",
                    level="parallel_unit",
                    status=_range_status(ras_ratio, 0.5, 1.5, 0.3, 2.0),
                    value=round(ras_ratio, 3),
                    unit="ratio",
                    plant_id=topology.plant.plant_id,
                    stage_id=unit.stage_id,
                    unit_id=unit.unit_id,
                    time_bucket=bucket,
                    formula="ras_flow / unit_flow",
                    evidence={"ras_flow": ras_flow, "unit_flow": unit_flow},
                )
            )

    return results


def _zone_kpis(
    records: list[MeasurementRecord],
    topology: Topology,
    bucket: datetime,
) -> list[KpiResult]:
    results: list[KpiResult] = []
    for zone in topology.zone_slices.values():
        do_value = latest_numeric(records, "zone_do", zone_id=zone.zone_id)
        orp_value = latest_numeric(records, "zone_orp", zone_id=zone.zone_id)
        if zone.zone_type == "anaerobic":
            results.append(_zone_do_result(zone, do_value, 0.2, 0.5, "anaerobic_do_guard", "厌氧段溶解氧守护指标", bucket))
            results.append(_zone_orp_result(zone, orp_value, -250, None, "anaerobic_orp_window", "厌氧段 ORP 窗口", bucket))
        elif zone.zone_type == "anoxic":
            results.append(_zone_do_result(zone, do_value, 0.5, 1.0, "anoxic_do_guard", "缺氧段溶解氧守护指标", bucket))
            recycle_flow = latest_numeric(records, "internal_recycle_flow", unit_id=zone.unit_id)
            influent_flow = latest_numeric(records, "influent_flow", plant_id=zone.plant_id)
            if recycle_flow is not None and influent_flow and influent_flow > 0:
                ratio = recycle_flow / influent_flow
                results.append(
                    KpiResult(
                        kpi_id="internal_recycle_ratio",
                        name="内回流比",
                        level="zone_slice",
                        status=_range_status(ratio, 1.0, 3.0, 0.5, 4.0),
                        value=round(ratio, 3),
                        unit="ratio",
                        plant_id=zone.plant_id,
                        stage_id=zone.stage_id,
                        unit_id=zone.unit_id,
                        zone_id=zone.zone_id,
                        zone_type=zone.zone_type,
                        time_bucket=bucket,
                        formula="internal_recycle_flow / influent_flow",
                        evidence={"internal_recycle_flow": recycle_flow, "influent_flow": influent_flow},
                    )
                )
        elif zone.zone_type == "oxic":
            results.append(_zone_do_result(zone, do_value, 3.0, 4.0, "oxic_do_profile_balance", "好氧段 DO 运行窗口", bucket, lower_ok=1.5, lower_critical=0.8))
            nh4 = latest_numeric(records, "zone_nh4_n", zone_id=zone.zone_id)
            if nh4 is not None:
                results.append(
                    KpiResult(
                        kpi_id="ammonia_oxidation_margin",
                        name="好氧段氨氮氧化裕量",
                        level="zone_slice",
                        status="critical" if nh4 > 5 else "warning" if nh4 > 2 else "ok",
                        value=round(nh4, 3),
                        unit="mg/L",
                        plant_id=zone.plant_id,
                        stage_id=zone.stage_id,
                        unit_id=zone.unit_id,
                        zone_id=zone.zone_id,
                        zone_type=zone.zone_type,
                        time_bucket=bucket,
                        evidence={"zone_nh4_n": nh4, "zone_do": do_value},
                    )
                )

        unit_flow = _unit_flow_by_id(records, topology, zone.unit_id)
        if unit_flow and unit_flow > 0:
            results.append(
                KpiResult(
                    kpi_id=f"{zone.zone_type}_hydraulic_retention",
                    name=f"{zone.zone_name}停留时间",
                    level="zone_slice",
                    status="warning" if zone.active_volume_m3 / unit_flow < 0.5 else "ok",
                    value=round(zone.active_volume_m3 / unit_flow, 3),
                    unit="h",
                    plant_id=zone.plant_id,
                    stage_id=zone.stage_id,
                    unit_id=zone.unit_id,
                    zone_id=zone.zone_id,
                    zone_type=zone.zone_type,
                    time_bucket=bucket,
                    formula="active_volume_m3 / unit_flow_m3h",
                    evidence={"active_volume_m3": zone.active_volume_m3, "unit_flow": unit_flow},
                )
            )

    return results


def _zone_do_result(
    zone: ZoneSlice,
    value: float | None,
    upper_ok: float,
    upper_critical: float,
    kpi_id: str,
    name: str,
    bucket: datetime,
    *,
    lower_ok: float | None = None,
    lower_critical: float | None = None,
) -> KpiResult:
    if value is None:
        status: ResultStatus = "unknown"
    elif lower_critical is not None and value < lower_critical:
        status = "critical"
    elif lower_ok is not None and value < lower_ok:
        status = "warning"
    elif value > upper_critical:
        status = "critical"
    elif value > upper_ok:
        status = "warning"
    else:
        status = "ok"
    return KpiResult(
        kpi_id=kpi_id,
        name=name,
        level="zone_slice",
        status=status,
        value=value,
        unit="mg/L",
        plant_id=zone.plant_id,
        stage_id=zone.stage_id,
        unit_id=zone.unit_id,
        zone_id=zone.zone_id,
        zone_type=zone.zone_type,
        time_bucket=bucket,
        evidence={"zone_do": value},
    )


def _zone_orp_result(
    zone: ZoneSlice,
    value: float | None,
    upper_ok: float | None,
    lower_ok: float | None,
    kpi_id: str,
    name: str,
    bucket: datetime,
) -> KpiResult:
    if value is None:
        status: ResultStatus = "unknown"
    elif upper_ok is not None and value > upper_ok:
        status = "warning"
    elif lower_ok is not None and value < lower_ok:
        status = "warning"
    else:
        status = "ok"
    return KpiResult(
        kpi_id=kpi_id,
        name=name,
        level="zone_slice",
        status=status,
        value=value,
        unit="mV",
        plant_id=zone.plant_id,
        stage_id=zone.stage_id,
        unit_id=zone.unit_id,
        zone_id=zone.zone_id,
        zone_type=zone.zone_type,
        time_bucket=bucket,
        evidence={"zone_orp": value},
    )


def _range_status(
    value: float,
    lower_ok: float,
    upper_ok: float,
    lower_critical: float,
    upper_critical: float,
) -> ResultStatus:
    if value < lower_critical or value > upper_critical:
        return "critical"
    if value < lower_ok or value > upper_ok:
        return "warning"
    return "ok"


def _compliance_status(effluent_nh4: float | None, effluent_tn: float | None) -> ResultStatus:
    if effluent_nh4 is None or effluent_tn is None:
        return "unknown"
    if effluent_nh4 > 5 or effluent_tn > 15:
        return "critical"
    if effluent_nh4 > 3 or effluent_tn > 12:
        return "warning"
    return "ok"


def _compliance_score(effluent_nh4: float | None, effluent_tn: float | None) -> float | None:
    if effluent_nh4 is None or effluent_tn is None:
        return None
    nh4_score = max(0, 100 - effluent_nh4 / 5 * 50)
    tn_score = max(0, 100 - effluent_tn / 15 * 50)
    return round(min(nh4_score, tn_score), 2)


def _unit_flow(records: list[MeasurementRecord], topology: Topology, unit: ParallelUnit) -> float | None:
    direct = latest_numeric(records, "unit_flow", unit_id=unit.unit_id)
    if direct is not None:
        return direct
    plant_flow = latest_numeric(records, "influent_flow", plant_id=topology.plant.plant_id)
    if plant_flow is None:
        return None
    return plant_flow * unit.design_flow_share_pct / 100


def _unit_flow_by_id(records: list[MeasurementRecord], topology: Topology, unit_id: str) -> float | None:
    unit = topology.parallel_units.get(unit_id)
    return _unit_flow(records, topology, unit) if unit else None


def _enrich_from_catalog(result: KpiResult, catalog_by_id: dict[str, dict[str, Any]]) -> KpiResult:
    catalog = catalog_by_id.get(result.kpi_id)
    if not catalog:
        return result
    if result.name == catalog.get("name") and result.unit == catalog.get("unit"):
        return result
    return KpiResult(
        **{
            **result.__dict__,
            "name": catalog.get("name", result.name),
            "unit": catalog.get("unit", result.unit),
            "formula": result.formula or catalog.get("formula"),
        }
    )

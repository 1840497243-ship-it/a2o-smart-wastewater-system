from __future__ import annotations

from .models import KpiResult, PeerComparison, ResultStatus
from .topology import Topology


PEER_METRICS = {"unit_energy_intensity", "unit_load_balance_index", "ras_ratio"}


def compare_parallel_units(
    kpis: list[KpiResult],
    topology: Topology,
    *,
    scenario_label: str = "same_day",
) -> list[PeerComparison]:
    comparisons: list[PeerComparison] = []
    for stage_id in topology.biological_stage_ids():
        units = [unit.unit_id for unit in topology.units_for_stage(stage_id) if unit.enabled]
        for metric in PEER_METRICS:
            values = [
                result
                for result in kpis
                if result.kpi_id == metric
                and result.unit_id in units
                and isinstance(result.value, (int, float))
            ]
            if len(values) < 2:
                continue
            peer_average = sum(float(result.value) for result in values) / len(values)
            if abs(peer_average) < 1e-9:
                continue
            for result in values:
                value = float(result.value)
                deviation_ratio = (value - peer_average) / peer_average
                comparisons.append(
                    PeerComparison(
                        unit_id=result.unit_id or "",
                        plant_id=result.plant_id,
                        stage_id=result.stage_id or stage_id,
                        metric=metric,
                        value=round(value, 4),
                        peer_average=round(peer_average, 4),
                        deviation_ratio=round(deviation_ratio, 4),
                        status=_deviation_status(metric, deviation_ratio),
                        scenario_label=scenario_label,
                        evidence={
                            "kpi_id": result.kpi_id,
                            "kpi_status": result.status,
                            "comparison_basis": "same biological stage and scenario label",
                        },
                    )
                )
    return comparisons


def peer_summary(comparisons: list[PeerComparison]) -> dict[str, object]:
    ranked = sorted(comparisons, key=lambda item: abs(item.deviation_ratio), reverse=True)
    return {
        "comparison_count": len(comparisons),
        "warning_or_critical_count": len(
            [item for item in comparisons if item.status in {"warning", "critical"}]
        ),
        "top_deviations": [
            {
                "unit_id": item.unit_id,
                "metric": item.metric,
                "value": item.value,
                "peer_average": item.peer_average,
                "deviation_ratio": item.deviation_ratio,
                "status": item.status,
            }
            for item in ranked[:5]
        ],
    }


def _deviation_status(metric: str, deviation_ratio: float) -> ResultStatus:
    threshold = 0.15 if metric == "unit_energy_intensity" else 0.2
    if abs(deviation_ratio) > threshold * 2:
        return "critical"
    if abs(deviation_ratio) > threshold:
        return "warning"
    return "ok"

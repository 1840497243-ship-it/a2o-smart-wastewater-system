from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .models import TagDefinition
from .topology import Topology


SIGNAL_DEFAULTS: dict[str, dict[str, Any]] = {
    "influent_flow": {"unit": "m3/h", "domain": "scada_process", "low": 0, "high": 20000},
    "effluent_flow": {"unit": "m3/h", "domain": "scada_process", "low": 0, "high": 20000},
    "influent_nh4_n": {"unit": "mg/L", "domain": "online_analyzer", "low": 0, "high": 100},
    "effluent_nh4_n": {"unit": "mg/L", "domain": "online_analyzer", "low": 0, "high": 20},
    "effluent_tn": {"unit": "mg/L", "domain": "online_analyzer", "low": 0, "high": 50},
    "zone_do": {"unit": "mg/L", "domain": "scada_process", "low": 0, "high": 10},
    "zone_orp": {"unit": "mV", "domain": "scada_process", "low": -500, "high": 500},
    "blower_power_kw": {"unit": "kW", "domain": "equipment_run", "low": 0, "high": 2000},
    "internal_recycle_flow": {"unit": "m3/h", "domain": "scada_process", "low": 0, "high": 50000},
    "ras_flow": {"unit": "m3/h", "domain": "scada_process", "low": 0, "high": 30000},
    "waste_sludge_flow": {"unit": "m3/h", "domain": "scada_process", "low": 0, "high": 2000},
    "clarifier_sludge_blanket_or_lab_substitute": {
        "unit": "m",
        "domain": "laboratory",
        "low": 0,
        "high": 6,
    },
}


ZONE_SIGNALS = {"zone_do", "zone_orp"}
UNIT_SIGNALS = {
    "blower_power_kw",
    "internal_recycle_flow",
    "ras_flow",
    "waste_sludge_flow",
    "clarifier_sludge_blanket_or_lab_substitute",
}


def build_minimum_tag_inventory(
    data_contracts: dict[str, Any],
    topology: Topology,
) -> list[TagDefinition]:
    tags: list[TagDefinition] = []
    minimum_sources = data_contracts.get("minimum_mvp_sources", [])

    for signal in minimum_sources:
        if signal in ZONE_SIGNALS:
            for zone in topology.zone_slices.values():
                tags.append(_zone_tag(signal, zone.zone_type, topology, zone.zone_id))
        elif signal in UNIT_SIGNALS:
            for unit in topology.parallel_units.values():
                tags.append(_unit_tag(signal, topology, unit.unit_id, unit.stage_id))
        else:
            tags.append(_plant_tag(signal, topology))

    return sorted(tags, key=lambda tag: tag.tag_code)


def inventory_summary(tags: list[TagDefinition]) -> dict[str, Any]:
    by_domain: dict[str, int] = {}
    by_level = {"plant": 0, "parallel_unit": 0, "zone_slice": 0}
    for tag in tags:
        by_domain[tag.source_domain] = by_domain.get(tag.source_domain, 0) + 1
        if tag.zone_id:
            by_level["zone_slice"] += 1
        elif tag.unit_id:
            by_level["parallel_unit"] += 1
        else:
            by_level["plant"] += 1

    return {
        "tag_count": len(tags),
        "by_source_domain": by_domain,
        "by_object_level": by_level,
        "required_columns": [
            "tag_code",
            "chinese_name",
            "english_name",
            "source_domain",
            "plant_id",
            "stage_id",
            "unit_id",
            "zone_id",
            "equipment_id",
            "signal_code",
            "engineering_unit",
            "collection_frequency",
            "data_type",
            "aggregation_class",
            "low_limit",
            "high_limit",
            "owner_team",
        ],
    }


def inventory_gap_report(
    expected_tags: list[TagDefinition],
    existing_tag_codes: set[str],
) -> dict[str, Any]:
    expected_codes = {tag.tag_code for tag in expected_tags}
    missing = sorted(expected_codes - existing_tag_codes)
    extra = sorted(existing_tag_codes - expected_codes)
    return {
        "expected_count": len(expected_codes),
        "provided_count": len(existing_tag_codes),
        "missing_count": len(missing),
        "extra_count": len(extra),
        "missing_tags": missing,
        "extra_tags": extra,
        "mapping_complete": not missing,
    }


def tags_as_dicts(tags: list[TagDefinition]) -> list[dict[str, Any]]:
    return [asdict(tag) for tag in tags]


def _plant_tag(signal: str, topology: Topology) -> TagDefinition:
    defaults = _defaults(signal)
    return TagDefinition(
        tag_code=_tag_code(topology.plant.plant_id, "PLANT", "ALL", "ALL", signal),
        chinese_name=_chinese_name(signal),
        english_name=signal,
        source_domain=defaults["domain"],
        plant_id=topology.plant.plant_id,
        signal_code=signal,
        engineering_unit=defaults["unit"],
        collection_frequency=_frequency(defaults["domain"]),
        aggregation_class=_aggregation_class(signal),
        low_limit=defaults["low"],
        high_limit=defaults["high"],
    )


def _unit_tag(signal: str, topology: Topology, unit_id: str, stage_id: str) -> TagDefinition:
    defaults = _defaults(signal)
    return TagDefinition(
        tag_code=_tag_code(topology.plant.plant_id, stage_id, unit_id, "ALL", signal),
        chinese_name=_chinese_name(signal),
        english_name=signal,
        source_domain=defaults["domain"],
        plant_id=topology.plant.plant_id,
        stage_id=stage_id,
        unit_id=unit_id,
        signal_code=signal,
        engineering_unit=defaults["unit"],
        collection_frequency=_frequency(defaults["domain"]),
        aggregation_class=_aggregation_class(signal),
        low_limit=defaults["low"],
        high_limit=defaults["high"],
    )


def _zone_tag(signal: str, zone_type: str, topology: Topology, zone_id: str) -> TagDefinition:
    zone = topology.zone_slices[zone_id]
    defaults = _defaults(signal)
    return TagDefinition(
        tag_code=_tag_code(topology.plant.plant_id, zone.stage_id, zone.unit_id, zone.zone_id, signal),
        chinese_name=f"{zone.zone_name}{_chinese_name(signal)}",
        english_name=f"{zone_type}_{signal}",
        source_domain=defaults["domain"],
        plant_id=topology.plant.plant_id,
        stage_id=zone.stage_id,
        unit_id=zone.unit_id,
        zone_id=zone.zone_id,
        signal_code=signal,
        engineering_unit=defaults["unit"],
        collection_frequency=_frequency(defaults["domain"]),
        aggregation_class=_aggregation_class(signal),
        low_limit=defaults["low"],
        high_limit=defaults["high"],
    )


def _defaults(signal: str) -> dict[str, Any]:
    return SIGNAL_DEFAULTS.get(
        signal,
        {"unit": "unknown", "domain": "scada_process", "low": None, "high": None},
    )


def _tag_code(plant_id: str, stage_id: str, unit_id: str, zone_id: str, signal: str) -> str:
    return ".".join(
        [
            plant_id.replace("_", ""),
            stage_id.replace("_", ""),
            unit_id.replace("_", ""),
            zone_id.replace("_", ""),
            signal.upper(),
        ]
    )


def _frequency(source_domain: str) -> str:
    if source_domain == "online_analyzer":
        return "15m"
    if source_domain == "laboratory":
        return "1d"
    if source_domain == "equipment_run":
        return "1m"
    return "1m"


def _aggregation_class(signal: str) -> str:
    if signal.endswith("_flow") or "power" in signal:
        return "totalizing_or_energy"
    return "analog_continuous"


def _chinese_name(signal: str) -> str:
    names = {
        "influent_flow": "进水流量",
        "effluent_flow": "出水流量",
        "influent_nh4_n": "进水氨氮",
        "effluent_nh4_n": "出水氨氮",
        "effluent_tn": "出水总氮",
        "zone_do": "溶解氧",
        "zone_orp": "ORP",
        "blower_power_kw": "风机功率",
        "internal_recycle_flow": "内回流流量",
        "ras_flow": "污泥回流流量",
        "waste_sludge_flow": "剩余污泥流量",
        "clarifier_sludge_blanket_or_lab_substitute": "二沉池污泥界面",
    }
    return names.get(signal, signal)

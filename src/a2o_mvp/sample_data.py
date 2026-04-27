from __future__ import annotations

from datetime import datetime, timedelta

from .models import MeasurementRecord, TagDefinition
from .topology import Topology


def generate_demo_records(
    topology: Topology,
    tags: list[TagDefinition],
    *,
    now: datetime | None = None,
) -> list[MeasurementRecord]:
    now = now or datetime.utcnow().replace(microsecond=0)
    records: list[MeasurementRecord] = []
    for tag in tags:
        for minutes_ago in (10, 5, 0):
            timestamp = now - timedelta(minutes=minutes_ago)
            records.append(
                MeasurementRecord(
                    timestamp=timestamp,
                    plant_id=tag.plant_id,
                    source_domain=tag.source_domain,
                    signal_code=tag.signal_code,
                    value=_value_for_tag(tag, topology),
                    quality_flag="valid",
                    tag_code=tag.tag_code,
                    stage_id=tag.stage_id,
                    unit_id=tag.unit_id,
                    zone_id=tag.zone_id,
                    equipment_id=tag.equipment_id,
                    source_system="demo_generator",
                )
            )

    records.extend(_unit_flow_records(topology, now))
    records.extend(_oxic_ammonia_records(topology, now))
    return records


def _value_for_tag(tag: TagDefinition, topology: Topology) -> float:
    if tag.signal_code == "influent_flow":
        return 4000.0
    if tag.signal_code == "effluent_flow":
        return 3900.0
    if tag.signal_code == "influent_nh4_n":
        return 28.0
    if tag.signal_code == "effluent_nh4_n":
        return 1.2
    if tag.signal_code == "effluent_tn":
        return 14.0
    if tag.signal_code == "blower_power_kw":
        return 700.0 if tag.unit_id == "BIO_L1" else 1100.0
    if tag.signal_code == "internal_recycle_flow":
        return 14000.0 if tag.unit_id == "BIO_L1" else 8000.0
    if tag.signal_code == "ras_flow":
        return 1600.0 if tag.unit_id == "BIO_L1" else 700.0
    if tag.signal_code == "waste_sludge_flow":
        return 120.0
    if tag.signal_code == "clarifier_sludge_blanket_or_lab_substitute":
        return 2.1
    if tag.signal_code == "zone_do" and tag.zone_id:
        zone = topology.zone_slices[tag.zone_id]
        if zone.zone_type == "anaerobic":
            return 0.3
        if zone.zone_type == "anoxic":
            return 0.7 if zone.unit_id == "BIO_L1" else 0.2
        if zone.zone_type == "oxic":
            return 3.6 if zone.unit_id == "BIO_L1" else 1.2
    if tag.signal_code == "zone_orp" and tag.zone_id:
        zone = topology.zone_slices[tag.zone_id]
        if zone.zone_type == "anaerobic":
            return -180.0
        if zone.zone_type == "anoxic":
            return -80.0
        if zone.zone_type == "oxic":
            return 120.0
    return 1.0


def _unit_flow_records(topology: Topology, now: datetime) -> list[MeasurementRecord]:
    records: list[MeasurementRecord] = []
    for unit in topology.parallel_units.values():
        value = 2000.0 if unit.unit_id == "BIO_L1" else 2000.0
        records.append(
            MeasurementRecord(
                timestamp=now,
                plant_id=unit.plant_id,
                source_domain="scada_process",
                signal_code="unit_flow",
                value=value,
                quality_flag="valid",
                tag_code=f"{unit.plant_id}.BIO.{unit.unit_id}.ALL.UNIT_FLOW",
                stage_id=unit.stage_id,
                unit_id=unit.unit_id,
                source_system="demo_generator",
            )
        )
    return records


def _oxic_ammonia_records(topology: Topology, now: datetime) -> list[MeasurementRecord]:
    records: list[MeasurementRecord] = []
    for zone in topology.zones_by_type("oxic"):
        records.append(
            MeasurementRecord(
                timestamp=now,
                plant_id=zone.plant_id,
                source_domain="online_analyzer",
                signal_code="zone_nh4_n",
                value=0.8 if zone.unit_id == "BIO_L1" else 3.1,
                quality_flag="valid",
                tag_code=f"{zone.plant_id}.BIO.{zone.unit_id}.{zone.zone_id}.ZONE_NH4_N",
                stage_id=zone.stage_id,
                unit_id=zone.unit_id,
                zone_id=zone.zone_id,
                source_system="demo_generator",
            )
        )
    return records

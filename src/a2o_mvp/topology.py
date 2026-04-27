from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .models import ParallelUnit, Plant, ProcessStage, ZoneSlice


CORE_A2O_ZONE_TYPES = ("anaerobic", "anoxic", "oxic")


@dataclass(frozen=True)
class Topology:
    plant: Plant
    process_stages: dict[str, ProcessStage]
    parallel_units: dict[str, ParallelUnit]
    zone_slices: dict[str, ZoneSlice]

    def biological_stage_ids(self) -> list[str]:
        return [
            stage.stage_id
            for stage in self.process_stages.values()
            if stage.stage_type == "biological_a2o"
        ]

    def units_for_stage(self, stage_id: str) -> list[ParallelUnit]:
        return sorted(
            [unit for unit in self.parallel_units.values() if unit.stage_id == stage_id],
            key=lambda unit: unit.unit_id,
        )

    def zones_for_unit(self, unit_id: str) -> list[ZoneSlice]:
        return sorted(
            [zone for zone in self.zone_slices.values() if zone.unit_id == unit_id],
            key=lambda zone: zone.sequence_no,
        )

    def zones_by_type(self, zone_type: str) -> list[ZoneSlice]:
        return [
            zone for zone in self.zone_slices.values() if zone.zone_type == zone_type
        ]

    def slice_key(
        self,
        time_bucket: datetime | str,
        stage_id: str | None = None,
        unit_id: str | None = None,
        zone_id: str | None = None,
    ) -> str:
        bucket = time_bucket.isoformat() if isinstance(time_bucket, datetime) else time_bucket
        return "|".join(
            [
                self.plant.plant_id,
                stage_id or "",
                unit_id or "",
                zone_id or "",
                bucket,
            ]
        )

    def coverage_report(self) -> dict[str, Any]:
        biological_stage_ids = self.biological_stage_ids()
        biological_units = [
            unit
            for unit in self.parallel_units.values()
            if unit.stage_id in biological_stage_ids and unit.enabled
        ]
        missing_core_zones: dict[str, list[str]] = {}
        for unit in biological_units:
            existing = {zone.zone_type for zone in self.zones_for_unit(unit.unit_id)}
            missing = [zone_type for zone_type in CORE_A2O_ZONE_TYPES if zone_type not in existing]
            if missing:
                missing_core_zones[unit.unit_id] = missing

        return {
            "plant_id": self.plant.plant_id,
            "stage_count": len(self.process_stages),
            "parallel_unit_count": len(self.parallel_units),
            "zone_slice_count": len(self.zone_slices),
            "biological_unit_count": len(biological_units),
            "missing_core_zones": missing_core_zones,
            "is_mvp_ready": len(biological_units) >= 1 and not missing_core_zones,
        }


def build_topology(
    object_model: dict[str, Any],
    *,
    complete_missing_core_zones: bool = True,
) -> Topology:
    template = object_model.get("sample_site_template", {})
    plant_source = template.get("plant", {})
    plant = Plant(
        plant_id=plant_source["plant_id"],
        plant_name=plant_source["plant_name"],
        design_capacity_m3d=float(plant_source["design_capacity_m3d"]),
        effluent_standard=plant_source["effluent_standard"],
        timezone=plant_source["timezone"],
        metadata={k: v for k, v in plant_source.items() if k not in {
            "plant_id",
            "plant_name",
            "design_capacity_m3d",
            "effluent_standard",
            "timezone",
        }},
    )

    process_stages = {
        item["stage_id"]: ProcessStage(
            stage_id=item["stage_id"],
            plant_id=item.get("plant_id", plant.plant_id),
            stage_name=item["stage_name"],
            stage_type=item["stage_type"],
            sequence_no=int(item["sequence_no"]),
        )
        for item in template.get("process_stages", [])
    }

    parallel_units = {
        item["unit_id"]: ParallelUnit(
            unit_id=item["unit_id"],
            plant_id=item.get("plant_id", plant.plant_id),
            stage_id=item["stage_id"],
            unit_name=item["unit_name"],
            design_flow_share_pct=float(item["design_flow_share_pct"]),
            enabled=bool(item.get("enabled", True)),
            unit_group=item.get("unit_group"),
        )
        for item in template.get("parallel_units", [])
    }

    zone_slices = {
        item["zone_id"]: _zone_from_mapping(item)
        for item in template.get("zone_slices", [])
    }

    topology = Topology(plant, process_stages, parallel_units, zone_slices)
    if complete_missing_core_zones:
        zone_slices = dict(zone_slices)
        for generated in _generate_missing_core_zones(topology):
            zone_slices.setdefault(generated.zone_id, generated)
        topology = Topology(plant, process_stages, parallel_units, zone_slices)

    return topology


def _zone_from_mapping(item: dict[str, Any]) -> ZoneSlice:
    return ZoneSlice(
        zone_id=item["zone_id"],
        plant_id=item["plant_id"],
        stage_id=item["stage_id"],
        unit_id=item["unit_id"],
        zone_name=item["zone_name"],
        zone_type=item["zone_type"],
        sequence_no=int(item["sequence_no"]),
        active_volume_m3=float(item["active_volume_m3"]),
        design_hydraulic_retention_h=item.get("design_hydraulic_retention_h"),
        aeration_control_group=item.get("aeration_control_group"),
        mixer_group=item.get("mixer_group"),
    )


def _generate_missing_core_zones(topology: Topology) -> list[ZoneSlice]:
    generated: list[ZoneSlice] = []
    biological_stage_ids = set(topology.biological_stage_ids())
    for unit in topology.parallel_units.values():
        if unit.stage_id not in biological_stage_ids or not unit.enabled:
            continue
        existing = {zone.zone_type for zone in topology.zones_for_unit(unit.unit_id)}
        reference_by_type = {
            zone.zone_type: zone
            for zone in topology.zone_slices.values()
            if zone.stage_id == unit.stage_id and zone.zone_type in CORE_A2O_ZONE_TYPES
        }
        for sequence_no, zone_type in enumerate(CORE_A2O_ZONE_TYPES, start=1):
            if zone_type in existing:
                continue
            reference = reference_by_type.get(zone_type)
            generated.append(
                ZoneSlice(
                    zone_id=f"{unit.unit_id}_{zone_type.upper()[:3]}",
                    plant_id=unit.plant_id,
                    stage_id=unit.stage_id,
                    unit_id=unit.unit_id,
                    zone_name=zone_type.replace("_", " ").title(),
                    zone_type=zone_type,
                    sequence_no=sequence_no,
                    active_volume_m3=reference.active_volume_m3 if reference else 1000.0,
                    design_hydraulic_retention_h=(
                        reference.design_hydraulic_retention_h if reference else None
                    ),
                )
            )
    return generated

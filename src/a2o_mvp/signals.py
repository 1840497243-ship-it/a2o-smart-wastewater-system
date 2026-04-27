from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Iterable

from .models import MeasurementRecord


def latest_records(records: Iterable[MeasurementRecord]) -> list[MeasurementRecord]:
    latest: dict[tuple[str | None, str, str | None, str | None, str | None], MeasurementRecord] = {}
    for record in records:
        key = (
            record.tag_code,
            record.signal_code,
            record.stage_id,
            record.unit_id,
            record.zone_id,
        )
        current = latest.get(key)
        if current is None or record.timestamp > current.timestamp:
            latest[key] = record
    return list(latest.values())


def latest_numeric(
    records: Iterable[MeasurementRecord],
    signal_code: str,
    *,
    plant_id: str | None = None,
    stage_id: str | None = None,
    unit_id: str | None = None,
    zone_id: str | None = None,
) -> float | None:
    candidates = [
        record
        for record in records
        if record.signal_code == signal_code
        and record.quality_flag in {"valid", "estimated"}
        and (plant_id is None or record.plant_id == plant_id)
        and (stage_id is None or record.stage_id == stage_id)
        and (unit_id is None or record.unit_id == unit_id)
        and (zone_id is None or record.zone_id == zone_id)
        and isinstance(record.value, (int, float))
    ]
    if not candidates:
        return None
    return float(max(candidates, key=lambda record: record.timestamp).value)


def latest_timestamp(records: Iterable[MeasurementRecord]) -> datetime | None:
    timestamps = [record.timestamp for record in records]
    return max(timestamps) if timestamps else None


def group_by_tag(records: Iterable[MeasurementRecord]) -> dict[str, list[MeasurementRecord]]:
    grouped: dict[str, list[MeasurementRecord]] = defaultdict(list)
    for record in records:
        key = record.tag_code or f"{record.plant_id}:{record.signal_code}:{record.zone_id or record.unit_id or 'plant'}"
        grouped[key].append(record)
    for values in grouped.values():
        values.sort(key=lambda record: record.timestamp)
    return dict(grouped)

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class MvpConfig:
    object_model: dict[str, Any]
    data_contracts: dict[str, Any]
    kpi_catalog: dict[str, Any]
    diagnostic_rules: dict[str, Any]


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        loaded = yaml.safe_load(file) or {}
    if not isinstance(loaded, dict):
        raise ValueError(f"Expected YAML mapping at {path}")
    return loaded


def load_config(root: Path | None = None) -> MvpConfig:
    root = root or REPO_ROOT
    return MvpConfig(
        object_model=load_yaml(root / "config" / "object-model" / "a2o-slice-model.yaml"),
        data_contracts=load_yaml(root / "config" / "data-foundation" / "data-contracts.yaml"),
        kpi_catalog=load_yaml(root / "config" / "kpis" / "kpi-catalog.yaml"),
        diagnostic_rules=load_yaml(root / "config" / "diagnosis" / "diagnostic-rules.yaml"),
    )


def validate_config(config: MvpConfig) -> list[str]:
    errors: list[str] = []
    required_sections = {
        "object_model": ["object_hierarchy", "analysis_keys", "sample_site_template"],
        "data_contracts": ["source_domains", "tag_naming_standard", "data_quality_rules"],
        "kpi_catalog": ["categories", "kpis"],
        "diagnostic_rules": ["rule_engine_policies", "rules"],
    }
    for attr, sections in required_sections.items():
        document = getattr(config, attr)
        for section in sections:
            if section not in document:
                errors.append(f"{attr} missing section: {section}")

    object_levels = {
        item.get("level")
        for item in config.object_model.get("object_hierarchy", [])
        if isinstance(item, dict)
    }
    for level in ("plant", "process_stage", "parallel_unit", "zone_slice"):
        if level not in object_levels:
            errors.append(f"object model missing level: {level}")

    if len(config.diagnostic_rules.get("rules", [])) < 20:
        errors.append("diagnostic rule catalog should contain at least 20 MVP rules")

    return errors

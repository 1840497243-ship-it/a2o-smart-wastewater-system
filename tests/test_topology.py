from datetime import datetime

from a2o_mvp.config import load_config
from a2o_mvp.tag_inventory import build_minimum_tag_inventory
from a2o_mvp.topology import build_topology


def test_topology_completes_core_a2o_zones():
    config = load_config()
    topology = build_topology(config.object_model)

    report = topology.coverage_report()

    assert report["is_mvp_ready"] is True
    assert report["parallel_unit_count"] == 2
    assert report["zone_slice_count"] == 6
    assert report["missing_core_zones"] == {}


def test_slice_key_uses_canonical_dimensions():
    config = load_config()
    topology = build_topology(config.object_model)

    key = topology.slice_key(
        datetime(2026, 4, 25, 8, 0),
        stage_id="BIO",
        unit_id="BIO_L1",
        zone_id="BIO_L1_OX",
    )

    assert key == "PLANT_A|BIO|BIO_L1|BIO_L1_OX|2026-04-25T08:00:00"


def test_minimum_tag_inventory_covers_all_object_levels():
    config = load_config()
    topology = build_topology(config.object_model)
    tags = build_minimum_tag_inventory(config.data_contracts, topology)

    assert any(tag.zone_id and tag.signal_code == "zone_do" for tag in tags)
    assert any(tag.unit_id and tag.signal_code == "internal_recycle_flow" for tag in tags)
    assert any(not tag.unit_id and tag.signal_code == "influent_flow" for tag in tags)

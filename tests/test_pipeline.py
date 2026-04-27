from a2o_mvp.config import load_config, validate_config
from a2o_mvp.dashboard import build_dashboard_model
from a2o_mvp.data_quality import evaluate_data_quality
from a2o_mvp.diagnostics import evaluate_diagnostics
from a2o_mvp.kpi_engine import evaluate_kpis
from a2o_mvp.peer_compare import compare_parallel_units
from a2o_mvp.pilot_review import build_pilot_review
from a2o_mvp.sample_data import generate_demo_records
from a2o_mvp.tag_inventory import build_minimum_tag_inventory
from a2o_mvp.topology import build_topology


def test_config_catalogs_are_valid_for_mvp():
    config = load_config()

    assert validate_config(config) == []


def test_demo_pipeline_produces_diagnosis_and_dashboard():
    config = load_config()
    topology = build_topology(config.object_model)
    tags = build_minimum_tag_inventory(config.data_contracts, topology)
    records = generate_demo_records(topology, tags)

    quality_issues = evaluate_data_quality(records, tags)
    kpis = evaluate_kpis(records, topology, config.kpi_catalog)
    peer_comparisons = compare_parallel_units(kpis, topology)
    incidents = evaluate_diagnostics(
        kpis,
        quality_issues,
        peer_comparisons,
        config.diagnostic_rules,
    )
    dashboard = build_dashboard_model(
        topology,
        tags,
        quality_issues,
        kpis,
        peer_comparisons,
        incidents,
    )
    review = build_pilot_review(quality_issues, incidents, peer_comparisons, dashboard)

    assert kpis
    assert peer_comparisons
    assert incidents
    assert dashboard["operation_advice_sheet"]["recommended_actions"]
    assert review.acceptance_checks["has_four_core_dashboards"] is True
    assert any(incident.rule_id == "anoxic_do_carryover" for incident in incidents)

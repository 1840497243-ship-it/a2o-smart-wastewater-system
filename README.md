# A2O Smart Wastewater System

This repository implements the initial delivery package for an A2O wastewater
treatment smart analysis system. The first release focuses on slice-based
analysis and diagnosis rather than closed-loop control.

## Scope

The assets in this repository are designed to support:

- plant -> process stage -> parallel unit -> zone slice object modeling
- unified data contracts for SCADA, online analyzers, lab data, and equipment
- KPI catalog design for anaerobic, anoxic, oxic, and settling contexts
- rule-based diagnostics, prewarnings, and peer-line comparisons
- pilot rollout planning for a single plant or biological train

## Repository layout

- `docs/object-slice-model.md`: object hierarchy and slicing standards
- `docs/business-requirements.md`: functional scope and user-facing needs
- `docs/system-architecture.md`: recommended architecture and data flow
- `docs/pilot-rollout.md`: pilot implementation plan and acceptance criteria
- `config/object-model/a2o-slice-model.yaml`: configurable object model
- `config/data-foundation/data-contracts.yaml`: source contracts and quality rules
- `config/kpis/kpi-catalog.yaml`: KPI definitions for all analysis levels
- `config/diagnosis/diagnostic-rules.yaml`: rule catalog for diagnosis and alerts

## Intended next step

The repository now includes a lightweight Python MVP that consumes the
configuration files above and produces:

- an A2O object topology with plant, stage, parallel-unit, and zone slices
- a minimum SCADA / online / lab / equipment tag inventory
- data-quality checks for missing, stale, frozen, spike, and range issues
- KPI results for plant, parallel unit, anaerobic, anoxic, and oxic analysis
- rule-based incidents with evidence and suggested operator actions
- dashboard JSON / HTML outputs and pilot-review acceptance checks

## Quick start

```powershell
python -m pip install -e ".[dev]"
python -m a2o_mvp validate-config
python -m a2o_mvp topology
python -m a2o_mvp export-demo --output-dir outputs
pytest
```

The demo command writes `outputs/dashboard.json`, `outputs/dashboard.html`, and
`outputs/pilot-review.json`. The generated advice remains decision-support only;
it does not send control commands to PLC / SCADA.
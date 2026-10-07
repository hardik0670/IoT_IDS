# IoT AI IDS

IoT AI IDS is a local, IoT-first intrusion detection and incident investigation platform. The MVP ingests network-flow CSV data, normalizes it into a stable event schema, combines behavioral rules with Random Forest and Isolation Forest detection, creates explainable alerts, correlates incidents, calculates a 0-100 risk score, and records analyst-approved response simulations.

The current version is a research and demonstration system. It does not modify firewalls, devices, or external services.

## Current capabilities

- CSV/TSV connector with a source-independent connector contract
- Normalized IoT network-event schema
- DuckDB event, asset, alert, incident, action, and model-run storage
- YAML behavioral rules
- Random Forest binary attack classification
- Optional attack-category classification when training data supports it
- Isolation Forest anomaly detection trained on benign traffic
- Explainable fused risk score
- Five-minute asset-centric incident correlation
- Simulated, approval-gated response playbooks
- Streamlit SOC dashboard with overview, queues, investigation, assets, replay, model health, and audit log
- Deterministic vending-machine-centered sample traffic
- Unit and end-to-end tests

## Quick start on Windows

From this folder:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup.ps1
.\scripts\run_dashboard.ps1
```

The setup script creates `.venv`, installs the package, generates sample telemetry, trains the baseline models, and builds the initial database.

Manual equivalent:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m iot_ai_ids.cli demo
.\.venv\Scripts\python.exe -m streamlit run app\dashboard.py
```

## Command line

```powershell
# Initialize database tables
python -m iot_ai_ids.cli init

# Generate deterministic sample data
python -m iot_ai_ids.cli sample

# Run the complete demo, including model training
python -m iot_ai_ids.cli demo

# Process another network CSV
python -m iot_ai_ids.cli run data\raw\my_flows.csv --retrain

# Inspect stored counts
python -m iot_ai_ids.cli status

# Delete database rows while preserving source files and models
python -m iot_ai_ids.cli reset
```

## Risk formula

```text
risk = 100 * (
    0.45 * attack_probability
  + 0.30 * normalized_anomaly_score
  + 0.25 * rule_severity_score
)
```

All three inputs are clamped to `[0, 1]`. The dashboard retains the detector evidence instead of displaying an unexplained score.

## Dataset integration

The built-in dataset exists to exercise the software only. For final experiments, place the selected TON_IoT processed network CSV in `data/raw/`, inspect its columns, add aliases in `src/iot_ai_ids/normalization.py` if required, and run the pipeline with `--retrain`.

Never include `label` or `attack_type` in the feature set. Prefer the dataset's official train/test partition for final reported metrics.

## Safety boundary

- Response execution is always marked `simulated`.
- No credentials are stored by the current application.
- Active device scanning is not implemented.
- Future physical-device work should begin with passive monitoring and vendor-approved interfaces in an isolated lab.
- Payment payloads and cardholder data must never be collected from vending equipment.

See `docs/architecture.md` and `docs/security-boundaries.md` for extension guidance.


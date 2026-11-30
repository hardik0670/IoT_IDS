# IoT AI IDS

IoT AI IDS is a local, IoT-first intrusion detection and incident investigation platform. The MVP ingests network-flow CSV data, normalizes it into a stable event schema, combines behavioral rules with Random Forest and Isolation Forest detection, creates explainable alerts, correlates incidents, calculates a 0-100 risk score, and records analyst-approved response simulations. The dashboard is a Vite/React app backed by a local FastAPI service.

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
- Vite/React SOC dashboard with HMR, backed by a FastAPI JSON API
- Deterministic vending-machine-centered sample traffic
- Unit and end-to-end tests

## Quick start on Windows

From this folder:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup.ps1
.\scripts\run_dashboard.ps1
```

The setup script creates `.venv`, installs the backend and frontend dependencies, and initializes an empty database. Use **Build demo environment** in the dashboard only when you intentionally want sample telemetry.

The developer server opens at `http://localhost:5173`. Vite hot-module replacement refreshes UI edits immediately, and the FastAPI process also reloads when Python source changes.

Manual equivalent (in two terminals):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m iot_ai_ids.cli init
.\.venv\Scripts\python.exe -m uvicorn iot_ai_ids.api:app --reload --port 8000
```

```powershell
npm.cmd --prefix frontend install
npm.cmd --prefix frontend run dev:ui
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

## Live Kali device lab

Run **GoGrab**, **Coffee Station**, and **Smart Home Hub** on Kali while the Windows IDS collects and analyzes their device logs. The device app shows each action in its own journal. The IDS displays events and rule-based incidents as they arrive. See the [setup and demo guide](docs/live-device-lab.md).

## Virtual vending-machine demo

In the React dashboard, open **Import data** and select **Load vending-machine demo**. In **Events**, set **Source** to **Device logs** to see the four sample records. In **Incidents**, search for `virtual-vending-01` to find **Unauthorized configuration attempt**.

To produce fresh logs, start the simulator from the project directory:

```powershell
.\.venv\Scripts\python.exe .\scripts\virtual_vending_machine.py
```

Open the catalogue at `http://127.0.0.1:8766/`. In a second PowerShell window, exercise the simulator's two access-control checks:

```powershell
curl.exe -i -X POST http://127.0.0.1:8766/config/prices
curl.exe -i -X POST http://127.0.0.1:8766/purchase
```

The simulator returns HTTP 403 for the price change and HTTP 402 for the purchase. Import `data/raw/virtual-vending-01.jsonl` through **Import data** to see both denials in **Events**. The price-change denial creates the incident. You can also import the file with `python -m iot_ai_ids.cli run data/raw/virtual-vending-01.jsonl`.

## Offline attack lab and Kali testing

Run a repeatable attack demonstration with a separate database and models:

```powershell
.\.venv\Scripts\python.exe -m iot_ai_ids.cli lab-demo
```

Each run creates `output/lab/<run>/report.md`, a JSON report, flow fixtures, and
isolated pipeline artifacts. The four scenarios cover port sweeping, connection
bursts, large outbound transfers, and rejected Telnet connections. No network
traffic is generated. See [the Kali lab guide](docs/kali-lab.md) for the presentation
sequence, interpretation limits, and an optional isolated live-lab plan.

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

### UNSW-NB15

The four raw `UNSW-NB15_1.csv` through `UNSW-NB15_4.csv` files contain the most useful
flow context, but they ship without header rows and are strongly class-imbalanced. Prepare a
reproducible, headered, class-aware working set from the untouched source directory:

```powershell
.\.venv\Scripts\python.exe -m iot_ai_ids.cli unsw-prepare `
  "D:\Semester Workflow\SEM 7\Major Project\Datasets\CSV Files"

.\.venv\Scripts\python.exe -m iot_ai_ids.cli run `
  "data\raw\unsw_nb15_balanced.csv" --source-name "UNSW-NB15" --retrain
```

The preparation step streams all four raw files, uses `NUSW-NB15_features.csv` as their schema,
keeps a deterministic per-attack sample plus a balanced benign sample, adds bidirectional packet
counts and device identities, and writes a JSON manifest beside the output CSV. Adjust the sample
without changing the source files using `--rows-per-attack`, `--benign-rows`, and `--seed`.

### N-BaIoT botnet detector

N-BaIoT uses 115 engineered traffic-statistics features rather than the normalized network-flow
schema. It therefore has a dedicated multiclass Random Forest detector for benign, Mirai, and
Gafgyt traffic. Labels and device identities are derived from the official filenames.

```powershell
# Uniformly sample every N-BaIoT class/device file, hold out devices 8 and 9,
# evaluate the model, and save a final model fitted on the complete sample.
python -m iot_ai_ids.cli botnet-train "D:\path\to\N-BaIoT" --rows-per-file 1000

# Scan an N-BaIoT-compatible feature file and persist probable botnet detections.
python -m iot_ai_ids.cli botnet-scan "D:\path\to\1.mirai.udp.csv" --limit 10000
```

The dashboard's **Botnet Detection** workspace displays held-out-device metrics, important
features, supports compatible CSV uploads, and lists stored detections. Raw packets and arbitrary
logs must first be transformed into the same N-BaIoT feature schema.

## Safety boundary

- Response execution is always marked `simulated`.
- No credentials are stored by the current application.
- Active device scanning is not implemented.
- Future physical-device work should begin with passive monitoring and vendor-approved interfaces in an isolated lab.
- Payment payloads and cardholder data must never be collected from vending equipment.

See `docs/architecture.md` and `docs/security-boundaries.md` for extension guidance.

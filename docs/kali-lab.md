# Kali lab and offline attack demonstration

## Run the implemented demonstration

From the project root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m iot_ai_ids.cli lab-demo
```

This creates a new timestamped folder in `output/lab/`. It generates synthetic
flows, runs normalization, rules, Random Forest, Isolation Forest, risk scoring,
and incident correlation through the existing pipeline. It writes:

- `flows.csv`: labeled baseline and four attack fixtures.
- `report.md` and `report.json`: scenario-to-rule checks and alert counts.
- `data/iot_ai_ids.duckdb`: isolated events, assets, alerts, and incidents.
- `models/`: a separate demonstration model and synthetic-data metrics.

An explicit destination and seed are supported:

```powershell
.\.venv\Scripts\python.exe -m iot_ai_ids.cli lab-demo --output output/lab/my-exercise --seed 42
```

The destination must not exist. The main application database and trained models
are not used. The exercise does not send packets or require Kali to be installed.
Its results are available in the reports and isolated database; they are not
automatically added to the main dashboard.

## Presentation sequence

1. Explain the normal IoT baseline and show the generated flow CSV.
2. Show the port sweep from `kali-lab-simulator` (`10.20.0.50`) to the lab target.
3. Show the high connection-rate fixture and its rate-rule evidence.
4. Show large outbound transfers and rejected Telnet connections.
5. Open `report.md` and compare each expected rule with the observed result.
6. Inspect correlated incidents in the isolated DuckDB database if needed.

Rejected Telnet flows are evidence of connections, not failed passwords. A burst
of synthetic flows does not establish service disruption or a distributed attack.
The existing scenario keys are retained for compatibility with the sample data.

## Optional later live lab

Use two disposable VMs and an isolated internal network:

```text
Kali VM -> isolated lab network -> dummy Linux/IoT service VM
                                      |
                            passive flow exporter
                                      |
                           CSV -> IDS import pipeline
```

Kali offers official VM images and installation instructions:
<https://www.kali.org/get-kali/>
<https://www.kali.org/docs/virtualization/>

Use an internal VM network with no bridge to the campus, home, payment, or
production network. Take snapshots, use dummy credentials and data, and agree
on target addresses and a stop condition before generating traffic.

Begin with normal HTTP requests to establish a baseline. Then perform one bounded
service-discovery exercise against the dummy VM, capture its flows, and stop.
Do not use flood traffic for a presentation. Compare the exported flows and IDS
rule evidence with the recorded source, target, and start/end times.

This project currently reads CSV/TSV, not raw PCAP or arbitrary Kali output.
An exporter or adapter must supply UTC timestamps, source/destination addresses
and ports, protocol, duration in seconds, packets, bytes in/out, and connection
state using the schema in `docs/data_dictionary.md`. Preserve byte direction
relative to the source; do not infer flow bytes from file size. Mark unverified
labels as `unknown`. Keep synthetic fixtures separate from real captures.

Importing into the main dashboard is an intentional separate action: the current
pipeline replaces analytics for its latest batch. Use the isolated lab workflow
for repeatable demonstrations until live capture and storage behavior are extended.

## Evidence and evaluation

The report checks whether each scenario triggered its expected behavioral rule.
Aggregate rules store a representative event, so alert totals are not event recall.
Baseline alert counts include multiple detectors and are not unique false positives.
Model replay overlaps synthetic training data: do not present these counts or the
synthetic split metrics as real-world accuracy. Use a separate, labeled held-out
capture or dataset for final accuracy, recall, false-positive, and latency claims.
Offline replay cannot measure live detection latency, blocking, or device impact.

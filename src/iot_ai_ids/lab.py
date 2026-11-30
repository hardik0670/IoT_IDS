"""Offline attack exercises using the real IDS pipeline and isolated artifacts."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .config import Settings
from .pipeline import run_pipeline
from .sample_data import generate_sample_dataset
from .storage import Database

SCENARIOS = {
    "scanning": ("Port sweep", "IOT-NET-002"),
    "ddos": ("Connection burst (synthetic, not a demonstrated DDoS)", "IOT-NET-001"),
    "data_exfiltration": ("Large outbound transfer", "IOT-NET-003"),
    "credential_attack": (
        "Rejected Telnet connections (not proof of failed authentication)",
        "IOT-NET-004",
    ),
}


def run_lab(settings: Settings, output: Path, *, seed: int = 42) -> dict[str, object]:
    """Create a fresh exercise directory; never reuse the main database or models.

    This generates flow records only. No packets, scans, or login attempts are sent.
    """
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    source = output / "flows.csv"
    frame = generate_sample_dataset(seed=seed)
    # Keep the baseline out of aggregate attack windows. Rules associate each
    # aggregate alert with its last flow, which could otherwise be benign.
    attack = frame["label"].eq(1)
    frame["timestamp"] = frame["timestamp"] + pd.to_timedelta(attack.astype(int) * 2, unit="h")
    # Model an external lab source rather than calling a compromised IoT asset Kali.
    scan = frame["attack_type"].eq("scanning")
    frame.loc[scan, "device_id"] = "kali-lab-simulator"
    frame.loc[scan, "src_ip"] = "10.20.0.50"
    frame = frame.sort_values("timestamp").reset_index(drop=True)
    frame.to_csv(source, index=False)

    isolated = Settings(
        project_root=output,
        rules_path=Path(settings.rules_path).resolve(),
        sample_path=source,
        classifier_threshold=settings.classifier_threshold,
        anomaly_threshold=settings.anomaly_threshold,
        incident_window_minutes=settings.incident_window_minutes,
    )
    result = run_pipeline(
        isolated,
        source,
        source_name="offline-kali-lab",
        collection_mode="simulation",
        retrain=True,
    )
    database = Database(isolated.database_path)
    with database.connect() as connection:
        alerts = connection.execute(
            """SELECT e.ground_truth_attack_type AS scenario, a.detector_type,
                      a.evidence_json
               FROM alerts a JOIN events e ON a.event_id = e.event_id"""
        ).fetchdf()

    scenarios = []
    for key, (title, expected_rule) in SCENARIOS.items():
        matched = alerts[alerts["scenario"].eq(key)]
        rule_ids = sorted({
            json.loads(row.evidence_json)["rule_id"]
            for row in matched.itertuples(index=False)
            if row.detector_type == "rule"
        })
        scenarios.append({
            "scenario": key,
            "title": title,
            "flow_count": int(frame["attack_type"].eq(key).sum()),
            "expected_rule": expected_rule,
            "observed_rules": rule_ids,
            "expected_rule_detected": expected_rule in rule_ids,
            "alert_count": len(matched),
        })

    report = {
        "mode": "offline_simulation",
        "network_packets_sent": 0,
        "seed": seed,
        "output_directory": str(output),
        "pipeline": result.to_dict(),
        "scenarios": scenarios,
        "baseline_flow_count": int(frame["label"].eq(0).sum()),
        "baseline_alert_count": int(alerts["scenario"].eq("normal").sum()),
        "limitations": [
            "Synthetic fixtures demonstrate integration, not real-world detection accuracy.",
            "The lab model is trained on a split of this fixture; replay overlaps training data.",
            "Aggregate rules attach alerts to representative events; alert counts are not recall.",
            "No live capture, Kali execution, authentication testing, or blocking is performed.",
        ],
    }
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = [
        "# Offline attack simulation report",
        "",
        "Synthetic flow replay; network packets sent: **0**.",
        "",
        "| Scenario | Flows | Expected rule | Detected | Alerts |",
        "| --- | ---: | --- | --- | ---: |",
    ]
    for scenario in scenarios:
        lines.append(
            f"| {scenario['title']} | {scenario['flow_count']} | "
            f"{scenario['expected_rule']} | {scenario['expected_rule_detected']} | "
            f"{scenario['alert_count']} |"
        )
    lines.extend([
        "",
        (
            f"Baseline: {report['baseline_flow_count']} flows, "
            f"{report['baseline_alert_count']} alerts (all detectors; not unique events)."
        ),
        "",
        f"Total alerts: {result.total_alerts}; correlated incidents: {result.incidents}.",
        "",
        "## Interpretation",
        "",
        *[f"- {note}" for note in report["limitations"]],
        "",
    ])
    (output / "report.md").write_text("\n".join(lines), encoding="utf-8")
    return report

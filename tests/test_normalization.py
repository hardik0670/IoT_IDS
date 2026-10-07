from __future__ import annotations

import pandas as pd

from iot_ai_ids.normalization import EVENT_COLUMNS, normalize_events


def test_normalize_aliases_and_labels() -> None:
    raw = pd.DataFrame(
        [
            {
                "ts": "2026-10-06T10:00:00Z",
                "host": "vending-01",
                "srcip": "10.0.0.10",
                "sport": 50100,
                "dstip": "10.0.0.20",
                "dport": 443,
                "proto": "tcp",
                "src_bytes": 1200,
                "dst_bytes": 400,
                "label": 1,
                "attack": "Scanning",
            }
        ]
    )

    normalized = normalize_events(raw, source_name="unit-test")

    assert list(normalized.columns) == EVENT_COLUMNS
    assert normalized.iloc[0]["device_id"] == "vending-01"
    assert normalized.iloc[0]["protocol"] == "TCP"
    assert normalized.iloc[0]["bytes_out"] == 1200
    assert normalized.iloc[0]["ground_truth_label"] == "attack"
    assert normalized.iloc[0]["ground_truth_attack_type"] == "scanning"
    assert normalized.iloc[0]["event_id"].startswith("event_")
    assert normalized.iloc[0]["asset_id"].startswith("asset_")


def test_normalize_missing_identity_uses_source_ip() -> None:
    raw = pd.DataFrame([{"src_ip": "192.0.2.12", "dst_ip": "192.0.2.20"}])
    normalized = normalize_events(raw, source_name="unit-test")
    assert normalized.iloc[0]["device_id"] == "device-192-0-2-12"
    assert normalized.iloc[0]["ground_truth_label"] == "unknown"

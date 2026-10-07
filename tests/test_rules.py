from __future__ import annotations

from iot_ai_ids.detection.rules import RuleEngine
from iot_ai_ids.normalization import normalize_events
from iot_ai_ids.sample_data import generate_sample_dataset


def test_rules_find_scan_and_large_transfer() -> None:
    raw = generate_sample_dataset(rows=360)
    events = normalize_events(raw, source_name="test-sample", collection_mode="replay")
    engine = RuleEngine(
        [
            {
                "id": "TEST-SCAN",
                "title": "Port sweep",
                "description": "Many ports were contacted.",
                "type": "aggregate",
                "metric": "distinct_dst_port",
                "group_by": "src_ip",
                "window_seconds": 120,
                "operator": "greater_than",
                "threshold": 12,
                "severity": "high",
            },
            {
                "id": "TEST-VOLUME",
                "title": "Large transfer",
                "description": "Outbound bytes exceeded policy.",
                "type": "event",
                "metric": "bytes_out",
                "operator": "greater_than",
                "threshold": 500_000,
                "severity": "critical",
            },
        ]
    )

    alerts = engine.evaluate(events)

    assert not alerts.empty
    assert "Port sweep" in alerts["detector_name"].values
    assert "Large transfer" in alerts["detector_name"].values
    assert alerts["evidence_json"].map(lambda value: isinstance(value, dict)).all()

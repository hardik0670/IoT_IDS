from __future__ import annotations

import csv

import pandas as pd

from iot_ai_ids.normalization import normalize_events
from iot_ai_ids.unsw_nb15 import prepare_unsw_nb15


def test_unsw_normalization_maps_native_fields() -> None:
    raw = pd.DataFrame(
        [
            {
                "Stime": 1421927414,
                "srcip": "59.166.0.1",
                "sport": 1234,
                "dstip": "149.171.126.1",
                "dsport": 80,
                "proto": "tcp",
                "state": "FIN",
                "dur": 0.5,
                "sbytes": 400,
                "dbytes": 200,
                "Spkts": 6,
                "Dpkts": 4,
                "attack_cat": "Exploits",
                "Label": 1,
            }
        ]
    )

    event = normalize_events(raw, source_name="unsw-test").iloc[0]

    assert event["src_ip"] == "59.166.0.1"
    assert event["dst_port"] == 80
    assert event["packets"] == 10
    assert event["ground_truth_label"] == "attack"
    assert event["ground_truth_attack_type"] == "exploits"
    assert str(event["timestamp"]).startswith("2015-01-22")


def test_prepare_unsw_adds_headers_and_samples(tmp_path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    headers = [
        "srcip",
        "sport",
        "dstip",
        "dsport",
        "proto",
        "state",
        "dur",
        "sbytes",
        "dbytes",
        "spkts",
        "dpkts",
        "service",
        "stime",
        "attack_cat",
        "label",
    ]
    with (source / "NUSW-NB15_features.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["No.", "Name", "Type ", "Description"])
        for index, name in enumerate(headers, start=1):
            writer.writerow([index, name, "nominal", name])

    rows = [
        ["10.0.0.1", 10, "10.0.0.2", 80, "tcp", "FIN", 1, 20, 10, 2, 3, "http", 2, "", 0],
        ["10.0.0.3", 11, "10.0.0.4", 23, "tcp", "FIN", 1, 40, 20, 4, 5, "telnet", 1, "Exploits", 1],
    ]
    for part in range(1, 5):
        with (source / f"UNSW-NB15_{part}.csv").open(
            "w", newline="", encoding="utf-8"
        ) as handle:
            csv.writer(handle).writerows(rows)

    output = tmp_path / "prepared.csv"
    manifest = prepare_unsw_nb15(
        source, output, rows_per_attack=2, benign_rows=2, seed=7
    )
    prepared = pd.read_csv(output)

    assert manifest["output_rows"] == 4
    assert list(prepared["packets"]) == [9, 9, 5, 5]
    assert set(prepared["device_id"]) == {"unsw-10.0.0.1", "unsw-10.0.0.3"}
    assert output.with_suffix(".manifest.json").exists()

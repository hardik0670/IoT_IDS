from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from iot_ai_ids.detection.botnet import (
    load_botnet_bundle,
    load_n_baiot_training_data,
    parse_n_baiot_filename,
    scan_botnet_frame,
    train_botnet_bundle,
)
from iot_ai_ids.storage import Database


def test_parse_n_baiot_filename() -> None:
    benign = parse_n_baiot_filename("1.benign.csv")
    assert benign is not None
    assert benign.device_id == "n-baiot-1"
    assert benign.target_label == "benign"

    attack = parse_n_baiot_filename("4.mirai.udpplain.csv")
    assert attack is not None
    assert attack.botnet_family == "mirai"
    assert attack.target_label == "mirai_udpplain"
    assert parse_n_baiot_filename("features.csv") is None


def test_train_scan_and_store_n_baiot(tmp_path: Path) -> None:
    dataset = tmp_path / "n_baiot"
    dataset.mkdir()
    rng = np.random.default_rng(42)
    classes = {
        "benign": 0.0,
        "gafgyt.tcp": 5.0,
        "mirai.udp": 10.0,
    }
    for device in (1, 2):
        for label, center in classes.items():
            values = rng.normal(center + device * 0.05, 0.2, size=(60, 4))
            pd.DataFrame(values, columns=["f1", "f2", "f3", "f4"]).to_csv(
                dataset / f"{device}.{label}.csv", index=False
            )

    frame, features, diagnostics = load_n_baiot_training_data(
        dataset,
        rows_per_file=40,
        chunk_size=25,
        random_state=7,
    )
    assert features == ["f1", "f2", "f3", "f4"]
    assert diagnostics["source_files"] == 6
    assert set(frame["target_label"]) == {"benign", "gafgyt_tcp", "mirai_udp"}

    model_path = tmp_path / "botnet.joblib"
    metrics_path = tmp_path / "metrics.json"
    bundle, metrics = train_botnet_bundle(
        frame,
        features,
        test_devices=["2"],
        model_path=model_path,
        metrics_path=metrics_path,
        diagnostics=diagnostics,
        n_estimators=24,
    )
    assert model_path.exists()
    assert metrics_path.exists()
    assert metrics["feature_count"] == 4
    assert metrics["test_devices"] == ["n-baiot-2"]
    assert metrics["binary"]["recall"] > 0.9

    loaded = load_botnet_bundle(model_path)
    malicious = pd.read_csv(dataset / "2.mirai.udp.csv", nrows=20)
    detections, summary = scan_botnet_frame(
        loaded,
        malicious,
        source_file="2.mirai.udp.csv",
        threshold=0.5,
    )
    assert summary["rows_scanned"] == 20
    assert summary["detections"] == 20
    assert not detections.empty
    assert set(detections["predicted_family"]) == {"mirai"}

    database = Database(tmp_path / "ids.duckdb")
    database.initialize()
    assert database.upsert_botnet_detections(detections) == 20
    assert database.scalar("SELECT COUNT(*) FROM botnet_detections") == 20
    assert bundle.feature_importance()

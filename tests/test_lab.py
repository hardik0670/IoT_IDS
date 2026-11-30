from pathlib import Path

import pandas as pd
import pytest

from iot_ai_ids.config import Settings
from iot_ai_ids.lab import run_lab
from iot_ai_ids.storage import Database


def test_lab_runs_real_pipeline_without_touching_primary_artifacts(tmp_path: Path) -> None:
    primary = tmp_path / "primary"
    primary.mkdir()
    database = primary / "existing.duckdb"
    model = primary / "existing.joblib"
    database.write_bytes(b"primary database sentinel")
    model.write_bytes(b"primary model sentinel")
    settings = Settings(
        project_root=primary,
        database_path=database,
        model_path=model,
        rules_path=Path(__file__).resolve().parents[1] / "rules/network_rules.yml",
    )
    output = tmp_path / "exercise"
    report = run_lab(settings, output)

    assert report["network_packets_sent"] == 0
    assert all(item["expected_rule_detected"] for item in report["scenarios"])
    assert report["pipeline"]["incidents"] > 0
    assert database.read_bytes() == b"primary database sentinel"
    assert model.read_bytes() == b"primary model sentinel"
    assert (output / "report.json").is_file()
    assert (output / "report.md").is_file()
    flows = pd.read_csv(output / "flows.csv")
    assert set(flows.loc[flows.attack_type.eq("scanning"), "src_ip"]) == {"10.20.0.50"}
    lab_db = Database(output / "data/iot_ai_ids.duckdb")
    assert lab_db.scalar("SELECT COUNT(*) FROM events WHERE collection_mode <> 'simulation'") == 0

    with pytest.raises(FileExistsError):
        run_lab(settings, output)
    assert database.read_bytes() == b"primary database sentinel"

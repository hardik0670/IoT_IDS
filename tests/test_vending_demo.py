from pathlib import Path

import pytest

from iot_ai_ids.config import Settings
from iot_ai_ids.pipeline import run_pipeline
from iot_ai_ids.response import simulate_response
from iot_ai_ids.sample_data import generate_sample_dataset
from iot_ai_ids.storage import Database

PROJECT = Path(__file__).resolve().parents[1]
SAMPLE = PROJECT / "data/samples/virtual_vending_demo.jsonl"
DEVICE_RULES = PROJECT / "rules/device_log_rules.yml"


def test_vending_demo_preserves_incident_on_reimport_and_network_replay(tmp_path: Path) -> None:
    settings = Settings(
        project_root=tmp_path,
        rules_path=PROJECT / "rules/network_rules.yml",
        device_rules_path=DEVICE_RULES,
    )
    result = run_pipeline(settings, SAMPLE)
    assert (result.normalized_events, result.rule_alerts, result.incidents) == (4, 1, 1)
    assert not result.model_trained

    database = Database(settings.database_path)
    incident_id = database.scalar("SELECT incident_id FROM incidents")
    database.update_incident_status(incident_id, "investigating")
    simulate_response(database, incident_id, "ISOLATE_DEVICE", actor="pytest")

    renamed = tmp_path / "renamed.ndjson"
    renamed.write_bytes(SAMPLE.read_bytes())
    run_pipeline(settings, renamed)
    assert database.scalar("SELECT COUNT(*) FROM events") == 4
    assert database.scalar("SELECT COUNT(*) FROM alerts") == 1
    assert database.scalar("SELECT COUNT(*) FROM incidents") == 1

    flow_file = tmp_path / "flows.csv"
    generate_sample_dataset(rows=360).to_csv(flow_file, index=False)
    run_pipeline(settings, flow_file)
    assert database.scalar(
        "SELECT status FROM incidents WHERE incident_id = ?", [incident_id]
    ) == "investigating"
    assert database.scalar(
        "SELECT COUNT(*) FROM actions WHERE incident_id = ?", [incident_id]
    ) == 1
    assert database.scalar(
        "SELECT COUNT(*) FROM alerts WHERE detector_name = 'Unauthorized configuration attempt'"
    ) == 1


def test_invalid_vending_log_does_not_partially_import(tmp_path: Path) -> None:
    settings = Settings(project_root=tmp_path, device_rules_path=DEVICE_RULES)
    source = tmp_path / "invalid.jsonl"
    sample_row = SAMPLE.read_text(encoding="utf-8").splitlines()[0]
    source.write_text(sample_row + "\n{}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Device log line 2: timestamp"):
        run_pipeline(settings, source)

    assert not settings.database_path.exists()

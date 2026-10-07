from __future__ import annotations

from pathlib import Path

from iot_ai_ids.config import Settings
from iot_ai_ids.pipeline import run_pipeline
from iot_ai_ids.response import simulate_response
from iot_ai_ids.sample_data import generate_sample_dataset
from iot_ai_ids.storage import Database

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_end_to_end_pipeline_and_simulated_response(tmp_path: Path) -> None:
    source = tmp_path / "sample.csv"
    generate_sample_dataset(rows=360).to_csv(source, index=False)
    settings = Settings(
        project_root=tmp_path,
        database_path=tmp_path / "iot_ai_ids.duckdb",
        model_path=tmp_path / "ids_bundle.joblib",
        metrics_path=tmp_path / "metrics.json",
        rules_path=PROJECT_ROOT / "rules/network_rules.yml",
        sample_path=source,
    )

    result = run_pipeline(settings, source, retrain=True)

    assert result.normalized_events == 360
    assert result.total_alerts > 0
    assert result.incidents > 0
    assert result.model_trained is True
    assert settings.model_path.exists()
    assert settings.metrics_path.exists()

    database = Database(settings.database_path)
    incident_id = database.scalar(
        "SELECT incident_id FROM incidents ORDER BY risk_score DESC LIMIT 1"
    )
    action = simulate_response(database, incident_id, "ISOLATE_DEVICE", actor="pytest")
    assert action["mode"] == "simulated"
    assert database.scalar("SELECT COUNT(*) FROM actions") == 1

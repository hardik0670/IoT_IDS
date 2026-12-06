from __future__ import annotations

from contextlib import nullcontext
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter

import pandas as pd

from .config import Settings
from .connectors import DEVICE_LOG_SUFFIXES, CsvConnector, DeviceLogConnector
from .detection.ml import load_model_bundle, model_alerts, train_model_bundle
from .detection.rules import RuleEngine
from .domain import stable_id
from .incidents import correlate_incidents
from .normalization import normalize_events
from .risk import attach_risk_scores
from .storage import Database


@dataclass(frozen=True)
class PipelineResult:
    source_path: str
    raw_events: int
    normalized_events: int
    rule_alerts: int
    model_alerts: int
    total_alerts: int
    incidents: int
    assets: int
    model_trained: bool
    elapsed_seconds: float
    batch_alerts: int | None = None
    incident_ids: tuple[str, ...] = ()
    batch_event_ids: tuple[str, ...] = ()
    batch_alert_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        result = asdict(self)
        del result["batch_event_ids"], result["batch_alert_ids"]
        return result


def run_pipeline(
    settings: Settings,
    source_path: str | Path,
    *,
    source_name: str | None = None,
    collection_mode: str = "replay",
    limit: int | None = None,
    retrain: bool = False,
    reset_analytics: bool = True,
    capture_batch: bool = False,
) -> PipelineResult:
    path = Path(source_path)
    if path.suffix.lower() in DEVICE_LOG_SUFFIXES:
        if retrain:
            raise ValueError("Device logs use device rules. Turn off network model retraining.")
        device_connector = DeviceLogConnector(
            path, name=path.name if source_name is None else source_name
        )
        return ingest_device_events(
            settings,
            device_connector.collect_events(limit=limit),
            source_name=device_connector.name,
            source_path=str(path.resolve()),
            capture_batch=capture_batch,
        )

    source_name = "iot-network-csv" if source_name is None else source_name
    connector = CsvConnector(path, name=source_name, collection_mode=collection_mode)
    return ingest_network_events(
        settings, connector.collect_events(limit=limit), source_name=source_name,
        source_path=str(path.resolve()), collection_mode=collection_mode, retrain=retrain,
        reset_analytics=reset_analytics,
        capture_batch=capture_batch,
    )


def ingest_network_events(
    settings: Settings,
    raw: pd.DataFrame,
    *,
    source_name: str,
    source_path: str,
    collection_mode: str = "replay",
    retrain: bool = False,
    reset_analytics: bool = False,
    archive: bool = False,
    database: Database | None = None,
    capture_batch: bool = False,
) -> PipelineResult:
    started = perf_counter()
    settings.ensure_directories()
    events = normalize_events(raw, source_name=source_name, collection_mode=collection_mode)
    if events.empty:
        raise ValueError("Network flow file contains no events")
    if archive:
        events["event_id"] = raw["event_id"].to_numpy()
        events["raw_json"] = raw["raw_json"].to_numpy()
    events = events.drop_duplicates("event_id")

    with (nullcontext(database) if database is not None else Database(settings.database_path).transaction()) as transaction:
        transaction.initialize()
        if archive:
            existing = transaction.query_df(
                "SELECT * FROM events WHERE event_id IN (SELECT unnest(?))",
                [events["event_id"].tolist()],
            )
            if not existing.empty:
                if existing["collection_mode"].eq(DeviceLogConnector.collection_mode).any():
                    raise ValueError("An archived network flow ID conflicts with a device log")
                new_events = events.loc[~events["event_id"].isin(existing["event_id"])]
                events = existing if new_events.empty else pd.concat([new_events, existing], ignore_index=True)
        return _analyze_network_events(
            settings, transaction, events, len(raw), source_path, started, retrain, reset_analytics, archive,
            capture_batch,
        )


def _analyze_network_events(
    settings: Settings, database: Database, events: pd.DataFrame, raw_count: int,
    source_path: str, started: float, retrain: bool, reset_analytics: bool, archive: bool, capture_batch: bool,
) -> PipelineResult:
    rule_engine = RuleEngine.from_yaml(settings.rules_path)
    rule_alerts = rule_engine.evaluate(events)
    model_exists = Path(settings.model_path).exists()
    labels = events["ground_truth_label"].value_counts().reindex(["attack", "benign"], fill_value=0)
    can_train = labels.min() >= 2 and labels.sum() >= 5
    trained = retrain or (not model_exists and can_train)
    learned_alerts = pd.DataFrame()

    if trained:
        bundle, metrics = train_model_bundle(
            events,
            model_path=settings.model_path,
            metrics_path=settings.metrics_path,
        )
        database.insert_model_run(
            {
                "run_id": stable_id("model-run", metrics["trained_at"], metrics["training_rows"]),
                "trained_at": pd.Timestamp(metrics["trained_at"]),
                "model_version": metrics["model_version"],
                "training_rows": metrics["training_rows"],
                "feature_count": metrics["feature_count"],
                "metrics_json": metrics,
            }
        )
    elif model_exists:
        bundle = load_model_bundle(settings.model_path)

    if trained or model_exists:
        scored = attach_risk_scores(bundle.predict(events), rule_alerts)
        learned_alerts = model_alerts(
            scored,
            classifier_threshold=settings.classifier_threshold,
            anomaly_threshold=settings.anomaly_threshold,
        )
        risk_lookup = scored.set_index("event_id")["risk_score"]
        if not rule_alerts.empty:
            rule_alerts["risk_score"] = (
                rule_alerts["event_id"].map(risk_lookup).fillna(rule_alerts["risk_score"])
            )
        if not learned_alerts.empty:
            learned_alerts["risk_score"] = learned_alerts["event_id"].map(risk_lookup).fillna(0.0)

    database.upsert_events(events, append_only=archive)
    database.upsert_assets_from_events(events)
    if reset_analytics:
        database.clear_analytics(preserve_device_logs=True)
    all_alerts = pd.concat(
        [
            rule_alerts.drop(columns=["rule_score"], errors="ignore"),
            learned_alerts,
        ],
        ignore_index=True,
    )
    if not all_alerts.empty:
        database.upsert_alerts(all_alerts, preserve_status=not reset_analytics)

    incidents, links = correlate_incidents(
        all_alerts,
        events,
        window_minutes=settings.incident_window_minutes,
    )
    if not incidents.empty:
        database.upsert_incidents(incidents, links, preserve_status=not reset_analytics)

    assets = int(database.scalar("SELECT COUNT(*) FROM assets") or 0)
    return PipelineResult(
        source_path=source_path,
        raw_events=raw_count,
        normalized_events=len(events),
        rule_alerts=len(rule_alerts),
        model_alerts=len(learned_alerts),
        total_alerts=len(all_alerts),
        incidents=len(incidents),
        assets=assets,
        model_trained=trained,
        elapsed_seconds=round(perf_counter() - started, 3),
        batch_alerts=len(all_alerts),
        incident_ids=tuple(incidents["incident_id"]) if not incidents.empty else (),
        batch_event_ids=tuple(events["event_id"]) if capture_batch else (),
        batch_alert_ids=tuple(all_alerts["alert_id"]) if capture_batch and not all_alerts.empty else (),
    )


def ingest_device_events(
    settings: Settings,
    raw: pd.DataFrame,
    *,
    source_name: str,
    source_path: str,
    database: Database | None = None,
    capture_batch: bool = False,
) -> PipelineResult:
    started = perf_counter()
    collection_mode = DeviceLogConnector.collection_mode
    events = normalize_events(
        raw, source_name=source_name, collection_mode=collection_mode
    )
    events["event_id"] = events["raw_record_id"].map(lambda record_id: stable_id("event", record_id))
    events = events.drop_duplicates("event_id")
    engine = RuleEngine.from_yaml(settings.device_rules_path)

    settings.ensure_directories()
    with (nullcontext(database) if database is not None else Database(settings.database_path).transaction()) as transaction:
        transaction.initialize()
        transaction.upsert_events(events, append_only=True)
        history = transaction.query_df(
            """
            SELECT *,
                   CASE WHEN event_type = 'payment_received' THEN
                       json_extract_string(try_cast(raw_json AS JSON), '$.product') END AS product,
                   CASE WHEN event_type = 'payment_received' THEN try_cast(
                       json_extract_string(try_cast(raw_json AS JSON), '$.expected_amount_inr')
                       AS DOUBLE) END AS expected_amount_inr,
                   CASE WHEN event_type = 'payment_received' THEN try_cast(
                       json_extract_string(try_cast(raw_json AS JSON), '$.received_amount_inr')
                       AS DOUBLE) END AS received_amount_inr
            FROM events WHERE asset_id IN (SELECT unnest(?)) ORDER BY timestamp, event_id
            """,
            [events["asset_id"].unique().tolist()],
        )
        transaction.upsert_assets_from_events(history)
        device_history = history.loc[history["collection_mode"] == collection_mode]
        alerts = engine.evaluate(device_history)
        incidents, links = correlate_incidents(
            alerts, device_history, window_minutes=settings.incident_window_minutes, device_logs=True
        )
        transaction.upsert_alerts(
            alerts.drop(columns=["rule_score"], errors="ignore"), preserve_status=True
        )
        transaction.upsert_incidents(incidents, links, preserve_status=True)
        assets = int(transaction.scalar("SELECT COUNT(*) FROM assets") or 0)

    batch_alerts = alerts.loc[alerts["event_id"].isin(events["event_id"])] if not alerts.empty else alerts
    batch_links = links.loc[links["alert_id"].isin(batch_alerts["alert_id"])] if not batch_alerts.empty else pd.DataFrame()
    return PipelineResult(
        source_path=source_path,
        raw_events=len(raw),
        normalized_events=len(events),
        rule_alerts=len(alerts),
        model_alerts=0,
        total_alerts=len(alerts),
        incidents=len(incidents),
        assets=assets,
        model_trained=False,
        elapsed_seconds=round(perf_counter() - started, 3),
        batch_alerts=len(batch_alerts),
        incident_ids=tuple(batch_links["incident_id"].unique()) if not batch_links.empty else (),
        batch_event_ids=tuple(events["event_id"]) if capture_batch else (),
        batch_alert_ids=tuple(batch_alerts["alert_id"]) if capture_batch and not batch_alerts.empty else (),
    )

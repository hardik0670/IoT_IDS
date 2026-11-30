from __future__ import annotations

import asyncio
import json
import math
import re
from contextlib import asynccontextmanager, nullcontext
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal
from uuid import uuid4

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import get_settings
from .connectors import DEVICE_LOG_SUFFIXES
from .device_feed import DeviceFeed
from .pipeline import run_pipeline
from .response import ALLOWED_ACTIONS, simulate_response
from .sample_data import ensure_sample_dataset
from .storage import Database

settings = get_settings()
settings.ensure_directories()
database = Database(settings.database_path)
if not Path(settings.database_path).exists():
    database.initialize()

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.device_feed = None
    app.state.device_feed_error = None
    try:
        feed = DeviceFeed.from_environment(settings)
    except ValueError as error:
        feed = None
        app.state.device_feed_error = str(error)
    if feed is None:
        yield
        return
    database.initialize()
    app.state.device_feed = feed
    stop = asyncio.Event()
    task = asyncio.create_task(feed.run(stop))
    try:
        yield
    finally:
        stop.set()
        await task


app = FastAPI(title="IoT AI IDS API", version="0.2.0", lifespan=lifespan)


class IncidentUpdate(BaseModel):
    status: str


class ResponseRequest(BaseModel):
    action_type: str
    actor: str = "Local analyst"
    reason: str = "Approved from the IoT AI IDS incident workspace"


def _json_value(value: Any) -> Any:
    if value is None or value is pd.NaT:
        return None
    if isinstance(value, datetime):
        return (value.replace(tzinfo=UTC) if value.tzinfo is None else value).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value


def records(sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
    frame = database.query_df(sql, params)
    return [
        {column: _json_value(value) for column, value in row.items()}
        for row in frame.to_dict(orient="records")
    ]


def scalar(sql: str, params: list[Any] | None = None) -> int | float:
    result = database.scalar(sql, params)
    return result if result is not None else 0


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "simulation"}


@app.get("/api/device-feed")
def device_feed_status() -> dict[str, Any]:
    feed = app.state.device_feed
    if feed:
        return feed.status
    detail = app.state.device_feed_error
    return {
        "state": "disconnected" if detail else "disabled",
        "revision": None,
        "last_seen": None,
        "detail": detail,
    }


@app.get("/api/overview")
def overview() -> dict[str, Any]:
    return {
        "model_metrics": model_health()["metrics"],
        "metrics": {
            "events": int(scalar("SELECT COUNT(*) FROM events")),
            "alerts": int(scalar("SELECT COUNT(*) FROM alerts")),
            "open_incidents": int(
                scalar("SELECT COUNT(*) FROM incidents WHERE status <> 'closed'")
            ),
            "critical": int(
                scalar(
                    "SELECT COUNT(*) FROM incidents "
                    "WHERE severity = 'critical' AND status <> 'closed'"
                )
            ),
            "assets": int(scalar("SELECT COUNT(*) FROM assets")),
            "botnet_hits": int(scalar("SELECT COUNT(*) FROM botnet_detections")),
        },
        "timeline": records(
            """
            SELECT date_trunc('minute', timestamp) AS minute, COUNT(*) AS events
            FROM events GROUP BY minute ORDER BY minute
            """
        ),
        "severity": records(
            "SELECT severity, COUNT(*) AS alerts FROM alerts GROUP BY severity ORDER BY alerts DESC"
        ),
        "incidents": records(
            """
            SELECT i.incident_id, i.severity, i.risk_score, a.asset_name,
                   i.primary_src_ip, i.alert_count, i.status, i.updated_at, i.title
            FROM incidents i LEFT JOIN assets a USING (asset_id)
            ORDER BY i.risk_score DESC, i.updated_at DESC LIMIT 12
            """
        ),
    }


@app.get("/api/incidents")
def incidents(limit: int = Query(100, ge=1, le=1000)) -> list[dict[str, Any]]:
    return records(
        """
        SELECT i.*, a.asset_name, a.asset_type, a.ip_address, a.site
        FROM incidents i LEFT JOIN assets a USING (asset_id)
        ORDER BY i.risk_score DESC, i.updated_at DESC LIMIT ?
        """,
        [limit],
    )


@app.get("/api/incidents/{incident_id}")
def incident_detail(incident_id: str) -> dict[str, Any]:
    incident = records(
        """
        SELECT i.*, a.asset_name, a.asset_type, a.ip_address, a.site, a.criticality
        FROM incidents i LEFT JOIN assets a USING (asset_id)
        WHERE i.incident_id = ?
        """,
        [incident_id],
    )
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    alerts = records(
        """
        SELECT al.* FROM alerts al
        JOIN incident_alerts ia USING (alert_id)
        WHERE ia.incident_id = ? ORDER BY al.risk_score DESC, al.timestamp DESC
        """,
        [incident_id],
    )
    actions = records(
        "SELECT * FROM actions WHERE incident_id = ? ORDER BY requested_at DESC",
        [incident_id],
    )
    return {"incident": incident[0], "alerts": alerts, "actions": actions}


@app.patch("/api/incidents/{incident_id}")
def update_incident(incident_id: str, update: IncidentUpdate) -> dict[str, str]:
    if not scalar("SELECT COUNT(*) FROM incidents WHERE incident_id = ?", [incident_id]):
        raise HTTPException(status_code=404, detail="Incident not found")
    try:
        database.update_incident_status(incident_id, update.status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"incident_id": incident_id, "status": update.status}


@app.post("/api/incidents/{incident_id}/responses")
def create_response(incident_id: str, request: ResponseRequest) -> dict[str, Any]:
    if request.action_type not in ALLOWED_ACTIONS:
        raise HTTPException(status_code=400, detail="Unsupported response action")
    try:
        return simulate_response(
            database,
            incident_id,
            request.action_type,
            actor=request.actor,
            reason=request.reason,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/alerts")
def alerts(limit: int = Query(250, ge=1, le=2000)) -> list[dict[str, Any]]:
    return records(
        """
        SELECT al.timestamp, al.alert_id, al.severity, al.risk_score, al.detector_type,
               al.detector_name, al.src_ip, a.asset_name, al.explanation, al.status, al.evidence_json, al.confidence, al.event_id
        FROM alerts al LEFT JOIN assets a USING (asset_id)
        ORDER BY al.risk_score DESC, al.timestamp DESC LIMIT ?
        """,
        [limit],
    )


@app.get("/api/events")
def events(
    limit: int = Query(300, ge=1, le=5000),
    source: Literal["all", "device_logs", "network_flows"] = "all",
) -> list[dict[str, Any]]:
    source_filter = {
        "all": "",
        "device_logs": "WHERE collection_mode = 'device_log'",
        "network_flows": "WHERE collection_mode IS DISTINCT FROM 'device_log'",
    }[source]
    return records(
        f"""
        SELECT timestamp, event_id, device_id, src_ip, src_port, dst_ip, dst_port,
               protocol, service, event_type, packets, bytes_in, bytes_out,
               connection_state, source_name, collection_mode,
               CASE WHEN collection_mode = 'device_log'
                    THEN json_extract_string(try_cast(raw_json AS JSON), '$.message') END AS message
        FROM events {source_filter} ORDER BY timestamp DESC LIMIT ?
        """,
        [limit],
    )


@app.get("/api/assets")
def assets() -> list[dict[str, Any]]:
    return records(
        """
        SELECT a.*,
               COUNT(DISTINCT al.alert_id) AS alert_count,
               COALESCE(MAX(al.risk_score), 0) AS max_risk
        FROM assets a LEFT JOIN alerts al USING (asset_id)
        GROUP BY ALL ORDER BY max_risk DESC, a.asset_name
        """
    )


@app.get("/api/actions")
def actions() -> list[dict[str, Any]]:
    return records(
        """
        SELECT ac.requested_at, ac.action_id, ac.incident_id, i.title AS incident,
               ac.action_type, ac.mode, ac.actor, ac.reason, ac.result
        FROM actions ac LEFT JOIN incidents i USING (incident_id)
        ORDER BY ac.requested_at DESC
        """
    )


@app.get("/api/model-health")
def model_health() -> dict[str, Any]:
    runs = records("SELECT * FROM model_runs ORDER BY trained_at DESC LIMIT 20")
    metrics: dict[str, Any] | None = None
    if runs and Path(settings.metrics_path).exists():
        metrics = json.loads(Path(settings.metrics_path).read_text(encoding="utf-8"))
    return {
        "metrics": metrics,
        "runs": runs,
        "detectors": records(
            """
            SELECT detector_type, detector_name, COUNT(*) AS alerts
            FROM alerts GROUP BY ALL ORDER BY alerts DESC
            """
        ),
    }


@app.get("/api/botnet-detections")
def botnet_detections(limit: int = Query(250, ge=1, le=2000)) -> list[dict[str, Any]]:
    return records(
        "SELECT * FROM botnet_detections ORDER BY detected_at DESC LIMIT ?", [limit]
    )


@app.post("/api/demo")
def build_demo() -> dict[str, Any]:
    sample = ensure_sample_dataset(settings.sample_path)
    return run_pipeline(settings, sample, retrain=True).to_dict()


@app.post("/api/demo/vending")
def load_vending_demo() -> dict[str, Any]:
    sample = settings.project_root / "data" / "samples" / "virtual_vending_demo.jsonl"
    return run_pipeline(settings, sample).to_dict()


@app.post("/api/import")
async def import_events(
    file: UploadFile, retrain: bool = False
) -> dict[str, Any]:
    suffix = Path(file.filename or "").suffix.lower()
    is_device_log = suffix in DEVICE_LOG_SUFFIXES
    if not is_device_log and suffix not in {".csv", ".tsv"}:
        raise HTTPException(status_code=400, detail="Upload a CSV, TSV, JSONL, or NDJSON file")
    safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(file.filename or "events.csv").name)
    raw_dir = settings.project_root / "data" / "raw"
    upload_dir = TemporaryDirectory(dir=raw_dir) if is_device_log else nullcontext(raw_dir)
    try:
        with upload_dir as directory:
            destination = Path(directory) / f"{uuid4().hex}_{safe_name}"
            destination.write_bytes(await file.read())
            return run_pipeline(
                settings, destination, source_name=safe_name, retrain=retrain
            ).to_dict()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Import failed: {exc}") from exc


# A production build can be served by the same process. During development Vite owns the UI.
dist = settings.project_root / "frontend" / "dist"
if dist.exists():
    assets_dir = dist / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        candidate = (dist / path).resolve()
        if not candidate.is_relative_to(dist.resolve()):
            raise HTTPException(status_code=404, detail="Not found")
        return FileResponse(candidate if candidate.is_file() else dist / "index.html")

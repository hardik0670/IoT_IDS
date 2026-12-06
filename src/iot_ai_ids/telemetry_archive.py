from __future__ import annotations

import csv
import json
import re
from datetime import UTC, datetime
from itertools import chain
from pathlib import Path
from typing import Any

import pandas as pd

from .config import Settings
from .connectors.device_logs import DEVICE_LOG_SUFFIXES, PAYMENT_FIELDS, parse_device_records
from .pipeline import PipelineResult, ingest_device_events, ingest_network_events
from .storage import Database

VERSION_FIELD = "iot_ids_format"
VERSION = "iot-ai-ids.events/1"
FLOW_FIELDS = (
    "src_ip", "src_port", "dst_ip", "dst_port", "protocol", "service", "duration",
    "packets", "bytes_in", "bytes_out", "connection_state", "raw_record_id",
)
EVENT_FIELDS = ("event_id", "timestamp", "device_id", "event_type", *FLOW_FIELDS)
EXPORT_FIELDS = (
    VERSION_FIELD, "kind", *EVENT_FIELDS, "source_name", "collection_mode",
    "ground_truth_label", "ground_truth_attack_type", "message", "origin", "raw_json",
)
EXPORT_QUERY = f"""
    SELECT CASE WHEN collection_mode = 'device_log' THEN 'device_log' ELSE 'network_flow' END AS kind,
           {', '.join(EVENT_FIELDS)}, source_name, collection_mode,
           ground_truth_label, ground_truth_attack_type,
           CASE WHEN collection_mode = 'device_log'
                THEN json_extract_string(try_cast(raw_json AS JSON), '$.message') END AS message,
           CASE WHEN collection_mode = 'device_log'
                THEN json_extract_string(try_cast(raw_json AS JSON), '$.origin') END AS origin,
           raw_json
    FROM events ORDER BY timestamp, event_id
"""


def export_telemetry(database: Database, destination: Path, format_name: str) -> None:
    with destination.open("w", encoding="utf-8", newline="") as stream:
        if format_name == "jsonl":
            for row in database.iter_records(EXPORT_QUERY):
                stream.write(json.dumps(_export_row(row), ensure_ascii=False) + "\n")
        else:
            writer = csv.DictWriter(stream, EXPORT_FIELDS, delimiter="\t" if format_name == "tsv" else ",")
            writer.writeheader()
            for row in database.iter_records(EXPORT_QUERY):
                writer.writerow({key: _spreadsheet_value(value) for key, value in _export_row(row).items()})


def _export_row(row: dict[str, Any]) -> dict[str, Any]:
    timestamp = row["timestamp"]
    if timestamp is not None:
        row["timestamp"] = timestamp.replace(tzinfo=UTC).isoformat(timespec="microseconds")
    return {VERSION_FIELD: VERSION, **row}


def _spreadsheet_value(value: Any) -> Any:
    if isinstance(value, str) and value.lstrip().startswith(("'", "=", "+", "-", "@")):
        return "'" + value
    return value


def read_telemetry_archive(path: Path) -> list[dict[str, Any]] | None:
    """Recognize exported files while letting ordinary inputs use their existing connectors."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if path.suffix in DEVICE_LOG_SUFFIXES:
            lines = (line for line in stream if line.strip())
            first = next(lines, None)
            if first is None:
                return None
            first_row = json.loads(first)
            if not isinstance(first_row, dict) or VERSION_FIELD not in first_row:
                return None
            return list(chain([first_row], (json.loads(line) for line in lines)))

        csv.field_size_limit(max(csv.field_size_limit(), 16 * 1024 * 1024))
        reader = csv.DictReader(stream, delimiter="\t" if path.suffix == ".tsv" else ",")
        if VERSION_FIELD not in (reader.fieldnames or []):
            return None
        return [
            {key: value[1:] if isinstance(value, str) and value.startswith("'") else value
             for key, value in row.items()}
            for row in reader
        ]


def ingest_telemetry_archive(
    settings: Settings, path: Path, rows: list[dict[str, Any]], *, source_name: str, retrain: bool,
) -> list[PipelineResult]:
    if not rows:
        raise ValueError("The telemetry export contains no events")
    devices, flows = _prepare_archive(rows)
    if retrain and not flows:
        raise ValueError("Retraining requires labeled network flows in the export")

    device_records = parse_device_records(devices) if devices else None
    results = []
    with Database(settings.database_path).transaction() as database:
        if device_records is not None:
            results.append(ingest_device_events(
                settings, device_records, source_name=source_name, source_path=str(path), database=database,
                capture_batch=True,
            ))
        if flows:
            results.append(ingest_network_events(
                settings, pd.DataFrame.from_records(flows), source_name=source_name,
                source_path=str(path), retrain=retrain, archive=True, database=database, capture_batch=True,
            ))
    return results


def _prepare_archive(rows: list[dict[str, Any]]) -> tuple[list[dict], list[dict]]:
    devices, flows = [], []
    for number, row in enumerate(rows, 1):
        try:
            if not isinstance(row, dict) or row.get(VERSION_FIELD) != VERSION:
                raise ValueError("Unsupported telemetry export format")
            if not re.fullmatch(r"event_[a-f0-9]{20}", row["event_id"]):
                raise ValueError("Invalid event ID")
            timestamp = datetime.fromisoformat(row["timestamp"])
            if timestamp.tzinfo is None:
                raise ValueError("Event timestamp must include a timezone")
            pd.Timestamp(timestamp).as_unit("ns")
            raw = json.loads(row["raw_json"])
            if not isinstance(raw, dict):
                raise ValueError("Invalid event payload")
            if row["kind"] == "device_log":
                for field in PAYMENT_FIELDS:
                    amount = raw.get(field)
                    if isinstance(amount, float) and amount.is_integer():
                        raw[field] = int(amount)
                devices.append(raw)
            elif row["kind"] == "network_flow":
                flow = {field: row.get(field) for field in EVENT_FIELDS}
                flow.update(
                    timestamp=timestamp.astimezone(UTC).isoformat(timespec="microseconds"),
                    label=row.get("ground_truth_label") or "unknown",
                    attack_type=row.get("ground_truth_attack_type") or "unknown",
                    raw_json=row["raw_json"],
                )
                flows.append(flow)
            else:
                raise ValueError("Unsupported event kind")
        except (KeyError, OverflowError, TypeError, ValueError) as error:
            raise ValueError(f"Exported event {number}: {error}") from error
    return devices, flows

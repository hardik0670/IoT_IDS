from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path

import pandas as pd

from ..domain import stable_id
from .base import BaseConnector, ConnectorHealth

DEVICE_LOG_SUFFIXES = {".jsonl", ".ndjson"}
REQUIRED_FIELDS = ("timestamp", "device_id", "event_type")
OPTIONAL_FIELDS = ("record_id", "src_ip", "dst_ip", "message", "origin")
PAYMENT_FIELDS = ("expected_amount_inr", "received_amount_inr")


class DeviceLogConnector(BaseConnector):
    collection_mode = "device_log"

    def __init__(self, path: str | Path, *, name: str) -> None:
        self.path = Path(path)
        self.name = name

    def test_connection(self) -> ConnectorHealth:
        try:
            self.collect_events(limit=1)
        except (OSError, ValueError) as error:
            return ConnectorHealth(False, str(error))
        return ConnectorHealth(True, "Readable JSON Lines device log")

    def collect_events(self, limit: int | None = None) -> pd.DataFrame:
        if self.path.suffix.lower() not in DEVICE_LOG_SUFFIXES:
            raise ValueError("Device logs must use a .jsonl or .ndjson extension")
        if limit is not None and limit < 1:
            raise ValueError("Device log limit must be at least 1")
        with self.path.open(encoding="utf-8-sig") as stream:
            lines = ((number, line) for number, line in enumerate(stream, 1) if line.strip())
            records = [_parse_record(line, number) for number, line in islice(lines, limit)]
        if not records:
            raise ValueError("Device log contains no events")
        return pd.DataFrame(records)


def _parse_record(line: str, number: int) -> dict[str, str | int]:
    try:
        value = json.loads(line)
    except ValueError as error:
        raise ValueError(f"Device log line {number}: {error}") from error
    return _validate_record(value, number)


def parse_device_records(records: Iterable[object]) -> pd.DataFrame:
    return pd.DataFrame(
        [_validate_record(record, number) for number, record in enumerate(records, 1)]
    )


def _validate_record(value: object, number: int) -> dict[str, str | int]:
    try:
        if not isinstance(value, dict):
            raise TypeError("expected a JSON object")
        record: dict[str, str | int] = {}
        for field in (*REQUIRED_FIELDS, *OPTIONAL_FIELDS):
            text = value.get(field)
            if field in OPTIONAL_FIELDS and (text is None or text == ""):
                continue
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"{field} must be a nonempty string")
            record[field] = text.strip()
        timestamp = datetime.fromisoformat(record["timestamp"])
        if timestamp.tzinfo is None:
            raise ValueError("timestamp must include a timezone, such as Z for UTC")
        timestamp = timestamp.astimezone(UTC)
        pd.Timestamp(timestamp).as_unit("ns")
        record["timestamp"] = timestamp.isoformat(timespec="microseconds")
        record["event_type"] = record["event_type"].lower()
        record["raw_record_id"] = stable_id(
            "device-log",
            record["device_id"].lower(),
            record["timestamp"],
            record.get("record_id") or json.dumps(record, sort_keys=True),
        )
        # Earlier lab servers used the ordinary lockout event for the unusual demo source.
        if (
            record["event_type"] == "login_source_blocked"
            and record.get("origin") == "operator_login"
            and record.get("src_ip") == "127.0.0.41"
            and record["device_id"] in ("gograb-01", "coffee-station-01")
        ):
            record["reported_event_type"] = record["event_type"]
            record["event_type"] = "login_unusual_source_blocked"
        if record["event_type"] == "payment_received":
            product = value.get("product")
            if isinstance(product, str) and product.strip():
                record["product"] = product.strip()
            for field in PAYMENT_FIELDS:
                amount = value.get(field)
                if amount is None:
                    continue
                if type(amount) is not int or not 0 <= amount <= 2**31 - 1:
                    raise ValueError(f"{field} must be a nonnegative whole-rupee amount")
                record[field] = amount
        return record
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"Device log line {number}: {error}") from error

from __future__ import annotations

import json
import re
from datetime import timedelta

import numpy as np
import pandas as pd

from .domain import stable_id, utc_now

ALIASES: dict[str, tuple[str, ...]] = {
    "timestamp": ("timestamp", "ts", "datetime", "event_time", "start_time", "stime", "time"),
    "date": ("date", "event_date"),
    "device_id": ("device_id", "device", "host", "hostname", "sensor_id", "asset_id"),
    "src_ip": ("src_ip", "source_ip", "srcip", "ip_src", "src"),
    "src_port": ("src_port", "source_port", "sport", "port_src"),
    "dst_ip": ("dst_ip", "destination_ip", "dest_ip", "dstip", "ip_dst", "dst"),
    "dst_port": ("dst_port", "destination_port", "dest_port", "dport", "dsport", "port_dst"),
    "protocol": ("protocol", "proto", "network_protocol"),
    "service": ("service", "app_proto", "application", "protocol_name"),
    "event_type": ("event_type", "type_event", "log_type"),
    "duration": ("duration", "dur", "flow_duration"),
    "packets": ("packets", "packet_count", "pkts", "tot_pkts"),
    "src_packets": ("spkts", "src_pkts", "orig_pkts"),
    "dst_packets": ("dpkts", "dst_pkts", "resp_pkts"),
    "bytes_in": ("bytes_in", "dst_bytes", "dbytes", "rx_bytes", "bytes_received"),
    "bytes_out": ("bytes_out", "src_bytes", "sbytes", "tx_bytes", "bytes_sent", "bytes"),
    "connection_state": ("connection_state", "conn_state", "state", "status", "flag"),
    "label": ("label", "binary_label", "is_attack", "class"),
    "attack_type": (
        "attack_type",
        "attack",
        "attack_cat",
        "category",
        "attack_category",
        "type",
    ),
    "raw_record_id": ("raw_record_id", "record_id", "flow_id", "id"),
}

EVENT_COLUMNS = [
    "event_id",
    "timestamp",
    "ingested_at",
    "source_name",
    "asset_id",
    "device_id",
    "src_ip",
    "src_port",
    "dst_ip",
    "dst_port",
    "protocol",
    "service",
    "event_type",
    "duration",
    "packets",
    "bytes_in",
    "bytes_out",
    "connection_state",
    "raw_record_id",
    "collection_mode",
    "ground_truth_label",
    "ground_truth_attack_type",
    "raw_json",
]


def normalize_events(
    raw: pd.DataFrame,
    *,
    source_name: str,
    collection_mode: str = "dataset",
) -> pd.DataFrame:
    if raw.empty:
        return pd.DataFrame(columns=EVENT_COLUMNS)

    frame = raw.copy().reset_index(drop=True)
    normalized_names = {_normalize_name(column): column for column in frame.columns}
    size = len(frame)

    timestamps = _extract_timestamps(frame, normalized_names)
    src_ip = _series(frame, normalized_names, "src_ip", "unknown").fillna("unknown").astype(str)
    dst_ip = _series(frame, normalized_names, "dst_ip", "unknown").fillna("unknown").astype(str)
    device = _series(frame, normalized_names, "device_id", "").fillna("").astype(str)
    device = pd.Series(
        [value.strip() or f"device-{_safe_token(ip)}" for value, ip in zip(device, src_ip)],
        index=frame.index,
    )

    raw_ids = _series(frame, normalized_names, "raw_record_id", "").fillna("").astype(str)
    raw_ids = pd.Series(
        [value.strip() or f"{source_name}:{index}" for index, value in enumerate(raw_ids)],
        index=frame.index,
    )
    labels = _series(frame, normalized_names, "label", "unknown").map(_normalize_label)
    attack_types = (
        _series(frame, normalized_names, "attack_type", "unknown").fillna("unknown").astype(str)
    )
    attack_types = pd.Series(
        [
            "normal" if label == "benign" else _normalize_attack(value)
            for label, value in zip(labels, attack_types)
        ],
        index=frame.index,
    )

    ingested_at = utc_now()
    asset_ids = device.map(lambda value: stable_id("asset", value.lower()))
    event_ids = [
        stable_id(
            "event",
            source_name,
            raw_ids.iloc[index],
            timestamps.iloc[index],
            src_ip.iloc[index],
            dst_ip.iloc[index],
        )
        for index in range(size)
    ]

    result = pd.DataFrame(
        {
            "event_id": event_ids,
            "timestamp": timestamps,
            "ingested_at": ingested_at,
            "source_name": source_name,
            "asset_id": asset_ids,
            "device_id": device,
            "src_ip": src_ip,
            "src_port": _numeric(
                frame, normalized_names, "src_port", integer=True, lower=0, upper=65535
            ),
            "dst_ip": dst_ip,
            "dst_port": _numeric(
                frame, normalized_names, "dst_port", integer=True, lower=0, upper=65535
            ),
            "protocol": _series(frame, normalized_names, "protocol", "UNKNOWN")
            .fillna("UNKNOWN")
            .astype(str)
            .str.upper(),
            "service": _series(frame, normalized_names, "service", "unknown")
            .fillna("unknown")
            .astype(str)
            .str.lower(),
            "event_type": _series(frame, normalized_names, "event_type", "network_flow")
            .fillna("network_flow")
            .astype(str),
            "duration": _numeric(frame, normalized_names, "duration", lower=0),
            "packets": _packet_count(frame, normalized_names),
            "bytes_in": _numeric(frame, normalized_names, "bytes_in", integer=True, lower=0),
            "bytes_out": _numeric(frame, normalized_names, "bytes_out", integer=True, lower=0),
            "connection_state": _series(frame, normalized_names, "connection_state", "unknown")
            .fillna("unknown")
            .astype(str),
            "raw_record_id": raw_ids,
            "collection_mode": collection_mode,
            "ground_truth_label": labels,
            "ground_truth_attack_type": attack_types,
            "raw_json": [_row_json(frame.iloc[index]) for index in range(size)],
        }
    )
    return result[EVENT_COLUMNS]


def _normalize_name(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def _candidate_column(names: dict[str, str], key: str) -> str | None:
    for alias in ALIASES[key]:
        found = names.get(_normalize_name(alias))
        if found is not None:
            return found
    return None


def _series(
    frame: pd.DataFrame,
    names: dict[str, str],
    key: str,
    default: object,
) -> pd.Series:
    column = _candidate_column(names, key)
    if column is None:
        return pd.Series([default] * len(frame), index=frame.index)
    return frame[column]


def _numeric(
    frame: pd.DataFrame,
    names: dict[str, str],
    key: str,
    *,
    integer: bool = False,
    lower: float | None = None,
    upper: float | None = None,
) -> pd.Series:
    values = pd.to_numeric(_series(frame, names, key, 0), errors="coerce").fillna(0)
    if lower is not None or upper is not None:
        values = values.clip(lower=lower, upper=upper)
    return values.round().astype("int64") if integer else values.astype(float)


def _packet_count(frame: pd.DataFrame, names: dict[str, str]) -> pd.Series:
    if _candidate_column(names, "packets") is not None:
        return _numeric(frame, names, "packets", integer=True, lower=0)
    source = _numeric(frame, names, "src_packets", integer=True, lower=0)
    destination = _numeric(frame, names, "dst_packets", integer=True, lower=0)
    return source + destination


def _extract_timestamps(frame: pd.DataFrame, names: dict[str, str]) -> pd.Series:
    time_column = _candidate_column(names, "timestamp")
    date_column = _candidate_column(names, "date")
    if time_column and date_column and _normalize_name(time_column) == "time":
        raw_time = frame[date_column].astype(str) + " " + frame[time_column].astype(str)
    elif time_column:
        raw_time = frame[time_column]
    else:
        base = pd.Timestamp(utc_now()) - timedelta(seconds=len(frame))
        return pd.Series([base + timedelta(seconds=index) for index in range(len(frame))])

    numeric = pd.to_numeric(raw_time, errors="coerce")
    if numeric.notna().mean() > 0.9:
        unit = "ms" if numeric.dropna().median() > 10_000_000_000 else "s"
        parsed = pd.to_datetime(numeric, unit=unit, errors="coerce", utc=True)
    else:
        parsed = pd.to_datetime(raw_time, format="mixed", errors="coerce", utc=True)
    fallback = pd.Timestamp(utc_now(), tz="UTC")
    parsed = parsed.fillna(fallback)
    return parsed.dt.tz_convert(None)


def _normalize_label(value: object) -> str:
    token = str(value).strip().lower()
    if token in {"0", "0.0", "normal", "benign", "false", "no", "none"}:
        return "benign"
    if token in {"", "nan", "unknown", "?"}:
        return "unknown"
    return "attack"


def _normalize_attack(value: object) -> str:
    token = _normalize_name(value)
    if token in {"", "unknown", "nan", "benign", "normal", "0"}:
        return "unspecified_attack"
    return token


def _safe_token(value: object) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", str(value)).strip("-").lower() or "unknown"


def _row_json(row: pd.Series) -> str:
    clean = {str(key): _json_value(value) for key, value in row.items()}
    return json.dumps(clean, sort_keys=True, default=str)


def _json_value(value: object) -> object:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    if isinstance(value, np.generic):
        return value.item()
    return value

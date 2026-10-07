from __future__ import annotations

from datetime import timedelta

import pandas as pd

from .domain import SEVERITY_RANK, stable_id
from .risk import severity_from_risk


def correlate_incidents(
    alerts: pd.DataFrame,
    events: pd.DataFrame,
    *,
    window_minutes: int = 5,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if alerts.empty:
        return pd.DataFrame(), pd.DataFrame()

    device_names = events.drop_duplicates("asset_id").set_index("asset_id")["device_id"].to_dict()
    working = alerts.copy()
    working["timestamp"] = pd.to_datetime(working["timestamp"])
    working = working.sort_values(["asset_id", "timestamp", "alert_id"])
    clusters: list[pd.DataFrame] = []

    for _, asset_alerts in working.groupby("asset_id", sort=True):
        current_indices: list[int] = []
        last_time: pd.Timestamp | None = None
        for index, row in asset_alerts.iterrows():
            if last_time is not None and row["timestamp"] - last_time > timedelta(
                minutes=window_minutes
            ):
                clusters.append(asset_alerts.loc[current_indices])
                current_indices = []
            current_indices.append(index)
            last_time = row["timestamp"]
        if current_indices:
            clusters.append(asset_alerts.loc[current_indices])

    incidents: list[dict[str, object]] = []
    links: list[dict[str, str]] = []
    for cluster in clusters:
        first_time = cluster["timestamp"].min()
        last_time = cluster["timestamp"].max()
        asset_id = str(cluster.iloc[0]["asset_id"])
        src_ip = str(cluster.iloc[0]["src_ip"])
        incident_id = stable_id("incident", asset_id, first_time.floor(f"{window_minutes}min"))
        risk = float(cluster["risk_score"].max())
        top = cluster.sort_values(["risk_score", "confidence"], ascending=[False, False]).iloc[0]
        severity = severity_from_risk(risk)
        if risk < 40:
            severity = max(
                cluster["severity"].astype(str),
                key=lambda value: SEVERITY_RANK.get(value, 0),
            )
        detector_names = cluster["detector_name"].drop_duplicates().tolist()
        device_name = device_names.get(asset_id, asset_id)
        incidents.append(
            {
                "incident_id": incident_id,
                "created_at": first_time,
                "updated_at": last_time,
                "asset_id": asset_id,
                "primary_src_ip": src_ip,
                "title": f"{top['detector_name']} on {device_name}",
                "severity": severity,
                "risk_score": round(risk, 2),
                "alert_count": len(cluster),
                "status": "new",
                "assignee": "Unassigned",
                "summary": (
                    f"{len(cluster)} alert(s) for {device_name} ({src_ip}) between "
                    f"{first_time} and {last_time}. Evidence: {', '.join(detector_names[:4])}."
                ),
            }
        )
        links.extend(
            {"incident_id": incident_id, "alert_id": str(alert_id)}
            for alert_id in cluster["alert_id"]
        )
    return pd.DataFrame(incidents), pd.DataFrame(links)

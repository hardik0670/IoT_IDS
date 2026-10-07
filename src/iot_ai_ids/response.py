from __future__ import annotations

from dataclasses import asdict

from .domain import ResponseRecommendation, stable_id, utc_now
from .storage import Database

ALLOWED_ACTIONS = {
    "MONITOR_DEVICE",
    "INVESTIGATE_DEVICE",
    "RESTRICT_NETWORK",
    "BLOCK_SOURCE_IP",
    "ISOLATE_DEVICE",
    "CREATE_ANALYST_TICKET",
}


def recommend_response(risk_score: float) -> ResponseRecommendation:
    if risk_score >= 80:
        return ResponseRecommendation(
            "ISOLATE_DEVICE",
            "Recommend device isolation",
            "Critical combined risk. Isolate only through an approved gateway or vendor control.",
        )
    if risk_score >= 60:
        return ResponseRecommendation(
            "BLOCK_SOURCE_IP",
            "Recommend network block",
            "High risk. Validate the source and block it at the lab gateway after analyst approval.",
        )
    if risk_score >= 40:
        return ResponseRecommendation(
            "INVESTIGATE_DEVICE",
            "Investigate device",
            "Medium risk requires analyst validation and additional evidence collection.",
        )
    return ResponseRecommendation(
        "MONITOR_DEVICE",
        "Continue monitoring",
        "Current evidence is low risk; preserve it and watch for recurrence.",
    )


def simulate_response(
    database: Database,
    incident_id: str,
    action_type: str,
    *,
    actor: str = "Local analyst",
    reason: str = "Approved from the IoT AI IDS incident workspace",
) -> dict[str, object]:
    if action_type not in ALLOWED_ACTIONS:
        raise ValueError(f"Unsupported response action: {action_type}")
    incident = database.query_df(
        "SELECT incident_id, risk_score, status FROM incidents WHERE incident_id = ?",
        [incident_id],
    )
    if incident.empty:
        raise ValueError(f"Unknown incident: {incident_id}")
    now = utc_now()
    action = {
        "action_id": stable_id("action", incident_id, action_type, now.isoformat()),
        "incident_id": incident_id,
        "action_type": action_type,
        "mode": "simulated",
        "actor": actor,
        "reason": reason,
        "requested_at": now,
        "executed_at": now,
        "result": "Simulation completed; no external system or device was changed.",
    }
    database.insert_action(action)
    if incident.iloc[0]["status"] == "new":
        database.update_incident_status(incident_id, "investigating")
    return action


def recommendation_dict(risk_score: float) -> dict[str, object]:
    return asdict(recommend_response(risk_score))

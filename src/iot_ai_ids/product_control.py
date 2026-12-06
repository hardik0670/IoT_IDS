from __future__ import annotations

from datetime import UTC, datetime

from .domain import stable_id
from .storage import Database

PRODUCT_NAMES = frozenset({"Water Bottle", "Orange Soda", "Potato Chips", "Chocolate"})
PAYMENT_RULE_ID = "IOT-DEV-006"
PAUSE_PRODUCT = "PAUSE_PRODUCT_SALES"
RESTORE_PRODUCT = "RESTORE_PRODUCT_SALES"


def payment_evidence(
    database: Database, source_name: str, incident_id: str | None = None,
) -> dict[str, list[dict]]:
    """Return the newest two distinct payment receipts per product on this feed."""
    scope = "AND ia.incident_id = ?" if incident_id else ""
    params = [source_name, PAYMENT_RULE_ID, *([incident_id] if incident_id else [])]
    frame = database.query_df(
        f"""
        WITH receipts AS (
            SELECT DISTINCT ia.incident_id, e.timestamp,
                   json_extract_string(e.raw_json, '$.record_id') AS receipt,
                   json_extract_string(a.evidence_json, '$.product') AS product
            FROM alerts a JOIN events e USING (event_id) JOIN incident_alerts ia USING (alert_id)
            WHERE e.device_id = 'gograb-01' AND e.collection_mode = 'device_log'
              AND e.event_type = 'payment_received' AND e.source_name = ?
              AND json_extract_string(a.evidence_json, '$.rule_id') = ? {scope}
        )
        SELECT incident_id, receipt, product FROM receipts WHERE receipt IS NOT NULL
        QUALIFY row_number() OVER (PARTITION BY product ORDER BY timestamp DESC, receipt DESC) <= 2
        ORDER BY timestamp DESC, receipt DESC
        """,
        params,
    )
    evidence: dict[str, list[dict]] = {}
    for row in frame.to_dict(orient="records"):
        product = row["product"]
        if product in PRODUCT_NAMES:
            evidence.setdefault(product, []).append(row)
    return evidence


def audit_product_control(database: Database, event: dict) -> None:
    event_type = event.get("event_type")
    operation = event.get("operation")
    if (
        event.get("origin") != "device_control" or event.get("device_id") != "gograb-01"
        or event.get("product") not in PRODUCT_NAMES
        or (event_type, operation) not in (
            ("product_sales_paused", "pause"), ("product_sales_paused", "automatic_pause"),
            ("product_sales_restored", "restore"),
        )
    ):
        return

    incident_id = event.get("incident_id")
    if not database.scalar("SELECT COUNT(*) FROM incidents WHERE incident_id = ?", [incident_id]):
        return
    paused = event_type == "product_sales_paused"
    automatic = operation == "automatic_pause"
    timestamp = datetime.fromisoformat(event["timestamp"]).astimezone(UTC).replace(tzinfo=None)
    database.insert_action({
        "action_id": stable_id("action", "device_control", event["record_id"]),
        "incident_id": incident_id,
        "action_type": PAUSE_PRODUCT if paused else RESTORE_PRODUCT,
        "mode": "enforced",
        "actor": "Automatic payment policy" if automatic else "Local analyst",
        "reason": "Two distinct payment mismatches." if automatic else "Approved from the incident workspace.",
        "requested_at": timestamp,
        "executed_at": timestamp,
        "result": f"Sales {'paused' if paused else 'restored'} on GoGrab for {event['product']}.",
    })

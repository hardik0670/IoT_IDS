from __future__ import annotations

from collections import Counter
from datetime import UTC
from pathlib import Path

from .mitigation import RULES, SEVERITIES, gemini_request_body, generate_gemini_report
from .product_control import PAYMENT_RULE_ID, PRODUCT_NAMES
from .storage import Database

DEVICE_EVENTS = {
    "device_started": "device startups", "heartbeat": "heartbeats",
    "inventory_checked": "inventory checks", "payment_status_checked": "payment terminal checks",
    "product_selected": "product selections", "payment_received": "checkout payment records",
    "product_dispensed": "dispense records", "product_sales_paused": "sales pause records",
    "product_sales_restored": "sales restore records", "supplies_checked": "supplies checks",
    "brewer_status_checked": "brewer status checks", "configuration_change_denied": "denied configuration changes",
    "heater_override_denied": "denied heater overrides", "guest_unlock_denied": "denied guest unlocks",
}
FLOW_PROTOCOLS = {"tcp": "TCP", "udp": "UDP", "icmp": "ICMP", "icmpv6": "ICMPv6"}
MODEL_DETECTORS = {"Random Forest attack classification", "Isolation Forest anomaly"}
SECTIONS = ("overview", "findings", "next_steps")
SCHEMA = {
    "type": "object",
    "properties": {section: {"type": "string"} for section in SECTIONS},
    "required": list(SECTIONS),
}
INSTRUCTIONS = (
    "Write a plain-language security summary of one imported batch for the IoT AI IDS dashboard. "
    "The supplied counts are computed locally from the entire batch. Use only these figures and findings. "
    "In overview, describe the time span in UTC, types of data present, and main routine activity. "
    "In findings, explain the relationship between all events, distinct events linked to alerts, "
    "and alert and incident counts. Events without linked alerts are not necessarily safe. "
    "Group repeated findings and cite the product, occurrence count, and catalog and recorded amounts in INR when available. "
    "GoGrab is a simulator. A checkout record alone does not establish which purchase dispensed a product, "
    "who caused the mismatch, real financial loss, or a product's current availability. Denials are blocked attempts. "
    "If a telemetry type is absent, identify the resulting coverage gap where relevant. "
    "In next_steps, suggest practical defensive checks based on the evidence. For repeat payment mismatches, "
    "suggest verifying the catalog and checkout records and reviewing the option to pause affected product sales. "
    "Do not claim any actions were applied or include commands, identifiers, or speculative causes. "
    "Write two to four short sentences per section, with each section under 900 characters."
)


def summarize_import(
    project_root: Path, database: Database, event_ids: list[str], alert_ids: list[str], incident_count: int,
) -> dict:
    with database.transaction() as snapshot:
        context = _batch_context(snapshot, event_ids, alert_ids, incident_count)

    body = gemini_request_body(INSTRUCTIONS, context, SCHEMA, output_tokens=1024)
    report = generate_gemini_report(
        project_root, body, validate=_validate_report, fallback=lambda detail: _local_report(context, detail),
    )
    return {**report, "events_with_alerts": context["events_linked_to_alerts"]}


def _batch_context(database: Database, event_ids: list[str], alert_ids: list[str], incident_count: int) -> dict:
    events = database.query_df("""
        SELECT coalesce(collection_mode = 'device_log', false) AS is_device,
               CASE WHEN collection_mode = 'device_log' THEN event_type ELSE lower(protocol) END AS activity,
               count(*) AS events, min(timestamp) AS first_seen, max(timestamp) AS last_seen,
               count(*) FILTER (WHERE collection_mode = 'device_log'
                    AND json_extract_string(try_cast(raw_json AS JSON), '$.origin') = 'simulator_auto') AS automatic
        FROM events WHERE event_id IN (SELECT unnest(?)) GROUP BY ALL
        """, [event_ids])
    devices: Counter[str] = Counter()
    flows: Counter[str] = Counter()
    for item in events.itertuples(index=False):
        if item.is_device:
            devices[DEVICE_EVENTS.get(item.activity, "other device events")] += item.events
        else:
            flows[FLOW_PROTOCOLS.get(item.activity, "other protocols")] += item.events

    findings = database.query_df("""
        SELECT json_extract_string(try_cast(evidence_json AS JSON), '$.rule_id') AS rule_id,
               detector_name, severity, count(*) AS occurrences
        FROM alerts WHERE alert_id IN (SELECT unnest(?)) GROUP BY ALL
        """, [alert_ids])
    alert_counts: Counter[tuple[str, str]] = Counter()
    for finding in findings.itertuples(index=False):
        label = RULES.get(finding.rule_id, "Other detector finding")
        if finding.detector_name in MODEL_DETECTORS:
            label = finding.detector_name
        severity = finding.severity if finding.severity in SEVERITIES else "unknown"
        alert_counts[label, severity] += finding.occurrences
    payments = database.query_df("""
        WITH evidence AS (
            SELECT try_cast(evidence_json AS JSON) AS data FROM alerts WHERE alert_id IN (SELECT unnest(?))
        )
        SELECT CASE WHEN json_extract_string(data, '$.product') IN (SELECT unnest(?))
                    THEN json_extract_string(data, '$.product') ELSE 'Unspecified product' END AS product,
               try_cast(json_extract_string(data, '$.expected_amount_inr') AS INTEGER) AS expected_inr,
               try_cast(json_extract_string(data, '$.received_amount_inr') AS INTEGER) AS received_inr,
               count(*) AS occurrences
        FROM evidence WHERE json_extract_string(data, '$.rule_id') = ?
        GROUP BY ALL ORDER BY occurrences DESC, product, expected_inr, received_inr LIMIT 6
        """, [alert_ids, sorted(PRODUCT_NAMES), PAYMENT_RULE_ID])
    linked_events = database.scalar("""
        SELECT count(DISTINCT event_id) FROM alerts WHERE alert_id IN (SELECT unnest(?))
        """, [alert_ids])
    first_seen, last_seen = events["first_seen"].min(), events["last_seen"].max()
    return {
        "total_events": sum(devices.values()) + sum(flows.values()),
        "device_log_count": sum(devices.values()), "network_flow_count": sum(flows.values()),
        "first_seen_utc": None if events.empty else first_seen.replace(tzinfo=UTC).isoformat(),
        "last_seen_utc": None if events.empty else last_seen.replace(tzinfo=UTC).isoformat(),
        "device_activity": dict(sorted(devices.items())), "network_protocols": dict(sorted(flows.items())),
        "automatic_simulator_logs": int(events["automatic"].sum()),
        "events_linked_to_alerts": linked_events,
        "events_without_linked_alerts": len(event_ids) - linked_events,
        "alert_count": sum(alert_counts.values()), "incident_count": incident_count,
        "alert_groups": [{"finding": label, "severity": severity, "count": count}
                         for (label, severity), count in sorted(alert_counts.items())],
        # DuckDB's nullable integer results use pandas NA for missing amounts.
        "most_frequent_payment_mismatches": payments.astype(object).where(payments.notna(), None).to_dict(orient="records"),
    }


def _validate_report(result: dict, model: str) -> dict:
    sections = {name: result[name].strip() for name in SECTIONS}
    if any(not text or len(text) > 1300 for text in sections.values()):
        raise ValueError("Invalid batch report length")
    return {**sections, "source": "gemini", "model": model, "cached": False}


def _local_report(context: dict, detail: str) -> dict:
    activity = context["device_activity"] if context["device_log_count"] else context["network_protocols"]
    common = sorted(activity.items(), key=lambda item: (-item[1], item[0]))[:3]
    overview = (
        f"The import contains {context['device_log_count']:,} device logs and "
        f"{context['network_flow_count']:,} network flows."
    )
    if common:
        overview += " Most frequent activity included " + ", ".join(f"{count:,} {label}" for label, count in common) + "."
    findings = (
        f"The detectors linked {context['alert_count']:,} alerts to {context['events_linked_to_alerts']:,} events "
        f"across {context['incident_count']:,} related incidents. "
        f"The other {context['events_without_linked_alerts']:,} events had no linked alerts."
    )
    payments = context["most_frequent_payment_mismatches"]
    next_steps = "Review the flagged events and compare the import with expected device or network activity."
    if payments:
        payment = payments[0]
        if payment["expected_inr"] is not None and payment["received_inr"] is not None:
            findings += (
                f" {payment['product']} had {payment['occurrences']} checkout records with ₹{payment['received_inr']} "
                f"recorded against ₹{payment['expected_inr']} in the catalog."
            )
        next_steps = "Verify the catalog and checkout records and review the affected product’s sales controls."
    return {"source": "local", "detail": detail, "overview": overview, "findings": findings, "next_steps": next_steps}

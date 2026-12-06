from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from typing import Any, Callable

from dotenv import dotenv_values

from .gemini_quota import CACHE_SECONDS, FALLBACK_CACHE_SECONDS, QuotaTracker
from .product_control import PAYMENT_RULE_ID, PAUSE_PRODUCT, PRODUCT_NAMES
from .response import ALLOWED_ACTIONS, recommend_response

MAX_ATTEMPTS = 2
UNUSUAL_LOGIN_RULE_ID = "IOT-DEV-008"
RULES = {
    "IOT-NET-001": "High connection rate",
    "IOT-NET-002": "Possible port sweep",
    "IOT-NET-003": "Abnormal outbound volume",
    "IOT-NET-004": "Insecure remote-management service",
    "IOT-DEV-003": "Guest price change was denied",
    "IOT-DEV-004": "Coffee heater safety override was denied",
    "IOT-DEV-005": "Guest door unlock was denied",
    UNUSUAL_LOGIN_RULE_ID: "The simulator blocked an unusual source IP after five failed operator sign-ins",
    PAYMENT_RULE_ID: "A completed vending payment differed from the catalog price",
}
ASSET_TYPES = {
    "Vending machine", "Coffee station", "Smart home hub", "IP camera",
    "Environmental sensor", "IoT gateway", "IoT device",
}
SEVERITIES = {"low", "medium", "high", "critical"}
INSTRUCTIONS = (
    "You write incident briefings for the IoT AI IDS teaching project. Its GoGrab simulator logs "
    "the catalog amount and the amount recorded at checkout in INR. Staged simulator payments "
    "do not move real money. A payment log alone does not establish dispensing or who caused a mismatch. "
    "The device simulator enforces product sales controls and temporary operator sign-in lockouts. "
    "GoGrab has unlimited inventory. Sales pause when an analyst acts, or after two separate "
    "payment mismatches since the last restore on a connected device if automatic_product_pause is true. "
    "Workspace mismatch counts are historical. The six general response actions are simulations. "
    "For five failed operator sign-ins from an unusual source, recommend keeping the source IP "
    "blocked on the affected device's operator sign-in and checking whether that source ever signed in successfully. "
    "Use the supplied findings and current control state. A denied control is an attempt, not a "
    "successful change. Avoid hypothetical exploits, hardware faults, gateways, and claims of actions "
    "that are not confirmed. Write briefing as one short sentence explaining the operational impact "
    "or what is still unknown. Write explanation as two short sentences explaining the selected action "
    "and giving a concrete check with the provided product, amounts, or recorded control details. "
    "If the product is already paused, explain what to verify before restoring it. If its control is "
    "unavailable, recommend reviewing the records or reconnecting GoGrab before changing sales. "
    "Use plain text without identifiers, references like E1, commands, addresses, or generic security filler."
)


def suggest_mitigation(
    project_root: Path, incident: dict[str, Any], alerts: list[dict[str, Any]],
    *, can_pause_product: bool = False, products: dict[str, dict] | None = None,
    automatic_product_pause: bool = False,
) -> dict[str, Any]:
    risk_score = float(incident.get("risk_score") or 0)
    context, event_ids = _evidence(incident, alerts, risk_score, products or {})
    context["can_pause_product"] = can_pause_product
    context["automatic_product_pause"] = automatic_product_pause
    if not event_ids:
        return _fallback(context, "This incident has no linked findings to analyze.")

    actions = {PAUSE_PRODUCT} if can_pause_product else ALLOWED_ACTIONS
    if _unusual_login_finding(context):
        actions = {"BLOCK_SOURCE_IP"}
    elif not can_pause_product and _payment_finding(context):
        actions = {"INVESTIGATE_DEVICE"}
    body = _request_body(context, actions)
    result = generate_gemini_report(
        project_root, body,
        validate=lambda result, model: _validate_result(result, context, model, actions),
        fallback=lambda detail: _fallback(context, detail),
        cache_scope=json.dumps(event_ids, sort_keys=True).encode(),
    )
    return {**result, "verification": _payment_verification(context)}


def generate_gemini_report(
    project_root: Path, body: bytes, *, validate: Callable[[dict, str], dict],
    fallback: Callable[[str], dict], cache_scope: bytes = b"",
) -> dict[str, Any]:
    settings = dotenv_values(project_root / ".env", interpolate=False, encoding="utf-8-sig")
    key = (os.environ.get("GEMINI_API_KEY") or settings.get("GEMINI_API_KEY") or "").strip()
    if not key:
        return fallback("Add an AI API key in Major/.env to enable AI reports.")
    if not key.isascii() or not key.isprintable() or any(char.isspace() for char in key):
        return fallback("Check the AI API key in Major/.env.")

    fingerprint = sha256(body + b"\n" + cache_scope).hexdigest()
    try:
        tracker = QuotaTracker(project_root / "data/raw/gemini-usage.sqlite3")
        cached, lease = tracker.claim(fingerprint)
        if cached is not None:
            return {**cached, "cached": True}
        if lease is None:
            return fallback("This AI report is already being generated.")
        result = None
        try:
            result = _route(tracker, key, body, validate, fallback)
            return result
        finally:
            ttl = CACHE_SECONDS if result and result["source"] == "gemini" else FALLBACK_CACHE_SECONDS
            tracker.finish(fingerprint, lease, result, ttl=ttl)
    except (OSError, sqlite3.Error):
        return fallback("The local AI usage tracker is unavailable.")


def _route(tracker, key, body, validate, fallback):
    detail = "The app's AI budget is in use or the models are cooling down."
    # The UTF-8 size plus overhead conservatively estimates tokens for these short JSON requests.
    input_tokens = len(body) + 256
    for _ in range(MAX_ATTEMPTS):
        model = tracker.reserve(input_tokens)
        if model is None:
            break
        try:
            return validate(_request(key, model, body), model)
        except GeminiError as error:
            detail = str(error)
            if error.cooldown is None:
                break
            tracker.cool_down(model, error.cooldown, daily=error.daily)
        except (TimeoutError, HTTPException):
            detail = "The AI service did not respond in time."
            tracker.cool_down(model, 45)
        except OSError:
            detail = "The IDS could not reach the AI service."
            break
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            detail = "The AI service returned an invalid report."
            break
    return fallback(detail)


def _validate_result(result, context, model, actions):
    action = result["action"]
    explanation = result["explanation"].strip()
    briefing = result["briefing"].strip()
    if (
        action not in actions or not 0 < len(explanation) <= 700 or not 0 < len(briefing) <= 350
        or re.search(r"\bE\d+\b|\b(?:event|alert|incident)_[\w-]+|(?:\.\.\.|…)$",
                     f"{briefing}\n{explanation}", re.IGNORECASE | re.MULTILINE)
    ):
        raise ValueError("Unsupported action or incomplete wording.")
    return {
        "source": "gemini", "action_type": action, "explanation": explanation,
        "briefing": f"{_finding_summary(context)}\n\n{briefing}",
        "verification": _payment_verification(context),
        "model": model, "cached": False,
    }


def _evidence(incident, alerts, risk_score, products):
    events = []
    seen = set()
    for alert in alerts:
        event_id = alert["event_id"]
        if not event_id or event_id in seen:
            continue
        seen.add(event_id)
        rule_id = alert.get("rule_id")
        severity = alert.get("severity")
        evidence = {"severity": severity if severity in SEVERITIES else "unknown"}
        if rule_id in RULES:
            evidence.update(rule_id=rule_id, observation=RULES[rule_id])
            if rule_id == PAYMENT_RULE_ID:
                product = alert.get("product")
                if product in PRODUCT_NAMES:
                    evidence["product"] = product
                    details = products.get(product, {})
                    sales = details.get("sales")
                    evidence["sales_control"] = sales if sales in {"enabled", "paused"} else "unavailable"
                    count = details.get("workspace_mismatches")
                    if type(count) is int and count > 0:
                        evidence["workspace_mismatches"] = count
                if alert.get("origin") == "simulator_scenario":
                    evidence["staged_simulator_checkout"] = True
                for field in ("expected_amount_inr", "received_amount_inr"):
                    amount = alert.get(field)
                    if isinstance(amount, (int, float)) and 0 <= amount <= 2**31 - 1:
                        evidence[field] = int(amount)
        else:
            evidence["observation"] = "A detector flagged activity without a classified rule finding."
        events.append(evidence)
        if len(events) == 8:
            break
    asset_type = incident.get("asset_type")
    severity = incident.get("severity")
    status = incident.get("status")
    return {
        "device_type": asset_type if asset_type in ASSET_TYPES else "IoT device",
        "severity": severity if severity in SEVERITIES else "unknown",
        "risk_score": risk_score,
        "alert_count": int(incident.get("alert_count") or 0),
        "case_status": status if status in {"new", "investigating", "contained", "closed"} else "unknown",
        "events": events,
    }, sorted(seen)


class GeminiError(Exception):
    def __init__(self, message: str, *, cooldown: float | None = None, daily: bool = False):
        super().__init__(message)
        self.cooldown = cooldown
        self.daily = daily


def _request_body(context: dict, actions: set[str]) -> bytes:
    schema = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": sorted(actions)},
            "explanation": {"type": "string"},
            "briefing": {"type": "string"},
        },
        "required": ["action", "explanation", "briefing"],
    }
    return gemini_request_body(INSTRUCTIONS, context, schema)


def gemini_request_body(instructions: str, context: dict, schema: dict, *, output_tokens: int = 512) -> bytes:
    body = {
        "systemInstruction": {"parts": [{"text": instructions}]},
        "contents": [{"parts": [{"text": json.dumps(context)}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
            "maxOutputTokens": output_tokens,
        },
    }
    return json.dumps(body).encode()


def _request(key: str, model: str, body: bytes) -> dict:
    request_body = json.loads(body)
    level = "LOW" if model in {"gemini-3.8-flash", "gemini-4-hydrogen"} else "MINIMAL"
    request_body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": level}
    with closing(HTTPSConnection("generativelanguage.googleapis.com", timeout=8)) as connection:
        connection.request(
            "POST", f"/v1beta/models/{model}:generateContent", json.dumps(request_body).encode(),
            {"Content-Type": "application/json", "x-goog-api-key": key},
        )
        with connection.getresponse() as response:
            if response.status >= 400:
                raise _service_error(
                    response.status, response.getheader("Retry-After"), response.read(16_384)
                )
            payload = json.loads(response.read(131_072))
    candidate = payload["candidates"][0]
    if candidate["finishReason"] != "STOP":
        raise GeminiError("The AI service did not finish the suggestion.")
    text = "".join(
        part.get("text", "") for part in candidate["content"]["parts"] if not part.get("thought")
    )
    return json.loads(text)


def _service_error(status: int, retry_after: str | None, body: bytes) -> GeminiError:
    if status == 429:
        # Google's quota detail can identify a PerDay limit without exposing its error body.
        daily = bool(re.search(rb"per[ _-]?day|daily", body, flags=re.IGNORECASE))
        retry = _retry_after(retry_after)
        if match := re.search(rb'"retryDelay"\s*:\s*"([0-9.]+)s"', body):
            retry = max(retry, float(match[1]))
        return GeminiError("The AI service reported a rate limit.", cooldown=max(60, retry), daily=daily)
    if status == 404:
        return GeminiError("A configured AI model is unavailable.", cooldown=3600)
    if status >= 500:
        cooldown = max(45, _retry_after(retry_after))
        return GeminiError("The AI service is temporarily unavailable.", cooldown=cooldown)
    if status == 401 or b"API_KEY_INVALID" in body:
        return GeminiError("The AI service rejected the API key. Check the key in Major/.env.")
    return GeminiError(f"The AI service rejected the request (HTTP {status}). Check the key and project.")


def _retry_after(value: str | None) -> float:
    if not value:
        return 0
    if value.isdecimal():
        return int(value)
    try:
        return max(0, (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return 0


def _payment_finding(context: dict) -> dict | None:
    return next((finding for finding in context["events"] if finding.get("rule_id") == PAYMENT_RULE_ID), None)


def _unusual_login_finding(context: dict) -> bool:
    return any(finding.get("rule_id") == UNUSUAL_LOGIN_RULE_ID for finding in context["events"])


def _payment_verification(context: dict) -> str | None:
    payment = _payment_finding(context)
    if payment and {"expected_amount_inr", "received_amount_inr"} <= payment.keys():
        product = payment.get("product", "the affected product")
        return (
            f"Compare the ₹{payment['received_amount_inr']} checkout record for {product} "
            f"with its ₹{payment['expected_amount_inr']} catalog entry."
        )
    return None


def _finding_summary(context: dict) -> str:
    if _unusual_login_finding(context):
        return "Five failed operator sign-ins from an unusual source triggered a temporary IP lockout."
    payment = _payment_finding(context)
    if payment is not None:
        product = payment.get("product", "the selected product")
        expected = payment.get("expected_amount_inr")
        received = payment.get("received_amount_inr")
        summary = f"The IDS flagged a checkout amount mismatch for {product}."
        if expected is not None and received is not None:
            summary = f"The checkout for {product} recorded ₹{received} against a catalog price of ₹{expected}."
        if payment.get("staged_simulator_checkout"):
            summary += " The checkout was staged in the GoGrab simulator."
        count = payment.get("workspace_mismatches", 0)
        if count > 1:
            summary += f" The workspace has {count} mismatch alerts for this product on this device."
        return summary
    if context["events"]:
        finding = context["events"][0]["observation"].rstrip(".")
        count = context["alert_count"]
        return f"{finding}. This case has {count} linked {'alert' if count == 1 else 'alerts'}."
    return "This incident has no linked findings to summarize."


def _fallback(context: dict, detail: str) -> dict[str, Any]:
    recommendation = recommend_response(context["risk_score"])
    action, explanation = recommendation.action_type, recommendation.reason
    payment = _payment_finding(context)
    if _unusual_login_finding(context):
        action = "BLOCK_SOURCE_IP"
        explanation = (
            "Keep the source IP blocked on this machine's operator sign-in. "
            "Check the device logs for any successful sign-ins from the same source."
        )
    elif payment is not None:
        product = payment.get("product", "the affected product")
        action = "INVESTIGATE_DEVICE"
        if context["can_pause_product"]:
            action = PAUSE_PRODUCT
            explanation = f"Pause sales for {product} to prevent another mismatched checkout while you review the price."
        elif payment.get("sales_control") == "paused":
            explanation = f"Sales for {product} are already paused. Verify the catalog price against the checkout records before restoring sales."
        else:
            explanation = f"Live sales control is unavailable for {product}. Reconnect GoGrab before changing product sales."
    return {
        "source": "rules", "action_type": action, "explanation": explanation,
        "briefing": _finding_summary(context), "verification": _payment_verification(context),
        "detail": detail,
    }

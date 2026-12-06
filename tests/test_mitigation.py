import json
from io import BytesIO

import pytest

from iot_ai_ids import mitigation

INCIDENT = {
    "risk_score": 22, "severity": "high", "asset_type": "Vending machine",
    "title": "Internal asset name", "ip_address": "192.0.2.15",
    "alert_count": 1,
}
ALERTS = [
    {"event_id": "private-event-id", "rule_id": "IOT-DEV-003", "severity": "high",
     "message": "Private device message"}
]


@pytest.fixture(autouse=True)
def no_live_keys(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


def test_gemini_request_sends_sanitized_findings_and_returns_both_sections(tmp_path, monkeypatch):
    sample_key = "test_key.padded="
    (tmp_path / ".env").write_text(f"GEMINI_API_KEY={sample_key}\n", encoding="utf-8")
    result = {
        "action": "INVESTIGATE_DEVICE",
        "explanation": "Review the denied service operation.",
        "briefing": "The device's price control stayed in effect.",
    }
    request = {}

    class Response(BytesIO):
        status = 200

    class Connection:
        def __init__(self, host, timeout):
            request["host"] = host

        def request(self, method, path, body, headers):
            request.update(path=path, body=json.loads(body), headers=headers)

        def getresponse(self):
            return Response(json.dumps({"candidates": [{
                "finishReason": "STOP",
                "content": {"parts": [{"text": json.dumps(result)}]},
            }]}).encode())

        def close(self):
            pass

    monkeypatch.setattr(mitigation, "HTTPSConnection", Connection)
    suggestion = mitigation.suggest_mitigation(tmp_path, INCIDENT, ALERTS)

    assert suggestion == {
        "source": "gemini", "action_type": "INVESTIGATE_DEVICE",
        "explanation": result["explanation"],
        "briefing": "Guest price change was denied. This case has 1 linked alert.\n\n" + result["briefing"],
        "verification": None,
        "model": "gemini-3.5-flash-lite", "cached": False,
    }
    assert request["host"] == "generativelanguage.googleapis.com"
    assert request["path"].endswith(":generateContent")
    assert request["headers"]["x-goog-api-key"] == sample_key
    payload = json.dumps(request["body"])
    for private_value in (sample_key, "private-event-id", "192.0.2.15", "Private device message"):
        assert private_value not in payload
    assert "IOT-DEV-003" in payload
    instructions = request["body"]["systemInstruction"]["parts"][0]["text"]
    assert "GoGrab simulator" in instructions
    assert "evidence_refs" not in payload
    assert request["body"]["generationConfig"]["thinkingConfig"]["thinkingLevel"] == "MINIMAL"


@pytest.mark.parametrize(
    ("result", "detail"),
    [
        ({"action": "UNKNOWN", "explanation": "Review the event.", "briefing": "A denial was logged."}, "invalid"),
        ({"action": "MONITOR_DEVICE", "explanation": "See E9.", "briefing": "A denial was logged."}, "invalid"),
        (TimeoutError(), "did not respond"),
    ],
)
def test_mitigation_falls_back_on_bad_or_unavailable_suggestion(tmp_path, monkeypatch, result, detail):
    monkeypatch.setenv("GEMINI_API_KEY", "test_key")

    def request(*args):
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(mitigation, "_request", request)
    suggestion = mitigation.suggest_mitigation(tmp_path, INCIDENT, ALERTS)
    assert suggestion["source"] == "rules"
    assert suggestion["action_type"] == "MONITOR_DEVICE"
    assert detail in suggestion["detail"]


def test_missing_key_uses_rules(tmp_path):
    suggestion = mitigation.suggest_mitigation(tmp_path, INCIDENT, ALERTS)
    assert suggestion["source"] == "rules"
    assert "Major/.env" in suggestion["detail"]


def test_critical_unusual_login_recommends_blocking_source(tmp_path, monkeypatch):
    incident = {**INCIDENT, "severity": "critical", "risk_score": 90, "primary_src_ip": "127.0.0.41"}
    alerts = [{**ALERTS[0], "rule_id": "IOT-DEV-008", "severity": "critical"}]
    fallback = mitigation.suggest_mitigation(tmp_path, incident, alerts)
    assert (fallback["source"], fallback["action_type"]) == ("rules", "BLOCK_SOURCE_IP")

    def request(key, model, body):
        payload = json.loads(body)
        schema = payload["generationConfig"]["responseJsonSchema"]
        assert schema["properties"]["action"]["enum"] == ["BLOCK_SOURCE_IP"]
        assert b"127.0.0.41" not in body
        return {"action": "BLOCK_SOURCE_IP", "explanation": "Keep the source IP blocked.",
                "briefing": "The operator sign-in is temporarily locked for the unusual source."}

    monkeypatch.setenv("GEMINI_API_KEY", "test_key")
    monkeypatch.setattr(mitigation, "_request", request)
    suggestion = mitigation.suggest_mitigation(tmp_path, incident, alerts)
    assert (suggestion["source"], suggestion["action_type"]) == ("gemini", "BLOCK_SOURCE_IP")


def test_gemini_can_recommend_pausing_sales_for_a_verified_payment_mismatch(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test_key")
    alerts = [{**ALERTS[0], "rule_id": "IOT-DEV-006", "product": "Water Bottle",
               "expected_amount_inr": 20, "received_amount_inr": 0, "origin": "simulator_scenario"}]
    products = {"Water Bottle": {"sales": "enabled", "workspace_mismatches": 2}}

    def request(key, model, body):
        payload = json.loads(body)
        schema = payload["generationConfig"]["responseJsonSchema"]
        assert schema["properties"]["action"]["enum"] == ["PAUSE_PRODUCT_SALES"]
        event = json.loads(payload["contents"][0]["parts"][0]["text"])["events"][0]
        assert event["product"] == "Water Bottle"
        assert (event["expected_amount_inr"], event["received_amount_inr"]) == (20, 0)
        assert event["sales_control"] == "enabled" and event["workspace_mismatches"] == 2
        return {"action": "PAUSE_PRODUCT_SALES", "explanation": "Pause Water Bottle sales.",
                "briefing": "The discrepancy affects the price recorded for this checkout."}

    monkeypatch.setattr(mitigation, "_request", request)
    recommendation = mitigation.suggest_mitigation(
        tmp_path, INCIDENT, alerts, can_pause_product=True, products=products,
    )
    assert recommendation["source"] == "gemini"
    assert recommendation["action_type"] == "PAUSE_PRODUCT_SALES"
    assert "₹0 against a catalog price of ₹20" in recommendation["briefing"]
    assert "staged in the GoGrab simulator" in recommendation["briefing"]
    assert recommendation["verification"] == "Compare the ₹0 checkout record for Water Bottle with its ₹20 catalog entry."


def test_rate_limited_model_is_skipped_and_suggestion_is_cached(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test_key")
    calls = []

    def request(key, model, body):
        calls.append(model)
        if model == "gemini-3.5-flash-lite":
            raise mitigation._service_error(
                429, "180", b'{"error":{"details":[{"quotaId":"GenerateRequestsPerDay"}]}}'
            )
        return {"action": "MONITOR_DEVICE", "explanation": "Monitor.", "briefing": "A denial was logged."}

    monkeypatch.setattr(mitigation, "_request", request)
    suggestion = mitigation.suggest_mitigation(tmp_path, INCIDENT, ALERTS)
    assert suggestion["model"] == "gemini-3.1-flash-lite"
    assert suggestion["cached"] is False
    assert mitigation.suggest_mitigation(tmp_path, INCIDENT, ALERTS) == {**suggestion, "cached": True}
    revised = mitigation.suggest_mitigation(tmp_path, {**INCIDENT, "alert_count": 2}, ALERTS)
    assert revised["cached"] is False
    monkeypatch.setattr(mitigation, "INSTRUCTIONS", "Updated suggestion instructions.")
    refreshed = mitigation.suggest_mitigation(tmp_path, INCIDENT, ALERTS)
    assert refreshed["cached"] is False
    assert calls == ["gemini-3.5-flash-lite"] + ["gemini-3.1-flash-lite"] * 3


def test_fallback_is_cached_after_two_transient_attempts(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test_key")
    calls = []

    def request(key, model, body):
        calls.append(model)
        raise mitigation._service_error(503, None, b"")

    monkeypatch.setattr(mitigation, "_request", request)
    fallback = mitigation.suggest_mitigation(tmp_path, INCIDENT, ALERTS)
    assert fallback["source"] == "rules"
    assert mitigation.suggest_mitigation(tmp_path, INCIDENT, ALERTS) == {**fallback, "cached": True}
    assert calls == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]

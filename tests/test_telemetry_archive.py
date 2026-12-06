from __future__ import annotations

import csv
import io
import json
import socket
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import uvicorn

from iot_ai_ids import api, mitigation
from iot_ai_ids.config import Settings
from iot_ai_ids.storage import Database

PROJECT = Path(__file__).resolve().parents[1]
OPENER = build_opener(ProxyHandler({}))


@contextmanager
def serve_dashboard():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(api.app, log_level="warning"))
        worker = Thread(target=server.run, kwargs={"sockets": [listener]})
        worker.start()
        try:
            deadline = monotonic() + 5
            while worker.is_alive() and not server.started and monotonic() < deadline:
                sleep(0.03)
            assert server.started
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            worker.join(timeout=8)
            assert not worker.is_alive()


def upload(base: str, filename: str, content: str | bytes, *, retrain: bool = False):
    boundary = "iot-ids-test-archive-boundary"
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n\r\n'
    ).encode() + (content.encode() if isinstance(content, str) else content) + f"\r\n--{boundary}--\r\n".encode()
    request = Request(
        base + ("/api/import?retrain=true" if retrain else "/api/import"), data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    try:
        response = OPENER.open(request, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


def test_events_export_import_roundtrip_and_import_analysis(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("IOT_DEVICE_FEED_URL", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    contexts = []

    def gemini_response(key, model, body):
        text = json.loads(body)["contents"][0]["parts"][0]["text"]
        assert "192.0.2.5" not in text and "flow-device" not in text and "=1+1" not in text
        context = json.loads(text)
        contexts.append(context)
        return {
            "overview": f"The batch contains {context['total_events']} events.",
            "findings": "Review the alert counts and related incidents.",
            "next_steps": "Compare the evidence with the device's expected behavior.",
        }

    monkeypatch.setattr(mitigation, "_request", gemini_response)

    def select_workspace(name: str) -> Database:
        settings = Settings(
            project_root=tmp_path / name,
            rules_path=PROJECT / "rules/network_rules.yml",
            device_rules_path=PROJECT / "rules/device_log_rules.yml",
        )
        database = Database(settings.database_path)
        database.initialize()
        monkeypatch.setattr(api, "settings", settings)
        monkeypatch.setattr(api, "database", database)
        return database

    original = select_workspace("source")
    with serve_dashboard() as base:
        start = datetime(2026, 12, 6, tzinfo=UTC)
        network = io.StringIO()
        writer = csv.writer(network)
        writer.writerow(["timestamp", "device_id", "src_ip", "dst_ip", "dst_port", "protocol", "bytes_out"])
        for index in range(1001):
            stamp = start + timedelta(minutes=index, microseconds=index % 2)
            writer.writerow([stamp.isoformat(), "flow-device", "192.0.2.5", "192.0.2.10", 443, "TCP", 80])
        status, flows = upload(base, "capture.csv", network.getvalue())
        assert status == 200, flows
        assert flows["normalized_events"] == 1001
        assert flows["model_trained"] is False
        assert flows["summary"]["source"] == "gemini"
        assert flows["summary"]["events_with_alerts"] == 0
        assert contexts[0]["network_protocols"] == {"TCP": 1001}

        devices = [
            {"timestamp": start.isoformat(), "device_id": "gograb-01", "event_type": "heartbeat",
             "record_id": "test-heartbeat", "message": "=1+1"},
            {"timestamp": (start + timedelta(minutes=1100)).isoformat(), "device_id": "gograb-01",
             "event_type": "payment_received", "record_id": "test-payment", "product": "Water Bottle",
             "expected_amount_inr": 20, "received_amount_inr": 0,
             "message": "Water Bottle: received ₹0, catalog ₹20."},
        ]
        payload = "\n".join(json.dumps(row) for row in devices)
        status, imported = upload(base, "device.jsonl", payload)
        assert status == 200, imported
        assert imported["total_alerts"] == 1
        assert imported["summary"]["events_with_alerts"] == 1
        assert contexts[1]["events_without_linked_alerts"] == 1
        assert contexts[1]["device_activity"] == {"checkout payment records": 1, "heartbeats": 1}
        assert contexts[1]["most_frequent_payment_mismatches"] == [
            {"product": "Water Bottle", "expected_inr": 20, "received_inr": 0, "occurrences": 1}
        ]
        case = imported["related_incidents"][0]
        assert "₹20" in case["explanation"] and "₹0" in case["explanation"]
        assert "catalog price" in case["suggestion"]
        with OPENER.open(base + "/api/events", timeout=5) as response:
            assert len(json.load(response)) == 1000
        original.update_incident_status(case["incident_id"], "investigating")

        exports = {}
        for name in ("csv", "tsv", "jsonl"):
            with OPENER.open(base + f"/api/events/export?format={name}", timeout=5) as response:
                assert response.status == 200
                assert response.headers["content-disposition"].endswith(f'.{name}"')
                exports[name] = response.read()
        csv_rows = list(csv.DictReader(io.StringIO(exports["csv"].decode())))
        assert len(csv_rows) == 1003
        assert {row["kind"] for row in csv_rows} == {"device_log", "network_flow"}
        assert any(row["message"] == "'=1+1" for row in csv_rows)
        assert len(exports["jsonl"].splitlines()) == 1003

        for name, content in exports.items():
            status, imported = upload(base, f"events.{name}", content)
            assert status == 200, imported
            assert imported["normalized_events"] == 1003
            assert imported["related_incidents"][0]["incident_id"] == case["incident_id"]
            assert imported["summary"]["overview"] == "The batch contains 1003 events."
            assert imported["summary"]["cached"] is (name != "csv")
        assert len(contexts) == 3
        assert contexts[2]["events_without_linked_alerts"] == 1002
        assert original.scalar("SELECT COUNT(*) FROM events") == 1003
        assert original.scalar("SELECT status FROM incidents WHERE incident_id = ?", [case["incident_id"]]) == "investigating"

        target = select_workspace("restored")
        status, _ = upload(base, "events.csv", exports["csv"], retrain=True)
        assert status == 400
        assert target.scalar("SELECT COUNT(*) FROM events") == 0
        for name, content in exports.items():
            status, restored = upload(base, f"events.{name}", content)
            assert status == 200, restored
            assert restored["total_alerts"] == 1
        assert target.scalar("SELECT COUNT(*) FROM events") == 1003
        assert set(target.query_df("SELECT event_id FROM events")["event_id"]) == set(original.query_df("SELECT event_id FROM events")["event_id"])
        original_times = original.query_df("SELECT event_id, timestamp FROM events ORDER BY event_id")
        assert original_times.equals(target.query_df("SELECT event_id, timestamp FROM events ORDER BY event_id"))

        monkeypatch.delenv("GEMINI_API_KEY")
        status, restored = upload(base, "events.csv", exports["csv"])
        assert status == 200, restored
        assert restored["summary"]["source"] == "local"
        assert "1,001 network flows" in restored["summary"]["overview"]
        assert "₹0" in restored["summary"]["findings"] and "₹20" in restored["summary"]["findings"]

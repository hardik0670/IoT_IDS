from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import UTC, datetime
from threading import RLock
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

import duckdb

from .config import Settings
from .connectors.device_logs import parse_device_records
from .domain import stable_id
from .pipeline import ingest_device_events
from .product_control import PRODUCT_NAMES, audit_product_control, payment_evidence
from .storage import Database


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class DeviceFeed:
    def __init__(
        self, settings: Settings, base_url: str, token: str, *, source_name: str = "Kali device lab",
        automatic_product_pause: bool = False,
    ) -> None:
        url = urlsplit(base_url)
        if (
            url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
            or url.path not in {"", "/"} or url.query or url.fragment or not token
            or not token.isascii() or any(char.isspace() for char in token)
        ):
            raise ValueError("Set a device server URL and IOT_DEVICE_FEED_TOKEN.")
        self.settings = settings
        self.database = Database(settings.database_path)
        self.base_url = base_url.rstrip("/")
        self.endpoint = self.base_url + "/api/feed"
        self.token = token
        self.source_name = source_name
        self.automatic_product_pause = automatic_product_pause
        self.opener = build_opener(ProxyHandler({}), NoRedirect())
        self.product_controls: dict[str, bool] = {}
        self._reconcile_products = True
        self._lock = RLock()
        self.status: dict = {
            "state": "connecting", "revision": None, "last_seen": None, "detail": None
        }

    @classmethod
    def from_environment(cls, settings: Settings) -> DeviceFeed | None:
        url = os.environ.get("IOT_DEVICE_FEED_URL", "").strip()
        if not url:
            return None
        return cls(
            settings, url, os.environ.get("IOT_DEVICE_FEED_TOKEN", ""),
            source_name=os.environ.get("IOT_DEVICE_FEED_SOURCE") or "Kali device lab",
            automatic_product_pause=os.environ.get("IOT_IDS_AUTO_PAUSE", "") == "1",
        )

    def collect(self) -> str:
        with self._lock:
            return self._collect()

    def _request(self, url: str, payload: dict | None = None) -> dict:
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        with self.opener.open(Request(url, data=data, headers=headers), timeout=3) as response:
            body = response.read(262_145)
        if len(body) > 262_144:
            raise ValueError("Device feed response is too large.")
        envelope = json.loads(body)
        if not isinstance(envelope, dict):
            raise TypeError("Invalid device feed response.")
        return envelope

    @staticmethod
    def _read_product_controls(raw: object) -> dict[str, bool]:
        if not isinstance(raw, dict) or any(
            product not in PRODUCT_NAMES or type(paused) is not bool for product, paused in raw.items()
        ):
            raise ValueError("Invalid device product controls.")
        return raw

    def controls_for_incident(self, incident_id: str) -> list[str]:
        return list(payment_evidence(self.database, self.source_name, incident_id))

    def change_product(self, incident_id: str, product: str, operation: str) -> dict:
        with self._lock:
            if self.status["state"] != "connected" or product not in self.product_controls:
                raise ConnectionError("Live GoGrab product controls are unavailable.")
            evidence = payment_evidence(self.database, self.source_name, incident_id).get(product)
            if not evidence:
                raise ValueError("This incident has no payment mismatch for that product.")
            self._send_product_control(product, operation, evidence)
            return {"product": product, "paused": self.product_controls[product]}

    def _send_product_control(self, product: str, operation: str, evidence: list[dict]) -> None:
        response = self._request(self.base_url + "/api/product-controls", {
            "product": product, "operation": operation, "incident_id": evidence[0]["incident_id"],
            "receipts": [entry["receipt"] for entry in evidence],
        })
        controls = self._read_product_controls(response.get("controls"))
        if product not in controls:
            raise ValueError("Device omitted the affected product in its acknowledgement.")
        self.product_controls = controls
        event = response.get("event")
        if isinstance(event, dict):
            audit_product_control(self.database, event)

    def _audit_login_lockout(self, event: dict) -> None:
        receipt = event.get("record_id")
        if (
            event.get("event_type") not in ("login_source_blocked", "login_unusual_source_blocked")
            or event.get("origin") not in ("simulator_scenario", "operator_login")
            or event.get("device_id") not in ("gograb-01", "coffee-station-01")
            or not isinstance(receipt, str)
        ):
            return
        evidence = self.database.query_df(
            """
            SELECT ia.incident_id, e.timestamp, e.src_ip
            FROM events e JOIN alerts a USING (event_id) JOIN incident_alerts ia USING (alert_id)
            WHERE e.device_id = ? AND e.source_name = ?
              AND json_extract_string(e.raw_json, '$.record_id') = ?
              AND json_extract_string(a.evidence_json, '$.rule_id') IN ('IOT-DEV-007', 'IOT-DEV-008')
            LIMIT 1
            """,
            [event["device_id"], self.source_name, receipt],
        )
        if evidence.empty:
            return
        row = evidence.iloc[0]
        self.database.insert_action({
            "action_id": stable_id("action", "simulator_login_lockout", receipt),
            "incident_id": row.incident_id,
            "action_type": "BLOCK_OPERATOR_LOGIN_IP",
            "mode": "enforced",
            "actor": "Simulator login policy",
            "reason": "Repeated failed operator sign-ins.",
            "requested_at": row.timestamp,
            "executed_at": row.timestamp,
            "result": f"Operator sign-ins from {row.src_ip} temporarily blocked on {event['device_id']}.",
        })

    def _collect(self) -> str:
        stream, cursor = self.database.device_feed_offset(self.endpoint)
        query = urlencode({"stream": stream, "after": cursor})
        envelope = self._request(f"{self.endpoint}?{query}")
        stream_id = envelope.get("stream_id")
        next_cursor = envelope.get("next_cursor")
        records = envelope.get("events")
        if (
            not isinstance(stream_id, str) or not re.fullmatch(r"[0-9a-f]{32}", stream_id)
            or not isinstance(records, list) or len(records) > 100
            or type(next_cursor) is not int
            or next_cursor != (cursor if stream_id == stream else 0) + len(records)
        ):
            raise ValueError("Invalid device feed batch.")
        if records:
            ingest_device_events(
                self.settings,
                parse_device_records(records),
                source_name=self.source_name,
                source_path=self.endpoint,
            )
            for record in records:
                audit_product_control(self.database, record)
                self._audit_login_lockout(record)
        self.product_controls = self._read_product_controls(envelope.get("product_controls", {}))
        if stream_id != stream or any(record["event_type"].lower() == "payment_received" for record in records):
            self._reconcile_products = True
        # Commit the offset after the IDS transaction. Replays use stable record IDs.
        if stream_id != stream or next_cursor != cursor:
            self.database.save_device_feed_offset(self.endpoint, stream_id, next_cursor)
        if self.automatic_product_pause and self.product_controls and self._reconcile_products:
            for product, evidence in payment_evidence(self.database, self.source_name).items():
                if self.product_controls.get(product) is False and len(evidence) == 2:
                    self._send_product_control(product, "automatic_pause", evidence)
            self._reconcile_products = False
        return f"{stream_id}:{next_cursor}"

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                revision = await asyncio.to_thread(self.collect)
            except HTTPError as error:
                detail = (
                    "Check the shared feed token." if error.code in (401, 403)
                    else f"Device server returned HTTP {error.code}."
                )
            except (URLError, OSError):
                detail = "Could not reach the device server."
            except (TypeError, ValueError):
                detail = "Device feed returned invalid data."
            except duckdb.Error:
                detail = "IDS storage is busy or unavailable. Retrying."
            else:
                detail = None
                self.status = {
                    "state": "connected", "revision": revision,
                    "last_seen": datetime.now(UTC).isoformat(), "detail": None,
                }
            if detail:
                self.status = {**self.status, "state": "disconnected", "detail": detail}
            try:
                await asyncio.wait_for(stop.wait(), timeout=1)
            except TimeoutError:
                pass

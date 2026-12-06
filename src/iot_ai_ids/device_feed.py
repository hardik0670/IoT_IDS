from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

import duckdb

from .config import Settings
from .connectors.device_logs import parse_device_records
from .pipeline import ingest_device_events
from .storage import Database


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class DeviceFeed:
    def __init__(
        self, settings: Settings, base_url: str, token: str, *, source_name: str = "Kali device lab"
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
        self.endpoint = base_url.rstrip("/") + "/api/feed"
        self.token = token
        self.source_name = source_name
        self.opener = build_opener(ProxyHandler({}), NoRedirect())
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
        )

    def collect(self) -> str:
        stream, cursor = self.database.device_feed_offset(self.endpoint)
        query = urlencode({"stream": stream, "after": cursor})
        request = Request(
            f"{self.endpoint}?{query}",
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"},
        )
        with self.opener.open(request, timeout=3) as response:
            body = response.read(262_145)
        if len(body) > 262_144:
            raise ValueError("Device feed response is too large.")
        envelope = json.loads(body)
        if not isinstance(envelope, dict):
            raise TypeError("Invalid device feed response.")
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
        # Commit the offset after the IDS transaction. Replays use stable record IDs.
        if stream_id != stream or next_cursor != cursor:
            self.database.save_device_feed_offset(self.endpoint, stream_id, next_cursor)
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

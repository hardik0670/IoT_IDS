from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from iot_ai_ids.config import Settings
from iot_ai_ids.device_feed import DeviceFeed
from iot_ai_ids.storage import Database
from scripts.device_lab import server as device_lab
from scripts.device_lab.server import Journal, make_handler

PROJECT = Path(__file__).resolve().parents[1]
RULES = PROJECT / "rules/device_log_rules.yml"
TOKEN = "test-device-feed-token"


def test_automatic_logs_repeat_until_stopped_and_keep_simulator_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = 100.0
    monkeypatch.setattr(device_lab, "monotonic", lambda: now)
    journal = Journal(tmp_path / "devices.sqlite3")
    settings = Settings(project_root=tmp_path / "ids", device_rules_path=RULES)
    database = Database(settings.database_path)
    database.initialize()

    with device_lab.DeviceServer(("127.0.0.1", 0), journal, TOKEN) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"

            def set_automatic(name: str, value: str) -> None:
                request = Request(
                    f"{base}/api/action",
                    data=json.dumps({
                        "device": name, "action": "automatic_logs", "value": value,
                    }).encode(),
                    headers={"Content-Type": "application/json"},
                )
                with urlopen(request, timeout=3) as response:
                    assert response.status == 200

            original_states = journal.snapshot()["states"]
            assert journal.snapshot()["automatic_logs"] == {"gograb": False, "coffee": False}
            set_automatic("gograb", "on")
            set_automatic("coffee", "on")
            journal.emit_automatic_logs()
            assert journal.feed("", 0)["next_cursor"] == 5
            now += 6
            journal.emit_automatic_logs()
            assert journal.feed("", 0)["next_cursor"] == 7

            set_automatic("gograb", "off")
            now += 6
            journal.emit_automatic_logs()
            assert journal.feed("", 0)["events"][-1]["device_id"] == "coffee-station-01"
            set_automatic("coffee", "off")
            now += 6
            journal.emit_automatic_logs()
            assert journal.feed("", 0)["next_cursor"] == 8
            assert journal.snapshot()["states"] == original_states

            DeviceFeed(settings, base, TOKEN).collect()
            assert database.scalar(
                "SELECT COUNT(*) FROM events WHERE json_extract_string(raw_json, '$.origin') = ?",
                ["simulator_auto"],
            ) == 5
            assert database.scalar("SELECT COUNT(*) FROM alerts") == 0
        finally:
            server.shutdown()
            thread.join()


def test_live_actions_stream_to_ids_and_resume_after_restart(tmp_path: Path) -> None:
    settings = Settings(project_root=tmp_path / "ids", device_rules_path=RULES)
    database = Database(settings.database_path)
    database.initialize()
    device_path = tmp_path / "kali.sqlite3"
    journal = Journal(device_path)
    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(journal, TOKEN)) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            feed = DeviceFeed(settings, base, TOKEN)
            with pytest.raises(HTTPError, match="401"):
                DeviceFeed(settings, base, "incorrect-token").collect()
            assert feed.collect().endswith(":3")
            assert database.scalar("SELECT COUNT(*) FROM alerts") == 0
            assets = database.query_df("SELECT asset_type FROM assets")
            assert set(assets["asset_type"]) == {"Vending machine", "Coffee station", "Smart home hub"}

            def act(device: str, action: str, value: str = "") -> tuple[int, dict]:
                request = Request(
                    f"{base}/api/action",
                    data=json.dumps({"device": device, "action": action, "value": value}).encode(),
                    headers={"Content-Type": "application/json"},
                )
                try:
                    response = urlopen(request, timeout=3)
                except HTTPError as error:
                    response = error
                with response:
                    return response.status, json.load(response)

            assert act("gograb", "select", "A2")[0] == 200
            assert act("gograb", "purchase")[0] == 402
            assert act("gograb", "pay", "50")[0] == 200
            _, purchase = act("gograb", "purchase")
            assert purchase["state"]["credit"] == 15
            assert purchase["state"]["stock"]["A2"] == 5
            assert act("coffee", "brew")[0] == 200
            assert act("home", "light")[1]["state"]["light"] is True
            assert feed.collect().endswith(":9")
            assert database.scalar("SELECT COUNT(*) FROM alerts") == 0

            assert act("gograb", "change_price")[0] == 403
            assert act("coffee", "heater_override")[0] == 403
            assert act("home", "guest_unlock")[0] == 403
            with ThreadPoolExecutor(max_workers=5) as pool:
                batch = pool.submit(feed.collect)
                reads = [
                    pool.submit(database.scalar, "SELECT COUNT(*) FROM events")
                    for _ in range(16)
                ]
                assert batch.result().endswith(":12")
                assert all(read.result() in {9, 12} for read in reads)
            assert database.scalar("SELECT COUNT(*) FROM alerts") == 3
            assert database.scalar("SELECT COUNT(*) FROM incidents") == 3
            assert database.scalar("SELECT COUNT(*) FROM events") == 12
            assert database.scalar("SELECT COUNT(*) FROM model_runs") == 0

            restarted_feed = DeviceFeed(settings, base, TOKEN)
            assert restarted_feed.collect() == feed.collect()
            assert database.scalar("SELECT COUNT(*) FROM events") == 12
            reopened_journal = Journal(device_path)
            assert reopened_journal.stream_id == journal.stream_id
            assert reopened_journal.snapshot()["states"]["gograb"]["stock"]["A2"] == 5
            assert reopened_journal.snapshot()["states"]["home"]["locked"] is True
        finally:
            server.shutdown()
            thread.join()

from __future__ import annotations

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from socket import socket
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


def test_gograb_configuration_replay_is_local_and_alerted(tmp_path: Path) -> None:
    journal = Journal(tmp_path / "devices.sqlite3")
    settings = Settings(project_root=tmp_path / "ids", device_rules_path=RULES)
    database = Database(settings.database_path)
    database.initialize()
    before = journal.snapshot()

    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(journal, TOKEN)) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with urlopen(base, timeout=3) as response:
                assert b'data-action="change_price"' not in response.read()
            request = Request(
                f"{base}/api/action",
                data=b'{"device":"gograb","action":"change_price"}',
                headers={"Content-Type": "application/json"},
            )
            with pytest.raises(HTTPError, match="400") as denied:
                urlopen(request, timeout=3)
            with denied.value as response:
                assert json.load(response)["error"] == "Unknown GoGrab control"
            assert journal.snapshot()["logs"] == before["logs"]
            assert journal.snapshot()["states"] == before["states"]
            assert journal.snapshot()["checkout"] == before["checkout"]

            subprocess.run(
                [sys.executable, str(PROJECT / "scripts/device_lab/server.py"),
                 "--db", str(journal.path), "--replay-configuration-denial"],
                check=True,
            )
            after = journal.snapshot()
            assert after["states"] == before["states"]
            assert after["checkout"] == before["checkout"]
            event = after["logs"][0]
            assert event["device_id"] == "gograb-01"
            assert event["event_type"] == "configuration_change_denied"
            assert event["origin"] == "simulator_scenario"

            DeviceFeed(settings, base, TOKEN).collect()
            incidents = database.query_df("SELECT title, severity FROM incidents")
            assert list(incidents.itertuples(index=False, name=None)) == [
                ("Unauthorized configuration attempt on gograb-01", "high"),
            ]
        finally:
            server.shutdown()
            thread.join()


def test_failed_login_replay_locks_each_device_and_audits_the_live_feed(tmp_path: Path) -> None:
    journal = Journal(tmp_path / "devices.sqlite3")
    settings = Settings(project_root=tmp_path / "ids", device_rules_path=RULES)
    database = Database(settings.database_path)
    database.initialize()
    demo_ip = device_lab.LOGIN_DEMO_IP

    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(journal, TOKEN)) as server:
        with device_lab.serving(server):
            feed = DeviceFeed(settings, f"http://127.0.0.1:{server.server_port}", TOKEN)
            for _ in range(2):
                assert [event["status"] for event in journal.replay_login_denial("gograb")] == [401]
            assert journal.replay_login_denial("coffee")[0]["status"] == 401
            feed.collect()
            assert database.scalar("SELECT COUNT(*) FROM alerts") == 0

            replay = subprocess.run(
                [sys.executable, str(PROJECT / "scripts/device_lab/server.py"),
                 "--db", str(journal.path), "--replay-login-denial", "gograb"],
                check=True, capture_output=True, text=True,
            )
            assert demo_ip in replay.stdout and "403" in replay.stdout
            assert Journal(journal.path).replay_login_denial("gograb")[0]["event_type"] == "login_attempt_blocked"
            assert journal.replay_login_denial("coffee")[0]["status"] == 401
            assert len(journal.replay_login_denial("coffee")) == 2
            assert journal.replay_login_denial("coffee")[0]["event_type"] == "login_attempt_blocked"
            assert journal.act("coffee", "brew", "", "127.0.0.1")[0] == 200

            feed.collect()
            feed.collect()
            alerts = database.query_df("SELECT detector_name, severity, src_ip FROM alerts")
            assert list(alerts.itertuples(index=False, name=None)) == [
                ("Repeated failed operator logins", "high", demo_ip),
            ] * 2
            actions = database.query_df("SELECT action_type, mode FROM actions")
            assert list(actions.itertuples(index=False, name=None)) == [("BLOCK_OPERATOR_LOGIN_IP", "enforced")] * 2
            events = database.query_df(
                "SELECT device_id, event_type FROM events WHERE src_ip = ?", [demo_ip],
            )
            for device_id in ("gograb-01", "coffee-station-01"):
                assert events.loc[events["device_id"] == device_id, "event_type"].tolist().count("login_failed") == 3


def test_login_window_and_expiry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)

    class LabClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    monkeypatch.setattr(device_lab, "datetime", LabClock)
    journal = Journal(tmp_path / "devices.sqlite3")
    journal.replay_login_denial("gograb")
    now += timedelta(seconds=61)
    for _ in range(2):
        assert len(journal.replay_login_denial("gograb")) == 1
    assert len(journal.replay_login_denial("gograb")) == 2
    now += timedelta(seconds=119)
    assert journal.replay_login_denial("gograb")[0]["event_type"] == "login_attempt_blocked"
    now += timedelta(seconds=1)
    events = journal.replay_login_denial("gograb")
    assert [event["event_type"] for event in events] == ["login_failed"]


def test_operator_aliases_authenticate_and_alert_after_five_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    gograb, coffee = device_lab.OPERATOR_IPS.values()
    with socket() as reservation:
        reservation.bind((gograb, 0))
        port = reservation.getsockname()[1]
    monkeypatch.setattr(device_lab, "OPERATOR_PORT", port)
    journal = Journal(tmp_path / "operator-demo.sqlite3")
    settings = Settings(project_root=tmp_path / "ids", device_rules_path=RULES)
    database = Database(settings.database_path)
    database.initialize()
    gograb_password = "vending test password"
    coffee_password = "coffee test password"
    credentials = {
        "gograb": device_lab.OperatorCredentials.create("vending-user", gograb_password),
        "coffee": device_lab.OperatorCredentials.create("coffee-user", coffee_password),
    }

    def sign_in(address: str, username: str, password: str, *, port: int = port) -> int:
        with closing(HTTPConnection(address, port, timeout=3)) as connection:
            body = json.dumps({"username": username, "password": password})
            connection.request("POST", device_lab.OPERATOR_LOGIN_PATH, body, {"Content-Type": "application/json"})
            with connection.getresponse() as response:
                response.read()
                return response.status

    with device_lab.device_listeners(
        "127.0.0.1", 0, journal, TOKEN, operator_credentials=credentials,
    ) as server, device_lab.serving(server):
        feed = DeviceFeed(settings, f"http://127.0.0.1:{server.server_port}", TOKEN)
        assert sign_in("127.0.0.1", "coffee-user", coffee_password, port=server.server_port) == 404
        monkeypatch.setattr("builtins.input", lambda _: "vending-user")
        monkeypatch.setattr(device_lab, "getpass", lambda _: gograb_password)
        assert device_lab.sign_in_from_terminal(gograb) is True
        assert sign_in(coffee, "vending-user", gograb_password) == 401

        for _ in range(4):
            assert sign_in(gograb, "vending-user", "incorrect") == 401
        feed.collect()
        assert database.scalar("SELECT COUNT(*) FROM alerts") == 0
        assert sign_in(gograb, "unknown-user", gograb_password) == 403
        assert sign_in(gograb, "vending-user", gograb_password) == 403
        assert sign_in(coffee, "coffee-user", coffee_password) == 200

        for _ in range(4):
            assert sign_in(coffee, "coffee-user", "incorrect") == 401
        feed.collect()
        assert database.scalar("SELECT COUNT(*) FROM alerts") == 1
        assert sign_in(coffee, "coffee-user", "incorrect") == 403
        feed.collect()

    alerts = database.query_df(
        "SELECT e.device_id, e.dst_ip, a.src_ip FROM alerts a JOIN events e USING (event_id)",
    )
    assert set(alerts.itertuples(index=False, name=None)) == {
        ("gograb-01", gograb, "127.0.0.1"), ("coffee-station-01", coffee, "127.0.0.1"),
    }
    assert database.scalar("SELECT COUNT(*) FROM actions WHERE mode = 'enforced'") == 2
    recorded = json.dumps(journal.snapshot()["logs"])
    assert all(secret not in recorded for secret in ("vending-user", "coffee-user", gograb_password, coffee_password))


def test_one_terminal_command_reprompts_and_detects_unusual_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    first_address = device_lab.OPERATOR_IPS["gograb"]
    with socket() as reservation:
        reservation.bind((first_address, 0))
        monkeypatch.setattr(device_lab, "OPERATOR_PORT", reservation.getsockname()[1])
    journal = Journal(tmp_path / "operator-demo.sqlite3")
    settings = Settings(project_root=tmp_path / "ids", device_rules_path=RULES)
    database = Database(settings.database_path)
    database.initialize()
    credentials = {name: device_lab.OperatorCredentials.create("demo", "correct") for name in device_lab.OPERATOR_IPS}
    unusual_ip = device_lab.OPERATOR_UNUSUAL_IP

    with device_lab.device_listeners(
        "127.0.0.1", 0, journal, TOKEN, operator_credentials=credentials,
    ) as server, device_lab.serving(server):
        feed = DeviceFeed(settings, f"http://127.0.0.1:{server.server_port}", TOKEN)
        monkeypatch.setattr("builtins.input", lambda _: "demo")
        retry = iter(("incorrect", "correct"))
        monkeypatch.setattr(device_lab, "getpass", lambda _: next(retry))
        assert device_lab.sign_in_from_terminal(first_address) is True
        feed.collect()
        assert database.scalar("SELECT count(*) FROM events WHERE event_type = 'login_succeeded'") == 1
        assert database.scalar("SELECT count(*) FROM events WHERE event_type = 'login_failed'") == 1
        assert database.scalar("SELECT count(*) FROM alerts") == 0

        for expected, address in enumerate(device_lab.OPERATOR_IPS.values()):
            def enter_password(_):
                feed.collect()
                assert database.scalar("SELECT count(*) FROM alerts WHERE severity = 'critical'") == expected
                return next(entries)

            entries = iter(("", "wrong", "wrong", "wrong", "wrong"))
            monkeypatch.setattr(device_lab, "getpass", enter_password)
            assert device_lab.sign_in_from_terminal(address, unusual_ip) is False
            feed.collect()

    # The fifth attempt per device produces one incident and one audited lockout.
    assert database.scalar("SELECT count(*) FROM events WHERE event_type = 'login_failed' AND src_ip = ?", [unusual_ip]) == 10
    assert database.scalar("SELECT count(*) FROM alerts WHERE severity = 'critical' AND src_ip = ?", [unusual_ip]) == 2
    assert database.scalar("SELECT count(*) FROM incidents WHERE severity = 'critical' AND primary_src_ip = ?", [unusual_ip]) == 2
    assert database.scalar("SELECT count(*) FROM actions WHERE mode = 'enforced'") == 2


def test_legacy_unusual_login_event_still_creates_critical_incident(tmp_path: Path) -> None:
    journal = Journal(tmp_path / "devices.sqlite3")
    settings = Settings(project_root=tmp_path / "ids", device_rules_path=RULES)
    database = Database(settings.database_path)
    database.initialize()
    with closing(journal.connect()) as connection, connection:
        journal.record(
            connection, "gograb", "login_source_blocked", "Operator lockout after five consecutive failures.",
            device_lab.HTTPStatus.FORBIDDEN, device_lab.OPERATOR_UNUSUAL_IP, origin="operator_login",
        )
    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(journal, TOKEN)) as server, device_lab.serving(server):
        DeviceFeed(settings, f"http://127.0.0.1:{server.server_port}", TOKEN).collect()
    assert database.scalar("SELECT severity FROM incidents") == "critical"
    assert database.scalar("SELECT COUNT(*) FROM actions WHERE mode = 'enforced'") == 1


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
            normal = journal.snapshot()["checkout"]
            assert normal["amount_inr"] == 35
            status, purchase = act("gograb", "pay", normal["id"])
            assert status == 200
            assert purchase["event"]["event_type"] == "product_dispensed"
            assert act("gograb", "pay", normal["id"])[0] == 409
            assert journal.snapshot()["checkout"]["available"] is True
            assert act("coffee", "brew")[0] == 200
            assert act("home", "light")[1]["state"]["light"] is True
            assert feed.collect().endswith(":8")
            assert database.scalar("SELECT COUNT(*) FROM alerts") == 0

            assert act("gograb", "select", "A1")[0] == 200
            before_stage = journal.snapshot()["checkout"]
            assert before_stage["amount_inr"] == 20
            subprocess.run(
                [sys.executable, str(PROJECT / "scripts/device_lab/server.py"),
                 "--db", str(device_path), "--stage-zero-price-water"],
                check=True,
            )
            assert feed.collect().endswith(":9")
            assert database.scalar("SELECT COUNT(*) FROM alerts") == 0
            staged = journal.snapshot()["checkout"]
            assert staged["amount_inr"] == 0
            assert act("gograb", "pay", before_stage["id"])[0] == 409
            assert act("gograb", "pay", staged["id"])[1]["event"]["message"] == "Dispensed Water Bottle."
            assert journal.snapshot()["checkout"]["amount_inr"] == 20
            assert journal.snapshot()["checkout"]["available"] is True
            assert act("coffee", "heater_override")[0] == 403
            assert act("home", "guest_unlock")[0] == 403
            with ThreadPoolExecutor(max_workers=5) as pool:
                batch = pool.submit(feed.collect)
                reads = [
                    pool.submit(database.scalar, "SELECT COUNT(*) FROM events")
                    for _ in range(16)
                ]
                assert batch.result().endswith(":13")
                assert all(read.result() in {9, 13} for read in reads)
            assert database.scalar("SELECT COUNT(*) FROM alerts") == 3
            assert database.scalar("SELECT COUNT(*) FROM incidents") == 3
            assert database.scalar("SELECT COUNT(*) FROM events") == 13
            assert database.scalar("SELECT COUNT(*) FROM model_runs") == 0
            assert database.scalar(
                "SELECT COUNT(*) FROM incidents WHERE title = 'Vending payment mismatch on gograb-01'"
            ) == 1
            evidence = json.loads(database.scalar(
                "SELECT evidence_json FROM alerts WHERE detector_name = 'Vending payment mismatch'"
            ))
            assert evidence == {
                "rule_id": "IOT-DEV-006", "product": "Water Bottle",
                "expected_amount_inr": 20, "received_amount_inr": 0,
            }

            restarted_feed = DeviceFeed(settings, base, TOKEN)
            assert restarted_feed.collect() == feed.collect()
            assert database.scalar("SELECT COUNT(*) FROM events") == 13
            reopened_journal = Journal(device_path)
            assert reopened_journal.stream_id == journal.stream_id
            assert reopened_journal.snapshot()["states"]["gograb"]["dispensed"] == "Water Bottle"
            assert reopened_journal.snapshot()["states"]["home"]["locked"] is True
        finally:
            server.shutdown()
            thread.join()


def test_product_containment_survives_restart_and_restore_resets_the_count(tmp_path: Path) -> None:
    journal = Journal(tmp_path / "device.sqlite3")
    settings = Settings(project_root=tmp_path / "ids", device_rules_path=RULES)
    database = Database(settings.database_path)
    database.initialize()
    with device_lab.DeviceServer(("127.0.0.1", 0), journal, TOKEN) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            feed = DeviceFeed(settings, base, TOKEN)

            unauthorized = Request(f"{base}/api/product-controls", data=b"{}", method="POST")
            with pytest.raises(HTTPError, match="401"):
                urlopen(unauthorized, timeout=3)

            def mismatch() -> None:
                journal.stage_zero_price_water()
                checkout = journal.snapshot()["checkout"]
                assert checkout["amount_inr"] == 0
                assert journal.act("gograb", "pay", checkout["id"], "127.0.0.1")[0] == 200
                feed.collect()

            mismatch()
            incident = database.scalar("SELECT incident_id FROM incidents LIMIT 1")
            assert feed.product_controls["Water Bottle"] is False
            feed.status["state"] = "connected"
            with pytest.raises(ValueError, match="no payment mismatch"):
                feed.change_product(incident, "Chocolate", "pause")
            assert feed.change_product(incident, "Water Bottle", "pause")["paused"] is True
            held = journal.snapshot()
            assert held["checkout"]["available"] is False
            assert journal.act("gograb", "pay", held["checkout"]["id"], "127.0.0.1")[0] == 409
            assert feed.change_product(incident, "Water Bottle", "restore")["paused"] is False

            mismatch()
            feed.collect()
            assert feed.product_controls["Water Bottle"] is False
            mismatch()
            assert feed.product_controls["Water Bottle"] is False

            feed = DeviceFeed(settings, base, TOKEN, automatic_product_pause=True)
            feed.collect()
            feed.status["state"] = "connected"
            assert feed.product_controls["Water Bottle"] is True
            assert all(not paused for product, paused in feed.product_controls.items() if product != "Water Bottle")
            assert Journal(journal.path).snapshot()["checkout"]["available"] is False
            feed.collect()
            assert database.scalar("SELECT COUNT(*) FROM actions WHERE mode = 'enforced'") == 3
            assert database.scalar("SELECT COUNT(*) FROM actions WHERE actor = 'Automatic payment policy'") == 1

            assert feed.change_product(incident, "Water Bottle", "restore")["paused"] is False
            assert journal.snapshot()["checkout"]["available"] is True
            feed.collect()
            assert database.scalar("SELECT COUNT(*) FROM actions WHERE mode = 'enforced'") == 4
        finally:
            server.shutdown()
            thread.join()


def test_gograb_ignores_empty_legacy_inventory_and_allows_repeated_purchases(tmp_path: Path) -> None:
    journal = Journal(tmp_path / "device.sqlite3")
    with closing(journal.connect()) as database, database:
        row = database.execute("SELECT state FROM devices WHERE name = 'gograb'").fetchone()
        legacy = json.loads(row[0])
        legacy["stock"] = dict.fromkeys(device_lab.PRODUCTS, 0)
        database.execute("UPDATE devices SET state = ? WHERE name = 'gograb'", (json.dumps(legacy),))

    assert journal.snapshot()["checkout"]["available"] is True
    for slot in device_lab.PRODUCTS:
        journal.act("gograb", "select", slot, "127.0.0.1")
        for _ in range(7):
            checkout = journal.snapshot()["checkout"]
            assert checkout["available"] is True
            assert journal.act("gograb", "pay", checkout["id"], "127.0.0.1")[0] == 200


def test_forwarded_listener_only_serves_authenticated_feed_and_controls(tmp_path: Path) -> None:
    journal = Journal(tmp_path / "devices.sqlite3")
    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(journal, TOKEN, feed_only=True)) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            credentials = {"Authorization": f"Bearer {TOKEN}"}
            for path in ("/", "/api/state"):
                with pytest.raises(HTTPError, match="404"):
                    urlopen(Request(base + path, headers=credentials), timeout=3)
            with pytest.raises(HTTPError, match="404"):
                urlopen(Request(base + "/api/action", data=b"{}", headers=credentials), timeout=3)
            with pytest.raises(HTTPError, match="401"):
                urlopen(base + "/api/feed", timeout=3)
            with urlopen(Request(base + "/api/feed", headers=credentials), timeout=3) as response:
                assert len(json.load(response)["events"]) == 3
        finally:
            server.shutdown()
            thread.join()

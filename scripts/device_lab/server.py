"""Serve the virtual devices and their event journal on a private lab network."""

from __future__ import annotations

import argparse
import hmac
import ipaddress
import json
import logging
import os
import random
import re
import sqlite3
import webbrowser
from contextlib import ExitStack, closing, contextmanager
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from time import monotonic
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

ASSETS = Path(__file__).resolve().parent
DEVICES = {"gograb": "gograb-01", "coffee": "coffee-station-01", "home": "smart-home-01"}
WATER_SLOT = "A1"
PRODUCTS = {
    WATER_SLOT: {"name": "Water Bottle", "price": 20},
    "A2": {"name": "Orange Soda", "price": 35},
    "B1": {"name": "Potato Chips", "price": 25},
    "B2": {"name": "Chocolate", "price": 40},
}
RECIPES = {"espresso": (60, 9), "americano": (150, 9), "double espresso": (120, 18)}
AUTOMATIC_DEVICES = ("gograb", "coffee")
LOGIN_DEMO_IP = "192.0.2.41"
LOGIN_FAILURE_LIMIT = 3
LOGIN_FAILURE_WINDOW = timedelta(minutes=1)
LOGIN_BLOCK_TIME = timedelta(minutes=2)
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


def vending_action(state: dict, action: str, value: str) -> tuple[HTTPStatus, str, str]:
    if action == "select" and value in PRODUCTS:
        state.update(selected=value, checkout_id=uuid4().hex)
        return HTTPStatus.OK, "product_selected", f"Selected {PRODUCTS[value]['name']}."
    raise ValueError("Unknown GoGrab control")


def vending_checkout(state: dict) -> dict:
    slot = state["selected"]
    product = PRODUCTS[slot]
    amount = 0 if slot == WATER_SLOT and state.get("zero_price_water") else product["price"]
    return {
        "id": state.get("checkout_id", "initial"),
        "product": product["name"], "amount_inr": amount,
        "available": slot not in state.get("sales_paused", []),
    }


def product_controls(state: dict) -> dict[str, bool]:
    return {product["name"]: slot in state.get("sales_paused", []) for slot, product in PRODUCTS.items()}


def coffee_action(state: dict, action: str, value: str) -> tuple[HTTPStatus, str, str]:
    if action == "select" and value in RECIPES:
        state["recipe"] = value
        return HTTPStatus.OK, "recipe_selected", f"Selected {value}."
    if action == "refill":
        state.update(water=600, beans=90)
        return HTTPStatus.OK, "ingredients_refilled", "Refilled the water tank and bean hopper."
    if action == "brew":
        recipe = state["recipe"]
        water, beans = RECIPES[recipe]
        if state["water"] < water or state["beans"] < beans:
            return HTTPStatus.CONFLICT, "ingredients_low", "Refill water or beans before brewing."
        state["water"] -= water
        state["beans"] -= beans
        state["cup"] = recipe.capitalize()
        return HTTPStatus.OK, "coffee_brewed", f"Brewed {recipe} using {water} ml of water."
    if action == "heater_override":
        return HTTPStatus.FORBIDDEN, "heater_override_denied", "Heater override was blocked by the safety interlock."
    raise ValueError("Unknown coffee station control")


def home_action(state: dict, action: str, value: str) -> tuple[HTTPStatus, str, str]:
    if action == "light":
        state["light"] = not state["light"]
        return HTTPStatus.OK, "light_changed", f"Living room light turned {'on' if state['light'] else 'off'}."
    if action == "temperature" and value in {"18", "20", "22", "24", "26", "28"}:
        state["temperature"] = int(value)
        return HTTPStatus.OK, "temperature_changed", f"Thermostat set to {value} C."
    if action == "lock":
        state["locked"] = not state["locked"]
        return HTTPStatus.OK, "owner_lock_changed", f"Owner {'locked' if state['locked'] else 'unlocked'} the door."
    if action == "guest_unlock":
        return HTTPStatus.FORBIDDEN, "guest_unlock_denied", "The hub rejected a guest request to unlock the door."
    raise ValueError("Unknown smart home control")


ACTIONS = {"gograb": vending_action, "coffee": coffee_action, "home": home_action}


class Journal:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.automatic_logs: dict[str, float] = {}
        self.automatic_lock = Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY, stream_id TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS devices (name TEXT PRIMARY KEY, state TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events (cursor INTEGER PRIMARY KEY, event TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS login_blocks (
                    device TEXT NOT NULL, src_ip TEXT NOT NULL, expires_at TEXT NOT NULL,
                    PRIMARY KEY (device, src_ip)
                );
            """)
            db.execute("INSERT OR IGNORE INTO metadata VALUES (1, ?)", (uuid4().hex,))
            self.stream_id = db.execute("SELECT stream_id FROM metadata WHERE id = 1").fetchone()[0]
            initial = {
                "gograb": {"selected": WATER_SLOT, "checkout_id": uuid4().hex, "dispensed": ""},
                "coffee": {"recipe": "espresso", "water": 600, "beans": 90, "cup": ""},
                "home": {"light": False, "temperature": 22, "locked": True},
            }
            for name, state in initial.items():
                inserted = db.execute(
                    "INSERT OR IGNORE INTO devices VALUES (?, ?)", (name, json.dumps(state))
                )
                if inserted.rowcount:
                    self.record(db, name, "device_started", "Device initialized.", HTTPStatus.OK)

    def connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=5)

    @staticmethod
    def record(db, name, event_type, message, status, src_ip=None, *, origin=None, details=None):
        event = {
            "record_id": uuid4().hex,
            "timestamp": datetime.now(UTC).isoformat(timespec="microseconds"),
            "device_id": DEVICES[name],
            "event_type": event_type,
            "message": message,
            "outcome": "accepted" if status < 400 else "denied",
            "status": int(status),
        }
        if src_ip:
            event["src_ip"] = src_ip
        if origin:
            event["origin"] = origin
        if details:
            event.update(details)
        db.execute("INSERT INTO events (event) VALUES (?)", (json.dumps(event),))
        return event

    def act(self, name: str, action: str, value: str, src_ip: str) -> tuple[HTTPStatus, dict]:
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = json.loads(db.execute("SELECT state FROM devices WHERE name = ?", (name,)).fetchone()[0])
            if name == "gograb":
                state.pop("credit", None)
                state.pop("stock", None)
                if action == "pay":
                    return self._pay(db, state, value, src_ip)
            status, event_type, message = ACTIONS[name](state, action, value)
            if status < 400:
                db.execute("UPDATE devices SET state = ? WHERE name = ?", (json.dumps(state), name))
            event = self.record(db, name, event_type, message, status, src_ip)
            return status, {"state": state, "event": event}

    def _pay(self, db, state: dict, checkout_id: str, src_ip: str) -> tuple[HTTPStatus, dict]:
        checkout = vending_checkout(state)
        if not hmac.compare_digest(checkout_id.encode(), checkout["id"].encode()):
            return HTTPStatus.CONFLICT, {"message": "Checkout updated. Review the amount and try again."}
        if not checkout["available"]:
            return HTTPStatus.CONFLICT, {"message": f"{checkout['product']} is out of stock."}

        slot = state["selected"]
        product = checkout["product"]
        expected = PRODUCTS[slot]["price"]
        received = checkout["amount_inr"]
        origin = "simulator_scenario" if slot == WATER_SLOT and state.pop("zero_price_water", False) else None
        state.update(dispensed=product, checkout_id=uuid4().hex)
        db.execute("UPDATE devices SET state = ? WHERE name = 'gograb'", (json.dumps(state),))
        self.record(
            db, "gograb", "payment_received", f"{product}: received ₹{received}, catalog price ₹{expected}.",
            HTTPStatus.OK, src_ip, origin=origin, details={
                "product": product, "expected_amount_inr": expected, "received_amount_inr": received,
            },
        )
        event = self.record(
            db, "gograb", "product_dispensed", f"Dispensed {product}.", HTTPStatus.OK, src_ip,
            origin=origin,
        )
        return HTTPStatus.OK, {"event": event}

    def stage_zero_price_water(self) -> None:
        """Arrange one simulated Water Bottle checkout with a zero-rupee quote."""
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = json.loads(db.execute("SELECT state FROM devices WHERE name = 'gograb'").fetchone()[0])
            if WATER_SLOT in state.get("sales_paused", []):
                raise ValueError("Restore Water Bottle sales from the IDS before staging another checkout.")
            state.update(zero_price_water=True, checkout_id=uuid4().hex)
            db.execute("UPDATE devices SET state = ? WHERE name = 'gograb'", (json.dumps(state),))

    def replay_configuration_denial(self) -> None:
        with closing(self.connect()) as db, db:
            self.record(
                db, "gograb", "configuration_change_denied",
                "Simulated backend configuration request was denied because it lacked operator authorization.",
                HTTPStatus.FORBIDDEN, origin="simulator_scenario",
            )

    def replay_login_denial(self, name: str) -> list[dict]:
        """Evaluate one synthetic operator sign-in in the local journal."""
        if name not in AUTOMATIC_DEVICES:
            raise ValueError("The login demo supports GoGrab and Coffee Station.")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = datetime.now(UTC)
            expires = db.execute(
                "SELECT expires_at FROM login_blocks WHERE device = ? AND src_ip = ?",
                (name, LOGIN_DEMO_IP),
            ).fetchone()
            if expires and now < datetime.fromisoformat(expires[0]):
                return [self.record(
                    db, name, "login_attempt_blocked", "Operator sign-in rejected by the active IP lockout.",
                    HTTPStatus.FORBIDDEN, LOGIN_DEMO_IP, origin="simulator_scenario",
                )]

            events = [self.record(
                db, name, "login_failed", "Simulated operator sign-in rejected due to invalid credentials.",
                HTTPStatus.UNAUTHORIZED, LOGIN_DEMO_IP, origin="simulator_scenario",
            )]
            failures = db.execute(
                """SELECT COUNT(*) FROM events
                   WHERE json_extract(event, '$.device_id') = ?
                     AND json_extract(event, '$.src_ip') = ?
                     AND json_extract(event, '$.event_type') = 'login_failed'
                     AND json_extract(event, '$.origin') = 'simulator_scenario'
                     AND json_extract(event, '$.timestamp') >= ?""",
                (DEVICES[name], LOGIN_DEMO_IP, (now - LOGIN_FAILURE_WINDOW).isoformat(timespec="microseconds")),
            ).fetchone()[0]
            if failures >= LOGIN_FAILURE_LIMIT:
                db.execute(
                    """INSERT INTO login_blocks VALUES (?, ?, ?)
                       ON CONFLICT(device, src_ip) DO UPDATE SET expires_at = excluded.expires_at""",
                    (name, LOGIN_DEMO_IP, (now + LOGIN_BLOCK_TIME).isoformat()),
                )
                events.append(self.record(
                    db, name, "login_source_blocked",
                    f"Simulator blocked operator sign-ins from {LOGIN_DEMO_IP} for "
                    f"{int(LOGIN_BLOCK_TIME.total_seconds())} seconds after {failures} failures within "
                    f"{int(LOGIN_FAILURE_WINDOW.total_seconds())} seconds.",
                    HTTPStatus.FORBIDDEN, LOGIN_DEMO_IP, origin="simulator_scenario",
                ))
            return events

    def control_product(self, request: dict) -> dict:
        operation = request.get("operation")
        product = request.get("product")
        incident_id = request.get("incident_id")
        receipts = request.get("receipts")
        slot = next((key for key, item in PRODUCTS.items() if item["name"] == product), None)
        if (
            slot is None or operation not in ("automatic_pause", "pause", "restore")
            or not isinstance(incident_id, str) or not re.fullmatch(r"incident_[a-f0-9]{20}", incident_id)
            or not isinstance(receipts, list) or not 1 <= len(receipts) <= 2
            or not all(isinstance(receipt, str) and re.fullmatch(r"[a-f0-9]{32}", receipt) for receipt in receipts)
        ):
            raise ValueError("Invalid product control request.")

        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = json.loads(db.execute("SELECT state FROM devices WHERE name = 'gograb'").fetchone()[0])
            paused = state.setdefault("sales_paused", [])
            restore_offsets = state.setdefault("sales_restore_offsets", {})
            after = restore_offsets.get(slot, 0) if operation == "automatic_pause" else 0
            verified = db.execute(
                """SELECT COUNT(DISTINCT json_extract(event, '$.record_id')) FROM events
                   WHERE cursor > ? AND json_extract(event, '$.record_id') IN (SELECT value FROM json_each(?))
                     AND json_extract(event, '$.device_id') = 'gograb-01'
                     AND json_extract(event, '$.event_type') = 'payment_received'
                     AND json_extract(event, '$.product') = ?
                     AND json_extract(event, '$.expected_amount_inr') <> json_extract(event, '$.received_amount_inr')""",
                (after, json.dumps(receipts), product),
            ).fetchone()[0]
            should_pause = operation != "restore"
            if operation != "automatic_pause" and verified == 0:
                raise ValueError("Payment evidence does not match this device journal.")
            if (operation == "automatic_pause" and verified < 2) or (slot in paused) == should_pause:
                return {"controls": product_controls(state), "event": None}

            if should_pause:
                paused.append(slot)
            else:
                paused.remove(slot)
                restore_offsets[slot] = db.execute("SELECT COALESCE(MAX(cursor), 0) FROM events").fetchone()[0]
            if slot == WATER_SLOT:
                state.pop("zero_price_water", None)
            if slot == state["selected"]:
                state["checkout_id"] = uuid4().hex
            db.execute("UPDATE devices SET state = ? WHERE name = 'gograb'", (json.dumps(state),))
            event_type = "product_sales_paused" if should_pause else "product_sales_restored"
            message = f"Sales {'paused' if should_pause else 'restored'} for {product}."
            event = self.record(
                db, "gograb", event_type, message, HTTPStatus.OK, origin="device_control",
                details={"product": product, "incident_id": incident_id, "operation": operation},
            )
            return {"controls": product_controls(state), "event": event}

    def set_automatic_logs(self, name: str, value: str) -> dict[str, str]:
        if name not in AUTOMATIC_DEVICES or value not in {"on", "off"}:
            raise ValueError("Automatic logs are available for GoGrab and Coffee Station.")
        with self.automatic_lock:
            if value == "on":
                self.automatic_logs.setdefault(name, monotonic())
                return {"message": "Automatic simulator logs started."}
            self.automatic_logs.pop(name, None)
            return {"message": "Automatic simulator logs stopped."}

    def emit_automatic_logs(self) -> None:
        with self.automatic_lock:
            now = monotonic()
            due = [name for name, deadline in self.automatic_logs.items() if deadline <= now]
            if not due:
                return
            with closing(self.connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                for name in due:
                    row = db.execute("SELECT state FROM devices WHERE name = ?", (name,)).fetchone()
                    state = json.loads(row[0])
                    event_type, message = random.choice(automatic_log_options(name, state))
                    self.record(db, name, event_type, message, HTTPStatus.OK, origin="simulator_auto")
            for name in due:
                self.automatic_logs[name] = now + random.uniform(2, 5)

    def snapshot(self) -> dict:
        with closing(self.connect()) as db, db:
            db.execute("BEGIN")
            states = {name: json.loads(state) for name, state in db.execute("SELECT * FROM devices")}
            logs = [json.loads(event) for (event,) in db.execute(
                "SELECT event FROM events ORDER BY cursor DESC LIMIT 35"
            )]
        gograb = states["gograb"]
        checkout = vending_checkout(gograb)
        gograb.pop("credit", None)
        gograb.pop("stock", None)
        gograb.pop("zero_price_water", None)
        gograb.pop("checkout_id", None)
        gograb.pop("sales_restore_offsets", None)
        with self.automatic_lock:
            automatic_logs = {name: name in self.automatic_logs for name in AUTOMATIC_DEVICES}
        return {
            "states": states, "logs": logs, "checkout": checkout, "device_ids": DEVICES,
            "automatic_logs": automatic_logs,
        }

    def feed(self, stream: str, after: int) -> dict:
        start = after if stream == self.stream_id else 0
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            rows = db.execute(
                "SELECT cursor, event FROM events WHERE cursor > ? ORDER BY cursor LIMIT 100",
                (start,),
            ).fetchall()
            state = json.loads(db.execute("SELECT state FROM devices WHERE name = 'gograb'").fetchone()[0])
        return {
            "stream_id": self.stream_id,
            "next_cursor": rows[-1][0] if rows else start,
            "events": [json.loads(event) for _, event in rows],
            "product_controls": product_controls(state),
        }


def automatic_log_options(name: str, state: dict) -> list[tuple[str, str]]:
    options = [("heartbeat", "Device is online.")]
    if name == "gograb":
        options.extend([
            ("inventory_checked", f"Unlimited inventory. {len(state.get('sales_paused', []))} product sales holds."),
            ("payment_status_checked", "Payment terminal online."),
        ])
    else:
        options.extend([
            ("supplies_checked", f"Supplies checked: {state['water']} ml water, {state['beans']} g beans."),
            ("brewer_status_checked", f"Brewer online. Selected recipe: {state['recipe']}."),
        ])
    return options


def make_handler(journal: Journal, token: str, *, feed_only: bool = False):
    class Handler(BaseHTTPRequestHandler):
        def authorized(self) -> bool:
            provided = self.headers.get("Authorization", "")
            return hmac.compare_digest(provided.encode(), f"Bearer {token}".encode())

        def respond(self, status, body, content_type="application/json; charset=utf-8"):
            if isinstance(body, dict):
                body = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; form-action 'self'",
            )
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urlsplit(self.path)
            if feed_only and url.path != "/api/feed":
                self.respond(HTTPStatus.NOT_FOUND, {"error": "Unknown route."})
                return
            if url.path in STATIC:
                name, content_type = STATIC[url.path]
                self.respond(HTTPStatus.OK, (ASSETS / name).read_bytes(), content_type)
            elif url.path == "/api/state":
                self.respond(HTTPStatus.OK, journal.snapshot())
            elif url.path == "/api/feed":
                if not self.authorized():
                    self.respond(HTTPStatus.UNAUTHORIZED, {"error": "A device feed token is required."})
                    return
                params = parse_qs(url.query)
                try:
                    after = int(params.get("after", ["0"])[0])
                    if not 0 <= after <= 2**63 - 1:
                        raise ValueError
                except ValueError:
                    self.respond(HTTPStatus.BAD_REQUEST, {"error": "Invalid event cursor."})
                    return
                self.respond(HTTPStatus.OK, journal.feed(params.get("stream", [""])[0], after))
            else:
                self.respond(HTTPStatus.NOT_FOUND, {"error": "Unknown route."})

        def do_POST(self):
            control = self.path == "/api/product-controls"
            if not control and (feed_only or self.path != "/api/action"):
                self.respond(HTTPStatus.NOT_FOUND, {"error": "Unknown route."})
                return
            if control and not self.authorized():
                self.respond(HTTPStatus.UNAUTHORIZED, {"error": "A device feed token is required."})
                return
            if self.headers.get_content_type() != "application/json":
                self.respond(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Send a JSON action."})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 1024:
                    raise ValueError("Invalid action size.")
                self.connection.settimeout(5)
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise TypeError("Expected an action object.")
                if control:
                    self.respond(HTTPStatus.OK, journal.control_product(data))
                    return
                device, action, value = (data.get(key, "") for key in ("device", "action", "value"))
                if not all(isinstance(field, str) for field in (device, action, value)):
                    raise ValueError("Invalid action fields.")
                if device not in DEVICES:
                    raise ValueError("Unknown device.")
                if action == "automatic_logs":
                    status, result = HTTPStatus.OK, journal.set_automatic_logs(device, value)
                else:
                    status, result = journal.act(device, action, value, self.client_address[0])
            except (TypeError, ValueError, TimeoutError) as error:
                self.respond(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                return
            self.respond(status, result)

        def log_message(self, fmt, *args):
            # The SQLite journal records device actions. Avoid printing routine polling requests.
            if self.command == "POST":
                super().log_message(fmt, *args)

    return Handler


class DeviceServer(ThreadingHTTPServer):
    def __init__(self, address: tuple[str, int], journal: Journal, token: str) -> None:
        self.journal = journal
        super().__init__(address, make_handler(journal, token))

    def service_actions(self) -> None:
        try:
            self.journal.emit_automatic_logs()
        except sqlite3.OperationalError as error:
            logging.warning("Could not write an automatic simulator log: %s", error)


def private_device_address(value: str) -> str:
    try:
        address = ipaddress.IPv4Address(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use an IPv4 address assigned to the private lab adapter.") from error
    if not address.is_private or address.is_loopback or address.is_unspecified:
        raise argparse.ArgumentTypeError("Use an IPv4 address assigned to the private lab adapter.")
    return str(address)


@contextmanager
def serving(server: ThreadingHTTPServer):
    thread = Thread(target=server.serve_forever, name="device-lab")
    thread.start()
    try:
        yield
    finally:
        server.shutdown()
        thread.join()


@contextmanager
def device_listeners(
    host: str, port: int, journal: Journal, token: str, *, feed_bind: str | None = None,
):
    with ExitStack() as stack:
        server = stack.enter_context(DeviceServer((host, port), journal, token))
        if feed_bind:
            try:
                forwarded = stack.enter_context(ThreadingHTTPServer(
                    (feed_bind, server.server_port), make_handler(journal, token, feed_only=True),
                ))
            except OSError as error:
                print(f"Windows feed unavailable on {feed_bind}: {error}", flush=True)
            else:
                stack.enter_context(serving(forwarded))
        yield server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--db", type=Path, default=Path("device-journal.sqlite3"))
    parser.add_argument("--feed-bind", type=private_device_address, help="Serve the authenticated feed on this private adapter")
    parser.add_argument("--open-browser", action="store_true", help="Open the device console in the browser")
    commands = parser.add_mutually_exclusive_group()
    commands.add_argument(
        "--stage-zero-price-water", action="store_true",
        help="Stage one simulated GoGrab Water Bottle checkout at INR 0 in this journal",
    )
    commands.add_argument(
        "--replay-configuration-denial", action="store_true",
        help="Record a simulated unauthorized GoGrab configuration request in the local journal",
    )
    commands.add_argument(
        "--replay-login-denial", choices=AUTOMATIC_DEVICES,
        help="Replay one synthetic operator sign-in in the local journal",
    )
    args = parser.parse_args()
    if args.stage_zero_price_water or args.replay_configuration_denial or args.replay_login_denial:
        if not args.db.is_file():
            parser.error("Pass the existing journal used by the running console with --db.")
        try:
            journal = Journal(args.db.resolve())
            if args.replay_login_denial:
                for event in journal.replay_login_denial(args.replay_login_denial):
                    print(f"{event['device_id']} | {event['src_ip']} | {event['status']} | {event['message']}")
                return
            if args.replay_configuration_denial:
                journal.replay_configuration_denial()
                print("Simulated configuration denial recorded in the GoGrab journal.")
                return
            journal.stage_zero_price_water()
        except (OSError, ValueError, sqlite3.OperationalError) as error:
            parser.exit(1, f"Could not stage the presentation scenario: {error}\n")
        print("Next Water Bottle checkout staged at INR 0. Catalog price remains INR 20.")
        return
    token = os.environ.get("IOT_DEVICE_FEED_TOKEN", "")
    if len(token) < 16 or not token.isascii() or any(char.isspace() for char in token):
        parser.error("Set IOT_DEVICE_FEED_TOKEN to an ASCII token of at least 16 characters.")
    journal = Journal(args.db.resolve())
    try:
        with device_listeners(args.host, args.port, journal, token, feed_bind=args.feed_bind) as server:
            url = f"http://{args.host}:{server.server_port}/"
            print(f"Devices and live journal: {url}", flush=True)
            if args.open_browser:
                webbrowser.open_new_tab(url)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except OSError as error:
        parser.exit(1, f"Could not start the device lab: {error}\n")


if __name__ == "__main__":
    main()

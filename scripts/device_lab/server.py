"""Serve the virtual devices and their event journal on a private lab network."""

from __future__ import annotations

import argparse
import hmac
import json
import logging
import os
import random
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

ASSETS = Path(__file__).resolve().parent
DEVICES = {"gograb": "gograb-01", "coffee": "coffee-station-01", "home": "smart-home-01"}
PRODUCTS = (
    {"slot": "A1", "name": "Water", "price": 20},
    {"slot": "A2", "name": "Orange soda", "price": 35},
    {"slot": "B1", "name": "Potato chips", "price": 25},
    {"slot": "B2", "name": "Chocolate", "price": 40},
)
RECIPES = {"espresso": (60, 9), "americano": (150, 9), "double espresso": (120, 18)}
AUTOMATIC_DEVICES = ("gograb", "coffee")
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


def vending_action(state: dict, action: str, value: str) -> tuple[HTTPStatus, str, str]:
    if action == "select" and value in {item["slot"] for item in PRODUCTS}:
        state["selected"] = value
        return HTTPStatus.OK, "product_selected", f"Selected slot {value}."
    if action == "pay" and value in {"10", "20", "50"}:
        state["credit"] += int(value)
        return HTTPStatus.OK, "credit_added", f"Added Rs {value} in demo credit."
    if action == "refund":
        amount = state["credit"]
        state["credit"] = 0
        return HTTPStatus.OK, "credit_refunded", f"Returned Rs {amount} in demo credit."
    if action == "purchase":
        item = next(item for item in PRODUCTS if item["slot"] == state["selected"])
        if not state["stock"][item["slot"]]:
            return HTTPStatus.CONFLICT, "out_of_stock", f"{item['name']} is out of stock."
        if state["credit"] < item["price"]:
            return HTTPStatus.PAYMENT_REQUIRED, "purchase_denied", "Insufficient demo credit."
        state["credit"] -= item["price"]
        state["stock"][item["slot"]] -= 1
        state["dispensed"] = item["name"]
        return HTTPStatus.OK, "product_dispensed", f"Dispensed {item['name']} from {item['slot']}."
    if action == "change_price":
        return HTTPStatus.FORBIDDEN, "configuration_change_denied", "Guest price change was denied."
    raise ValueError("Unknown GoGrab control")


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
            """)
            db.execute("INSERT OR IGNORE INTO metadata VALUES (1, ?)", (uuid4().hex,))
            self.stream_id = db.execute("SELECT stream_id FROM metadata WHERE id = 1").fetchone()[0]
            initial = {
                "gograb": {"selected": "A1", "stock": dict.fromkeys(("A1", "A2", "B1", "B2"), 6),
                           "credit": 0, "dispensed": ""},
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
    def record(db, name, event_type, message, status, src_ip=None, *, origin=None):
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
        db.execute("INSERT INTO events (event) VALUES (?)", (json.dumps(event),))
        return event

    def act(self, name: str, action: str, value: str, src_ip: str) -> tuple[HTTPStatus, dict]:
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = json.loads(db.execute("SELECT state FROM devices WHERE name = ?", (name,)).fetchone()[0])
            status, event_type, message = ACTIONS[name](state, action, value)
            if status < 400:
                db.execute("UPDATE devices SET state = ? WHERE name = ?", (json.dumps(state), name))
            event = self.record(db, name, event_type, message, status, src_ip)
            return status, {"state": state, "event": event}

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
        with self.automatic_lock:
            automatic_logs = {name: name in self.automatic_logs for name in AUTOMATIC_DEVICES}
        return {
            "states": states, "logs": logs, "products": PRODUCTS, "device_ids": DEVICES,
            "automatic_logs": automatic_logs,
        }

    def feed(self, stream: str, after: int) -> dict:
        start = after if stream == self.stream_id else 0
        with closing(self.connect()) as db:
            rows = db.execute(
                "SELECT cursor, event FROM events WHERE cursor > ? ORDER BY cursor LIMIT 100",
                (start,),
            ).fetchall()
        return {
            "stream_id": self.stream_id,
            "next_cursor": rows[-1][0] if rows else start,
            "events": [json.loads(event) for _, event in rows],
        }


def automatic_log_options(name: str, state: dict) -> list[tuple[str, str]]:
    options = [("heartbeat", "Device is online.")]
    if name == "gograb":
        options.extend([
            ("inventory_checked", f"Inventory checked: {sum(state['stock'].values())} items in stock."),
            ("payment_status_checked", f"Payment terminal online. Rs {state['credit']} credit available."),
        ])
    else:
        options.extend([
            ("supplies_checked", f"Supplies checked: {state['water']} ml water, {state['beans']} g beans."),
            ("brewer_status_checked", f"Brewer online. Selected recipe: {state['recipe']}."),
        ])
    return options


def make_handler(journal: Journal, token: str):
    class Handler(BaseHTTPRequestHandler):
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
            if url.path in STATIC:
                name, content_type = STATIC[url.path]
                self.respond(HTTPStatus.OK, (ASSETS / name).read_bytes(), content_type)
            elif url.path == "/api/state":
                self.respond(HTTPStatus.OK, journal.snapshot())
            elif url.path == "/api/feed":
                provided = self.headers.get("Authorization", "")
                if not hmac.compare_digest(provided.encode(), f"Bearer {token}".encode()):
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
            if self.path != "/api/action":
                self.respond(HTTPStatus.NOT_FOUND, {"error": "Unknown route."})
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--db", type=Path, default=Path("device-journal.sqlite3"))
    args = parser.parse_args()
    token = os.environ.get("IOT_DEVICE_FEED_TOKEN", "")
    if len(token) < 16 or not token.isascii() or any(char.isspace() for char in token):
        parser.error("Set IOT_DEVICE_FEED_TOKEN to an ASCII token of at least 16 characters.")
    journal = Journal(args.db.resolve())
    try:
        with DeviceServer((args.host, args.port), journal, token) as server:
            print(f"Devices and live journal: http://{args.host}:{server.server_port}/", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except OSError as error:
        parser.exit(1, f"Could not start the device lab: {error}\n")


if __name__ == "__main__":
    main()

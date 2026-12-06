"""Start the IDS dashboard, optionally with the virtual device lab."""

from __future__ import annotations

import argparse
import getpass
import os
import secrets
import shutil
import subprocess
import sys
import venv
import webbrowser
from pathlib import Path
from threading import Event, Thread
from urllib.request import ProxyHandler, build_opener
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
LOCAL_HOST = "127.0.0.1"


def port_number(value: str) -> int:
    try:
        port = int(value)
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("Use a port number between 1 and 65535.")
    return port


def device_url(value: str) -> str:
    url = urlsplit(value)
    if (
        url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
        or url.path not in {"", "/"} or url.query or url.fragment
    ):
        raise argparse.ArgumentTypeError("Use a device server URL such as http://192.168.56.15:8766.")
    try:
        url.port
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error
    return value.rstrip("/")


def prepare_backend() -> Path:
    environment = ROOT / ".venv"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        print("Creating the Python environment…", flush=True)
        venv.create(environment, with_pip=True)
    probe = subprocess.run(
        [python, "-c", "import iot_ai_ids, dotenv, duckdb, fastapi, multipart, pandas, sklearn, uvicorn, yaml"],
        cwd=ROOT, capture_output=True,
    )
    if probe.returncode:
        print("Installing the IDS backend…", flush=True)
        subprocess.run([python, "-m", "pip", "install", "-e", "."], cwd=ROOT, check=True)
    return python


def prepare_frontend() -> None:
    built_index = FRONTEND / "dist/index.html"
    lockfile = FRONTEND / "package-lock.json"
    has_build = built_index.is_file() and (FRONTEND / "dist/assets").is_dir()
    if has_build and not lockfile.is_file():
        return  # The Kali launcher ships a prebuilt dashboard.
    inputs = [lockfile, FRONTEND / "index.html", FRONTEND / "vite.config.js"]
    inputs.extend(path for path in (FRONTEND / "src").rglob("*") if path.is_file())
    if (
        has_build
        and all(path.stat().st_mtime_ns <= built_index.stat().st_mtime_ns for path in inputs)
    ):
        return

    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if npm is None:
        raise RuntimeError("Install Node.js 22.12+ and npm to build the dashboard.")
    installed_lock = FRONTEND / "node_modules/.package-lock.json"
    if not installed_lock.is_file() or installed_lock.stat().st_mtime_ns < lockfile.stat().st_mtime_ns:
        print("Installing dashboard dependencies…", flush=True)
        subprocess.run([npm, "ci"], cwd=FRONTEND, check=True)
    subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True)


def open_browser_when_ready(dashboard_url: str, device_url: str | None, stop: Event) -> None:
    opener = build_opener(ProxyHandler({}))
    while not stop.is_set():
        try:
            with opener.open(f"{dashboard_url}api/health", timeout=1):
                break
        except OSError:
            stop.wait(0.5)
    if not stop.is_set():
        webbrowser.open_new_tab(dashboard_url)
        if device_url:
            webbrowser.open_new_tab(f"{device_url}/")


def run_dashboard(
    python: Path, port: int, environment: dict[str, str], *, open_browser: bool = False,
) -> int:
    dashboard_url = f"http://{LOCAL_HOST}:{port}/"
    print(f"IDS dashboard: {dashboard_url}", flush=True)
    stop = Event()
    if open_browser:
        Thread(target=open_browser_when_ready, args=(
            dashboard_url, environment.get("IOT_DEVICE_FEED_URL"), stop,
        ), daemon=True).start()
    try:
        return subprocess.run(
            [python, "-m", "uvicorn", "iot_ai_ids.api:app", "--host", LOCAL_HOST, "--port", str(port)],
            cwd=ROOT, env=environment,
        ).returncode
    finally:
        stop.set()


def main() -> int:
    if sys.version_info < (3, 11):
        raise SystemExit("Python 3.11 or newer is required.")
    from scripts.device_lab.server import Journal, device_listeners, private_device_address, serving

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", choices=("dashboard", "lab"), default="dashboard")
    parser.add_argument("--port", type=port_number, default=8000, help="Dashboard port")
    parser.add_argument("--device-port", type=port_number, default=8766, help="Local device console port")
    parser.add_argument("--device-url", type=device_url, help="Use a device console on a separate lab machine")
    parser.add_argument("--device-feed-bind", type=private_device_address, help="Also serve the authenticated device feed on this private adapter")
    parser.add_argument("--open-browser", action="store_true", help="Open the dashboard and device console once ready")
    args = parser.parse_args()
    if args.mode != "lab" and args.device_url:
        parser.error("Use lab mode with --device-url.")
    if args.device_feed_bind and (args.mode != "lab" or args.device_url):
        parser.error("Use --device-feed-bind with a local device lab.")
    if args.mode == "lab" and not args.device_url and args.port == args.device_port:
        parser.error("Choose different ports for the dashboard and the device console.")

    try:
        environment = os.environ.copy()
        if args.mode == "lab":
            environment["IOT_IDS_DATABASE_PATH"] = str(ROOT / "data/device-simulation.duckdb")
            environment["IOT_DEVICE_FEED_SOURCE"] = "Virtual device lab"
            if args.device_url:
                token = environment.get("IOT_DEVICE_FEED_TOKEN") or getpass.getpass("Device feed token: ")
                if len(token) < 16 or not token.isascii() or any(char.isspace() for char in token):
                    parser.error("Use the device server's ASCII token of at least 16 characters.")
                environment["IOT_DEVICE_FEED_TOKEN"] = token
                environment["IOT_DEVICE_FEED_URL"] = args.device_url

        python = prepare_backend()
        prepare_frontend()
        if args.mode == "dashboard" or args.device_url:
            return run_dashboard(python, args.port, environment, open_browser=args.open_browser)

        journal = Journal(ROOT / "data/raw/device-simulation.sqlite3")
        token = environment.get("IOT_DEVICE_FEED_TOKEN", "") if args.device_feed_bind else secrets.token_urlsafe(32)
        if len(token) < 16 or not token.isascii() or any(char.isspace() for char in token):
            parser.error("Set IOT_DEVICE_FEED_TOKEN to an ASCII token of at least 16 characters.")
        with device_listeners(LOCAL_HOST, args.device_port, journal, token, feed_bind=args.device_feed_bind) as server, serving(server):
            url = f"http://{LOCAL_HOST}:{server.server_port}"
            environment["IOT_DEVICE_FEED_URL"] = url
            environment["IOT_DEVICE_FEED_TOKEN"] = token
            print(f"Virtual device console: {url}/", flush=True)
            return run_dashboard(python, args.port, environment, open_browser=args.open_browser)
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Could not start IoT AI IDS: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())

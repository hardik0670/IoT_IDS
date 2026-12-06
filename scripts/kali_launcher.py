"""Export and start the Kali device console."""

from __future__ import annotations

import argparse
import hashlib
import os
import secrets
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

DEVICE_PORT = 8770
SUPPORT_DIR = ".iot-ids-launcher"
SHARED_FOLDER = "/media/sf_SharedToKali/MajorProject-DeviceLab"


def export_launcher(destination: Path) -> None:
    project = Path(__file__).resolve().parents[1]
    support = destination / SUPPORT_DIR
    support.mkdir(parents=True, exist_ok=True)
    with ZipFile(support / "lab.zip", "w", ZIP_DEFLATED) as bundle:
        for name in ("server.py", "index.html", "app.js", "style.css"):
            path = project / "scripts/device_lab" / name
            bundle.write(path, path.relative_to(project))
    shutil.copyfile(__file__, support / "start.py")
    (destination / "Open IoT Machines.desktop").write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Open IoT Machines\n"
        "Comment=Start GoGrab, Coffee Station, and Smart Home Hub inside Kali\n"
        f'Exec=/usr/bin/python3 "{SHARED_FOLDER}/{SUPPORT_DIR}/start.py"\n'
        "Icon=network-workgroup\n"
        "Terminal=true\n",
        encoding="utf-8", newline="\n",
    )


def install_bundle(bundle: Path, install_dir: Path) -> None:
    with bundle.open("rb") as source:
        fingerprint = hashlib.file_digest(source, "sha256").hexdigest()
    installed = install_dir / ".bundle-sha256"
    if installed.is_file() and installed.read_text(encoding="ascii") == fingerprint:
        return
    print("Updating the IoT device console in your Kali home directory…", flush=True)
    with ZipFile(bundle) as archive:
        for entry in archive.infolist():
            target = (install_dir / entry.filename).resolve()
            if not target.is_relative_to(install_dir):
                raise ValueError("Unexpected path in the device console bundle.")
        archive.extractall(install_dir)
    installed.write_text(fingerprint, encoding="ascii")


def launch_kali() -> int:
    import fcntl

    if sys.version_info < (3, 11):
        raise RuntimeError("The IoT device console requires Python 3.11 or newer.")
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    install_dir = (data_home / "iot-ids-presentation").resolve()
    install_dir.mkdir(parents=True, exist_ok=True)
    with (install_dir / ".launch-lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("The IoT device console is already starting or running.", flush=True)
            webbrowser.open_new_tab(f"http://127.0.0.1:{DEVICE_PORT}/")
            return 0

        install_bundle(Path(__file__).with_name("lab.zip"), install_dir)
        journal = install_dir / "data/raw/device-simulation.sqlite3"
        command = [
            sys.executable, str(install_dir / "scripts/device_lab/server.py"),
            "--db", str(journal), "--port", str(DEVICE_PORT), "--open-browser",
        ]
        environment = os.environ.copy()
        share = Path(__file__).resolve().parent.parent
        forward_address = share / ".iot-device-forward-address"
        if forward_address.is_file():
            address = forward_address.read_text(encoding="ascii").strip()
            environment["IOT_DEVICE_FEED_TOKEN"] = (share / ".iot-device-feed-token").read_text(encoding="ascii").strip()
            command.extend(["--feed-bind", address])
        else:
            environment["IOT_DEVICE_FEED_TOKEN"] = secrets.token_urlsafe(32)
        return subprocess.run(command, cwd=install_dir, env=environment).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="Write the desktop shortcut and its bundled lab")
    args = parser.parse_args()
    if args.export:
        export_launcher(args.export)
        return 0
    if not sys.platform.startswith("linux"):
        parser.error("Open this launcher inside Kali Linux.")
    try:
        status = launch_kali()
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, RuntimeError, BadZipFile, subprocess.CalledProcessError) as error:
        print(f"Could not start the IoT device console: {error}", file=sys.stderr)
        status = 1
    if status and sys.stdin.isatty():
        input("Press Enter to close this window.")
    return status


if __name__ == "__main__":
    raise SystemExit(main())

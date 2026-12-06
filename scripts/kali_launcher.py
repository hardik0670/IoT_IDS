"""Export and start the one-click Kali presentation lab."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

DASHBOARD_PORT = 8015
DEVICE_PORT = 8770
SUPPORT_DIR = ".iot-ids-launcher"
SHARED_FOLDER = "/media/sf_SharedToKali/MajorProject-DeviceLab"


def export_launcher(destination: Path) -> None:
    project = Path(__file__).resolve().parents[1]
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise RuntimeError("Node.js and npm are needed to build the launcher bundle.")
    subprocess.run([npm, "--prefix", "frontend", "run", "build"], cwd=project, check=True)

    support = destination / SUPPORT_DIR
    support.mkdir(parents=True, exist_ok=True)
    sources = [project / name for name in ("run.py", "pyproject.toml", "README.md")]
    sources.extend((project / "src/iot_ai_ids").rglob("*.py"))
    sources.extend((project / "rules").glob("*.yml"))
    sources.extend(project / "scripts/device_lab" / name for name in (
        "server.py", "index.html", "app.js", "style.css",
    ))
    sources.extend(path for path in (project / "frontend/dist").rglob("*") if path.is_file())
    with ZipFile(support / "lab.zip", "w", ZIP_DEFLATED) as bundle:
        for path in sources:
            bundle.write(path, path.relative_to(project))
    shutil.copyfile(__file__, support / "start.py")
    (destination / "Open IoT IDS Lab.desktop").write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Open IoT IDS Lab\n"
        "Comment=Start the IDS dashboard and GoGrab inside Kali\n"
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
    print("Installing the updated IoT IDS lab in your Kali home directory…", flush=True)
    with ZipFile(bundle) as archive:
        for entry in archive.infolist():
            target = (install_dir / entry.filename).resolve()
            if not target.is_relative_to(install_dir):
                raise ValueError("Unexpected path in the IoT IDS bundle.")
        archive.extractall(install_dir)
    installed.write_text(fingerprint, encoding="ascii")


def launch_kali() -> int:
    import fcntl

    if sys.version_info < (3, 11):
        raise RuntimeError("The IoT IDS lab requires Python 3.11 or newer.")
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    install_dir = (data_home / "iot-ids-presentation").resolve()
    install_dir.mkdir(parents=True, exist_ok=True)
    with (install_dir / ".launch-lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("The IoT IDS lab is already starting or running.", flush=True)
            webbrowser.open_new_tab(f"http://127.0.0.1:{DASHBOARD_PORT}/")
            return 0

        install_bundle(Path(__file__).with_name("lab.zip"), install_dir)
        if not (install_dir / ".venv/bin/python").is_file() and importlib.util.find_spec("ensurepip") is None:
            print("Installing Kali's Python virtual environment support. Enter your Kali password if prompted.", flush=True)
            subprocess.run(["sudo", "apt-get", "install", "-y", "python3-venv"], check=True)

        return subprocess.run([
            sys.executable, str(install_dir / "run.py"), "lab",
            "--port", str(DASHBOARD_PORT), "--device-port", str(DEVICE_PORT), "--open-browser",
        ], cwd=install_dir).returncode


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
        print(f"Could not start the IoT IDS lab: {error}", file=sys.stderr)
        status = 1
    if status and sys.stdin.isatty():
        input("Press Enter to close this window.")
    return status


if __name__ == "__main__":
    raise SystemExit(main())

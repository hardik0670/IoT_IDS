from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from .config import Settings, get_settings
from .detection.botnet import load_botnet_bundle, scan_botnet_frame, train_n_baiot_directory
from .domain import stable_id
from .lab import run_lab
from .pipeline import run_pipeline
from .sample_data import ensure_sample_dataset
from .storage import Database
from .unsw_nb15 import prepare_unsw_nb15


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="iot-ai-ids", description="IoT AI IDS local IDS/SIEM tools")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init", help="Create local directories and database tables")
    sample = subparsers.add_parser("sample", help="Generate the deterministic IoT sample dataset")
    sample.add_argument("--overwrite", action="store_true")

    demo = subparsers.add_parser(
        "demo", help="Build sample telemetry and models in output/lab/baseline-demo"
    )
    demo.add_argument("--no-retrain", action="store_true")

    lab = subparsers.add_parser(
        "lab-demo", help="Replay offline attack fixtures in a fresh, isolated lab directory"
    )
    lab.add_argument("--output", type=Path, help="New directory; existing paths are refused")
    lab.add_argument("--seed", type=int, default=42)

    run = subparsers.add_parser("run", help="Import network CSV/TSV or device JSON Lines logs")
    run.add_argument("input", type=Path)
    run.add_argument("--source-name")
    run.add_argument("--limit", type=int)
    run.add_argument("--retrain", action="store_true")

    unsw = subparsers.add_parser(
        "unsw-prepare",
        help="Create a headered, class-aware sample from the raw UNSW-NB15 CSV files",
    )
    unsw.add_argument("input", type=Path, help="Directory containing the UNSW-NB15 CSV files")
    unsw.add_argument("--output", type=Path)
    unsw.add_argument("--rows-per-attack", type=int, default=3000)
    unsw.add_argument("--benign-rows", type=int, default=24000)
    unsw.add_argument("--seed", type=int, default=42)

    botnet_train = subparsers.add_parser(
        "botnet-train", help="Train the dedicated N-BaIoT multiclass botnet detector"
    )
    botnet_train.add_argument("input", type=Path, help="Directory containing N-BaIoT CSV files")
    botnet_train.add_argument("--rows-per-file", type=int, default=1000)
    botnet_train.add_argument("--chunk-size", type=int, default=50000)
    botnet_train.add_argument("--test-devices", nargs="+", default=["8", "9"])
    botnet_train.add_argument("--trees", type=int, default=160)

    botnet_scan = subparsers.add_parser(
        "botnet-scan", help="Scan an N-BaIoT-compatible feature CSV with the botnet detector"
    )
    botnet_scan.add_argument("input", type=Path)
    botnet_scan.add_argument("--limit", type=int, default=10000)
    botnet_scan.add_argument("--threshold", type=float, default=0.5)
    botnet_scan.add_argument("--store-limit", type=int, default=5000)

    subparsers.add_parser("status", help="Show stored record counts")
    subparsers.add_parser("reset", help="Delete local database rows; keeps source files and models")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    if args.command == "lab-demo":
        output = args.output or settings.project_root / "output/lab" / datetime.now(
            UTC
        ).strftime("%Y%m%dT%H%M%S%fZ")
        print(json.dumps(run_lab(settings, output, seed=args.seed), indent=2))
        return 0
    settings.ensure_directories()
    if args.command == "sample":
        path = ensure_sample_dataset(settings.sample_path, overwrite=args.overwrite)
        print(f"Sample dataset ready: {path}")
        return 0
    if args.command == "demo":
        demo_settings = Settings(
            project_root=settings.project_root / "output/lab/baseline-demo",
            rules_path=settings.rules_path,
            device_rules_path=settings.device_rules_path,
        )
        demo_settings.ensure_directories()
        path = ensure_sample_dataset(settings.sample_path)
        result = run_pipeline(
            demo_settings, path, collection_mode="simulation", retrain=not args.no_retrain
        )
        print(json.dumps(result.to_dict(), indent=2))
        return 0
    if args.command == "unsw-prepare":
        manifest = prepare_unsw_nb15(
            args.input,
            args.output or settings.project_root / "data/raw/unsw_nb15_balanced.csv",
            rows_per_attack=args.rows_per_attack,
            benign_rows=args.benign_rows,
            seed=args.seed,
        )
        print(json.dumps(manifest, indent=2))
        return 0

    database = Database(settings.database_path)
    database.initialize()

    if args.command == "init":
        print(f"Initialized IoT AI IDS at {settings.project_root}")
        return 0
    if args.command == "run":
        result = run_pipeline(
            settings,
            args.input,
            source_name=args.source_name,
            limit=args.limit,
            retrain=args.retrain,
        )
        print(json.dumps(result.to_dict(), indent=2))
        return 0
    if args.command == "botnet-train":
        bundle, metrics = train_n_baiot_directory(
            args.input,
            test_devices=args.test_devices,
            rows_per_file=args.rows_per_file,
            chunk_size=args.chunk_size,
            model_path=settings.botnet_model_path,
            metrics_path=settings.botnet_metrics_path,
            n_estimators=args.trees,
            progress=lambda current, total, source: print(
                f"[{current:02d}/{total:02d}] Sampling {source.path.name}", flush=True
            ),
        )
        database.insert_model_run(
            {
                "run_id": stable_id("model-run", "n-baiot", bundle.trained_at),
                "trained_at": pd.Timestamp(bundle.trained_at),
                "model_version": f"n-baiot-{bundle.model_version}",
                "training_rows": metrics["final_fit_rows"],
                "feature_count": metrics["feature_count"],
                "metrics_json": metrics,
            }
        )
        print(json.dumps(metrics, indent=2, default=str))
        return 0
    if args.command == "botnet-scan":
        if not Path(settings.botnet_model_path).exists():
            raise FileNotFoundError(
                "N-BaIoT botnet model not found. Run the botnet-train command first."
            )
        frame = pd.read_csv(args.input, nrows=args.limit, low_memory=False)
        bundle = load_botnet_bundle(settings.botnet_model_path)
        detections, summary = scan_botnet_frame(
            bundle,
            frame,
            source_file=args.input.name,
            threshold=args.threshold,
            store_limit=args.store_limit,
        )
        database.upsert_botnet_detections(detections)
        print(json.dumps(summary, indent=2, default=str))
        return 0
    if args.command == "status":
        counts = {
            table: int(database.scalar(f"SELECT COUNT(*) FROM {table}") or 0)
            for table in (
                "assets",
                "events",
                "alerts",
                "incidents",
                "actions",
                "model_runs",
                "botnet_detections",
            )
        }
        print(json.dumps(counts, indent=2))
        return 0
    if args.command == "reset":
        database.clear_all()
        print("Local IoT AI IDS database rows removed. Models and source files were preserved.")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

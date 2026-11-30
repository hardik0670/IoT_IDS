from __future__ import annotations

import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

RAW_FILE_PATTERN = "UNSW-NB15_[1-4].csv"
FEATURE_FILE = "NUSW-NB15_features.csv"


def prepare_unsw_nb15(
    source_dir: str | Path,
    output_path: str | Path,
    *,
    rows_per_attack: int = 3000,
    benign_rows: int = 24000,
    seed: int = 42,
) -> dict[str, Any]:
    """Create a headered, class-aware sample from the four raw UNSW-NB15 CSV parts.

    Sampling is streaming and bounded in memory. Source files are never modified.
    """
    source = Path(source_dir).resolve()
    output = Path(output_path).resolve()
    if rows_per_attack < 1 or benign_rows < 1:
        raise ValueError("Sample sizes must be positive")

    feature_path = source / FEATURE_FILE
    if not feature_path.exists():
        raise FileNotFoundError(f"Feature schema not found: {feature_path}")
    raw_paths = sorted(source.glob(RAW_FILE_PATTERN))
    if len(raw_paths) != 4:
        raise FileNotFoundError(
            f"Expected four files matching {RAW_FILE_PATTERN} in {source}; found {len(raw_paths)}"
        )

    headers = _read_headers(feature_path)
    attack_index = headers.index("attack_cat")
    label_index = headers.index("label")
    source_packets_index = headers.index("spkts")
    destination_packets_index = headers.index("dpkts")
    timestamp_index = headers.index("stime")
    source_ip_index = headers.index("srcip")

    rng = random.Random(seed)
    seen: Counter[str] = Counter()
    sampled: dict[str, list[list[str]]] = defaultdict(list)
    source_rows: dict[str, int] = {}

    for raw_path in raw_paths:
        file_rows = 0
        with raw_path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row_number, row in enumerate(csv.reader(handle), start=1):
                file_rows += 1
                if len(row) != len(headers):
                    raise ValueError(
                        f"{raw_path.name}:{row_number} has {len(row)} columns; "
                        f"expected {len(headers)}"
                    )
                category = _category(row[attack_index], row[label_index])
                row[attack_index] = category
                limit = benign_rows if category == "Normal" else rows_per_attack
                seen[category] += 1
                bucket = sampled[category]
                if len(bucket) < limit:
                    bucket.append(row)
                else:
                    replacement = rng.randrange(seen[category])
                    if replacement < limit:
                        bucket[replacement] = row
        source_rows[raw_path.name] = file_rows

    selected = [row for bucket in sampled.values() for row in bucket]
    selected.sort(key=lambda row: (_number(row[timestamp_index]), row[source_ip_index]))
    output.parent.mkdir(parents=True, exist_ok=True)
    output_headers = headers + ["packets", "device_id"]
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(output_headers)
        for row in selected:
            packets = _integer(row[source_packets_index]) + _integer(
                row[destination_packets_index]
            )
            writer.writerow(row + [packets, f"unsw-{row[source_ip_index]}"])

    manifest = {
        "dataset": "UNSW-NB15",
        "source_directory": str(source),
        "output_path": str(output),
        "seed": seed,
        "rows_per_attack": rows_per_attack,
        "benign_rows_requested": benign_rows,
        "source_rows": source_rows,
        "source_class_counts": dict(sorted(seen.items())),
        "sample_class_counts": dict(
            sorted((category, len(rows)) for category, rows in sampled.items())
        ),
        "output_rows": len(selected),
    }
    manifest_path = output.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    manifest["manifest_path"] = str(manifest_path)
    return manifest


def _read_headers(path: Path) -> list[str]:
    # The official feature description contains Windows-1252 punctuation.
    with path.open("r", encoding="cp1252", newline="") as handle:
        reader = csv.DictReader(handle)
        names = [str(row.get("Name", "")).strip().lower().replace(" ", "") for row in reader]
    if not names or any(not name for name in names):
        raise ValueError(f"Could not read a complete feature schema from {path}")
    return names


def _category(value: str, label: str) -> str:
    if str(label).strip() in {"0", "0.0"}:
        return "Normal"
    token = str(value).strip() or "Unspecified"
    return "Backdoor" if token.lower() == "backdoors" else token


def _integer(value: str) -> int:
    try:
        return max(0, round(float(value)))
    except (TypeError, ValueError):
        return 0


def _number(value: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0

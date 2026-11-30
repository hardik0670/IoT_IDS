from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline

from ..domain import stable_id, utc_now

MODEL_VERSION = "0.1.0"
N_BAIOT_FILE_PATTERN = re.compile(
    r"^(?P<device>\d+)\.(?P<family>benign|gafgyt|mirai)"
    r"(?:\.(?P<attack>[a-z0-9_-]+))?\.csv$",
    re.IGNORECASE,
)
METADATA_FILENAMES = {"data_summary.csv", "device_info.csv", "features.csv"}


@dataclass(frozen=True)
class NBaIoTSource:
    path: Path
    device_id: str
    device_name: str
    target_label: str
    botnet_family: str
    attack_type: str


@dataclass
class BotnetModelBundle:
    feature_columns: list[str]
    pipeline: Pipeline
    trained_at: str
    model_version: str = MODEL_VERSION

    def predict(self, frame: pd.DataFrame) -> pd.DataFrame:
        features = prepare_feature_frame(frame, self.feature_columns)
        predicted = self.pipeline.predict(features).astype(str)
        probabilities = self.pipeline.predict_proba(features)
        classifier: RandomForestClassifier = self.pipeline.named_steps["classifier"]
        classes = classifier.classes_.astype(str)
        confidence = probabilities.max(axis=1)
        benign_indices = np.flatnonzero(classes == "benign")
        if len(benign_indices) == 1:
            botnet_probability = 1.0 - probabilities[:, benign_indices[0]]
        else:
            botnet_probability = np.ones(len(frame), dtype=float)
        return pd.DataFrame(
            {
                "predicted_label": predicted,
                "predicted_family": [label_family(value) for value in predicted],
                "botnet_probability": np.clip(botnet_probability, 0, 1),
                "confidence": np.clip(confidence, 0, 1),
            },
            index=frame.index,
        )

    def feature_importance(self, limit: int = 20) -> list[dict[str, object]]:
        classifier: RandomForestClassifier = self.pipeline.named_steps["classifier"]
        ranked = sorted(
            zip(self.feature_columns, classifier.feature_importances_, strict=True),
            key=lambda item: item[1],
            reverse=True,
        )
        return [
            {"feature": feature, "importance": round(float(importance), 8)}
            for feature, importance in ranked[:limit]
        ]

    def save(self, path: str | Path) -> None:
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, output)


def parse_n_baiot_filename(
    path: str | Path,
    *,
    device_names: dict[str, str] | None = None,
) -> NBaIoTSource | None:
    source_path = Path(path)
    match = N_BAIOT_FILE_PATTERN.fullmatch(source_path.name)
    if not match:
        return None
    device_number = match.group("device")
    family = match.group("family").lower()
    attack = (match.group("attack") or "benign").lower().replace("-", "_")
    target_label = "benign" if family == "benign" else f"{family}_{attack}"
    names = device_names or {}
    return NBaIoTSource(
        path=source_path,
        device_id=f"n-baiot-{device_number}",
        device_name=names.get(device_number, f"N-BaIoT device {device_number}"),
        target_label=target_label,
        botnet_family=family,
        attack_type=attack,
    )


def discover_n_baiot_sources(dataset_dir: str | Path) -> list[NBaIoTSource]:
    directory = Path(dataset_dir)
    if not directory.is_dir():
        raise ValueError(f"N-BaIoT directory not found: {directory}")
    device_names = load_device_names(directory / "device_info.csv")
    sources = [
        source
        for path in sorted(directory.glob("*.csv"))
        if path.name.lower() not in METADATA_FILENAMES
        if (source := parse_n_baiot_filename(path, device_names=device_names)) is not None
    ]
    if not sources:
        raise ValueError(f"No N-BaIoT data files found in {directory}")
    return sources


def load_device_names(path: str | Path) -> dict[str, str]:
    source = Path(path)
    if not source.exists():
        return {}
    frame = pd.read_csv(source)
    if not {"DeviceID", "DeviceName"}.issubset(frame.columns):
        return {}
    return {
        str(row.DeviceID): str(row.DeviceName).replace("_", " ")
        for row in frame.itertuples(index=False)
    }


def load_n_baiot_training_data(
    dataset_dir: str | Path,
    *,
    rows_per_file: int = 1_000,
    chunk_size: int = 50_000,
    random_state: int = 42,
    progress: Callable[[int, int, NBaIoTSource], None] | None = None,
) -> tuple[pd.DataFrame, list[str], dict[str, int]]:
    if rows_per_file <= 0:
        raise ValueError("rows_per_file must be positive")
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    sources = discover_n_baiot_sources(dataset_dir)
    expected_columns: list[str] | None = None
    sampled: list[pd.DataFrame] = []
    total_source_rows = 0
    for position, source in enumerate(sources, start=1):
        if progress:
            progress(position, len(sources), source)
        file_sample, file_rows = _uniform_sample_csv(
            source.path,
            sample_size=rows_per_file,
            chunk_size=chunk_size,
            random_state=random_state + position,
        )
        total_source_rows += file_rows
        columns = list(file_sample.columns)
        if expected_columns is None:
            expected_columns = columns
        elif columns != expected_columns:
            raise ValueError(
                f"Feature schema mismatch in {source.path.name}: expected "
                f"{len(expected_columns)} columns, found {len(columns)}"
            )
        file_sample["device_id"] = source.device_id
        file_sample["device_name"] = source.device_name
        file_sample["target_label"] = source.target_label
        file_sample["botnet_family"] = source.botnet_family
        file_sample["attack_type"] = source.attack_type
        file_sample["source_file"] = source.path.name
        sampled.append(file_sample)
    if expected_columns is None:
        raise ValueError("N-BaIoT dataset has no feature columns")
    frame = pd.concat(sampled, ignore_index=True)
    feature_columns = expected_columns
    before_deduplication = len(frame)
    frame = frame.drop_duplicates(subset=feature_columns + ["target_label"]).reset_index(drop=True)
    diagnostics = {
        "source_files": len(sources),
        "source_rows_scanned": total_source_rows,
        "sampled_rows_before_deduplication": before_deduplication,
        "duplicate_sample_rows_removed": before_deduplication - len(frame),
    }
    return frame, feature_columns, diagnostics


def train_botnet_bundle(
    frame: pd.DataFrame,
    feature_columns: Sequence[str],
    *,
    test_devices: Sequence[str],
    model_path: str | Path | None = None,
    metrics_path: str | Path | None = None,
    diagnostics: dict[str, int] | None = None,
    random_state: int = 42,
    n_estimators: int = 160,
) -> tuple[BotnetModelBundle, dict[str, Any]]:
    required_metadata = {"device_id", "target_label"}
    missing_metadata = sorted(required_metadata.difference(frame.columns))
    if missing_metadata:
        raise ValueError(f"Training frame is missing metadata: {', '.join(missing_metadata)}")
    normalized_test_devices = {
        value if str(value).startswith("n-baiot-") else f"n-baiot-{value}"
        for value in map(str, test_devices)
    }
    test_mask = frame["device_id"].astype(str).isin(normalized_test_devices)
    if not test_mask.any():
        raise ValueError(
            "None of the requested held-out devices exist in the sampled data: "
            + ", ".join(sorted(normalized_test_devices))
        )
    if test_mask.all():
        raise ValueError("At least one device must remain in the training partition")

    x = prepare_feature_frame(frame, feature_columns)
    y = frame["target_label"].astype(str)
    x_train, x_test = x.loc[~test_mask], x.loc[test_mask]
    y_train, y_test = y.loc[~test_mask], y.loc[test_mask]
    if y_train.nunique() < 2:
        raise ValueError("Botnet training requires benign and attack classes")

    evaluation_pipeline = _build_pipeline(random_state=random_state, n_estimators=n_estimators)
    evaluation_pipeline.fit(x_train, y_train)
    predicted = evaluation_pipeline.predict(x_test).astype(str)
    probabilities = evaluation_pipeline.predict_proba(x_test)
    evaluation_classifier: RandomForestClassifier = evaluation_pipeline.named_steps["classifier"]
    classes = evaluation_classifier.classes_.astype(str)
    benign_index = np.flatnonzero(classes == "benign")
    botnet_probability = (
        1.0 - probabilities[:, benign_index[0]]
        if len(benign_index) == 1
        else np.ones(len(x_test), dtype=float)
    )
    truth_binary = (y_test.to_numpy() != "benign").astype(int)
    predicted_binary = (predicted != "benign").astype(int)
    tn, fp, fn, tp = confusion_matrix(truth_binary, predicted_binary, labels=[0, 1]).ravel()
    labels = sorted(set(y.unique()).union(predicted.tolist()))
    trained_at = utc_now().isoformat(timespec="seconds")

    final_pipeline = _build_pipeline(random_state=random_state, n_estimators=n_estimators)
    final_pipeline.fit(x, y)
    bundle = BotnetModelBundle(
        feature_columns=list(feature_columns),
        pipeline=final_pipeline,
        trained_at=trained_at,
    )
    metrics: dict[str, Any] = {
        "model_kind": "n_baiot_botnet_multiclass",
        "model_version": MODEL_VERSION,
        "trained_at": trained_at,
        "training_rows": len(x_train),
        "test_rows": len(x_test),
        "final_fit_rows": len(x),
        "feature_count": len(feature_columns),
        "classes": labels,
        "train_devices": sorted(frame.loc[~test_mask, "device_id"].astype(str).unique().tolist()),
        "test_devices": sorted(frame.loc[test_mask, "device_id"].astype(str).unique().tolist()),
        "class_distribution": {
            str(key): int(value) for key, value in y.value_counts().sort_index().items()
        },
        "multiclass": {
            "accuracy": round(float(accuracy_score(y_test, predicted)), 4),
            "balanced_accuracy": round(float(balanced_accuracy_score(y_test, predicted)), 4),
            "macro_f1": round(
                float(f1_score(y_test, predicted, average="macro", zero_division=0)), 4
            ),
            "weighted_f1": round(
                float(f1_score(y_test, predicted, average="weighted", zero_division=0)), 4
            ),
            "labels": labels,
            "confusion_matrix": confusion_matrix(y_test, predicted, labels=labels).tolist(),
            "classification_report": classification_report(
                y_test,
                predicted,
                labels=labels,
                output_dict=True,
                zero_division=0,
            ),
        },
        "binary": {
            "precision": round(
                float(precision_score(truth_binary, predicted_binary, zero_division=0)), 4
            ),
            "recall": round(
                float(recall_score(truth_binary, predicted_binary, zero_division=0)), 4
            ),
            "f1": round(float(f1_score(truth_binary, predicted_binary, zero_division=0)), 4),
            "roc_auc": round(float(_safe_roc_auc(truth_binary, botnet_probability)), 4),
            "false_positive_rate": round(float(fp / max(fp + tn, 1)), 4),
            "confusion_matrix": [[int(tn), int(fp)], [int(fn), int(tp)]],
        },
        "top_features": bundle.feature_importance(),
        "sampling": diagnostics or {},
    }
    if model_path:
        bundle.save(model_path)
    if metrics_path:
        output = Path(metrics_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(metrics, indent=2, default=str), encoding="utf-8")
    return bundle, metrics


def train_n_baiot_directory(
    dataset_dir: str | Path,
    *,
    test_devices: Sequence[str] = ("8", "9"),
    rows_per_file: int = 1_000,
    chunk_size: int = 50_000,
    model_path: str | Path | None = None,
    metrics_path: str | Path | None = None,
    random_state: int = 42,
    n_estimators: int = 160,
    progress: Callable[[int, int, NBaIoTSource], None] | None = None,
) -> tuple[BotnetModelBundle, dict[str, Any]]:
    frame, feature_columns, diagnostics = load_n_baiot_training_data(
        dataset_dir,
        rows_per_file=rows_per_file,
        chunk_size=chunk_size,
        random_state=random_state,
        progress=progress,
    )
    return train_botnet_bundle(
        frame,
        feature_columns,
        test_devices=test_devices,
        model_path=model_path,
        metrics_path=metrics_path,
        diagnostics=diagnostics,
        random_state=random_state,
        n_estimators=n_estimators,
    )


def load_botnet_bundle(path: str | Path) -> BotnetModelBundle:
    bundle = joblib.load(Path(path))
    if not isinstance(bundle, BotnetModelBundle):
        raise TypeError("Model artifact is not an N-BaIoT botnet model bundle")
    return bundle


def scan_botnet_frame(
    bundle: BotnetModelBundle,
    frame: pd.DataFrame,
    *,
    source_file: str,
    threshold: float = 0.5,
    store_limit: int = 5_000,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    if not 0 <= threshold <= 1:
        raise ValueError("threshold must be between 0 and 1")
    predictions = bundle.predict(frame)
    source = parse_n_baiot_filename(source_file)
    truth = source.target_label if source else "unknown"
    device_id = source.device_id if source else "n-baiot-unknown"
    device_name = source.device_name if source else "Unknown N-BaIoT device"
    detected_at = utc_now()
    flagged = predictions[predictions["botnet_probability"] >= threshold].copy()
    flagged = flagged.sort_values("botnet_probability", ascending=False).head(store_limit)
    records: list[dict[str, object]] = []
    for index, row in flagged.iterrows():
        source_row = int(index) + 1 if isinstance(index, (int, np.integer)) else len(records) + 1
        records.append(
            {
                "detection_id": stable_id(
                    "botnet-detection", source_file, source_row, bundle.trained_at
                ),
                "detected_at": detected_at,
                "source_file": Path(source_file).name,
                "source_row": source_row,
                "device_id": device_id,
                "device_name": device_name,
                "ground_truth_label": truth,
                "predicted_label": str(row["predicted_label"]),
                "predicted_family": str(row["predicted_family"]),
                "botnet_probability": round(float(row["botnet_probability"]), 6),
                "confidence": round(float(row["confidence"]), 6),
                "status": "new",
                "evidence_json": {
                    "threshold": threshold,
                    "model_version": bundle.model_version,
                    "feature_count": len(bundle.feature_columns),
                },
            }
        )
    detections = pd.DataFrame(records)
    summary = {
        "source_file": Path(source_file).name,
        "rows_scanned": len(frame),
        "detections": int((predictions["botnet_probability"] >= threshold).sum()),
        "detections_stored": len(detections),
        "threshold": threshold,
        "predicted_labels": {
            str(key): int(value)
            for key, value in predictions["predicted_label"].value_counts().items()
        },
        "mean_botnet_probability": round(float(predictions["botnet_probability"].mean()), 6),
    }
    return detections, summary


def prepare_feature_frame(frame: pd.DataFrame, feature_columns: Sequence[str]) -> pd.DataFrame:
    missing = [column for column in feature_columns if column not in frame.columns]
    if missing:
        preview = ", ".join(missing[:8])
        suffix = "..." if len(missing) > 8 else ""
        raise ValueError(f"N-BaIoT input is missing required features: {preview}{suffix}")
    prepared = frame.loc[:, list(feature_columns)].apply(pd.to_numeric, errors="coerce")
    return prepared.replace([np.inf, -np.inf], np.nan)


def label_family(label: str) -> str:
    token = str(label).lower()
    if token == "benign":
        return "benign"
    return token.split("_", 1)[0]


def _uniform_sample_csv(
    path: Path,
    *,
    sample_size: int,
    chunk_size: int,
    random_state: int,
) -> tuple[pd.DataFrame, int]:
    rng = np.random.default_rng(random_state)
    reservoir: pd.DataFrame | None = None
    total_rows = 0
    for chunk in pd.read_csv(path, chunksize=chunk_size, low_memory=False):
        total_rows += len(chunk)
        chunk = chunk.copy()
        chunk["__sample_priority"] = rng.random(len(chunk))
        if reservoir is None:
            candidates = chunk
        else:
            candidates = pd.concat([reservoir, chunk], ignore_index=True)
        reservoir = candidates.nsmallest(min(sample_size, len(candidates)), "__sample_priority")
    if reservoir is None:
        raise ValueError(f"N-BaIoT file is empty: {path}")
    return reservoir.drop(columns="__sample_priority").reset_index(drop=True), total_rows


def _build_pipeline(*, random_state: int, n_estimators: int) -> Pipeline:
    return Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            (
                "classifier",
                RandomForestClassifier(
                    n_estimators=n_estimators,
                    max_depth=18,
                    min_samples_leaf=2,
                    class_weight="balanced_subsample",
                    random_state=random_state,
                    n_jobs=-1,
                ),
            ),
        ]
    )


def _safe_roc_auc(truth: np.ndarray, probability: np.ndarray) -> float:
    if len(np.unique(truth)) < 2:
        return 0.0
    return float(roc_auc_score(truth, probability))

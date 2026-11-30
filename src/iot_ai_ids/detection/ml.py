from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ..domain import stable_id, utc_now

NUMERIC_FEATURES = [
    "src_port",
    "dst_port",
    "duration",
    "packets",
    "bytes_in",
    "bytes_out",
]
CATEGORICAL_FEATURES = ["protocol", "service", "connection_state"]
FEATURE_COLUMNS = NUMERIC_FEATURES + CATEGORICAL_FEATURES


@dataclass
class IDSModelBundle:
    preprocessor: ColumnTransformer
    classifier: RandomForestClassifier
    anomaly_detector: IsolationForest
    anomaly_low: float
    anomaly_high: float
    attack_type_classifier: RandomForestClassifier | None
    trained_at: str
    model_version: str = "0.1.0"

    def predict(self, events: pd.DataFrame) -> pd.DataFrame:
        features = _feature_frame(events)
        transformed = self.preprocessor.transform(features)
        attack_probability = self.classifier.predict_proba(transformed)[:, 1]
        predicted = (attack_probability >= 0.5).astype(int)
        anomaly_raw = -self.anomaly_detector.decision_function(transformed)
        spread = max(self.anomaly_high - self.anomaly_low, 1e-9)
        anomaly_score = np.clip((anomaly_raw - self.anomaly_low) / spread, 0, 1)

        attack_types = np.full(len(events), "normal", dtype=object)
        if self.attack_type_classifier is not None and predicted.any():
            attack_types[predicted == 1] = self.attack_type_classifier.predict(
                transformed[predicted == 1]
            )
        else:
            attack_types[predicted == 1] = "attack"

        return pd.DataFrame(
            {
                "event_id": events["event_id"].values,
                "asset_id": events["asset_id"].values,
                "src_ip": events["src_ip"].values,
                "timestamp": pd.to_datetime(events["timestamp"]).values,
                "attack_probability": attack_probability,
                "anomaly_score": anomaly_score,
                "predicted_label": np.where(predicted == 1, "attack", "benign"),
                "predicted_attack_type": attack_types,
            }
        )

    def save(self, path: str | Path) -> None:
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, output)


def train_model_bundle(
    events: pd.DataFrame,
    *,
    model_path: str | Path | None = None,
    metrics_path: str | Path | None = None,
    random_state: int = 42,
) -> tuple[IDSModelBundle, dict[str, Any]]:
    labelled = events[events["ground_truth_label"].isin(["benign", "attack"])].copy()
    if labelled["ground_truth_label"].nunique() < 2:
        raise ValueError("Training requires both benign and attack-labelled records")

    x = _feature_frame(labelled)
    y = (labelled["ground_truth_label"] == "attack").astype(int)
    x_train, x_test, y_train, y_test, index_train, index_test = train_test_split(
        x,
        y,
        labelled.index,
        test_size=0.25,
        random_state=random_state,
        stratify=y,
    )

    preprocessor = _build_preprocessor()
    x_train_encoded = preprocessor.fit_transform(x_train)
    x_test_encoded = preprocessor.transform(x_test)

    classifier = RandomForestClassifier(
        n_estimators=180,
        max_depth=14,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=random_state,
        n_jobs=-1,
    )
    classifier.fit(x_train_encoded, y_train)
    predictions = classifier.predict(x_test_encoded)

    benign_mask = y_train.to_numpy() == 0
    benign_encoded = x_train_encoded[benign_mask]
    anomaly_detector = IsolationForest(
        n_estimators=160,
        contamination="auto",
        random_state=random_state,
        n_jobs=-1,
    )
    anomaly_detector.fit(benign_encoded)
    train_anomaly = -anomaly_detector.decision_function(benign_encoded)
    anomaly_low, anomaly_high = np.quantile(train_anomaly, [0.05, 0.98])

    attack_type_classifier: RandomForestClassifier | None = None
    attack_type_metrics: dict[str, Any] = {"available": False}
    attack_train_mask = y_train.to_numpy() == 1
    attack_labels = labelled.loc[index_train[attack_train_mask], "ground_truth_attack_type"].astype(
        str
    )
    if attack_labels.nunique() >= 2 and attack_labels.value_counts().min() >= 2:
        attack_type_classifier = RandomForestClassifier(
            n_estimators=140,
            max_depth=12,
            class_weight="balanced",
            random_state=random_state,
            n_jobs=-1,
        )
        attack_type_classifier.fit(x_train_encoded[attack_train_mask], attack_labels)
        attack_test_mask = y_test.to_numpy() == 1
        if attack_test_mask.any():
            type_truth = labelled.loc[
                index_test[attack_test_mask], "ground_truth_attack_type"
            ].astype(str)
            type_pred = attack_type_classifier.predict(x_test_encoded[attack_test_mask])
            attack_type_metrics = {
                "available": True,
                "macro_f1": round(
                    float(f1_score(type_truth, type_pred, average="macro", zero_division=0)), 4
                ),
                "classes": sorted(attack_labels.unique().tolist()),
            }

    tn, fp, fn, tp = confusion_matrix(y_test, predictions, labels=[0, 1]).ravel()
    metrics: dict[str, Any] = {
        "model_version": "0.1.0",
        "trained_at": utc_now().isoformat(timespec="seconds"),
        "training_rows": len(x_train),
        "test_rows": len(x_test),
        "feature_count": int(x_train_encoded.shape[1]),
        "accuracy": round(float(accuracy_score(y_test, predictions)), 4),
        "precision": round(float(precision_score(y_test, predictions, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, predictions, zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, predictions, zero_division=0)), 4),
        "false_positive_rate": round(float(fp / max(fp + tn, 1)), 4),
        "confusion_matrix": [[int(tn), int(fp)], [int(fn), int(tp)]],
        "classification_report": classification_report(
            y_test,
            predictions,
            target_names=["benign", "attack"],
            output_dict=True,
            zero_division=0,
        ),
        "attack_type": attack_type_metrics,
    }
    probabilities = classifier.predict_proba(x_test_encoded)[:, 1]
    metrics["threshold_comparison"] = []
    for threshold in (0.3, 0.5, 0.68, 0.8, 0.9):
        detected = probabilities >= threshold
        _, n_fp, n_fn, _ = confusion_matrix(y_test, detected, labels=[0, 1]).ravel()
        metrics["threshold_comparison"].append({
            "threshold": threshold,
            "precision": round(float(precision_score(y_test, detected, zero_division=0)), 4),
            "recall": round(float(recall_score(y_test, detected, zero_division=0)), 4),
            "false_positives": int(n_fp),
            "missed_attacks": int(n_fn),
        })
    bundle = IDSModelBundle(
        preprocessor=preprocessor,
        classifier=classifier,
        anomaly_detector=anomaly_detector,
        anomaly_low=float(anomaly_low),
        anomaly_high=float(anomaly_high),
        attack_type_classifier=attack_type_classifier,
        trained_at=metrics["trained_at"],
    )
    if model_path:
        bundle.save(model_path)
    if metrics_path:
        output = Path(metrics_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(metrics, indent=2, default=str), encoding="utf-8")
    return bundle, metrics


def load_model_bundle(path: str | Path) -> IDSModelBundle:
    bundle = joblib.load(Path(path))
    if not isinstance(bundle, IDSModelBundle):
        raise TypeError("Model artifact is not an IoT AI IDS model bundle")
    return bundle


def model_alerts(
    predictions: pd.DataFrame,
    *,
    classifier_threshold: float,
    anomaly_threshold: float,
) -> pd.DataFrame:
    alerts: list[dict[str, Any]] = []
    for row in predictions.itertuples(index=False):
        if row.attack_probability >= classifier_threshold:
            confidence = float(row.attack_probability)
            alerts.append(
                {
                    "alert_id": stable_id("alert", "random-forest", row.event_id),
                    "event_id": row.event_id,
                    "timestamp": row.timestamp,
                    "asset_id": row.asset_id,
                    "src_ip": row.src_ip,
                    "detector_type": "classifier",
                    "detector_name": "Random Forest attack classification",
                    "severity": _probability_severity(confidence),
                    "confidence": round(confidence, 4),
                    "risk_score": 0.0,
                    "explanation": (
                        f"The classifier assigned {confidence:.1%} attack probability "
                        f"and predicted {row.predicted_attack_type}."
                    ),
                    "status": "new",
                    "evidence_json": {
                        "attack_probability": round(confidence, 4),
                        "predicted_attack_type": row.predicted_attack_type,
                        "threshold": classifier_threshold,
                    },
                }
            )
        if row.anomaly_score >= anomaly_threshold:
            confidence = float(row.anomaly_score)
            alerts.append(
                {
                    "alert_id": stable_id("alert", "isolation-forest", row.event_id),
                    "event_id": row.event_id,
                    "timestamp": row.timestamp,
                    "asset_id": row.asset_id,
                    "src_ip": row.src_ip,
                    "detector_type": "anomaly",
                    "detector_name": "Isolation Forest anomaly",
                    "severity": _probability_severity(confidence),
                    "confidence": round(confidence, 4),
                    "risk_score": 0.0,
                    "explanation": f"Behavior deviated from the benign baseline with anomaly score {confidence:.2f}.",
                    "status": "new",
                    "evidence_json": {
                        "anomaly_score": round(confidence, 4),
                        "threshold": anomaly_threshold,
                    },
                }
            )
    return pd.DataFrame(alerts)


def _build_preprocessor() -> ColumnTransformer:
    numeric = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scale", StandardScaler()),
        ]
    )
    categorical = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        [
            ("numeric", numeric, NUMERIC_FEATURES),
            ("categorical", categorical, CATEGORICAL_FEATURES),
        ]
    )


def _feature_frame(events: pd.DataFrame) -> pd.DataFrame:
    frame = events.copy()
    for column in NUMERIC_FEATURES:
        frame[column] = pd.to_numeric(frame.get(column, 0), errors="coerce")
    for column in CATEGORICAL_FEATURES:
        frame[column] = frame.get(column, "unknown").fillna("unknown").astype(str)
    return frame[FEATURE_COLUMNS]


def _probability_severity(value: float) -> str:
    if value >= 0.90:
        return "critical"
    if value >= 0.80:
        return "high"
    if value >= 0.65:
        return "medium"
    return "low"

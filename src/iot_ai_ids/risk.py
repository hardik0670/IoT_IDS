from __future__ import annotations

import numpy as np
import pandas as pd


def calculate_risk(
    attack_probability: float,
    anomaly_score: float,
    rule_score: float,
) -> float:
    components = np.clip([attack_probability, anomaly_score, rule_score], 0, 1)
    return round(
        float(100 * (0.45 * components[0] + 0.30 * components[1] + 0.25 * components[2])), 2
    )


def attach_risk_scores(predictions: pd.DataFrame, rule_alerts: pd.DataFrame) -> pd.DataFrame:
    scored = predictions.copy()
    if rule_alerts.empty:
        rule_scores: dict[str, float] = {}
    else:
        rule_scores = rule_alerts.groupby("event_id")["rule_score"].max().to_dict()
    scored["rule_score"] = scored["event_id"].map(rule_scores).fillna(0.0)
    scored["risk_score"] = [
        calculate_risk(row.attack_probability, row.anomaly_score, row.rule_score)
        for row in scored.itertuples(index=False)
    ]
    return scored


def severity_from_risk(risk: float) -> str:
    if risk >= 80:
        return "critical"
    if risk >= 60:
        return "high"
    if risk >= 40:
        return "medium"
    return "low"

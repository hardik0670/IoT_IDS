from __future__ import annotations

from iot_ai_ids.response import recommend_response
from iot_ai_ids.risk import calculate_risk, severity_from_risk


def test_risk_formula_and_clamping() -> None:
    assert calculate_risk(1, 1, 1) == 100
    assert calculate_risk(0, 0, 0) == 0
    assert calculate_risk(2, -1, 0.5) == 57.5


def test_risk_maps_to_guarded_response() -> None:
    assert severity_from_risk(85) == "critical"
    recommendation = recommend_response(85)
    assert recommendation.action_type == "ISOLATE_DEVICE"
    assert recommendation.requires_approval is True

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any
from uuid import NAMESPACE_URL, uuid5


class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


SEVERITY_SCORES: dict[str, float] = {
    Severity.LOW.value: 0.25,
    Severity.MEDIUM.value: 0.50,
    Severity.HIGH.value: 0.75,
    Severity.CRITICAL.value: 1.00,
}

SEVERITY_RANK: dict[str, int] = {
    Severity.LOW.value: 1,
    Severity.MEDIUM.value: 2,
    Severity.HIGH.value: 3,
    Severity.CRITICAL.value: 4,
}


def utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def stable_id(kind: str, *parts: object) -> str:
    value = "|".join(str(part) for part in parts)
    return f"{kind}_{uuid5(NAMESPACE_URL, f'iot_ai_ids:{kind}:{value}').hex[:20]}"


@dataclass(frozen=True)
class Alert:
    alert_id: str
    event_id: str
    timestamp: datetime
    asset_id: str
    src_ip: str
    detector_type: str
    detector_name: str
    severity: str
    confidence: float
    risk_score: float
    explanation: str
    status: str = "new"
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_record(self) -> dict[str, Any]:
        record = asdict(self)
        record["evidence_json"] = record.pop("evidence")
        return record


@dataclass(frozen=True)
class ResponseRecommendation:
    action_type: str
    title: str
    reason: str
    requires_approval: bool = True

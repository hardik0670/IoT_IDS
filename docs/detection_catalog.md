# Detection catalog

## Rule detections

Rules are defined in `rules/network_rules.yml` and validated when loaded.

| ID | Detection | Type | Purpose |
|---|---|---|---|
| `IOT-NET-001` | High connection rate | Aggregate | Identify bursty behavior over 60 seconds |
| `IOT-NET-002` | Possible port sweep | Aggregate | Identify contact with many destination ports |
| `IOT-NET-003` | Abnormal outbound volume | Event | Identify unusually large outbound transfers |
| `IOT-NET-004` | Insecure remote-management service | Event | Identify Telnet traffic outside the baseline |

Thresholds are demonstration defaults. Final thresholds must be calibrated on the selected dataset and documented with false-positive tradeoffs.

## Learned detections

- Random Forest estimates binary attack probability.
- A secondary Random Forest predicts attack category when the training subset contains enough examples from at least two categories.
- Isolation Forest learns a benign baseline and returns a normalized anomaly score.

## Explainability contract

Every alert contains detector name, confidence, severity, risk, plain-language explanation, and machine-readable evidence. Every incident links back to its contributing alerts.


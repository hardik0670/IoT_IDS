# Offline attack simulation report

Synthetic flow replay; network packets sent: **0**.

| Scenario | Flows | Expected rule | Detected | Alerts |
| --- | ---: | --- | --- | ---: |
| Port sweep | 42 | IOT-NET-002 | True | 87 |
| Connection burst (synthetic, not a demonstrated DDoS) | 64 | IOT-NET-001 | False | 121 |
| Large outbound transfer | 10 | IOT-NET-003 | True | 20 |
| Rejected Telnet connections (not proof of failed authentication) | 24 | IOT-NET-004 | True | 72 |

Baseline: 620 flows, 117 alerts (all detectors; not unique events).

Total alerts: 417; correlated incidents: 21.

## Interpretation

- Synthetic fixtures demonstrate integration, not real-world detection accuracy.
- The lab model is trained on a split of this fixture; replay overlaps training data.
- Aggregate rules attach alerts to representative events; alert counts are not recall.
- No live capture, Kali execution, authentication testing, or blocking is performed.

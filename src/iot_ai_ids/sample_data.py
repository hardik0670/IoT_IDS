from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

DEVICES = [
    ("vending-01", "10.20.0.11"),
    ("vending-02", "10.20.0.12"),
    ("camera-01", "10.20.0.21"),
    ("sensor-01", "10.20.0.31"),
    ("iot-gateway-01", "10.20.0.1"),
]

SERVICES = {
    53: ("UDP", "dns"),
    80: ("TCP", "http"),
    123: ("UDP", "ntp"),
    443: ("TCP", "https"),
    1883: ("TCP", "mqtt"),
    8883: ("TCP", "mqtts"),
}


def generate_sample_dataset(rows: int = 760, seed: int = 42) -> pd.DataFrame:
    """Create deterministic IoT traffic with several visible attack scenarios."""
    rng = np.random.default_rng(seed)
    base = pd.Timestamp("2026-10-06 09:00:00")
    records: list[dict[str, object]] = []

    benign_rows = max(rows - 140, 200)
    destinations = ["10.20.1.10", "10.20.1.11", "8.8.8.8", "1.1.1.1", "203.0.113.10"]
    service_ports = list(SERVICES)
    for index in range(benign_rows):
        device_id, src_ip = DEVICES[index % len(DEVICES)]
        dst_port = int(rng.choice(service_ports, p=[0.10, 0.12, 0.08, 0.30, 0.25, 0.15]))
        protocol, service = SERVICES[dst_port]
        records.append(
            {
                "timestamp": base + timedelta(seconds=index * 6 + int(rng.integers(0, 4))),
                "device_id": device_id,
                "src_ip": src_ip,
                "src_port": int(rng.integers(20000, 65000)),
                "dst_ip": str(rng.choice(destinations)),
                "dst_port": dst_port,
                "protocol": protocol,
                "service": service,
                "duration": round(float(rng.uniform(0.02, 2.5)), 4),
                "packets": int(rng.integers(2, 28)),
                "bytes_in": int(rng.integers(100, 9000)),
                "bytes_out": int(rng.integers(80, 7000)),
                "connection_state": "SF",
                "label": 0,
                "attack_type": "normal",
            }
        )

    # A compromised vending machine rapidly scans many services.
    scan_start = base + timedelta(minutes=22)
    for index in range(42):
        records.append(
            {
                "timestamp": scan_start + timedelta(milliseconds=index * 900),
                "device_id": "vending-02",
                "src_ip": "10.20.0.12",
                "src_port": 41000 + index,
                "dst_ip": "10.20.0.200",
                "dst_port": 20 + index,
                "protocol": "TCP",
                "service": "unknown",
                "duration": 0.01,
                "packets": 2,
                "bytes_in": 0,
                "bytes_out": 64,
                "connection_state": "REJ",
                "label": 1,
                "attack_type": "scanning",
            }
        )

    # Burst traffic from a compromised camera.
    ddos_start = base + timedelta(minutes=38)
    for index in range(64):
        records.append(
            {
                "timestamp": ddos_start + timedelta(milliseconds=index * 500),
                "device_id": "camera-01",
                "src_ip": "10.20.0.21",
                "src_port": int(rng.integers(30000, 65000)),
                "dst_ip": "198.51.100.44",
                "dst_port": 443,
                "protocol": "TCP",
                "service": "https",
                "duration": round(float(rng.uniform(0.001, 0.04)), 4),
                "packets": int(rng.integers(40, 100)),
                "bytes_in": int(rng.integers(0, 300)),
                "bytes_out": int(rng.integers(20000, 80000)),
                "connection_state": "S0",
                "label": 1,
                "attack_type": "ddos",
            }
        )

    # Large outbound transfers from the payment-capable vending asset.
    exfil_start = base + timedelta(minutes=50)
    for index in range(10):
        records.append(
            {
                "timestamp": exfil_start + timedelta(seconds=index * 8),
                "device_id": "vending-01",
                "src_ip": "10.20.0.11",
                "src_port": 52000 + index,
                "dst_ip": "192.0.2.90",
                "dst_port": 8443,
                "protocol": "TCP",
                "service": "unknown",
                "duration": round(float(rng.uniform(4, 12)), 4),
                "packets": int(rng.integers(800, 1800)),
                "bytes_in": int(rng.integers(1000, 5000)),
                "bytes_out": int(rng.integers(750000, 2200000)),
                "connection_state": "SF",
                "label": 1,
                "attack_type": "data_exfiltration",
            }
        )

    # Repeated rejected Telnet attempts against an environmental sensor.
    brute_start = base + timedelta(minutes=58)
    for index in range(24):
        records.append(
            {
                "timestamp": brute_start + timedelta(seconds=index * 2),
                "device_id": "sensor-01",
                "src_ip": "10.20.0.31",
                "src_port": 60000 + index,
                "dst_ip": "10.20.0.31",
                "dst_port": 23,
                "protocol": "TCP",
                "service": "telnet",
                "duration": 0.05,
                "packets": 3,
                "bytes_in": 40,
                "bytes_out": 80,
                "connection_state": "REJ",
                "label": 1,
                "attack_type": "credential_attack",
            }
        )

    return pd.DataFrame(records).sort_values("timestamp").reset_index(drop=True)


def ensure_sample_dataset(path: str | Path, *, overwrite: bool = False) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    if overwrite or not output.exists():
        generate_sample_dataset().to_csv(output, index=False)
    return output

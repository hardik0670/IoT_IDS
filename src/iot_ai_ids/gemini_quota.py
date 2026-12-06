from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from pathlib import Path
from time import time as timestamp
from uuid import uuid4
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
CACHE_SECONDS = 86_400
FALLBACK_CACHE_SECONDS = 120
LEASE_SECONDS = 90
TPM = 225_000
APP_RPM = 8
APP_RPD = 120


@dataclass(frozen=True)
class ModelQuota:
    name: str
    rpm: int
    rpd: int
    tier: int


# The IDS reserves part of the AI Studio quota for requests made outside this app.
MODELS = (
    ModelQuota("gemini-3.5-flash-lite", 6, 120, 0),
    ModelQuota("gemini-3.1-flash-lite", 6, 120, 0),
    ModelQuota("gemini-3.8-flash", 2, 8, 1),
    ModelQuota("gemini-3.6-flash", 2, 8, 1),
    ModelQuota("gemini-4-hydrogen", 2, 8, 1),
    ModelQuota("gemini-3-flash-preview", 2, 8, 2),
)


def _pacific_midnight(now: float, days_ahead: int = 0) -> float:
    day = datetime.fromtimestamp(now, PACIFIC).date() + timedelta(days=days_ahead)
    return datetime.combine(day, time.min, PACIFIC).timestamp()


class QuotaTracker:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS calls (
                    model TEXT NOT NULL, sent_at REAL NOT NULL, tokens INTEGER NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS calls_time ON calls (sent_at)")
            db.execute("""
                CREATE TABLE IF NOT EXISTS cooldowns (model TEXT PRIMARY KEY, until REAL NOT NULL)
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS suggestions (
                    fingerprint TEXT PRIMARY KEY, lease TEXT, result TEXT, expires REAL NOT NULL
                )
            """)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=4)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def claim(self, fingerprint: str) -> tuple[dict | None, str | None]:
        now = timestamp()
        with self.transaction() as db:
            db.execute("DELETE FROM suggestions WHERE expires <= ?", (now,))
            row = db.execute(
                "SELECT result FROM suggestions WHERE fingerprint = ?", (fingerprint,)
            ).fetchone()
            if row is not None:
                return (json.loads(row[0]) if row[0] is not None else None), None
            lease = uuid4().hex
            db.execute(
                "INSERT INTO suggestions VALUES (?, ?, NULL, ?)",
                (fingerprint, lease, now + LEASE_SECONDS),
            )
        return None, lease

    def finish(
        self, fingerprint: str, lease: str, result: dict | None, *, ttl: int = CACHE_SECONDS,
    ) -> None:
        with self.transaction() as db:
            if result is None:
                db.execute(
                    "DELETE FROM suggestions WHERE fingerprint = ? AND lease = ?",
                    (fingerprint, lease),
                )
            else:
                db.execute(
                    "UPDATE suggestions SET lease = NULL, result = ?, expires = ? "
                    "WHERE fingerprint = ? AND lease = ?",
                    (json.dumps(result), timestamp() + ttl, fingerprint, lease),
                )

    def reserve(self, input_tokens: int) -> str | None:
        now = timestamp()
        minute_ago = now - 60
        midnight = _pacific_midnight(now)
        with self.transaction() as db:
            db.execute("DELETE FROM calls WHERE sent_at < ?", (min(midnight, minute_ago),))
            db.execute("DELETE FROM cooldowns WHERE until <= ?", (now,))
            cooldowns = {name for (name,) in db.execute("SELECT model FROM cooldowns")}
            usage = {
                model: (minute, day, tokens)
                for model, minute, day, tokens in db.execute("""
                    SELECT model, SUM(sent_at > ?), SUM(sent_at >= ?),
                           SUM(CASE WHEN sent_at > ? THEN tokens ELSE 0 END)
                    FROM calls GROUP BY model
                """, (minute_ago, midnight, minute_ago))
            }
            if (
                sum(minute for minute, _, _ in usage.values()) >= APP_RPM
                or sum(day for _, day, _ in usage.values()) >= APP_RPD
            ):
                return None
            available = []
            for priority, model in enumerate(MODELS):
                minute, day, tokens = usage.get(model.name, (0, 0, 0))
                if (
                    model.name not in cooldowns and minute < model.rpm and day < model.rpd
                    and tokens + input_tokens <= TPM
                ):
                    available.append((model.tier, day / model.rpd, priority, model.name))
            if not available:
                return None
            name = min(available)[-1]
            db.execute("INSERT INTO calls VALUES (?, ?, ?)", (name, now, input_tokens))
        return name

    def cool_down(self, model: str, seconds: float, *, daily: bool = False) -> None:
        now = timestamp()
        until = max(now + seconds, _pacific_midnight(now, 1)) if daily else now + seconds
        with self.transaction() as db:
            db.execute("""
                INSERT INTO cooldowns VALUES (?, ?)
                ON CONFLICT(model) DO UPDATE SET until = MAX(until, excluded.until)
            """, (model, until))

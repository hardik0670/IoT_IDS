from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from iot_ai_ids import gemini_quota
from iot_ai_ids.gemini_quota import PACIFIC, ModelQuota, QuotaTracker


def test_unavailable_primaries_keep_reserve_models_in_order(tmp_path, monkeypatch):
    now = datetime(2026, 11, 30, 12, tzinfo=PACIFIC).timestamp()
    monkeypatch.setattr(gemini_quota, "timestamp", lambda: now)
    monkeypatch.setattr(gemini_quota, "APP_RPM", 30)
    tracker = QuotaTracker(tmp_path / "quota.sqlite3")
    primary = [tracker.reserve(1000) for _ in range(12)]
    assert Counter(primary) == {"gemini-3.5-flash-lite": 6, "gemini-3.1-flash-lite": 6}
    assert [tracker.reserve(1000) for _ in range(4)] == [
        "gemini-3.8-flash", "gemini-3.6-flash", "gemini-4-hydrogen", "gemini-3.8-flash",
    ]
    for model in gemini_quota.MODELS[:-1]:
        tracker.cool_down(model.name, 60)
    assert tracker.reserve(1000) == "gemini-3-flash-preview"


def test_daily_quota_and_cooldowns_survive_restart_and_reset_at_pacific_midnight(tmp_path, monkeypatch):
    now = datetime(2026, 11, 30, 23, 58, tzinfo=PACIFIC).timestamp()
    monkeypatch.setattr(gemini_quota, "timestamp", lambda: now)
    monkeypatch.setattr(gemini_quota, "MODELS", (ModelQuota("model", 2, 2, 0),))
    path = tmp_path / "quota.sqlite3"
    tracker = QuotaTracker(path)
    assert tracker.reserve(1000) == "model"
    assert tracker.reserve(1000) == "model"
    tracker.cool_down("model", 60, daily=True)
    now += 61
    assert QuotaTracker(path).reserve(1000) is None
    now += 60
    assert QuotaTracker(path).reserve(1000) == "model"


def test_token_budget_and_duplicate_claims_are_enforced_across_workers(tmp_path, monkeypatch):
    monkeypatch.setattr(gemini_quota, "MODELS", (ModelQuota("model", 12, 450, 0),))
    tracker = QuotaTracker(tmp_path / "quota.sqlite3")
    assert tracker.reserve(200_000) == "model"
    assert tracker.reserve(30_000) is None
    with ThreadPoolExecutor(max_workers=4) as pool:
        claims = list(pool.map(lambda _: tracker.claim("identical"), range(6)))
    leases = [lease for _, lease in claims if lease]
    assert len(leases) == 1
    tracker.finish("identical", leases[0], {"model": "model"})
    assert tracker.claim("identical") == ({"model": "model"}, None)


def test_shared_app_limits_apply_across_models(tmp_path, monkeypatch):
    now = datetime(2026, 11, 30, 12, tzinfo=PACIFIC).timestamp()
    monkeypatch.setattr(gemini_quota, "timestamp", lambda: now)
    monkeypatch.setattr(gemini_quota, "APP_RPD", 10)
    tracker = QuotaTracker(tmp_path / "quota.sqlite3")
    assert all(tracker.reserve(1000) for _ in range(8))
    assert tracker.reserve(1000) is None
    now += 61
    assert tracker.reserve(1000) is not None
    assert tracker.reserve(1000) is not None
    assert tracker.reserve(1000) is None

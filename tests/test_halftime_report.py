from datetime import datetime, timedelta, timezone

from fpi.evaluation.halftime_report import build_halftime_report


def test_report_refuses_activation_with_insufficient_verified_archives():
    report = build_halftime_report([])
    assert report["eligible"] is False
    assert report["verified_records"] == 0
    assert report["activation_allowed"] is False


def test_report_uses_chronological_train_and_holdout():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    for i in range(100):
        kickoff = start + timedelta(days=i)
        observed = kickoff + timedelta(minutes=45)
        checked = kickoff + timedelta(hours=3)
        rows.append({
            "match_id": f"m-{i}", "prediction_type": "half_time",
            "status": "finished", "verified": True,
            "prediction_archived_before_final": True,
            "kickoff_at": kickoff, "observed_at": observed,
            "predicted_at": observed, "result_verified_at": checked,
            "final_home_score": 1 if i % 2 else 2,
            "final_away_score": 0,
            "probabilities": {"home": 0.6, "draw": 0.2, "away": 0.2},
        })
    report = build_halftime_report(rows)
    assert report["eligible"] is True
    assert report["train_size"] == 80
    assert report["holdout_size"] == 20
    assert report["train_end"] < report["holdout_start"]
    assert report["activation_allowed"] is False

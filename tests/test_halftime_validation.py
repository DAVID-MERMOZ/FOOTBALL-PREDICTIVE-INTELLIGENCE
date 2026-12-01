from datetime import datetime, timedelta, timezone

from fpi.evaluation.halftime_validation import (
    eligible_halftime_records, chronological_halftime_holdout,
    evaluate_halftime_probabilities,
)


def rows(n=100):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    result = []
    for i in range(n):
        kickoff = start + timedelta(days=i)
        ht = kickoff + timedelta(minutes=45)
        end = kickoff + timedelta(minutes=100)
        result.append({
            "match_id": f"ht-{i}", "prediction_type": "half_time",
            "status": "finished", "verified": True,
            "kickoff_at": kickoff.isoformat(), "observed_at": ht.isoformat(),
            "predicted_at": (ht + timedelta(seconds=10)).isoformat(),
            "result_verified_at": end.isoformat(), "prediction_archived_before_final": True,
            "final_home_score": 2 if i % 2 == 0 else 0,
            "final_away_score": 0 if i % 2 == 0 else 1,
            "probabilities": {"home": 0.5, "draw": 0.2, "away": 0.3},
        })
    return result


def test_ht_archive_chronological_split():
    result = chronological_halftime_holdout(rows())
    assert result["eligible"]
    assert len(result["train"]) == 80
    assert len(result["holdout"]) == 20
    assert not chronological_halftime_holdout(rows(99))["eligible"]


def test_rejects_prediction_after_final_or_unverified():
    data = rows(3)
    data[0]["predicted_at"] = data[0]["result_verified_at"]
    data[1]["verified"] = False
    assert len(eligible_halftime_records(data)) == 1


def test_ht_metrics():
    result = evaluate_halftime_probabilities(rows(20))
    assert result["sample_size"] == 20
    assert 0 <= result["brier_score"] <= 1
    assert result["log_loss"] > 0


def test_incomplete_legacy_archive_is_skipped_not_fatal():
    data = rows(3)
    data[0]["probabilities"] = None
    data[1]["probabilities"] = {"home": 0.7, "draw": 0.2}  # away missing
    eligible = eligible_halftime_records(data)
    assert [row["match_id"] for row in eligible] == ["ht-2"]

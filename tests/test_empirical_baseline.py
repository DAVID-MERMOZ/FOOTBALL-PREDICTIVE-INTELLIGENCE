from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fpi.live.empirical_baseline import EmpiricalHalfTimeBaseline


def context(home=1, away=0):
    return SimpleNamespace(
        observed_at="2026-12-01T12:00:00+00:00",
        home_score=home, away_score=away, data_coverage=0.0,
        missing_optional_fields=("statistics", "events", "lineups"),
    )


def history_rows(n=40):
    start = datetime(2026, 11, 1, tzinfo=timezone.utc)
    rows = []
    for i in range(n):
        rows.append({
            "halftime_home_score": 1, "halftime_away_score": 0,
            "final_home_score": 2 if i % 2 == 0 else 1,
            "final_away_score": 0 if i % 2 == 0 else 1,
            "observed_at": start + timedelta(hours=i),\n            "result_checked_at": start + timedelta(hours=i, minutes=90),
        })
    return rows


def test_baseline_uses_only_prior_verified_history_and_marks_experimental():
    rows = history_rows(40)
    rows.append({
        "halftime_home_score": 1, "halftime_away_score": 0,
        "final_home_score": 0, "final_away_score": 5,
        "observed_at": datetime(2026, 12, 2, tzinfo=timezone.utc),\n        "result_checked_at": datetime(2026, 12, 2, hours=1, tzinfo=timezone.utc),
    })
    model = EmpiricalHalfTimeBaseline(lambda before: rows)
    result = model.predict(context())
    assert result["status"] == "experimental_baseline"
    assert result["model"]["validation_status"] == "experimental"
    assert result["model"]["training_sample_size"] == 40
    assert result["model"]["training_cutoff"] == "2026-12-01T12:00:00+00:00"
    assert abs(sum(result["probabilities"].values()) - 1.0) < 1e-12


def test_baseline_refuses_to_invent_probabilities_with_insufficient_history():
    model = EmpiricalHalfTimeBaseline(lambda before: history_rows(29))
    result = model.predict(context())
    assert result["status"] == "insufficient_baseline_history"
    assert result["prediction"] is None
    assert result["probabilities"] is None


def test_baseline_uses_state_bucket_when_enough_matching_cases():
    rows = history_rows(35)
    rows.extend([
        {
            "halftime_home_score": 0, "halftime_away_score": 0,
            "final_home_score": 0, "final_away_score": 0,
            "observed_at": datetime(2026, 11, 20, tzinfo=timezone.utc),
        } for _ in range(10)
    ])
    model = EmpiricalHalfTimeBaseline(lambda before: rows)
    result = model.predict(context())
    assert result["model"]["state_sample_size"] == 35
    assert result["model"]["training_sample_size"] == 35

def test_baseline_excludes_results_not_yet_verified_at_prediction_time():
    rows = history_rows(35)
    rows[0]["result_checked_at"] = datetime(2026, 12, 1, 12, 1, tzinfo=timezone.utc)
    model = EmpiricalHalfTimeBaseline(lambda before: rows)
    result = model.predict(context())
    assert result["model"]["training_sample_size"] == 34
    assert result["model"]["state_sample_size"] == 34
\n
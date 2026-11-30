from datetime import datetime, timedelta, timezone

from fpi.evaluation.validation import (
    chronological_holdout, evaluate_probabilities, model_activation_gate,
)


def make_rows(n=100):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    for i in range(n):
        kickoff = start + timedelta(days=i)
        rows.append({
            "match_id": f"m{i}", "kickoff_at": kickoff.isoformat(),
            "predicted_at": (kickoff - timedelta(hours=2)).isoformat(),
            "prediction_archived_before_kickoff": True,
            "status": "finished", "verified": True,
            "home_score": 1 if i % 3 == 0 else 0,
            "away_score": 1 if i % 3 == 1 else 0,
            "probabilities": {"home": 0.4, "draw": 0.3, "away": 0.3},
        })
    return rows


def test_chronological_split_and_minimum_history():
    result = chronological_holdout(make_rows())
    assert result["eligible"] is True
    assert len(result["train"]) == 80
    assert len(result["holdout"]) == 20
    assert result["train"][-1]["kickoff_at"] < result["holdout"][0]["kickoff_at"]
    assert chronological_holdout(make_rows(99))["eligible"] is False


def test_metrics_are_calculated_on_archived_outcomes():
    result = evaluate_probabilities(make_rows(20))
    assert result["sample_size"] == 20
    assert 0 <= result["brier_score"] <= 1
    assert result["log_loss"] > 0
    assert len(result["calibration_bins"]) == 10


def test_activation_requires_data_holdout_and_explicit_approval():
    assert model_activation_gate(verified_history_count=120, evaluation={"sample_size": 20}, approved=True, independent_holdout_passed=True)["enabled"]
    assert not model_activation_gate(verified_history_count=99, evaluation={"sample_size": 20}, approved=True)["enabled"]
    assert not model_activation_gate(verified_history_count=120, evaluation={"sample_size": 20}, approved=False, independent_holdout_passed=True)["enabled"]

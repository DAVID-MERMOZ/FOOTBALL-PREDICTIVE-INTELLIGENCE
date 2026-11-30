from datetime import datetime, timezone

import pytest

from fpi.live.halftime import (
    NoValidatedModel, build_half_time_context, is_half_time,
    run_half_time_prediction,
)


def halftime_match(**extra):
    return {
        "canonical_id": "home|away|2026-11-30T14:00+00:00",
        "status": "HT", "home_score": 1, "away_score": 0,
        "home_team": "Home", "away_team": "Away", **extra,
    }


def test_missing_secondary_data_does_not_block_context_or_prediction():
    context = build_half_time_context(
        halftime_match(), observed_at=datetime(2026, 11, 30, 14, 45, tzinfo=timezone.utc)
    )
    assert context.data_coverage == 0
    assert len(context.missing_optional_fields) == 7
    result = run_half_time_prediction(context)
    assert result["status"] == "no_validated_model"
    assert result["prediction"] is None


def test_available_optional_data_is_preserved_and_missing_ones_reported():
    context = build_half_time_context(
        halftime_match(), observed_at="2026-11-30T14:45:00Z",
        statistics={"shots": [4, 2]}, events=[],
    )
    assert context.available_optional_fields == ("statistics", "events")
    assert "lineups" in context.missing_optional_fields
    assert context.data_coverage == pytest.approx(2 / 7)


def test_explicit_ht_only_paused_is_not_enough():
    assert is_half_time(halftime_match())
    assert not is_half_time(halftime_match(status="PAUSED"))


@pytest.mark.parametrize("changes", [
    {"canonical_id": None}, {"home_score": None}, {"away_score": -1},
    {"status": "LIVE"},
])
def test_missing_critical_data_blocks(changes):
    with pytest.raises(ValueError):
        build_half_time_context(
            halftime_match(**changes),
            observed_at=datetime(2026, 11, 30, 14, 45, tzinfo=timezone.utc),
        )


def test_naive_timestamp_rejected():
    with pytest.raises(ValueError):
        build_half_time_context(halftime_match(), observed_at=datetime(2026, 11, 30, 14, 45))

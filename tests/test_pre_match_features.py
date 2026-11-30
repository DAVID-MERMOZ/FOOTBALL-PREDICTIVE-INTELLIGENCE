from fpi.pre_match.features import build_pre_match_features


KICKOFF = "2026-11-30T18:00:00Z"
MATCH = {
    "canonical_id": "home|away|2026-11-30T18:00+00:00",
    "kickoff_at": KICKOFF,
    "home_team_id": "home",
    "away_team_id": "away",
}


def test_form_uses_only_verified_finished_matches_before_kickoff():
    history = [
        {"kickoff_at": "2026-11-20T18:00:00Z", "status": "finished", "verified": True,
         "home_team_id": "home", "away_team_id": "x", "home_score": 2, "away_score": 0},
        {"kickoff_at": "2026-11-25T18:00:00Z", "status": "finished", "verified": False,
         "home_team_id": "home", "away_team_id": "y", "home_score": 0, "away_score": 5},
        {"kickoff_at": KICKOFF, "status": "finished", "verified": True,
         "home_team_id": "home", "away_team_id": "z", "home_score": 0, "away_score": 9},
    ]
    result = build_pre_match_features(match=MATCH, historical_matches=history)
    assert result["team_form"]["home"] == {
        "matches": 1, "points_per_match": 3.0, "goal_difference_per_match": 2.0
    }


def test_missing_lineup_availability_and_tactics_remain_unknown():
    result = build_pre_match_features(match=MATCH, historical_matches=[])
    home = result["team_context"]["home"]
    assert home["lineup_confirmed"] is False
    assert home["starter_count"] is None
    assert home["unavailable_starter_impact_sum"] is None
    assert home["bench_mean_impact"] is None
    assert home["tactical_style_tags"] is None


def test_only_confirmed_pre_kickoff_lineup_is_used_and_bench_needs_verified_metrics():
    lineups = [
        {"team_id": "home", "observed_at": "2026-11-30T16:00:00Z", "is_confirmed": True,
         "formation": "4-3-3",
         "starters": [{"player_id": "p1"}],
         "substitutes": [{"player_id": "p2"}]},
        {"team_id": "away", "observed_at": "2026-11-30T19:00:00Z", "is_confirmed": True,
         "formation": "3-5-2", "starters": [], "substitutes": []},
    ]
    result = build_pre_match_features(
        match=MATCH, historical_matches=[], lineup_snapshots=lineups,
        player_metrics={"p2": {"verified": False, "impact": 8.0}},
    )
    home = result["team_context"]["home"]
    assert home["formation"] == "4-3-3"
    assert home["starter_count"] == 1
    assert home["bench_mean_impact"] is None
    assert result["team_context"]["away"]["lineup_confirmed"] is False


def test_absent_starter_impact_requires_verified_player_metric():
    lineup = {"team_id": "home", "observed_at": "2026-11-30T16:00:00Z",
              "is_confirmed": True, "starters": [{"player_id": "p1"}],
              "substitutes": []}
    availability = {"team_id": "home", "observed_at": "2026-11-30T17:00:00Z",
                    "unavailable_player_ids": ["p1"]}
    unknown = build_pre_match_features(
        match=MATCH, historical_matches=[], lineup_snapshots=[lineup],
        availability_records=[availability],
    )
    assert unknown["team_context"]["home"]["unavailable_starter_impact_sum"] is None
    known = build_pre_match_features(
        match=MATCH, historical_matches=[], lineup_snapshots=[lineup],
        availability_records=[availability],
        player_metrics={"p1": {"verified": True, "impact": 0.7}},
    )
    assert known["team_context"]["home"]["unavailable_starter_impact_sum"] == 0.7


def test_naive_kickoff_timestamp_is_rejected():
    bad_match = {**MATCH, "kickoff_at": "2026-11-30T18:00:00"}
    try:
        build_pre_match_features(match=bad_match, historical_matches=[])
    except ValueError as exc:
        assert "timezone-aware" in str(exc)
    else:
        raise AssertionError("naive timestamp must be rejected")

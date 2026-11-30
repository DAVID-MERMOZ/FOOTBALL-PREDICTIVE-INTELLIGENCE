from fpi.ingestion.providers import _api_football_normalize, _football_data_normalize


def test_api_football_fixture_is_normalized():
    rows = [{
        "fixture": {"id": 123, "date": "2026-11-30T18:00:00+00:00",
                    "status": {"short": "NS"}, "venue": {"name": "Arena"}},
        "teams": {"home": {"id": 1, "name": "Team A"},
                  "away": {"id": 2, "name": "Team B"}},
        "league": {"name": "League", "season": 2026},
        "goals": {"home": None, "away": None},
    }]
    item = _api_football_normalize("fixtures", rows)[0]
    assert item["source_id"] == 123
    assert item["home_team"] == "Team A"
    assert item["away_team"] == "Team B"
    assert item["canonical_id"] == "team-a|team-b|2026-11-30T18:00+00:00"


def test_football_data_fixture_uses_same_canonical_key():
    rows = [{
        "id": 999, "utcDate": "2026-11-30T18:00:00Z",
        "homeTeam": {"id": 71, "name": "Team A"},
        "awayTeam": {"id": 72, "name": "Team B"},
        "status": "SCHEDULED", "score": {"fullTime": {"home": None, "away": None}},
        "competition": {"name": "League"}, "season": {"startDate": "2026-08-01"},
    }]
    item = _football_data_normalize(rows)[0]
    assert item["source_id"] == 999
    assert item["canonical_id"] == "team-a|team-b|2026-11-30T18:00+00:00"


def test_api_football_lineup_preserves_starters_and_substitutes():
    rows = [{
        "team": {"id": 10, "name": "Team A"},
        "formation": "4-3-3",
        "coach": {"name": "Coach A"},
        "startXI": [{"player": {"id": 1, "name": "Player One", "number": 9, "pos": "F", "grid": "1:1"}}],
        "substitutes": [{"player": {"id": 2, "name": "Player Two", "number": 10, "pos": "M"}}],
    }]
    item = _api_football_normalize(
        "lineups", rows, "team-a|team-b|2026-11-30T18:00+00:00"
    )[0]
    assert item["canonical_id"] == "team-a|team-b|2026-11-30T18:00+00:00|team-a"
    assert item["formation"] == "4-3-3"
    assert item["starting_xi"][0]["role"] == "starter"
    assert item["starting_xi"][0]["player_source_id"] == 1
    assert item["substitutes"][0]["role"] == "substitute"
    assert item["substitutes"][0]["player"] == "Player Two"


def test_lineup_without_resolved_match_identity_is_not_cross_source_mergeable():
    rows = [{
        "team": {"id": 10, "name": "Team A"},
        "startXI": [{"player": {"id": 1, "name": "Player One"}}],
        "substitutes": [],
    }]
    item = _api_football_normalize("lineups", rows)[0]
    assert "canonical_id" not in item
    assert item["starting_xi"][0]["player"] == "Player One"

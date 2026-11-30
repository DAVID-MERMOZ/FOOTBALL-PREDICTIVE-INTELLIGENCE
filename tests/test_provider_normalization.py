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

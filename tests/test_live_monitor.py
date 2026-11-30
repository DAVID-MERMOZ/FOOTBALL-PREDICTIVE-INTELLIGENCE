from fpi.live.monitor import find_half_time_matches


def test_monitor_selects_only_explicit_ht_and_deduplicates():
    fixtures = [
        {"canonical_id": "a", "status": "HT"},
        {"canonical_id": "a", "status": "HT"},
        {"canonical_id": "b", "status": "LIVE"},
        {"canonical_id": "c", "status": "PAUSED"},
        {"status": "HT"},
    ]
    assert [m["canonical_id"] for m in find_half_time_matches(fixtures)] == ["a"]

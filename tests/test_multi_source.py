from fpi.ingestion.multi_source import SourceResult, aggregate


def test_two_sources_agree_and_corroborate():
    report = aggregate("fixtures", [
        SourceResult("a", "fixtures", [{"canonical_id": "fixture:A-B-2026-11-30T10:00Z", "home_team": "A", "score": 2}]),
        SourceResult("b", "fixtures", [{"canonical_id": "fixture:A-B-2026-11-30T10:00Z", "home_team": "A", "score": 2}]),
    ])
    assert len(report.records) == 1
    assert report.records[0].status == "CORROBORATED"
    assert report.records[0].values["score"] == 2
    assert report.records[0].quality_score == 100


def test_conflicts_are_not_silently_resolved():
    report = aggregate("fixtures", [
        SourceResult("a", "fixtures", [{"canonical_id": "fixture:A-B-2026-11-30T10:00Z", "score": 2}]),
        SourceResult("b", "fixtures", [{"canonical_id": "fixture:A-B-2026-11-30T10:00Z", "score": 1}]),
    ])
    record = report.records[0]
    assert record.status == "CONFLICT"
    assert "score" in record.conflicts
    assert "score" not in record.values


def test_failed_provider_is_reported():
    report = aggregate("fixtures", [
        SourceResult("a", "fixtures", [{"canonical_id": "fixture:A-B-2026-11-30T10:00Z"}]),
        SourceResult("b", "fixtures", error="timeout"),
    ])
    assert report.successful_sources == 1
    assert report.failed_sources == 1

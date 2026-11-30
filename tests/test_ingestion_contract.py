from datetime import datetime, timezone

import pytest

from fpi.ingestion.contracts import make_batch


def test_make_batch_preserves_records_and_hashes_raw_payload():
    payload = {"items": [{"external_id": "fixture-1", "status": "scheduled"}]}
    timestamp = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)

    batch = make_batch("fixtures", "test-provider", payload, timestamp)

    assert batch.source_name == "test-provider"
    assert batch.records[0]["external_id"] == "fixture-1"
    assert batch.raw_payload.payload == payload
    assert len(batch.raw_payload.payload_hash) == 64
    assert batch.fetched_at == timestamp


def test_rejects_unknown_resource():
    with pytest.raises(ValueError, match="non prise en charge"):
        make_batch("unknown", "test", {"items": []})


def test_rejects_non_normalized_payload():
    with pytest.raises(ValueError, match="liste 'items'"):
        make_batch("fixtures", "test", {"data": []})


def test_rejects_naive_timestamp():
    with pytest.raises(ValueError, match="fuseau horaire"):
        make_batch("fixtures", "test", {"items": []}, datetime(2026, 11, 30))


def test_rejects_non_object_items():
    with pytest.raises(ValueError, match="liste d'objets"):
        make_batch("fixtures", "test", {"items": ["not-an-object"]})

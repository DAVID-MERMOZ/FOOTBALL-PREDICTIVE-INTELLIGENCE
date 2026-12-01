import asyncio

from fpi.live.runner import HalfTimeRunner, InMemoryDeliveryStore


class FakeNotifier:
    def __init__(self):
        self.messages = []

    async def send_half_time(self, match, analysis):
        self.messages.append((match, analysis))
        return {"message_id": 123}


def match():
    return {"canonical_id": "m1", "status": "HT", "home_score": 1,
            "away_score": 0, "home_team": "Home", "away_team": "Away"}


def test_optional_provider_failures_do_not_send_without_prediction():
    async def fetch_live():
        return [match()]

    async def fetch_optional(resource, fixture):
        if resource in {"statistics", "lineups"}:
            raise RuntimeError("provider unavailable")
        return None

    notifier = FakeNotifier()
    runner = HalfTimeRunner(
        fetch_live_matches=fetch_live,
        fetch_optional_data=fetch_optional,
        notifier=notifier,
    )
    results = asyncio.run(runner.poll_once())
    assert results[0]["status"] == "skipped_no_prediction"
    assert results[0]["data_coverage"] == 0
    assert notifier.messages == []


def test_same_match_is_not_notified_twice_with_same_store():
    async def fetch_live():
        return [match()]

    async def fetch_optional(resource, fixture):
        raise TimeoutError("optional source timeout")

    notifier = FakeNotifier()
    runner = HalfTimeRunner(
        fetch_live_matches=fetch_live, fetch_optional_data=fetch_optional,
        notifier=notifier, delivery_store=InMemoryDeliveryStore(),
    )
    first = asyncio.run(runner.poll_once())
    second = asyncio.run(runner.poll_once())
    assert first[0]["status"] == "skipped_no_prediction"
    assert second[0]["status"] == "duplicate"
    assert notifier.messages == []


def test_critical_score_error_releases_claim_for_retry():
    bad = {**match(), "home_score": None}

    async def fetch_live():
        return [bad]

    async def fetch_optional(resource, fixture):
        return None

    notifier = FakeNotifier()
    runner = HalfTimeRunner(
        fetch_live_matches=fetch_live, fetch_optional_data=fetch_optional,
        notifier=notifier,
    )
    first = asyncio.run(runner.poll_once())
    second = asyncio.run(runner.poll_once())
    assert first[0]["status"] == "failed"
    assert second[0]["status"] == "failed"
    assert notifier.messages == []

def test_normalized_probabilities_without_model_provenance_are_rejected():
    analysis = {
        "prediction": "home",
        "probabilities": {"home": 0.55, "draw": 0.25, "away": 0.20},
    }
    assert not HalfTimeRunner._has_prediction(analysis)


def test_experimental_model_is_rejected_even_with_valid_probabilities():
    analysis = {
        "prediction": "home",
        "probabilities": {"home": 0.55, "draw": 0.25, "away": 0.20},
        "model": {
            "model_id": "fpi-test",
            "version": "0.1",
            "evaluation_id": "eval-001",
            "validation_status": "experimental",
            "evaluation_sample_size": 120,
        },
    }
    assert not HalfTimeRunner._has_prediction(analysis)


def test_validated_model_requires_at_least_100_evaluation_matches():
    analysis = {
        "prediction": "home",
        "probabilities": {"home": 0.55, "draw": 0.25, "away": 0.20},
        "model": {
            "model_id": "fpi-test",
            "version": "1.0",
            "evaluation_id": "eval-001",
            "validation_status": "validated",
            "evaluation_sample_size": 99,
        },
    }
    assert not HalfTimeRunner._has_prediction(analysis)


def test_validated_model_with_provenance_and_100_matches_is_eligible():
    analysis = {
        "prediction": "home",
        "probabilities": {"home": 0.55, "draw": 0.25, "away": 0.20},
        "model": {
            "model_id": "fpi-test",
            "version": "1.0",
            "evaluation_id": "eval-001",
            "validation_status": "validated",
            "evaluation_sample_size": 100,
        },
    }
    assert HalfTimeRunner._has_prediction(analysis)


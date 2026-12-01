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

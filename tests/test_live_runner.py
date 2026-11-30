import asyncio

from fpi.live.runner import HalfTimeRunner


MATCH = {
    "canonical_id": "home|away|2026-11-30T14:00+00:00",
    "status": "HT", "home_score": 1, "away_score": 0,
    "home_team": "Home", "away_team": "Away",
}


class FakeNotifier:
    def __init__(self):
        self.messages = []

    async def send_half_time(self, match, analysis):
        self.messages.append((match, analysis))
        return {"message_id": 123}


def test_prediction_error_does_not_block_fact_based_notification():
    async def scenario():
        notifier = FakeNotifier()

        class BrokenPredictor:
            def predict(self, context):
                raise RuntimeError("model artifact unavailable")

        async def live():
            return [MATCH]

        async def optional(resource, match):
            return None

        runner = HalfTimeRunner(
            fetch_live_matches=live, fetch_optional_data=optional,
            notifier=notifier, predictor=BrokenPredictor(),
        )
        result = await runner.poll_once()

        assert result[0]["status"] == "sent"
        assert len(notifier.messages) == 1
        analysis = notifier.messages[0][1]
        assert analysis["status"] == "prediction_error"
        assert analysis["prediction"] is None

    asyncio.run(scenario())


def test_optional_provider_failure_does_not_block_notification():
    async def scenario():
        notifier = FakeNotifier()

        async def live():
            return [MATCH]

        async def optional(resource, match):
            raise TimeoutError(resource)

        runner = HalfTimeRunner(
            fetch_live_matches=live, fetch_optional_data=optional, notifier=notifier,
        )
        result = await runner.poll_once()

        assert result[0]["status"] == "sent"
        assert len(notifier.messages) == 1

    asyncio.run(scenario())

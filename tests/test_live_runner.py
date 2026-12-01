import asyncio

from fpi.live.runner import HalfTimeRunner


MATCH = {
    "canonical_id": "home|away|2026-11-30T14:00+00:00",
    "status": "HT", "home_score": 1, "away_score": 0,
    "home_team": "Home", "away_team": "Away",
}


class FakeArchive:
    def __init__(self):
        self.records = []

    async def record(self, match, context, analysis):
        self.records.append((match, context, analysis))
        return "prediction-key"


class FakeNotifier:
    def __init__(self):
        self.messages = []

    async def send_half_time(self, match, analysis):
        self.messages.append((match, analysis))
        return {"message_id": 123}


def test_prediction_error_suppresses_sports_notification():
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

        assert result[0]["status"] == "skipped_no_prediction"
        assert notifier.messages == []

    asyncio.run(scenario())


def test_optional_provider_failure_does_not_create_fake_prediction():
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

        assert result[0]["status"] == "skipped_no_prediction"
        assert notifier.messages == []

    asyncio.run(scenario())


def test_valid_prediction_with_normalized_probabilities_is_notified():
    async def scenario():
        notifier = FakeNotifier()

        class Predictor:
            def predict(self, context):
                return {
                    "status": "validated", "prediction": "home",
                    "probabilities": {"home": 0.5, "draw": 0.3, "away": 0.2},
                    "model": {
                        "model_id": "fpi-test", "version": "1.0",
                        "evaluation_id": "eval-001", "validation_status": "validated",
                        "evaluation_sample_size": 100,
                    },
                }

        async def live():
            return [MATCH]

        async def optional(resource, match):
            return None

        archive = FakeArchive()
        runner = HalfTimeRunner(
            fetch_live_matches=live, fetch_optional_data=optional,
            notifier=notifier, predictor=Predictor(),
            prediction_archive_store=archive,
        )
        result = await runner.poll_once()
        assert result[0]["status"] == "sent"
        assert len(notifier.messages) == 1
        assert len(archive.records) == 1

    asyncio.run(scenario())


def test_valid_prediction_is_not_sent_when_durable_archive_fails():
    async def scenario():
        notifier = FakeNotifier()

        class Predictor:
            def predict(self, context):
                return {
                    "prediction": "home",
                    "probabilities": {"home": 0.5, "draw": 0.3, "away": 0.2},
                    "model": {
                        "model_id": "fpi-test", "version": "1.0",
                        "evaluation_id": "eval-001", "validation_status": "validated",
                        "evaluation_sample_size": 100,
                    },
                }

        class BrokenArchive:
            async def record(self, match, context, analysis):
                raise RuntimeError("database unavailable")

        async def live():
            return [MATCH]

        async def optional(resource, match):
            return None

        runner = HalfTimeRunner(
            fetch_live_matches=live, fetch_optional_data=optional,
            notifier=notifier, predictor=Predictor(),
            prediction_archive_store=BrokenArchive(),
        )
        result = await runner.poll_once()
        assert result[0]["status"] == "failed"
        assert notifier.messages == []

    asyncio.run(scenario())

import asyncio
from fpi.live.result_verifier import HalfTimeResultVerifier


class Archive:
    def __init__(self, rows=None):
        self.rows = rows or [{"match_key": "m1", "source_fixture_id": "123"}]
        self.verified = []
        self.checked = []

    async def pending(self, limit):
        return self.rows[:limit]

    async def mark_checked(self, key):
        self.checked.append(key)

    async def verify(self, key, result):
        self.verified.append((key, result))
        return result["status"] in {"FT", "AET", "PEN"} and isinstance(result.get("home_score"), int)


class Provider:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    async def fetch(self, resource, **params):
        self.calls.append((resource, params))
        return {"items": self.rows}


def test_verified_final_score():
    async def go():
        archive = Archive()
        provider = Provider([{"source_id": 123, "status": "FT", "home_score": 2, "away_score": 1}])
        result = await HalfTimeResultVerifier(provider, archive).run_once()
        assert result == {"pending": 1, "checked": 1, "verified": 1, "errors": 0}
        assert provider.calls == [("results", {"match_id": "123"})]
        assert len(archive.verified) == 1
    asyncio.run(go())


def test_rejects_provider_result_for_another_fixture():
    async def go():
        archive = Archive()
        provider = Provider([{"source_id": 999, "status": "FT", "home_score": 2, "away_score": 1}])
        result = await HalfTimeResultVerifier(provider, archive).run_once()
        assert result == {"pending": 1, "checked": 1, "verified": 0, "errors": 0}
        assert archive.verified == []
    asyncio.run(go())


def test_does_not_verify_non_final_status():
    async def go():
        archive = Archive()
        provider = Provider([{"source_id": 123, "status": "2H", "home_score": 2, "away_score": 1}])
        result = await HalfTimeResultVerifier(provider, archive).run_once()
        assert result["verified"] == 0
        # The storage layer is the final authority and rejects non-final status.
        assert archive.verified[0][1]["status"] == "2H"
    asyncio.run(go())


def test_multiple_exact_rows_are_not_verified():
    async def go():
        archive = Archive()
        row = {"source_id": 123, "status": "FT", "home_score": 2, "away_score": 1}
        provider = Provider([row, row.copy()])
        result = await HalfTimeResultVerifier(provider, archive).run_once()
        assert result["verified"] == 0
        assert archive.verified == []
    asyncio.run(go())


def test_pending_fixture_is_marked_checked_for_rotation():
    async def go():
        archive = Archive()
        provider = Provider([{"source_id": 123, "status": "2H", "home_score": 1, "away_score": 0}])
        result = await HalfTimeResultVerifier(provider, archive).run_once()
        assert result["verified"] == 0
        assert archive.checked == ["m1"]
    asyncio.run(go())


def test_fixture_is_marked_checked_even_when_provider_raises():
    class FailingProvider:
        async def fetch(self, resource, **params):
            raise RuntimeError("temporary provider failure")

    async def go():
        archive = Archive()
        result = await HalfTimeResultVerifier(FailingProvider(), archive).run_once()
        assert result["errors"] == 1
        assert archive.checked == ["m1"]
    asyncio.run(go())

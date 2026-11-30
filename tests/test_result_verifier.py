import asyncio
from fpi.live.result_verifier import HalfTimeResultVerifier

class Archive:
    async def pending(self, limit):
        return [{"match_key":"m1","source_fixture_id":"123"}]
    async def verify(self, key, result):
        return result["status"] == "FT" and result["home_score"] == 2

class Provider:
    async def fetch(self, resource, **params):
        return {"items":[{"source_id":123,"status":"FT","home_score":2,"away_score":1}]}

def test_verified_final_score():
    async def go():
        result = await HalfTimeResultVerifier(Provider(), Archive()).run_once()
        assert result == {"pending":1,"checked":1,"verified":1,"errors":0}
    asyncio.run(go())

"""Adaptateurs HTTP facultatifs. Les clés API sont lues uniquement depuis l'environnement."""
from __future__ import annotations

import os
from typing import Any
import httpx


class JsonApiProvider:
    name = "json-api-base"

    def __init__(self, base_url: str, headers: dict[str, str] | None = None,
                 params: dict[str, str] | None = None, timeout: float = 15.0):
        self.base_url = base_url.rstrip("/")
        self.headers = headers or {}
        self.default_params = params or {}
        self.timeout = timeout

    async def request(self, path: str, params: dict[str, Any] | None = None) -> Any:
        merged = {**self.default_params, **(params or {})}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/{path.lstrip('/')}",
                headers=self.headers, params=merged
            )
            response.raise_for_status()
            return response.json()


class ApiFootballProvider(JsonApiProvider):
    """API-Football v3. Resource mapping is intentionally explicit."""
    name = "api-football"

    def __init__(self):
        key = os.getenv("API_FOOTBALL_KEY")
        if not key:
            raise RuntimeError("API_FOOTBALL_KEY absent")
        super().__init__(
            "https://v3.football.api-sports.io",
            headers={"x-apisports-key": key},
        )

    async def fetch(self, resource: str, **params: Any) -> dict[str, Any]:
        routes = {
            "fixtures": "fixtures", "lineups": "fixtures", "events": "fixtures/events",
            "statistics": "fixtures/statistics", "absences": "injuries",
            "results": "fixtures", "squads": "players/squads",
        }
        if resource not in routes:
            raise ValueError(f"Ressource non prise en charge: {resource}")
        query = dict(params)
        if resource in {"lineups", "events", "statistics", "results"} and "match_id" in query:
            query["fixture"] = query.pop("match_id")
        if resource == "results":
            query.setdefault("status", "FT")
        payload = await self.request(routes[resource], query)
        # Provider-specific JSON is retained by the caller's raw-payload layer.
        # Mapping is deliberately not guessed: unnormalized provider records are rejected.
        data = payload.get("response", [])
        return {"items": data, "provider_meta": {"errors": payload.get("errors", {})}}


class FootballDataOrgProvider(JsonApiProvider):
    """football-data.org v4 adapter for fixtures/results/standings."""
    name = "football-data-org"

    def __init__(self):
        token = os.getenv("FOOTBALL_DATA_TOKEN")
        if not token:
            raise RuntimeError("FOOTBALL_DATA_TOKEN absent")
        super().__init__(
            "https://api.football-data.org/v4",
            headers={"X-Auth-Token": token},
        )

    async def fetch(self, resource: str, **params: Any) -> dict[str, Any]:
        if resource not in {"fixtures", "results"}:
            raise ValueError(f"football-data.org ne fournit pas {resource} via cet adaptateur")
        competition = params.pop("competition", None)
        if not competition:
            raise ValueError("Paramètre competition requis (ex: PL, PD, BL1)")
        payload = await self.request(f"competitions/{competition}/matches", params)
        matches = payload.get("matches", [])
        if resource == "results":
            matches = [m for m in matches if m.get("status") == "FINISHED"]
        return {"items": matches}


class StatsBombOpenDataProvider:
    """Archive publique statique: recherche historique, pas un flux live."""
    name = "statsbomb-open-data"

    async def fetch(self, resource: str, **params: Any) -> dict[str, Any]:
        if resource not in {"events", "lineups", "fixtures", "results"}:
            raise ValueError(f"StatsBomb Open Data ne couvre pas {resource} ici")
        # GitHub raw content is fetched only for explicitly supplied file paths.
        path = params.get("path")
        if not path:
            raise ValueError("Fournir path vers un fichier JSON du dépôt StatsBomb Open Data")
        url = f"https://raw.githubusercontent.com/statsbomb/open-data/master/{path.lstrip('/')}"
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(url)
            response.raise_for_status()
            payload = response.json()
        items = payload if isinstance(payload, list) else [payload]
        return {"items": items}

"""Adaptateurs HTTP et normalisation canonique des fournisseurs football."""
from __future__ import annotations

import os
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any
import httpx


def _slug(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _fixture_key(home: Any, away: Any, kickoff: Any) -> str | None:
    if not home or not away or not kickoff:
        return None
    try:
        dt = datetime.fromisoformat(str(kickoff).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return None
        stamp = dt.astimezone(timezone.utc).isoformat(timespec="minutes")
    except ValueError:
        return None
    return f"{_slug(home)}|{_slug(away)}|{stamp}"


def _normalize_lineup_players(rows: list[dict[str, Any]], role: str) -> list[dict[str, Any]]:
    """Keep provider IDs namespaced; never infer cross-provider player identity."""
    normalized = []
    for entry in rows:
        player = entry.get("player") or {}
        name = player.get("name")
        if not name:
            continue
        normalized.append({
            "player": name,
            "player_source_id": player.get("id"),
            "shirt_number": player.get("number"),
            "position": player.get("pos"),
            "grid": player.get("grid"),
            "role": role,
        })
    return normalized


def _api_football_normalize(
    resource: str, rows: list[dict[str, Any]],
    match_canonical_id: str | None = None,
) -> list[dict[str, Any]]:
    out = []
    for row in rows:
        if resource in {"fixtures", "results"}:
            fx, teams, league, goals = (row.get(k) or {} for k in ("fixture", "teams", "league", "goals"))
            home, away = (teams.get(k) or {} for k in ("home", "away"))
            kickoff = fx.get("date")
            key = _fixture_key(home.get("name"), away.get("name"), kickoff)
            item = {
                "canonical_id": key, "source_id": fx.get("id"),
                "home_team": home.get("name"), "away_team": away.get("name"),
                "home_team_source_id": home.get("id"), "away_team_source_id": away.get("id"),
                "kickoff": kickoff, "status": (fx.get("status") or {}).get("short"),
                "competition": league.get("name"), "season": league.get("season"),
                "home_score": (goals or {}).get("home"), "away_score": (goals or {}).get("away"),
                "venue": (fx.get("venue") or {}).get("name"),
            }
            if key:
                out.append(item)
        elif resource == "lineups":
            team = row.get("team") or {}
            team_name = team.get("name")
            # Cross-source identity is allowed only when the caller supplies
            # the already-resolved provider-neutral match identity.
            canonical_id = (
                f"{match_canonical_id}|{_slug(team_name)}"
                if match_canonical_id and team_name else None
            )
            item = {
                "team_source_id": team.get("id"), "team": team_name,
                "team_canonical_key": _slug(team_name) or None,
                "formation": row.get("formation"),
                "coach": (row.get("coach") or {}).get("name"),
                "starting_xi": _normalize_lineup_players(row.get("startXI") or [], "starter"),
                "substitutes": _normalize_lineup_players(row.get("substitutes") or [], "substitute"),
            }
            if canonical_id:
                item["canonical_id"] = canonical_id
                item["match_canonical_id"] = match_canonical_id
            out.append(item)
        elif resource == "absences":
            player, team, fixture = row.get("player") or {}, row.get("team") or {}, row.get("fixture") or {}
            player_id = player.get("id")
            item = {
                "canonical_id": (
                    f"api-football|{match_canonical_id}|player:{player_id}"
                    if match_canonical_id and player_id is not None else None
                ),
                "identity_scope": "api-football",
                "match_canonical_id": match_canonical_id,
                "provider_player_key": (
                    f"api-football|{player_id}" if player_id is not None else None
                ),
                "player_source_id": player_id, "player": player.get("name"),
                "player_photo": player.get("photo"),
                "team_source_id": team.get("id"), "team": team.get("name"),
                "fixture_source_id": fixture.get("id"),
                "type": row.get("type"), "reason": row.get("reason"),
                "date": fixture.get("date"),
            }
            out.append(item)
        elif resource == "events":
            fixture_ref = row.get("fixture") or {}
            out.append({
                "match_canonical_id": match_canonical_id,
                "fixture_source_id": fixture_ref.get("id"),
                "source_id": row.get("id"),
                "elapsed": (row.get("time") or {}).get("elapsed"),
                "extra": (row.get("time") or {}).get("extra"),
                "team_source_id": (row.get("team") or {}).get("id"),
                "team": (row.get("team") or {}).get("name"),
                "player_source_id": (row.get("player") or {}).get("id"),
                "player": (row.get("player") or {}).get("name"),
                "type": row.get("type"), "detail": row.get("detail"),
                "comments": row.get("comments"),
            })
        elif resource == "statistics":
            team = row.get("team") or {}
            team_name = team.get("name")
            item = {
                "match_canonical_id": match_canonical_id,
                "team_source_id": team.get("id"), "team": team_name,
                "statistics": row.get("statistics") or [],
            }
            if match_canonical_id and team_name:
                item["canonical_id"] = f"{match_canonical_id}|{_slug(team_name)}"
            out.append(item)
        elif resource == "squads":
            team = row.get("team") or {}
            for player in row.get("players") or []:
                out.append({
                    "player_source_id": player.get("id"), "player": player.get("name"),
                    "team": team.get("name"), "position": player.get("position"),
                    "number": player.get("number"),
                })
    return out


def _football_data_normalize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for row in rows:
        home, away = row.get("homeTeam") or {}, row.get("awayTeam") or {}
        utc_date = row.get("utcDate")
        key = _fixture_key(home.get("name"), away.get("name"), utc_date)
        if not key:
            continue
        score = row.get("score") or {}
        full = score.get("fullTime") or {}
        out.append({
            "canonical_id": key, "source_id": row.get("id"),
            "home_team": home.get("name"), "away_team": away.get("name"),
            "home_team_source_id": home.get("id"), "away_team_source_id": away.get("id"),
            "kickoff": utc_date, "status": row.get("status"),
            "competition": (row.get("competition") or {}).get("name"),
            "season": (row.get("season") or {}).get("startDate"),
            "home_score": full.get("home"), "away_score": full.get("away"),
            "matchday": row.get("matchday"),
        })
    return out


class JsonApiProvider:
    name = "json-api-base"

    def __init__(self, base_url: str, headers: dict[str, str] | None = None,
                 params: dict[str, str] | None = None, timeout: float = 15.0):
        self.base_url = base_url.rstrip("/")
        self.headers = headers or {}
        self.default_params = params or {}
        self.timeout = timeout

    async def request(self, path: str, params: dict[str, Any] | None = None) -> Any:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/{path.lstrip('/')}",
                headers=self.headers, params={**self.default_params, **(params or {})}
            )
            response.raise_for_status()
            return response.json()


class ApiFootballProvider(JsonApiProvider):
    """API-Football v3; retourne des champs canoniques plus les IDs source."""
    name = "api-football"

    def __init__(self, api_key: str | None = None):
        key = api_key or os.getenv("API_FOOTBALL_KEY")
        if not key:
            raise RuntimeError("API_FOOTBALL_KEY absent")
        super().__init__("https://v3.football.api-sports.io",
                         headers={"x-apisports-key": key})

    async def fetch(self, resource: str, **params: Any) -> dict[str, Any]:
        routes = {
            "fixtures": "fixtures", "lineups": "fixtures/lineups", "events": "fixtures/events",
            "statistics": "fixtures/statistics", "absences": "injuries",
            "results": "fixtures", "squads": "players/squads",
        }
        if resource not in routes:
            raise ValueError(f"Ressource non prise en charge: {resource}")
        query = dict(params)
        if "match_id" in query:
            query["fixture"] = query.pop("match_id")
        if resource in {"fixtures", "results"} and "fixture" in query:
            query["id"] = query.pop("fixture")
        # Le vérificateur filtre lui-même FT/AET/PEN après normalisation.
        # Ne pas imposer un filtre status composite qui peut varier selon l’API.
        match_canonical_id = query.pop("match_canonical_id", None)
        payload = await self.request(routes[resource], query)
        if payload.get("errors"):
            raise RuntimeError(f"API-Football errors: {payload['errors']}")
        return {"items": _api_football_normalize(
                    resource, payload.get("response", []), match_canonical_id
                ), "raw_payload": payload}


class FootballDataOrgProvider(JsonApiProvider):
    """football-data.org v4: calendrier et résultats, pas de lineups/absences."""
    name = "football-data-org"

    def __init__(self):
        token = os.getenv("FOOTBALL_DATA_TOKEN")
        if not token:
            raise RuntimeError("FOOTBALL_DATA_TOKEN absent")
        super().__init__("https://api.football-data.org/v4",
                         headers={"X-Auth-Token": token})

    async def fetch(self, resource: str, **params: Any) -> dict[str, Any]:
        if resource not in {"fixtures", "results"}:
            raise ValueError(f"football-data.org ne fournit pas {resource} via cet adaptateur")
        query = dict(params)
        competition = query.pop("competition", None)
        if not competition:
            raise ValueError("Paramètre competition requis (ex: PL, PD, BL1)")
        payload = await self.request(f"competitions/{competition}/matches", query)
        matches = payload.get("matches", [])
        if resource == "results":
            matches = [m for m in matches if m.get("status") == "FINISHED"]
        return {"items": _football_data_normalize(matches), "raw_payload": payload}


class StatsBombOpenDataProvider:
    """Archives historiques StatsBomb; ce n'est pas un flux live."""
    name = "statsbomb-open-data"

    async def fetch(self, resource: str, **params: Any) -> dict[str, Any]:
        if resource not in {"events", "lineups", "fixtures"}:
            raise ValueError(f"StatsBomb Open Data ne couvre pas {resource}")
        path = params.get("path")
        if not path:
            raise ValueError("Fournir path vers un fichier JSON du dépôt StatsBomb Open Data")
        url = f"https://raw.githubusercontent.com/statsbomb/open-data/master/{path.lstrip('/')}"
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(url)
            response.raise_for_status()
            payload = response.json()
        rows = payload if isinstance(payload, list) else [payload]
        return {"items": rows, "raw_payload": payload}

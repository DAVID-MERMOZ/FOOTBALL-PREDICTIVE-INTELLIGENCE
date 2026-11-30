from __future__ import annotations
import asyncio, json
from datetime import datetime, timezone
from typing import Any

class PostgresHalfTimeArchive:
    def __init__(self, database_url: str):
        if not database_url: raise ValueError("DATABASE_URL requis")
        self.database_url = database_url
    def _connect(self):
        import psycopg
        return psycopg.connect(self.database_url)
    def _record_sync(self, match: dict[str, Any], context: Any, analysis: dict[str, Any]):
        stamp = context.observed_at
        if isinstance(stamp, str): stamp = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if stamp.tzinfo is None: raise ValueError("observed_at doit être timezone-aware")
        snapshot = {"match_id": context.match_id, "home_team": context.home_team, "away_team": context.away_team, "home_score": context.home_score, "away_score": context.away_score, "observed_at": context.observed_at, "optional_data": context.optional_data, "available_optional_fields": list(context.available_optional_fields), "missing_optional_fields": list(context.missing_optional_fields), "data_coverage": context.data_coverage}
        sql = """insert into public.halftime_prediction_archive (match_key,source_fixture_id,observed_at,home_team,away_team,halftime_home_score,halftime_away_score,context_snapshot,analysis_snapshot) values (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb) on conflict (match_key) do nothing"""
        source_id = match.get("source_id")
        with self._connect() as conn:
            conn.execute(sql, (context.match_id, str(source_id) if source_id is not None else None, stamp, context.home_team, context.away_team, context.home_score, context.away_score, json.dumps(snapshot, default=str), json.dumps(analysis, default=str)))
    def _pending_sync(self, limit: int):
        with self._connect() as conn:
            rows = conn.execute("select match_key,source_fixture_id from public.halftime_prediction_archive where result_verified=false and source_fixture_id is not null order by observed_at asc limit %s", (limit,)).fetchall()
        return [{"match_key": x[0], "source_fixture_id": x[1]} for x in rows]
    def _verify_sync(self, match_key: str, result: dict[str, Any]):
        status = str(result.get("status") or "").upper()
        home, away = result.get("home_score"), result.get("away_score")
        if status not in {"FT","AET","PEN"}: return False
        if any(isinstance(v,bool) or not isinstance(v,int) or v < 0 for v in (home,away)): return False
        with self._connect() as conn:
            cur = conn.execute("""update public.halftime_prediction_archive set final_home_score=%s,final_away_score=%s,finished_at=%s,result_verified=true,verification_source=%s,verified_at=now() where match_key=%s and result_verified=false""", (home,away,datetime.now(timezone.utc),"api-football",match_key))
            return cur.rowcount == 1
    async def record(self, match, context, analysis):
        await asyncio.to_thread(self._record_sync, match, context, analysis)
    async def pending(self, limit=10):
        return await asyncio.to_thread(self._pending_sync, limit)
    async def verify(self, match_key, result):
        return await asyncio.to_thread(self._verify_sync, match_key, result)

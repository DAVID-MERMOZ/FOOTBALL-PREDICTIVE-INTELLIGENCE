from __future__ import annotations
import asyncio, json
from datetime import datetime
from typing import Any

class PostgresHalfTimeArchive:
    def __init__(self, database_url: str):
        if not database_url: raise ValueError('DATABASE_URL requis')
        self.database_url = database_url
    def _connect(self):
        import psycopg
        return psycopg.connect(self.database_url)
    def _record_sync(self, context: Any, analysis: dict[str, Any]) -> None:
        stamp = context.observed_at
        if isinstance(stamp, str): stamp = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        if stamp.tzinfo is None: raise ValueError('observed_at doit être timezone-aware')
        snapshot = {'match_id': context.match_id, 'home_team': context.home_team, 'away_team': context.away_team, 'home_score': context.home_score, 'away_score': context.away_score, 'observed_at': context.observed_at, 'optional_data': context.optional_data, 'available_optional_fields': list(context.available_optional_fields), 'missing_optional_fields': list(context.missing_optional_fields), 'data_coverage': context.data_coverage}
        sql = '''insert into public.halftime_prediction_archive (match_key, observed_at, home_team, away_team, halftime_home_score, halftime_away_score, context_snapshot, analysis_snapshot) values (%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb) on conflict (match_key) do nothing'''
        with self._connect() as conn:
            conn.execute(sql, (context.match_id, stamp, context.home_team, context.away_team, context.home_score, context.away_score, json.dumps(snapshot, default=str), json.dumps(analysis, default=str)))
    async def record(self, match: dict[str, Any], context: Any, analysis: dict[str, Any]) -> None:
        await asyncio.to_thread(self._record_sync, context, analysis)

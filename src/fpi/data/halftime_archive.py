from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any


def _timestamp(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("timestamp doit être timezone-aware")
    return value.astimezone(timezone.utc)


class PostgresHalfTimeArchive:
    def __init__(self, database_url: str):
        if not database_url:
            raise ValueError("DATABASE_URL requis")
        self.database_url = database_url

    def _connect(self):
        import psycopg
        return psycopg.connect(self.database_url)

    def _record_sync(self, match: dict[str, Any], context: Any, analysis: dict[str, Any]):
        observed_at = _timestamp(context.observed_at)
        if observed_at is None:
            raise ValueError("observed_at requis")
        kickoff_at = _timestamp(match.get("kickoff_at") or match.get("kickoff") or match.get("date"))
        snapshot = {
            "match_id": context.match_id,
            "home_team": context.home_team,
            "away_team": context.away_team,
            "home_score": context.home_score,
            "away_score": context.away_score,
            "observed_at": observed_at.isoformat(),
            "optional_data": context.optional_data,
            "available_optional_fields": list(context.available_optional_fields),
            "missing_optional_fields": list(context.missing_optional_fields),
            "data_coverage": context.data_coverage,
        }
        sql = """
            insert into public.halftime_prediction_archive
            (match_key, source_fixture_id, kickoff_at, observed_at, predicted_at,
             prediction_type, status, prediction_archived_before_final,
             home_team, away_team, halftime_home_score, halftime_away_score,
             context_snapshot, analysis_snapshot)
            values (%s,%s,%s,%s,%s,'half_time','pending',true,%s,%s,%s,%s,%s::jsonb,%s::jsonb)
            on conflict (match_key) do nothing
        """
        source_id = match.get("source_id")
        with self._connect() as conn:
            conn.execute(sql, (
                context.match_id,
                str(source_id) if source_id is not None else None,
                kickoff_at,
                observed_at,
                observed_at,
                context.home_team,
                context.away_team,
                context.home_score,
                context.away_score,
                json.dumps(snapshot, default=str),
                json.dumps(analysis, default=str),
            ))
            # Archive d'apprentissage séparée: la ligne est écrite dans la même
            # transaction que l'archive HT, avec une clé stable anti-doublon.
            model = analysis.get("model") if isinstance(analysis.get("model"), dict) else {}
            model_id = model.get("model_id") or "unvalidated"
            model_version = model.get("version") or "unknown"
            prediction_key = f"{context.match_id}|half_time|{model_id}|{model_version}"
            probabilities = analysis.get("probabilities")
            if not isinstance(probabilities, dict):
                probabilities = None
            conn.execute(
                """insert into public.fpi_prediction_archive
                   (prediction_key,match_key,source_provider,source_fixture_id,
                    prediction_type,observed_at,predicted_at,home_team,away_team,
                    home_score,away_score,prediction_status,predicted_outcome,
                    probabilities,model_id,model_version,evaluation_id,
                    model_validation_status,model_evaluation_sample_size,
                    context_snapshot,analysis_snapshot)
                   values (%s,%s,'api-football',%s,'half_time',%s,%s,%s,%s,%s,%s,
                           %s,%s,%s::jsonb,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb)
                   on conflict (prediction_key) do nothing""",
                (
                    prediction_key, context.match_id,
                    str(source_id) if source_id is not None else None,
                    observed_at, observed_at, context.home_team, context.away_team,
                    context.home_score, context.away_score,
                    str(analysis.get("status") or "unknown"),
                    str(analysis.get("prediction")) if analysis.get("prediction") is not None else None,
                    json.dumps(probabilities) if probabilities is not None else None,
                    str(model_id), str(model_version), model.get("evaluation_id"),
                    model.get("validation_status"), model.get("evaluation_sample_size"),
                    json.dumps(snapshot, default=str), json.dumps(analysis, default=str),
                ),
            )

    def _pending_sync(self, limit: int):
        with self._connect() as conn:
            rows = conn.execute(
                """select match_key,source_fixture_id
                   from public.halftime_prediction_archive
                   where result_verified=false and source_fixture_id is not null
                   order by coalesce(last_result_check_at, observed_at) asc,
                            observed_at asc limit %s""",
                (limit,),
            ).fetchall()
        return [{"match_key": row[0], "source_fixture_id": row[1]} for row in rows]

    def _mark_checked_sync(self, match_key: str):
        """Faire tourner les matchs non terminés pour éviter qu'ils bloquent la file."""
        with self._connect() as conn:
            conn.execute(
                """update public.halftime_prediction_archive
                   set last_result_check_at=now(),
                       result_check_attempts=result_check_attempts+1
                   where match_key=%s and result_verified=false""",
                (match_key,),
            )

    def _verify_sync(self, match_key: str, result: dict[str, Any]):
        status = str(result.get("status") or "").upper()
        home, away = result.get("home_score"), result.get("away_score")
        if status not in {"FT", "AET", "PEN"}:
            return False
        if any(isinstance(value, bool) or not isinstance(value, int) or value < 0
               for value in (home, away)):
            return False
        # L'API confirme un résultat final, mais ne fournit pas l'heure exacte du coup de sifflet.
        # On conserve donc result_checked_at et on ne fabrique jamais finished_at.
        with self._connect() as conn:
            cur = conn.execute(
                """update public.halftime_prediction_archive
                   set final_home_score=%s, final_away_score=%s,
                       status='finished', result_verified=true,
                       verification_source='api-football',
                       result_checked_at=now(), verified_at=now()
                   where match_key=%s and result_verified=false""",
                (home, away, match_key),
            )
            return cur.rowcount == 1

    def _historical_outcomes_sync(self, before: datetime, limit: int = 5000):
        """Résultats HT vérifiés avant l'instant de prédiction (anti-fuite temporelle)."""
        with self._connect() as conn:
            rows = conn.execute(
                """select halftime_home_score, halftime_away_score,
                          final_home_score, final_away_score, observed_at, result_checked_at
                   from public.halftime_prediction_archive
                   where result_verified=true and status='finished'
                     and observed_at < %s and result_checked_at < %s
                     and final_home_score is not null and final_away_score is not null
                   order by observed_at desc limit %s""",
                (before, before, limit),
            ).fetchall()
        return [{
            "halftime_home_score": row[0], "halftime_away_score": row[1],
            "final_home_score": row[2], "final_away_score": row[3],
            "observed_at": row[4], "result_checked_at": row[5],
        } for row in rows]

    def historical_outcomes_before(self, before: datetime, limit: int = 5000):
        stamp = _timestamp(before)
        if stamp is None:
            raise ValueError("before doit être timezone-aware")
        return self._historical_outcomes_sync(stamp, limit)

    async def historical_outcomes(self, before: datetime, limit: int = 5000):
        stamp = _timestamp(before)
        if stamp is None:
            raise ValueError("before doit être timezone-aware")
        return await asyncio.to_thread(self._historical_outcomes_sync, stamp, limit)

    def _validation_records_sync(self):
        with self._connect() as conn:
            rows = conn.execute(
                """select match_key,kickoff_at,observed_at,predicted_at,
                          prediction_type,status,prediction_archived_before_final,
                          final_home_score,final_away_score,result_verified,
                          result_checked_at,analysis_snapshot
                   from public.halftime_prediction_archive
                   where result_verified=true"""
            ).fetchall()
        records = []
        for row in rows:
            analysis = row[11] or {}
            records.append({
                "match_id": row[0],
                "kickoff_at": row[1],
                "observed_at": row[2],
                "predicted_at": row[3],
                "prediction_type": row[4],
                "status": row[5],
                "prediction_archived_before_final": row[6],
                "final_home_score": row[7],
                "final_away_score": row[8],
                "verified": row[9],
                # C'est l'heure de consultation du résultat, pas le coup de sifflet final.
                "result_verified_at": row[10],
                "probabilities": analysis.get("probabilities"),
            })
        return records

    async def record(self, match, context, analysis):
        await asyncio.to_thread(self._record_sync, match, context, analysis)

    async def pending(self, limit=10):
        return await asyncio.to_thread(self._pending_sync, limit)

    async def verify(self, match_key, result):
        return await asyncio.to_thread(self._verify_sync, match_key, result)

    async def mark_checked(self, match_key):
        await asyncio.to_thread(self._mark_checked_sync, match_key)

    async def validation_records(self):
        return await asyncio.to_thread(self._validation_records_sync)

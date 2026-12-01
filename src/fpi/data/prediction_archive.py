from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import datetime, timezone
from typing import Any


def _utc(value: Any, fallback: datetime | None = None) -> datetime:
    if value is None:
        value = fallback or datetime.now(timezone.utc)
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("Les dates d'archive doivent inclure un fuseau horaire")
    return value.astimezone(timezone.utc)


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str, sort_keys=True)


class PostgresPredictionArchive:
    """Archive universelle idempotente des predictions; jamais de rapprochement par nom seul."""

    def __init__(self, database_url: str, provider_code: str = "api-football"):
        if not database_url:
            raise ValueError("DATABASE_URL requis")
        self.database_url = database_url
        self.provider_code = provider_code

    def _connect(self):
        import psycopg
        return psycopg.connect(self.database_url)

    def _record_sync(self, match: dict[str, Any], context: Any, analysis: dict[str, Any]) -> str:
        predicted_at = _utc(context.observed_at)
        fixture_id = match.get("source_id") or match.get("fixture_id")
        canonical_id = str(match.get("canonical_id") or context.match_id)
        prediction_type = str(analysis.get("prediction_type") or "half_time")
        model = analysis.get("model") if isinstance(analysis.get("model"), dict) else {}
        probabilities = analysis.get("probabilities")
        probabilities = probabilities if isinstance(probabilities, dict) else {}
        # Une relance identique ne crée pas de doublon; une nouvelle entrée ou
        # une nouvelle sortie du modèle produit une nouvelle empreinte.
        snapshot_fingerprint = hashlib.sha256(
            (_json({"match": match, "context": {
                "home_score": context.home_score, "away_score": context.away_score,
                "optional_data": context.optional_data,
            }}) + _json(analysis)).encode("utf-8")
        ).hexdigest()
        explicit_id = analysis.get("prediction_id")
        key_material = "|".join((
            self.provider_code, str(fixture_id or canonical_id), prediction_type,
            str(model.get("model_id") or "unmodelled"),
            str(model.get("version") or "unknown"),
            str(explicit_id or snapshot_fingerprint),
        ))
        prediction_key = hashlib.sha256(key_material.encode("utf-8")).hexdigest()
        input_snapshot = {
            "match": match,
            "context": {
                "match_id": context.match_id,
                "home_team": context.home_team,
                "away_team": context.away_team,
                "home_score": context.home_score,
                "away_score": context.away_score,
                "observed_at": predicted_at.isoformat(),
                "optional_data": context.optional_data,
                "available_optional_fields": list(context.available_optional_fields),
                "missing_optional_fields": list(context.missing_optional_fields),
                "data_coverage": context.data_coverage,
            },
        }
        sql = """
          insert into public.prediction_archive
          (prediction_key, canonical_match_key, provider_code, source_fixture_id,
           prediction_type, competition_name, season_label, kickoff_at, home_team,
           away_team, observed_at, predicted_at, model_id, model_version,
           evaluation_id, model_validation_status, evaluation_sample_size,
           predicted_outcome, probability_home, probability_draw, probability_away,
           input_snapshot, prediction_snapshot)
          values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                  %s,%s,%s,%s,%s::jsonb,%s::jsonb)
          on conflict (prediction_key) do nothing
        """
        kickoff = match.get("kickoff_at") or match.get("kickoff") or match.get("date")
        kickoff_at = _utc(kickoff) if kickoff else None
        sample = model.get("evaluation_sample_size")
        if isinstance(sample, bool) or not isinstance(sample, int):
            sample = None
        with self._connect() as conn:
            conn.execute(sql, (
                prediction_key, canonical_id, self.provider_code,
                str(fixture_id) if fixture_id is not None else None,
                prediction_type, match.get("competition_name") or match.get("league_name"),
                match.get("season_label"), kickoff_at, str(context.home_team or ""),
                str(context.away_team or ""), predicted_at, predicted_at,
                model.get("model_id"), model.get("version"), model.get("evaluation_id"),
                model.get("validation_status"), sample, analysis.get("prediction"),
                probabilities.get("home"), probabilities.get("draw"), probabilities.get("away"),
                _json(input_snapshot), _json(analysis),
            ))
        return prediction_key

    async def record(self, match: dict[str, Any], context: Any, analysis: dict[str, Any]) -> str:
        return await asyncio.to_thread(self._record_sync, match, context, analysis)

    def export_rows(self, verified_only: bool = False, limit: int = 100000) -> list[dict[str, Any]]:
        if limit < 1 or limit > 100000:
            raise ValueError("limit doit être compris entre 1 et 100000")
        table = "prediction_learning_dataset" if verified_only else "prediction_archive"
        with self._connect() as conn:
            cur = conn.execute(
                f"select * from public.{table} order by predicted_at asc limit %s", (limit,)
            )
            columns = [item.name for item in cur.description]
            return [dict(zip(columns, row)) for row in cur.fetchall()]

    async def export(self, verified_only: bool = False, limit: int = 100000):
        return await asyncio.to_thread(self.export_rows, verified_only, limit)

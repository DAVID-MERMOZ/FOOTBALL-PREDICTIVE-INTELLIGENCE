from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any


class PostgresDailyQuotaGuard:
    """Réservation atomique de requêtes par fournisseur et jour UTC.

    Le compteur est conservé en base: les redémarrages du service ne remettent
    pas le quota à zéro. Une réservation est consommée avant l'appel réseau.
    """
    def __init__(self, database_url: str, provider: str = "api-football", daily_limit: int = 90):
        if not database_url:
            raise ValueError("DATABASE_URL requis")
        if daily_limit < 1:
            raise ValueError("daily_limit doit être positif")
        self.database_url = database_url
        self.provider = provider
        self.daily_limit = daily_limit

    def _check_ready_sync(self) -> None:
        import psycopg
        required = {
            "provider_daily_request_usage": {
                "provider", "usage_date", "request_count", "daily_limit",
            },
            "notification_deliveries": {
                "match_key", "notification_key", "status", "attempt_count",
                "claimed_at", "sent_at", "telegram_message_id", "last_error",
            },
            "halftime_prediction_archive": {
                "match_key", "source_fixture_id", "kickoff_at", "observed_at",
                "predicted_at", "prediction_type", "status",
                "prediction_archived_before_final", "final_home_score",
                "final_away_score", "result_verified", "result_checked_at",
                "analysis_snapshot", "context_snapshot",
            },
        }
        with psycopg.connect(self.database_url) as conn:
            rows = conn.execute(
                """
                select table_name, column_name
                from information_schema.columns
                where table_schema = 'public'
                  and table_name = any(%s)
                """,
                (list(required),),
            ).fetchall()
        present: dict[str, set[str]] = {}
        for table_name, column_name in rows:
            present.setdefault(table_name, set()).add(column_name)
        missing = [
            f"{table}.{column}"
            for table, columns in required.items()
            for column in sorted(columns - present.get(table, set()))
        ]
        if missing:
            raise RuntimeError(
                "Schéma Supabase FPI incomplet (migrations manquantes): "
                + ", ".join(missing)
            )

    async def check_ready(self) -> None:
        """Vérifie au démarrage que les tables runtime sont installées."""
        await asyncio.to_thread(self._check_ready_sync)

    def _reserve_sync(self) -> bool:
        import psycopg
        day = datetime.now(timezone.utc).date()
        with psycopg.connect(self.database_url) as conn:
            row = conn.execute(
                """
                insert into public.provider_daily_request_usage
                    (provider, usage_date, request_count, daily_limit, updated_at)
                values (%s, %s, 1, %s, now())
                on conflict (provider, usage_date) do update
                   set request_count = provider_daily_request_usage.request_count + 1,
                       daily_limit = excluded.daily_limit,
                       updated_at = now()
                 where provider_daily_request_usage.request_count < excluded.daily_limit
                returning request_count
                """,
                (self.provider, day, self.daily_limit),
            ).fetchone()
        return row is not None

    async def reserve(self) -> bool:
        return await asyncio.to_thread(self._reserve_sync)


class QuotaGuardedProvider:
    """Décorateur empêchant un appel API si le quota quotidien est réservé."""
    def __init__(self, provider: Any, quota_guard: PostgresDailyQuotaGuard):
        self.provider = provider
        self.quota_guard = quota_guard

    async def fetch(self, resource: str, **params: Any) -> dict[str, Any]:
        if not await self.quota_guard.reserve():
            raise RuntimeError(
                f"Quota quotidien réservé épuisé pour {self.quota_guard.provider}"
            )
        return await self.provider.fetch(resource, **params)

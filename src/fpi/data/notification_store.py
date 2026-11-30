"""Déduplication persistante des alertes mi-temps via PostgreSQL/Supabase."""
from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any


class PostgresDeliveryStore:
    """Réservation atomique d'une notification, avec bail pour reprendre après crash.

    Nécessite la migration 20261130140000_halftime_notification_outbox.sql.
    À utiliser uniquement côté serveur avec DATABASE_URL/service_role.
    """

    def __init__(self, database_url: str, lease_seconds: int = 300):
        if not database_url:
            raise ValueError("DATABASE_URL est requis pour la déduplication persistante")
        if lease_seconds < 30:
            raise ValueError("lease_seconds doit être >= 30")
        self.database_url = database_url
        self.lease_seconds = lease_seconds

    def _connect(self):
        import psycopg
        return psycopg.connect(self.database_url)

    def _claim_sync(self, match_id: str, notification_key: str) -> bool:
        sql = """
            insert into public.notification_deliveries
                (match_key, notification_key, status, claimed_at, updated_at)
            values (%s, %s, 'processing', now(), now())
            on conflict (match_key, notification_key) do update
              set status = 'processing', claimed_at = now(), updated_at = now(),
                  attempt_count = public.notification_deliveries.attempt_count + 1,
                  last_error = null
              where public.notification_deliveries.status = 'failed'
                 or (public.notification_deliveries.status = 'processing'
                     and public.notification_deliveries.claimed_at
                         < now() - (%s * interval '1 second'))
            returning id
        """
        with self._connect() as conn:
            row = conn.execute(sql, (match_id, notification_key, self.lease_seconds)).fetchone()
            return row is not None

    def _complete_sync(self, match_id: str, notification_key: str, message_id: str | None) -> None:
        with self._connect() as conn:
            conn.execute(
                """update public.notification_deliveries
                   set status='sent', telegram_message_id=%s, sent_at=now(),
                       updated_at=now(), last_error=null
                   where match_key=%s and notification_key=%s and status='processing'""",
                (message_id, match_id, notification_key),
            )

    def _release_sync(self, match_id: str, notification_key: str, error: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """update public.notification_deliveries
                   set status='failed', last_error=%s, updated_at=now()
                   where match_key=%s and notification_key=%s and status='processing'""",
                (error[:1000], match_id, notification_key),
            )

    async def claim(self, match_id: str, notification_key: str) -> bool:
        return await asyncio.to_thread(self._claim_sync, match_id, notification_key)

    async def complete(self, match_id: str, notification_key: str, message_id: str | None) -> None:
        await asyncio.to_thread(self._complete_sync, match_id, notification_key, message_id)

    async def release(self, match_id: str, notification_key: str) -> None:
        await asyncio.to_thread(self._release_sync, match_id, notification_key, "Delivery attempt failed")

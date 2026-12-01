"""Point d'entrée serveur du surveillant mi-temps FPI.

Lancement: python -m fpi.live.service
Secrets requis dans l'environnement du serveur, jamais dans Git.
"""
from __future__ import annotations

import asyncio
import logging
import os

from fpi.config import settings
from fpi.data.notification_store import PostgresDeliveryStore
from fpi.data.halftime_archive import PostgresHalfTimeArchive
from fpi.data.prediction_archive import PostgresPredictionArchive
from fpi.data.provider_quota import PostgresDailyQuotaGuard, QuotaGuardedProvider
from fpi.ingestion.providers import ApiFootballProvider
from fpi.live.runner import HalfTimeRunner
from fpi.live.empirical_baseline import EmpiricalHalfTimeBaseline
from fpi.live.result_verifier import HalfTimeResultVerifier
from fpi.notifications.telegram import TelegramNotifier


async def build_runner() -> HalfTimeRunner:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        raise RuntimeError("Configurer TELEGRAM_BOT_TOKEN et TELEGRAM_CHAT_ID")
    if not settings.database_url:
        raise RuntimeError("Configurer DATABASE_URL et appliquer la migration outbox")
    if not settings.api_football_key:
        raise RuntimeError("Configurer API_FOOTBALL_KEY")
    raw_provider = ApiFootballProvider(api_key=settings.api_football_key)
    quota_guard = PostgresDailyQuotaGuard(settings.database_url, daily_limit=90)
    # Échoue immédiatement avec la liste des migrations manquantes.
    await quota_guard.check_ready()
    provider = QuotaGuardedProvider(raw_provider, quota_guard)
    notifier = TelegramNotifier(settings.telegram_bot_token, settings.telegram_chat_id)
    delivery_store = PostgresDeliveryStore(settings.database_url)

    async def fetch_live_matches():
        response = await provider.fetch("fixtures", live="all")
        return response.get("items", [])

    async def fetch_optional_data(resource, match):
        source_id = match.get("source_id")
        if source_id is None:
            return None
        response = await provider.fetch(
            resource,
            match_id=source_id,
            match_canonical_id=match.get("canonical_id"),
        )
        return response.get("items") or None

    archive_store = PostgresHalfTimeArchive(settings.database_url)
    prediction_archive_store = PostgresPredictionArchive(settings.database_url)
    # Baseline empirique en mode expérimental : elle archive des estimations
    # seulement à partir de résultats HT vérifiés antérieurs. Le garde-fou
    # du runner interdit toute notification tant que le modèle n'est pas validé.
    predictor = EmpiricalHalfTimeBaseline(archive_store.historical_outcomes_before)
    runner = HalfTimeRunner(
        fetch_live_matches=fetch_live_matches,
        fetch_optional_data=fetch_optional_data,
        notifier=notifier,
        delivery_store=delivery_store,
        archive_store=archive_store,
        prediction_archive_store=prediction_archive_store,
        predictor=predictor,
        optional_timeout=8.0,
        # API-Football gratuit: préserver le quota pour la détection live.
        # Les enrichissements seront activés avec un quota/provider supplémentaire.
        optional_resources=(),
    )
    runner.result_provider = provider
    return runner


async def main() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    runner = await build_runner()
    verifier = HalfTimeResultVerifier(runner.result_provider, runner.archive_store, batch_limit=5)
    mode = os.getenv("FPI_RUN_MODE", "continuous").strip().lower()
    logger = logging.getLogger("fpi.live")
    if mode == "live-once":
        logger.info("FPI scheduled live check started")
        results = await runner.poll_once()
        logger.info("FPI scheduled live check finished: %s", results)
        return
    if mode == "results-once":
        logger.info("FPI scheduled final-result verification started")
        result = await verifier.run_once()
        logger.info("FPI scheduled final-result verification finished: %s", result)
        return
    if mode != "continuous":
        raise RuntimeError("FPI_RUN_MODE doit être continuous, live-once ou results-once")
    logger.info("FPI halftime monitor started; persistent API-Football budget=90 requests/day; polling >=1200s")
    await asyncio.gather(
        runner.run_forever(interval_seconds=max(1200, settings.fpi_live_poll_seconds)),
        verifier.run_forever(interval_seconds=max(43200, settings.fpi_result_check_interval_seconds)),
    )


if __name__ == "__main__":
    asyncio.run(main())

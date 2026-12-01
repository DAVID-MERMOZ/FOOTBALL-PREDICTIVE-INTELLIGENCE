"""Orchestration mi-temps: collecte partielle, analyse puis notification."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Protocol

from fpi.live.halftime import build_half_time_context, run_half_time_prediction
from fpi.live.monitor import find_half_time_matches


class DeliveryStore(Protocol):
    async def claim(self, match_id: str, notification_key: str) -> bool: ...
    async def complete(self, match_id: str, notification_key: str, message_id: str | None) -> None: ...
    async def release(self, match_id: str, notification_key: str) -> None: ...


class InMemoryDeliveryStore:
    """Déduplication de processus pour tests/développement; pas persistante."""
    def __init__(self):
        self._claimed: set[tuple[str, str]] = set()
        self._completed: dict[tuple[str, str], str | None] = {}
        self._lock = asyncio.Lock()

    async def claim(self, match_id: str, notification_key: str) -> bool:
        key = (match_id, notification_key)
        async with self._lock:
            if key in self._claimed or key in self._completed:
                return False
            self._claimed.add(key)
            return True

    async def complete(self, match_id: str, notification_key: str, message_id: str | None) -> None:
        key = (match_id, notification_key)
        async with self._lock:
            self._claimed.discard(key)
            self._completed[key] = message_id

    async def release(self, match_id: str, notification_key: str) -> None:
        async with self._lock:
            self._claimed.discard((match_id, notification_key))


class HalfTimeRunner:
    """Les échecs des enrichissements facultatifs ne bloquent pas le message HT."""

    OPTIONAL_RESOURCES = ("statistics", "events", "lineups", "absences")

    @staticmethod
    def _has_prediction(analysis: dict[str, Any]) -> bool:
        """Require an explicit outcome and a complete normalized probability set."""
        import math

        outcome = analysis.get("prediction")
        probs = analysis.get("probabilities")
        # Une distribution normalisée ne prouve pas qu'un vrai modèle existe.
        # Exiger la traçabilité d'un modèle évalué avant toute notification.
        model = analysis.get("model")
        if not isinstance(model, dict):
            return False
        if not all(isinstance(model.get(key), str) and model.get(key).strip()
                   for key in ("model_id", "version", "evaluation_id")):
            return False
        if model.get("validation_status") != "validated":
            return False
        sample_size = model.get("evaluation_sample_size")
        if isinstance(sample_size, bool) or not isinstance(sample_size, int) or sample_size < 100:
            return False
        if outcome not in {"home", "draw", "away", "1", "N", "2"}:
            return False
        if not isinstance(probs, dict) or not {"home", "draw", "away"} <= set(probs):
            return False
        values = [probs.get("home"), probs.get("draw"), probs.get("away")]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values):
            return False
        if any(not math.isfinite(v) or v < 0 or v > 1 for v in values):
            return False
        return abs(sum(values) - 1.0) <= 0.02

    def __init__(
        self,
        *,
        fetch_live_matches: Callable[[], Awaitable[list[dict[str, Any]]]],
        fetch_optional_data: Callable[[str, dict[str, Any]], Awaitable[Any]],
        notifier: Any,
        predictor: Any = None,
        delivery_store: DeliveryStore | None = None,
        archive_store: Any = None,
        prediction_archive_store: Any = None,
        optional_timeout: float = 8.0,
        optional_resources: tuple[str, ...] | None = None,
    ):
        self.fetch_live_matches = fetch_live_matches
        self.fetch_optional_data = fetch_optional_data
        self.notifier = notifier
        self.predictor = predictor
        self.delivery_store = delivery_store or InMemoryDeliveryStore()
        self.archive_store = archive_store
        self.prediction_archive_store = prediction_archive_store
        self.optional_timeout = optional_timeout
        self.optional_resources = optional_resources if optional_resources is not None else self.OPTIONAL_RESOURCES

    async def _optional(self, resource: str, match: dict[str, Any]) -> Any:
        try:
            return await asyncio.wait_for(
                self.fetch_optional_data(resource, match), timeout=self.optional_timeout
            )
        except Exception:
            # Source indisponible, quota atteint ou timeout: donnée facultative ignorée.
            return None

    async def process_match(self, match: dict[str, Any]) -> dict[str, Any]:
        match_id = str(match.get("canonical_id") or match.get("match_id") or "")
        key = "halftime-v1"
        if not match_id:
            return {"status": "skipped", "reason": "missing_match_identity"}
        if not await self.delivery_store.claim(match_id, key):
            return {"status": "duplicate", "match_id": match_id}

        try:
            values = await asyncio.gather(*(
                self._optional(resource, match) for resource in self.optional_resources
            ))
            optional = dict(zip(self.optional_resources, values))
            context = build_half_time_context(
                match,
                observed_at=datetime.now(timezone.utc),
                statistics=optional.get("statistics"),
                events=optional.get("events"),
                lineups=optional.get("lineups"),
                absences=optional.get("absences"),
            )
            try:
                analysis = run_half_time_prediction(context, self.predictor)
            except Exception as prediction_error:
                # Une panne du moteur ne doit jamais devenir un pronostic fictif.
                logging.getLogger(__name__).exception(
                    "Moteur prédictif indisponible pour %s", match_id
                )
                analysis = {
                    "status": "prediction_error",
                    "prediction": None,
                    "probabilities": None,
                    "reason": str(prediction_error)[:300],
                    "data_coverage": context.data_coverage,
                    "missing_optional_fields": list(context.missing_optional_fields),
                }
            if self.archive_store is not None:
                try:
                    await self.archive_store.record(match, context, analysis)
                except Exception:
                    logging.getLogger(__name__).exception('Archivage HT impossible pour %s', match_id)
            # Archiver toute estimation effectivement calculée, même expérimentale.
            # Cela conserve les sorties à évaluer sans autoriser leur publication.
            has_estimate = (
                analysis.get("prediction") is not None
                or isinstance(analysis.get("probabilities"), dict)
            )
            if has_estimate:
                if self.prediction_archive_store is None:
                    raise RuntimeError("Archive universelle des prédictions non configurée")
                await self.prediction_archive_store.record(match, context, analysis)
            if not self._has_prediction(analysis):
                # Les estimations expérimentales restent archivées, mais jamais notifiées.
                await self.delivery_store.complete(match_id, key, None)
                return {
                    "status": "skipped_no_prediction", "match_id": match_id,
                    "data_coverage": context.data_coverage,
                    "missing_optional_fields": list(context.missing_optional_fields),
                }
            message = await self.notifier.send_half_time(match, analysis)
            message_id = str(message.get("message_id")) if message.get("message_id") is not None else None
            await self.delivery_store.complete(match_id, key, message_id)
            return {
                "status": "sent", "match_id": match_id,
                "data_coverage": context.data_coverage,
                "missing_optional_fields": list(context.missing_optional_fields),
                "message_id": message_id,
            }
        except Exception as exc:
            await self.delivery_store.release(match_id, key)
            return {"status": "failed", "match_id": match_id, "error": str(exc)}

    async def poll_once(self) -> list[dict[str, Any]]:
        """Une panne du flux principal est remontée; chaque match est isolé."""
        logger = logging.getLogger(__name__)
        cycle_started = datetime.now(timezone.utc)
        fixtures = await self.fetch_live_matches()
        candidates = find_half_time_matches(fixtures)
        logger.info(
            "FPI live poll: fixtures=%d halftime_candidates=%d observed_at=%s",
            len(fixtures), len(candidates), cycle_started.isoformat(),
        )
        results = await asyncio.gather(*(self.process_match(match) for match in candidates))
        counts: dict[str, int] = {}
        for result in results:
            status = str(result.get("status", "unknown"))
            counts[status] = counts.get(status, 0) + 1
            if status in {"failed", "skipped"}:
                logger.warning("FPI halftime match outcome: %s", result)
        logger.info("FPI live poll completed: outcomes=%s", counts)
        return results

    async def run_forever(self, interval_seconds: int = 60) -> None:
        if interval_seconds < 15:
            raise ValueError("interval_seconds doit être >= 15 secondes")
        while True:
            try:
                await self.poll_once()
            except Exception:
                # Le prochain cycle retentera; l'erreur reste visible dans les logs.
                logging.getLogger(__name__).exception("Échec du cycle de surveillance mi-temps")
            await asyncio.sleep(interval_seconds)

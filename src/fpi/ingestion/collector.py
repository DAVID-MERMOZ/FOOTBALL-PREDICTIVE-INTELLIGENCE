"""Orchestrateur de collecte FPI. Aucun format propriétaire n'est supposé."""
from __future__ import annotations

from typing import Any

from fpi.ingestion.contracts import IngestionBatch, make_batch


class FootballCollector:
    """Collecteur indépendant du fournisseur, qui exige une réponse normalisée."""

    def __init__(self, provider: Any):
        self.provider = provider

    async def collect(self, resource: str, **params: Any) -> IngestionBatch:
        payload = await self.provider.fetch(resource, **params)
        return make_batch(
            resource=resource,
            source_name=getattr(self.provider, "name", self.provider.__class__.__name__),
            payload=payload,
        )

    async def fetch_fixtures(self, **params: Any) -> IngestionBatch:
        return await self.collect("fixtures", **params)

    async def fetch_lineups_squads_absences(self, **params: Any) -> dict[str, IngestionBatch]:
        batches = {}
        for resource in ("lineups", "squads", "absences"):
            batches[resource] = await self.collect(resource, **params)
        return batches

    async def fetch_match_events_statistics(self, **params: Any) -> dict[str, IngestionBatch]:
        batches = {}
        for resource in ("events", "statistics"):
            batches[resource] = await self.collect(resource, **params)
        return batches

    async def fetch_final_results(self, **params: Any) -> IngestionBatch:
        return await self.collect("results", **params)

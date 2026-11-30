"""Agrégation multi-fournisseurs avec traçabilité et détection des conflits."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable


@dataclass
class SourceResult:
    source: str
    resource: str
    items: list[dict[str, Any]] = field(default_factory=list)
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    error: str | None = None


@dataclass
class AggregatedRecord:
    identity: str
    resource: str
    values: dict[str, Any]
    sources: list[str]
    conflicts: dict[str, dict[str, Any]]
    quality_score: float
    status: str


@dataclass
class AggregationReport:
    resource: str
    records: list[AggregatedRecord]
    source_results: list[SourceResult]
    successful_sources: int
    failed_sources: int


def _identity(resource: str, item: dict[str, Any]) -> str | None:
    """Use stable provider-neutral identifiers; never fuzzy-merge unknown records."""
    for key in ("canonical_id", "match_id", "fixture_id", "player_id", "team_id", "id"):
        value = item.get(key)
        if value is not None and str(value).strip():
            return f"{resource}:{value}"
    # A deterministic natural key is accepted only when all components exist.
    if resource == "fixtures":
        keys = ("home_team", "away_team", "kickoff")
        if all(item.get(k) for k in keys):
            return "fixtures:" + "|".join(str(item[k]).strip().lower() for k in keys)
    return None


def _canonical_value(value: Any) -> str:
    if isinstance(value, (dict, list)):
        import json
        return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return str(value).strip().lower()


def aggregate(resource: str, results: Iterable[SourceResult]) -> AggregationReport:
    """Merge same-identity records, expose field-level disagreement and provenance."""
    results = list(results)
    grouped: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for result in results:
        if result.error:
            continue
        for item in result.items:
            identity = _identity(resource, item)
            if identity is None:
                continue
            grouped.setdefault(identity, []).append((result.source, item))

    records: list[AggregatedRecord] = []
    for identity, observations in grouped.items():
        fields: dict[str, list[tuple[str, Any]]] = {}
        for source, item in observations:
            for key, value in item.items():
                if value is not None and key not in {"source", "source_id", "fetched_at"}:
                    fields.setdefault(key, []).append((source, value))

        merged: dict[str, Any] = {}
        conflicts: dict[str, dict[str, Any]] = {}
        for key, entries in fields.items():
            distinct: dict[str, list[str]] = {}
            values_by_key: dict[str, Any] = {}
            for source, value in entries:
                marker = _canonical_value(value)
                distinct.setdefault(marker, []).append(source)
                values_by_key[marker] = value
            if len(distinct) == 1:
                merged[key] = entries[0][1]
            else:
                conflicts[key] = {
                    "values": [
                        {"value": values_by_key[marker], "sources": sources}
                        for marker, sources in distinct.items()
                    ]
                }
                # Do not silently choose a conflicting value.
        distinct_sources = sorted({source for source, _ in observations})
        total_fields = max(len(fields), 1)
        agreement_fields = sum(1 for key in fields if key not in conflicts)
        agreement = agreement_fields / total_fields
        corroboration = min(len(distinct_sources) / 2, 1.0)
        score = round(100 * (0.65 * agreement + 0.35 * corroboration), 1)
        status = "CONFLICT" if conflicts else ("CORROBORATED" if len(distinct_sources) > 1 else "SINGLE_SOURCE")
        records.append(AggregatedRecord(
            identity=identity, resource=resource, values=merged,
            sources=distinct_sources, conflicts=conflicts,
            quality_score=score, status=status,
        ))

    successful = sum(1 for result in results if result.error is None)
    return AggregationReport(
        resource=resource, records=records, source_results=results,
        successful_sources=successful, failed_sources=len(results) - successful,
    )


class MultiSourceCollector:
    """Queries configured providers concurrently; each provider returns normalized items."""

    def __init__(self, providers: Iterable[Any], timeout_seconds: float = 20.0):
        self.providers = list(providers)
        self.timeout_seconds = timeout_seconds

    async def collect(self, resource: str, **params: Any) -> AggregationReport:
        async def one(provider: Any) -> SourceResult:
            name = getattr(provider, "name", provider.__class__.__name__)
            try:
                payload = await asyncio.wait_for(
                    provider.fetch(resource, **params), timeout=self.timeout_seconds
                )
                items = payload.get("items")
                if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
                    raise ValueError("Le fournisseur doit renvoyer {'items': [objets]} normalisé")
                return SourceResult(source=name, resource=resource, items=items)
            except Exception as exc:
                return SourceResult(source=name, resource=resource, error=f"{type(exc).__name__}: {exc}")

        results = await asyncio.gather(*(one(p) for p in self.providers))
        return aggregate(resource, results)

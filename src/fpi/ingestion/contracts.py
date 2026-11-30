"""Contrats internes neutres vis-à-vis du fournisseur de données football."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Any


SUPPORTED_RESOURCES = {
    "fixtures",
    "lineups",
    "squads",
    "absences",
    "events",
    "statistics",
    "results",
}


@dataclass(frozen=True)
class RawPayload:
    resource: str
    fetched_at: datetime
    payload: dict[str, Any]
    payload_hash: str


@dataclass(frozen=True)
class IngestionBatch:
    resource: str
    source_name: str
    fetched_at: datetime
    records: tuple[dict[str, Any], ...]
    raw_payload: RawPayload


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def make_batch(
    resource: str,
    source_name: str,
    payload: dict[str, Any],
    fetched_at: datetime | None = None,
) -> IngestionBatch:
    if resource not in SUPPORTED_RESOURCES:
        raise ValueError(f"Ressource FPI non prise en charge: {resource}")
    if not isinstance(payload, dict):
        raise TypeError("La réponse fournisseur doit être un objet JSON")
    records = payload.get("items")
    if records is None:
        raise ValueError(
            "Réponse non normalisée: l'adaptateur fournisseur doit fournir une liste 'items'"
        )
    if not isinstance(records, list) or any(not isinstance(row, dict) for row in records):
        raise ValueError("'items' doit être une liste d'objets JSON")
    timestamp = fetched_at or utc_now()
    if timestamp.tzinfo is None:
        raise ValueError("fetched_at doit inclure un fuseau horaire")
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    raw = RawPayload(
        resource=resource,
        fetched_at=timestamp.astimezone(timezone.utc),
        payload=payload,
        payload_hash=sha256(canonical.encode("utf-8")).hexdigest(),
    )
    return IngestionBatch(
        resource=resource,
        source_name=source_name,
        fetched_at=timestamp.astimezone(timezone.utc),
        records=tuple(records),
        raw_payload=raw,
    )

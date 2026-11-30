"""Sélection des rencontres actuellement à la mi-temps."""
from __future__ import annotations

from typing import Any

from fpi.live.halftime import is_half_time


def find_half_time_matches(fixtures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Retourne uniquement les matchs HT identifiables; ignore les autres statuts."""
    selected = []
    seen: set[str] = set()
    for match in fixtures:
        if not isinstance(match, dict) or not is_half_time(match):
            continue
        match_id = match.get("canonical_id") or match.get("match_id")
        if not match_id:
            continue
        key = str(match_id)
        if key in seen:
            continue
        seen.add(key)
        selected.append(match)
    return selected

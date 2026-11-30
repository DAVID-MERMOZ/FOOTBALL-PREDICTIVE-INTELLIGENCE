"""Mi-temps: validation souple, contexte partiel et prédiction explicable.

Seules l'identité du match, le statut HT, le score et un horodatage UTC
sont bloquants. Les statistiques, événements, compositions et métriques
avancées sont facultatifs: leur absence réduit la couverture, pas l'éligibilité.
Aucun pourcentage n'est fabriqué lorsqu'aucun modèle validé n'est injecté.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol


OPTIONAL_FIELDS = (
    "statistics", "events", "lineups", "absences", "tactical_data",
    "player_metrics", "odds",
)


def _utc_timestamp(value: str | datetime) -> str:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else value
    if dt.tzinfo is None:
        raise ValueError("observed_at doit inclure un fuseau horaire")
    return dt.astimezone(timezone.utc).isoformat()


def is_half_time(match: dict[str, Any]) -> bool:
    """Ne reconnaît que les statuts HT explicites; PAUSED seul est ambigu."""
    status = str(match.get("status") or "").strip().upper().replace("-", "_").replace(" ", "_")
    return status in {"HT", "HALF_TIME", "HALFTIME", "1ST_HALF_ENDED"}


@dataclass(frozen=True)
class HalfTimeContext:
    match_id: str
    home_team: str | None
    away_team: str | None
    home_score: int
    away_score: int
    observed_at: str
    optional_data: dict[str, Any]
    available_optional_fields: tuple[str, ...]
    missing_optional_fields: tuple[str, ...]
    data_coverage: float


def build_half_time_context(
    match: dict[str, Any],
    *,
    observed_at: str | datetime,
    statistics: Any = None,
    events: Any = None,
    lineups: Any = None,
    absences: Any = None,
    tactical_data: Any = None,
    player_metrics: Any = None,
    odds: Any = None,
) -> HalfTimeContext:
    """Construit un contexte même si toutes les données secondaires manquent."""
    if not is_half_time(match):
        raise ValueError("Le match n'est pas explicitement à la mi-temps")
    match_id = match.get("canonical_id") or match.get("match_id")
    if not match_id:
        raise ValueError("Identité canonique du match absente")
    home_score, away_score = match.get("home_score"), match.get("away_score")
    if (isinstance(home_score, bool) or not isinstance(home_score, int) or home_score < 0
            or isinstance(away_score, bool) or not isinstance(away_score, int) or away_score < 0):
        raise ValueError("Score de mi-temps absent ou invalide")
    stamp = _utc_timestamp(observed_at)
    supplied = {
        "statistics": statistics, "events": events, "lineups": lineups,
        "absences": absences, "tactical_data": tactical_data,
        "player_metrics": player_metrics, "odds": odds,
    }
    available = tuple(k for k, v in supplied.items() if v is not None)
    missing = tuple(k for k, v in supplied.items() if v is None)
    return HalfTimeContext(
        match_id=str(match_id), home_team=match.get("home_team"),
        away_team=match.get("away_team"), home_score=home_score,
        away_score=away_score, observed_at=stamp, optional_data=supplied,
        available_optional_fields=available, missing_optional_fields=missing,
        data_coverage=len(available) / len(OPTIONAL_FIELDS),
    )


class HalfTimePredictor(Protocol):
    def predict(self, context: HalfTimeContext) -> dict[str, Any]: ...


class NoValidatedModel:
    """Fail-closed: fournit le contexte, mais ne simule pas de probabilités."""
    def predict(self, context: HalfTimeContext) -> dict[str, Any]:
        return {
            "status": "no_validated_model",
            "prediction": None,
            "probabilities": None,
            "reason": "Aucun modèle mi-temps validé et approuvé n'est configuré.",
            "data_coverage": context.data_coverage,
            "missing_optional_fields": list(context.missing_optional_fields),
        }


def run_half_time_prediction(context: HalfTimeContext, predictor: HalfTimePredictor | None = None) -> dict[str, Any]:
    """Les données facultatives ne bloquent jamais l'appel du modèle."""
    active = predictor or NoValidatedModel()
    result = active.predict(context)
    if not isinstance(result, dict):
        raise TypeError("Le prédicteur doit retourner un dictionnaire")
    result.setdefault("data_coverage", context.data_coverage)
    result.setdefault("missing_optional_fields", list(context.missing_optional_fields))
    return result

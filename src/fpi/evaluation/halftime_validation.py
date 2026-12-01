"""Validation des prédictions émises à la mi-temps.

Le résultat final est vérifié par une source externe. L'API utilisée ne donnant
pas l'heure exacte du coup de sifflet, result_verified_at est une heure de
consultation du résultat, et non finished_at. La preuve d'antériorité repose
sur l'archive créée lorsque le statut du match était explicitement HT.
Aucun entraînement ni activation automatique n'est effectué ici.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping

OUTCOMES = ("home", "draw", "away")


def _utc(value: Any) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("timestamp timezone-aware requis")
    return value.astimezone(timezone.utc)


def _result(row: Mapping[str, Any]) -> str:
    home, away = row.get("final_home_score"), row.get("final_away_score")
    if (isinstance(home, bool) or not isinstance(home, int) or home < 0
            or isinstance(away, bool) or not isinstance(away, int) or away < 0):
        raise ValueError("score final invalide")
    return "home" if home > away else "away" if home < away else "draw"


def _probs(row: Mapping[str, Any]) -> tuple[float, float, float]:
    raw = row.get("probabilities")
    if not isinstance(raw, Mapping):
        raise ValueError("probabilities home/draw/away requises")
    values = tuple(float(raw.get(key)) for key in OUTCOMES)
    if any(not math.isfinite(value) or not 0 <= value <= 1 for value in values):
        raise ValueError("probabilité invalide")
    if not math.isclose(sum(values), 1.0, abs_tol=1e-6):
        raise ValueError("les probabilités doivent totaliser 1")
    return values


def eligible_halftime_records(records: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Ne conserve que les archives HT antérieures au résultat final vérifié."""
    eligible: list[tuple[datetime, dict[str, Any]]] = []
    seen: set[str] = set()
    for row in records:
        if row.get("verified") is not True or row.get("status") != "finished":
            continue
        if row.get("prediction_type") != "half_time":
            continue
        if row.get("prediction_archived_before_final") is not True:
            continue
        match_id = str(row.get("match_id") or "")
        if not match_id or match_id in seen:
            continue
        kickoff = _utc(row.get("kickoff_at"))
        observed = _utc(row.get("observed_at"))
        predicted = _utc(row.get("predicted_at"))
        checked = _utc(row.get("result_verified_at"))
        if not kickoff <= observed <= predicted < checked:
            continue
        # Certaines archives HT légitimes précèdent l'activation de la baseline
        # et ne contiennent donc aucune probabilité. Elles ne doivent pas faire
        # échouer tout le rapport: elles sont exclues de l'échantillon évalué.
        try:
            _probs(row)
            _result(row)
        except (TypeError, ValueError, KeyError, OverflowError):
            continue
        seen.add(match_id)
        eligible.append((kickoff, dict(row)))
    eligible.sort(key=lambda pair: pair[0])
    return [row for _, row in eligible]


def chronological_halftime_holdout(
    records: Iterable[Mapping[str, Any]], *, minimum_records: int = 100,
    holdout_fraction: float = 0.2,
) -> dict[str, Any]:
    if minimum_records < 1 or not 0 < holdout_fraction < 0.5:
        raise ValueError("paramètres invalides")
    rows = eligible_halftime_records(records)
    if len(rows) < minimum_records:
        return {"eligible": False, "reason": "insufficient_verified_halftime_history",
                "verified_records": len(rows), "train": [], "holdout": []}
    split = max(1, min(len(rows) - 1, int(len(rows) * (1 - holdout_fraction))))
    return {"eligible": True, "reason": None, "verified_records": len(rows),
            "train": rows[:split], "holdout": rows[split:]}


def evaluate_halftime_probabilities(records: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    rows = list(records)
    if not rows:
        raise ValueError("aucune archive HT éligible à évaluer")
    brier = logloss = 0.0
    correct = 0
    for row in rows:
        probabilities = _probs(row)
        actual = _result(row)
        index = OUTCOMES.index(actual)
        brier += sum((value - (1.0 if i == index else 0.0)) ** 2
                     for i, value in enumerate(probabilities)) / 2
        logloss -= math.log(max(probabilities[index], 1e-15))
        correct += OUTCOMES[probabilities.index(max(probabilities))] == actual
    count = len(rows)
    return {"sample_size": count, "brier_score": brier / count,
            "log_loss": logloss / count, "accuracy": correct / count,
            "note": "Évaluation descriptive sur archives HT vérifiées; aucune garantie."}

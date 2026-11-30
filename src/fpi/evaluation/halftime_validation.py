"""Validation dédiée aux prédictions émises à la mi-temps.

Une prédiction HT est légitime après le coup d'envoi, mais doit être archivée
avant la fin du match. Les résultats doivent être vérifiés indépendamment.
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
    values = tuple(float(raw.get(k)) for k in OUTCOMES)
    if any(not math.isfinite(v) or not 0 <= v <= 1 for v in values):
        raise ValueError("probabilité invalide")
    if not math.isclose(sum(values), 1.0, abs_tol=1e-6):
        raise ValueError("les probabilités doivent totaliser 1")
    return values


def eligible_halftime_records(records: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Garde les archives HT authentiques, antérieures à la fin et vérifiées."""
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
        observed = _utc(row.get("observed_at"))
        predicted = _utc(row.get("predicted_at"))
        finished = _utc(row.get("finished_at"))
        kickoff = _utc(row.get("kickoff_at"))
        if not kickoff <= observed <= predicted < finished:
            continue
        _probs(row)
        _result(row)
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
        raise ValueError("aucune archive HT à évaluer")
    brier = logloss = 0.0
    correct = 0
    for row in rows:
        p = _probs(row)
        actual = _result(row)
        index = OUTCOMES.index(actual)
        brier += sum((value - (1.0 if i == index else 0.0)) ** 2
                     for i, value in enumerate(p)) / 2
        logloss -= math.log(max(p[index], 1e-15))
        correct += OUTCOMES[p.index(max(p))] == actual
    n = len(rows)
    return {"sample_size": n, "brier_score": brier / n,
            "log_loss": logloss / n, "accuracy": correct / n,
            "note": "Évaluation descriptive sur archives HT vérifiées; aucune garantie."}

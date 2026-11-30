"""Évaluation chronologique et garde-fous avant activation d'un modèle.

Aucune fonction de ce module n'entraîne automatiquement un modèle.
Les prédictions doivent avoir été archivées avant le coup d'envoi et les
résultats doivent être terminés et vérifiés.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping

OUTCOMES = ("home", "draw", "away")


def _aware(value: Any) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("timestamp timezone-aware requis")
    return value.astimezone(timezone.utc)


def _probabilities(row: Mapping[str, Any]) -> tuple[float, float, float]:
    raw = row.get("probabilities")
    if not isinstance(raw, Mapping):
        raise ValueError("probabilities doit contenir home, draw, away")
    values = tuple(float(raw.get(key)) for key in OUTCOMES)
    if any(not math.isfinite(v) or v < 0 or v > 1 for v in values):
        raise ValueError("probabilité hors intervalle [0,1]")
    if not math.isclose(sum(values), 1.0, abs_tol=1e-6):
        raise ValueError("les probabilités doivent totaliser 1")
    return values


def _outcome(row: Mapping[str, Any]) -> str:
    home, away = row.get("home_score"), row.get("away_score")
    if (isinstance(home, bool) or not isinstance(home, int) or home < 0
            or isinstance(away, bool) or not isinstance(away, int) or away < 0):
        raise ValueError("score final invalide")
    return "home" if home > away else "away" if home < away else "draw"


def chronological_holdout(
    records: Iterable[Mapping[str, Any]], *, minimum_records: int = 100,
    holdout_fraction: float = 0.2,
) -> dict[str, Any]:
    """Sépare chronologiquement les archives; aucun mélange aléatoire."""
    if minimum_records < 1 or not 0 < holdout_fraction < 0.5:
        raise ValueError("paramètres de validation invalides")
    eligible = []
    seen = set()
    for row in records:
        if row.get("verified") is not True or row.get("status") != "finished":
            continue
        if row.get("prediction_archived_before_kickoff") is not True:
            continue
        match_id = row.get("match_id")
        if not match_id or match_id in seen:
            continue
        kickoff = _aware(row.get("kickoff_at"))
        predicted_at = _aware(row.get("predicted_at"))
        if predicted_at >= kickoff:
            continue
        _probabilities(row)
        _outcome(row)
        seen.add(match_id)
        eligible.append((kickoff, dict(row)))
    eligible.sort(key=lambda item: item[0])
    n = len(eligible)
    if n < minimum_records:
        return {
            "eligible": False, "reason": "insufficient_verified_history",
            "verified_records": n, "required_records": minimum_records,
            "train": [], "holdout": [],
        }
    split = max(1, min(n - 1, int(n * (1 - holdout_fraction))))
    train = [row for _, row in eligible[:split]]
    holdout = [row for _, row in eligible[split:]]
    return {
        "eligible": True, "reason": None, "verified_records": n,
        "required_records": minimum_records,
        "train": train, "holdout": holdout,
        "train_end": train[-1]["kickoff_at"],
        "holdout_start": holdout[0]["kickoff_at"],
    }


def evaluate_probabilities(records: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Brier multiclasses, log loss, exact 1X2 accuracy et bins de calibration."""
    rows = list(records)
    if not rows:
        raise ValueError("aucune prédiction à évaluer")
    brier, logloss, correct = 0.0, 0.0, 0
    bins = [{"count": 0, "mean_probability": 0.0, "observed_frequency": 0.0}
            for _ in range(10)]
    for row in rows:
        probs = _probabilities(row)
        actual = _outcome(row)
        actual_index = OUTCOMES.index(actual)
        brier += sum((p - (1.0 if i == actual_index else 0.0)) ** 2
                     for i, p in enumerate(probs)) / 2.0
        logloss -= math.log(max(probs[actual_index], 1e-15))
        correct += OUTCOMES[probs.index(max(probs))] == actual
        for index, probability in enumerate(probs):
            bucket = min(9, int(probability * 10))
            bins[bucket]["count"] += 1
            bins[bucket]["mean_probability"] += probability
            bins[bucket]["observed_frequency"] += float(index == actual_index)
    for bucket in bins:
        count = bucket["count"]
        if count:
            bucket["mean_probability"] /= count
            bucket["observed_frequency"] /= count
        else:
            bucket["mean_probability"] = None
            bucket["observed_frequency"] = None
    count = len(rows)
    return {
        "sample_size": count, "brier_score": brier / count,
        "log_loss": logloss / count, "accuracy": correct / count,
        "calibration_bins": bins,
        "note": "Scores descriptifs; aucune garantie de performance ni calibration.",
    }


def model_activation_gate(
    *, verified_history_count: int, evaluation: Mapping[str, Any] | None,
    approved: bool, independent_holdout_passed: bool = False,
) -> dict[str, Any]:
    """Le seuil d'historique ne suffit jamais à lui seul."""
    reasons = []
    if verified_history_count < 100:
        reasons.append("fewer_than_100_verified_matches")
    if not evaluation or evaluation.get("sample_size", 0) < 20:
        reasons.append("independent_holdout_missing_or_too_small")
    if not independent_holdout_passed:
        reasons.append("independent_holdout_not_passed")
    if not approved:
        reasons.append("explicit_human_approval_missing")
    return {"enabled": not reasons, "reasons": reasons}

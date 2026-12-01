"""Baseline HT empirique expérimentale, sans fuite temporelle.

Elle estime l'issue finale à partir d'archives HT antérieures et vérifiées.
Elle n'est pas validée et ne peut jamais déclencher une notification Telegram.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any, Callable

OUTCOMES = ("home", "draw", "away")


def _bucket(home: int, away: int) -> tuple[str, str]:
    diff = "home_leading" if home > away else "away_leading" if home < away else "level"
    total = home + away
    goals = "0" if total == 0 else "1" if total == 1 else "2" if total == 2 else "3plus"
    return diff, goals


class EmpiricalHalfTimeBaseline:
    """Baseline rétrospective; minimum de cas, lissage de Laplace, statut expérimental."""

    model_id = "fpi-ht-empirical-scorestate"
    version = "0.1.0"
    minimum_group = 30
    minimum_global = 30
    prior_alpha = 1.0

    def __init__(self, history_loader: Callable[[datetime], list[dict[str, Any]]]):
        self.history_loader = history_loader

    def _outcome(self, row: dict[str, Any]) -> str | None:
        home, away = row.get("final_home_score"), row.get("final_away_score")
        if (isinstance(home, bool) or not isinstance(home, int) or home < 0
                or isinstance(away, bool) or not isinstance(away, int) or away < 0):
            return None
        return "home" if home > away else "away" if home < away else "draw"

    def predict(self, context: Any) -> dict[str, Any]:
        observed = datetime.fromisoformat(context.observed_at.replace("Z", "+00:00"))
        history = self.history_loader(observed)
        valid = []
        for row in history:
            stamp = row.get("observed_at")
            checked = row.get("result_checked_at")
            if isinstance(stamp, str):
                stamp = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if isinstance(checked, str):
                checked = datetime.fromisoformat(checked.replace("Z", "+00:00"))
            # Le résultat doit déjà avoir été vérifié avant la prédiction courante.
            if (not isinstance(stamp, datetime) or stamp.tzinfo is None or stamp >= observed
                    or not isinstance(checked, datetime) or checked.tzinfo is None
                    or checked >= observed):
                continue
            outcome = self._outcome(row)
            if outcome:
                valid.append((row, outcome))

        state = _bucket(context.home_score, context.away_score)
        matching = [(row, outcome) for row, outcome in valid
                    if _bucket(row["halftime_home_score"], row["halftime_away_score"]) == state]
        sample = matching if len(matching) >= self.minimum_group else valid
        if len(sample) < self.minimum_global:
            return {
                "status": "insufficient_baseline_history",
                "prediction": None, "probabilities": None,
                "model": {
                    "model_id": self.model_id, "version": self.version,
                    "validation_status": "experimental",
                    "training_sample_size": len(sample),
                    "required_minimum": self.minimum_global,
                    "evaluation_id": "not-evaluated",
                },
                "reason": "Historique HT vérifié antérieur insuffisant pour estimer une distribution.",
                "data_coverage": context.data_coverage,
            }

        counts = Counter(outcome for _, outcome in sample)
        denominator = len(sample) + self.prior_alpha * len(OUTCOMES)
        probabilities = {
            outcome: (counts[outcome] + self.prior_alpha) / denominator
            for outcome in OUTCOMES
        }
        prediction = max(OUTCOMES, key=lambda outcome: probabilities[outcome])
        return {
            "status": "experimental_baseline",
            "prediction": prediction,
            "probabilities": probabilities,
            "model": {
                "model_id": self.model_id, "version": self.version,
                "validation_status": "experimental",
                "evaluation_id": "pending-chronological-holdout",
                "training_sample_size": len(sample),
                "state_sample_size": len(matching),
                "state_bucket": {"goal_difference": state[0], "total_goals": state[1]},
                "prior": "Laplace alpha=1",
                "training_cutoff": observed.isoformat(),
            },
            "data_coverage": context.data_coverage,
            "missing_optional_fields": list(context.missing_optional_fields),
        }

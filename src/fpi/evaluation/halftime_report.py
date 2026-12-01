"""Rapport reproductible de validation chronologique des archives HT."""
from __future__ import annotations

import json
import os
from typing import Any, Iterable, Mapping

from fpi.evaluation.halftime_validation import (
    chronological_halftime_holdout, evaluate_halftime_probabilities,
)


def build_halftime_report(records: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    split = chronological_halftime_holdout(records, minimum_records=100, holdout_fraction=0.2)
    report: dict[str, Any] = {
        "protocol": "chronological-80-20-v1",
        "eligible": split["eligible"],
        "reason": split["reason"],
        "verified_records": split["verified_records"],
        "required_records": 100,
        "activation_allowed": False,
    }
    if not split["eligible"]:
        report["next_step"] = "Collecter davantage de prédictions HT archivées avant le résultat final vérifié."
        return report
    train = split["train"]
    holdout = split["holdout"]
    report.update({
        "train_size": len(train),
        "holdout_size": len(holdout),
        "train_end": str(train[-1]["kickoff_at"]),
        "holdout_start": str(holdout[0]["kickoff_at"]),
        "train_metrics": evaluate_halftime_probabilities(train),
        "holdout_metrics": evaluate_halftime_probabilities(holdout),
        "activation_allowed": False,
        "activation_note": "Un rapport chiffré ne remplace pas la comparaison aux références et l'approbation humaine.",
    })
    return report


def main() -> None:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise SystemExit("DATABASE_URL absent; définir le secret dans l'environnement serveur.")
    from fpi.data.halftime_archive import PostgresHalfTimeArchive

    archive = PostgresHalfTimeArchive(database_url)
    records = archive._validation_records_sync()
    print(json.dumps(build_halftime_report(records), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()

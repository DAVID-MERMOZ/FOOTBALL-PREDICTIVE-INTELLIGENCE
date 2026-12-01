"""Export simple du dataset FPI depuis la vue Supabase fpi_learning_dataset.

Usage:
  python scripts/export_learning_dataset.py --format csv
  python scripts/export_learning_dataset.py --format json --output fpi_dataset.json
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row


def _serializable(value: Any) -> Any:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description="Exporter les prédictions FPI et leurs résultats vérifiés.")
    parser.add_argument("--format", choices=("csv", "json"), default="csv")
    parser.add_argument("--output", default=None, help="Fichier de sortie (défaut: fpi_learning_dataset.<format>)")
    parser.add_argument("--limit", type=int, default=None, help="Nombre maximum de lignes (optionnel)")
    args = parser.parse_args()

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        parser.error("La variable DATABASE_URL est obligatoire; ne la publiez jamais.")

    output = Path(args.output or f"fpi_learning_dataset.{args.format}")
    query = "select * from public.fpi_learning_dataset order by observed_at, match_key"
    params: tuple[Any, ...] = ()
    if args.limit is not None:
        if args.limit < 1:
            parser.error("--limit doit être supérieur ou égal à 1")
        query += " limit %s"
        params = (args.limit,)

    with psycopg.connect(database_url, row_factory=dict_row) as conn:
        rows = conn.execute(query, params).fetchall()

    normalized = [
        {key: _serializable(value) for key, value in row.items()}
        for row in rows
    ]
    if args.format == "json":
        output.write_text(json.dumps(normalized, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    else:
        fields = list(normalized[0]) if normalized else []
        with output.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            if fields:
                writer.writeheader()
                for row in normalized:
                    writer.writerow({
                        key: json.dumps(value, ensure_ascii=False, default=str)
                        if isinstance(value, (dict, list)) else value
                        for key, value in row.items()
                    })

    print(f"Export terminé: {len(normalized)} rencontre(s)/prédiction(s) -> {output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

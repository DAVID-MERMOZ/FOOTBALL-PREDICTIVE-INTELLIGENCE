from __future__ import annotations

import asyncio
import logging
from typing import Any


class HalfTimeResultVerifier:
    def __init__(self, provider: Any, archive: Any, batch_limit: int = 10):
        if not 1 <= batch_limit <= 20:
            raise ValueError("batch_limit doit être entre 1 et 20")
        self.provider, self.archive, self.batch_limit = provider, archive, batch_limit
        self.logger = logging.getLogger(__name__)

    async def run_once(self):
        pending = await self.archive.pending(self.batch_limit)
        checked = verified = errors = 0
        for item in pending:
            key = item["match_key"]
            try:
                payload = await self.provider.fetch(
                    "results", match_id=item["source_fixture_id"]
                )
                rows = payload.get("items") or []
                checked += 1
                exact = [
                    row for row in rows
                    if str(row.get("source_id")) == str(item["source_fixture_id"])
                ]
                if len(exact) == 1 and await self.archive.verify(key, exact[0]):
                    verified += 1
            except Exception:
                errors += 1
                self.logger.exception("Vérification impossible pour %s", key)
            finally:
                # Un match encore en cours ou une erreur réseau ne doit pas
                # monopoliser éternellement les premières places de la file.
                marker = getattr(self.archive, "mark_checked", None)
                if marker is not None:
                    try:
                        await marker(key)
                    except Exception:
                        self.logger.exception("Mise à jour du curseur impossible pour %s", key)
        return {
            "pending": len(pending), "checked": checked,
            "verified": verified, "errors": errors,
        }

    async def run_forever(self, interval_seconds: int = 1800):
        if interval_seconds < 300:
            raise ValueError("interval_seconds doit être >= 300")
        while True:
            try:
                self.logger.info("HT result verification: %s", await self.run_once())
            except Exception:
                self.logger.exception("Cycle de vérification HT en échec")
            await asyncio.sleep(interval_seconds)

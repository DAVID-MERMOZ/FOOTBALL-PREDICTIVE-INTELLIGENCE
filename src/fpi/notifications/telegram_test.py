"""Test d'envoi Telegram indépendant du cycle des matchs."""
from __future__ import annotations

import asyncio
import logging

from fpi.config import settings
from fpi.notifications.telegram import TelegramNotifier


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        raise RuntimeError("TELEGRAM_BOT_TOKEN ou TELEGRAM_CHAT_ID absent")
    notifier = TelegramNotifier(settings.telegram_bot_token, settings.telegram_chat_id)
    result = await notifier.send_half_time(
        {"home_team": "FPI", "away_team": "Test Telegram", "home_score": 1, "away_score": 0},
        {"status": "telegram_connection_test", "prediction": None},
    )
    print(f"TELEGRAM_TEST_OK message_id={result.get('message_id')}")


if __name__ == "__main__":
    asyncio.run(main())

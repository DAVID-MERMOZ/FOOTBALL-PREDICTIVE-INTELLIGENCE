"""Test de livraison Telegram, distinct de toute prédiction sportive."""
from __future__ import annotations

import asyncio

import httpx

from fpi.config import settings


async def main() -> None:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        raise RuntimeError("TELEGRAM_BOT_TOKEN ou TELEGRAM_CHAT_ID absent")
    endpoint = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    async with httpx.AsyncClient(timeout=12.0) as client:
        response = await client.post(endpoint, json={
            "chat_id": settings.telegram_chat_id,
            "text": (
                "✅ FPI — TEST TECHNIQUE TELEGRAM\n"
                "Canal de notification vérifié.\n"
                "Ceci est uniquement un test technique : aucun match ni pronostic sportif."
            ),
            "disable_web_page_preview": True,
        })
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    if response.is_error or not payload.get("ok"):
        description = payload.get("description") or f"HTTP {response.status_code}"
        raise RuntimeError(f"Échec du test Telegram : {description}")
    print(f"TELEGRAM_TEST_OK message_id={payload.get('result', {}).get('message_id')}")


if __name__ == "__main__":
    asyncio.run(main())

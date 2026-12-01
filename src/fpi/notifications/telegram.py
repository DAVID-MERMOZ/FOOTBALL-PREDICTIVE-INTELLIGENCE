"""Notification Telegram asynchrone, compatible avec les analyses partielles."""
from __future__ import annotations

import html
from typing import Any

import httpx


def render_half_time_message(match: dict[str, Any], analysis: dict[str, Any]) -> str:
    """Construit un message utile même si les données secondaires sont absentes."""
    home = html.escape(str(match.get("home_team") or "Équipe domicile"))
    away = html.escape(str(match.get("away_team") or "Équipe extérieure"))
    home_score, away_score = match.get("home_score"), match.get("away_score")
    if home_score is None or away_score is None:
        raise ValueError("Le score HT est indispensable à la notification")
    status = analysis.get("status", "analysis_unavailable")
    prediction = analysis.get("prediction")
    title = (
        "⚽ <b>FPI — PRONOSTIC MI-TEMPS</b>"
        if prediction is not None
        else "⚠️ <b>FPI — ALERTE FACTUELLE : SANS PRONOSTIC</b>"
    )
    lines = [
        title,
        f"<b>{home} {home_score} - {away_score} {away}</b>",
    ]
    if prediction is not None:
        lines.append(f"Analyse : <b>{html.escape(str(prediction))}</b>")
    elif status == "no_validated_model":
        lines.append("Prédiction : modèle validé non disponible pour le moment.")
    elif status == "prediction_error":
        lines.append("Prédiction : moteur momentanément indisponible ; alerte de score maintenue.")
    else:
        lines.append(f"Prédiction : {html.escape(str(status))}")
    coverage = analysis.get("data_coverage")
    if isinstance(coverage, (int, float)):
        lines.append(f"Données secondaires disponibles : {coverage:.0%}")
    missing = analysis.get("missing_optional_fields") or []
    if missing:
        labels = ", ".join(html.escape(str(item)) for item in missing)
        lines.append(f"Données non disponibles (non bloquantes) : {labels}")
    return "\n".join(lines)


class TelegramNotifier:
    """Envoie au chat configuré; aucune clé n'est codée dans le dépôt."""

    def __init__(self, bot_token: str, chat_id: str, timeout: float = 12.0):
        if not bot_token or not chat_id:
            raise ValueError("TELEGRAM_BOT_TOKEN et TELEGRAM_CHAT_ID sont requis")
        self._url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        self._chat_id = chat_id
        self._timeout = timeout

    async def send_half_time(self, match: dict[str, Any], analysis: dict[str, Any]) -> dict[str, Any]:
        message = render_half_time_message(match, analysis)
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(self._url, json={
                "chat_id": self._chat_id,
                "text": message,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            })
            try:
                payload = response.json()
            except ValueError:
                payload = {}
            if response.is_error or not payload.get("ok"):
                # Ne jamais inclure l'URL de requête : elle contient le token du bot.
                description = payload.get("description") or f"HTTP {response.status_code}"
                raise RuntimeError(f"Telegram a refusé la notification : {description}")
        return payload.get("result") or {}

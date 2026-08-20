"""Notificaciones opcionales por Telegram. Si no hay token/chat_id configurados, no hace nada."""

import logging

import requests

logger = logging.getLogger("binance_bot.notifier")


class TelegramNotifier:
    def __init__(self, bot_token: str, chat_id: str):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.enabled = bool(bot_token and chat_id)

    def send(self, message: str) -> None:
        if not self.enabled:
            return
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        try:
            requests.post(url, json={"chat_id": self.chat_id, "text": message}, timeout=10)
        except requests.RequestException as exc:
            logger.warning("No se pudo enviar notificación de Telegram: %s", exc)

    def get_commands(self, offset: int | None) -> tuple[list[str], int | None]:
        """Devuelve los mensajes nuevos escritos por el usuario configurado (chat_id) y
        el próximo offset a usar. No lanza excepción si Telegram no responde a tiempo."""
        if not self.enabled:
            return [], offset

        url = f"https://api.telegram.org/bot{self.bot_token}/getUpdates"
        params = {"timeout": 0}
        if offset is not None:
            params["offset"] = offset

        try:
            resp = requests.get(url, params=params, timeout=10)
            resp.raise_for_status()
            updates = resp.json().get("result", [])
        except requests.RequestException as exc:
            logger.warning("No se pudo consultar mensajes de Telegram: %s", exc)
            return [], offset

        texts = []
        next_offset = offset
        for update in updates:
            next_offset = update["update_id"] + 1
            message = update.get("message", {})
            if str(message.get("chat", {}).get("id")) != str(self.chat_id):
                continue  # ignora mensajes de cualquier chat que no sea el configurado
            text = message.get("text")
            if text:
                texts.append(text.strip())

        return texts, next_offset

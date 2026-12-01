"""Обёртка над Telegram Bot API."""

from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode

from app.config import Config

log = logging.getLogger(__name__)

DEFAULT_API_BASE = "https://api.telegram.org"


class TelegramPublisher:
    def __init__(self, config: Config):
        self.config = config
        api_base = (config.telegram_api_base or DEFAULT_API_BASE).rstrip("/")
        session = None
        if api_base != DEFAULT_API_BASE:
            # Работаем через свой прокси (Cloudflare Worker): путь /<secret>/bot<token>/<method>
            session = AiohttpSession(api=TelegramAPIServer.from_base(api_base))
            log.info("Telegram Bot API через прокси: %s", api_base)
        self.bot = Bot(
            token=config.bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
            session=session,
        )

    async def publish(self, text: str, image_url: str = "") -> int:
        """Публикует пост в канал. Возвращает message_id."""
        if image_url:
            try:
                msg = await self.bot.send_photo(
                    chat_id=self.config.channel_id,
                    photo=image_url,
                    caption=text,
                )
                return msg.message_id
            except Exception as exc:  # noqa: BLE001
                log.warning("Не удалось отправить фото (%s), публикую текстом", exc)
        msg = await self.bot.send_message(
            chat_id=self.config.channel_id,
            text=text,
            disable_web_page_preview=False,
        )
        return msg.message_id

    async def notify_admin(self, text: str) -> None:
        try:
            await self.bot.send_message(chat_id=self.config.admin_id, text=f"⚠️ {text}")
        except Exception as exc:  # noqa: BLE001
            log.error("Не удалось отправить уведомление админу: %s", exc)

    async def close(self) -> None:
        await self.bot.session.close()

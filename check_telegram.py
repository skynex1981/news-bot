"""Проверка связи с Telegram: getMe + одно тестовое сообщение в канал.

Запуск на сервере/хостинге:  python check_telegram.py
"""

from __future__ import annotations

import asyncio

from app.config import load_config
from app.tg import TelegramPublisher


async def main() -> None:
    cfg = load_config()
    publisher = TelegramPublisher(cfg)
    try:
        me = await publisher.bot.get_me()
        print(f"OK getMe: @{me.username} (id={me.id})")
        print(f"API: {cfg.telegram_api_base}")
        msg = await publisher.bot.send_message(
            chat_id=cfg.channel_id,
            text="✅ Проверка связи: бот переехал и снова может публиковать.",
        )
        print(f"OK сообщение в канал отправлено, message_id={msg.message_id}")
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: {type(exc).__name__}: {exc}")
    finally:
        await publisher.close()


asyncio.run(main())

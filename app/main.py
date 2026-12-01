"""Точка сборки бота."""

from __future__ import annotations

import asyncio
import logging
import sys

from app.config import load_config
from app.llm import LLMFilter
from app.pipeline import Pipeline
from app.scheduler import BotScheduler
from app.storage import Storage
from app.tg import TelegramPublisher


def setup_logging(log_file) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )


async def main() -> None:
    config = load_config()
    config.data_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(config.data_dir / "bot.log")
    log = logging.getLogger("main")

    storage = Storage(config.db_path)
    publisher = TelegramPublisher(config)
    llm = LLMFilter(config)
    pipeline = Pipeline(config, storage, llm, publisher)
    scheduler = BotScheduler(config, storage, pipeline)

    first_run = storage.count_news() == 0
    log.info("LLM-фильтр: %s", "включён" if llm.enabled else "выключен (нет ключа)")

    try:
        await pipeline.collect()
        if first_run:
            skipped = scheduler.skip_history(hours=1)
            if skipped:
                log.info("Первый запуск: пропущено старых новостей — %s", skipped)
            await scheduler.catch_up(dry=True)
        else:
            await scheduler.catch_up()
        scheduler.start()
        log.info("Бот запущен. Публикация в 9:00, 12:00, 18:00 МСК")
        await asyncio.Event().wait()
    except Exception as exc:  # noqa: BLE001
        log.exception("Критический сбой")
        await publisher.notify_admin(f"Бот упал: {exc}")
        raise
    finally:
        await publisher.close()
        storage.close()

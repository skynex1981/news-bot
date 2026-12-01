# -*- coding: utf-8 -*-
"""Тестовая публикация: собрать, отфильтровать и выгнать 3 поста в канал."""
import asyncio, logging, sys

from app.composer import build_post
from app.config import load_config
from app.llm import LLMFilter
from app.pipeline import Pipeline
from app.storage import Storage
from app.tg import TelegramPublisher

LIMIT = 3


def setup_logging(log_file):
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


async def main():
    cfg = load_config()
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(cfg.data_dir / "bot.log")
    log = logging.getLogger("test")

    storage = Storage(cfg.db_path)
    publisher = TelegramPublisher(cfg)
    llm = LLMFilter(cfg)
    pipeline = Pipeline(cfg, storage, llm, publisher)

    before = storage.count_news()
    log.info("В базе до сбора: %s новостей", before)

    await pipeline.collect()

    rows = storage.conn.execute(
        "SELECT * FROM news WHERE status = 'pending' ORDER BY id DESC LIMIT ?", (LIMIT,)
    ).fetchall()
    log.info("К публикации выбрано: %s", len(rows))
    if not rows:
        log.warning("Нечего публиковать")
        await publisher.close()
        return

    for row in rows:
        text = build_post(row["title"], row["summary"], row["url"], row["source"])
        print("\n" + "=" * 60)
        print(text)
        print("=" * 60)
        try:
            msg_id = await publisher.publish(text, row["image_url"])
            storage.mark_published(row["id"], msg_id)
            print(f">>> ОПУБЛИКОВАНО, message_id={msg_id}, фото={'да' if row['image_url'] else 'нет'}")
            await asyncio.sleep(cfg.post_delay)
        except Exception as exc:  # noqa: BLE001
            log.error("Публикация #%s не удалась: %s", row["id"], exc)
            storage.log_error(f"Тест-публикация #{row['id']}: {exc}", row["source"])

    print("\nГотово. Баланс публикаций проверь в канале.")
    await publisher.close()
    storage.close()


asyncio.run(main())

# -*- coding: utf-8 -*-
"""Ручная публикация окна 18:00 -> 09:00.

python publish_window.py --dry                             # только показать список
python publish_window.py                                   # опубликовать прошлое окно
python publish_window.py 2026-12-01T18:00:00 2026-12-02T09:00:00
"""
import asyncio
import logging
import sys
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.config import load_config
from app.llm import LLMFilter
from app.pipeline import Pipeline
from app.storage import Storage
from app.tg import TelegramPublisher

MSK = ZoneInfo("Europe/Moscow")
ISO = "%Y-%m-%dT%H:%M:%S"


def last_night():
    now = datetime.now(MSK)
    day = now.date() if now.hour >= 9 else (now - timedelta(days=1)).date()
    start = datetime.combine(day - timedelta(days=1), time(18, 0), tzinfo=MSK)
    end = datetime.combine(day, time(9, 0), tzinfo=MSK)
    return start.strftime(ISO), end.strftime(ISO)


async def main():
    dry = "--dry" in sys.argv or "-n" in sys.argv
    args = [a for a in sys.argv[1:] if a not in ("--dry", "-n")]
    start, end = (args[0], args[1]) if len(args) >= 2 else last_night()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    cfg = load_config()
    cfg.data_dir.mkdir(parents=True, exist_ok=True)

    storage = Storage(cfg.db_path)
    publisher = TelegramPublisher(cfg)
    pipeline = Pipeline(cfg, storage, LLMFilter(cfg), publisher)

    try:
        rows = storage.pending_for_window(start, end)
        print(f"Окно {start} .. {end} (МСК). К публикации: {len(rows)}")
        for row in rows[:30]:
            moment = row["published_at"] or row["collected_at"]
            print(f"  [{row['id']}] {moment} | {row['source']} | {row['title'][:80]}")
        if dry:
            print("Режим --dry: ничего не публикуем.")
            return
        if not rows:
            print("Нечего публиковать.")
            return
        print(f"Опубликовано: {await pipeline.publish_range(start, end)}")
    finally:
        await publisher.close()
        storage.close()


asyncio.run(main())

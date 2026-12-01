"""Обработка потока новостей: сбор, фильтрация, публикация."""

from __future__ import annotations

import asyncio
import logging
import time

import httpx

from app.composer import build_post
from app.config import Config
from app.dedup import fingerprint, similar, strip_speaker
from app.fetcher import RawNews, fetch_source
from app.filters import prefilter
from app.llm import LLMFilter
from app.sources import SOURCES
from app.storage import Storage
from app.tg import TelegramPublisher

log = logging.getLogger(__name__)


class Pipeline:
    def __init__(
        self,
        config: Config,
        storage: Storage,
        llm: LLMFilter,
        publisher: TelegramPublisher,
    ):
        self.config = config
        self.storage = storage
        self.llm = llm
        self.publisher = publisher
        self._last_notified: dict[str, float] = {}

    async def collect(self) -> int:
        added = 0
        errors: list[str] = []
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            for source in SOURCES:
                try:
                    items = await fetch_source(client, source)
                except Exception as exc:  # noqa: BLE001
                    log.warning("Источник %s: %s", source.name, exc)
                    errors.append(f"{source.name}: {type(exc).__name__}")
                    continue
                for item in items:
                    if await self.process(item):
                        added += 1
        if errors:
            message = "Не ответили источники: " + ", ".join(errors[:8])
            self.storage.log_error(message)
            now = time.monotonic()
            last = self._last_notified.get(message)
            if last is None or now - last > 6 * 3600:
                self._last_notified[message] = now
                await self.publisher.notify_admin(message)
        log.info("Сбор завершён, новых подходящих: %s", added)
        return added

    async def process(self, item: RawNews) -> bool:
        item.title = strip_speaker(item.title)
        if self.storage.url_exists(item.url):
            return False

        rule = prefilter(item.title, item.summary)
        fp = fingerprint(item.title)
        recent = self.storage.recent_titles(400)

        news_id = self.storage.add_news(
            url=item.url,
            title=item.title,
            source=item.source,
            summary=item.summary,
            image_url=item.image_url,
            published_at=item.published_at,
            fingerprint=fp,
        )
        if not news_id:
            return False

        if not rule.keep:
            self.storage.set_status(news_id, "rejected", rule.reason)
            return False

        if self.storage.fingerprint_exists_excluding(fp, news_id):
            self.storage.set_status(news_id, "duplicate", "тот же заголовок")
            return False

        if any(similar(item.title, title) for title in recent):
            self.storage.set_status(news_id, "duplicate", "похожая новость")
            return False

        if self.llm.enabled:
            keep, reason = await self.llm.check(item.title, item.summary)
            if not keep:
                self.storage.set_status(news_id, "rejected", f"LLM: {reason}")
                return False

        return True

    async def publish_range(self, start_iso: str, end_iso: str) -> int:
        rows = self.storage.pending_for_window(start_iso, end_iso)
        published = 0
        for row in rows:
            text = build_post(row["title"], row["summary"], row["url"], row["source"])
            try:
                message_id = await self.publisher.publish(text, row["image_url"])
                self.storage.mark_published(row["id"], message_id)
                published += 1
                await asyncio.sleep(self.config.post_delay)
            except Exception as exc:  # noqa: BLE001
                log.error("Публикация #%s: %s", row["id"], exc)
                self.storage.log_error(f"Публикация #{row['id']}: {exc}", row["source"])
                await self.publisher.notify_admin(
                    f"Не удалось опубликовать: {row['title'][:80]}"
                )
        return published

"""Расписание: окна 9:00, 12:00, 18:00 МСК и догон пропущенного."""

from __future__ import annotations

import logging
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.config import Config
from app.pipeline import Pipeline
from app.storage import Storage

log = logging.getLogger(__name__)
MSK = ZoneInfo("Europe/Moscow")
WINDOW_HOURS = (9, 12, 18)
ISO = "%Y-%m-%dT%H:%M:%S"


def window_bounds(dt: datetime) -> tuple[str, str]:
    """Границы окна для запуска в час dt.hour."""
    day = dt.date()
    if dt.hour == 9:
        start = datetime.combine(day - timedelta(days=1), time(18, 0), tzinfo=MSK)
        end = datetime.combine(day, time(9, 0), tzinfo=MSK)
    elif dt.hour == 12:
        start = datetime.combine(day, time(9, 0), tzinfo=MSK)
        end = datetime.combine(day, time(12, 0), tzinfo=MSK)
    else:
        start = datetime.combine(day, time(12, 0), tzinfo=MSK)
        end = datetime.combine(day, time(18, 0), tzinfo=MSK)
    return start.strftime(ISO), end.strftime(ISO)


def window_key(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M")


class BotScheduler:
    def __init__(self, config: Config, storage: Storage, pipeline: Pipeline):
        self.config = config
        self.storage = storage
        self.pipeline = pipeline
        self.scheduler = AsyncIOScheduler(timezone=MSK)

    async def collect_job(self) -> None:
        await self.pipeline.collect()

    async def publish_window(self, hour: int) -> None:
        now = datetime.now(MSK)
        dt = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        key = window_key(dt)
        start, end = window_bounds(dt)
        count = await self.pipeline.publish_range(start, end)
        self.storage.mark_window(key)
        log.info("Окно %s: опубликовано %s", key, count)

    def past_windows(self, now: datetime) -> list[datetime]:
        windows: list[datetime] = []
        for offset in (1, 0):
            day = (now - timedelta(days=offset)).date()
            for hour in WINDOW_HOURS:
                dt = datetime.combine(day, time(hour, 0), tzinfo=MSK)
                if dt <= now:
                    windows.append(dt)
        windows.sort()
        return windows

    async def catch_up(self, dry: bool = False) -> int:
        """Догоняет пропущенные окна. dry=True — только помечает, без публикации."""
        now = datetime.now(MSK)
        total = 0
        for dt in self.past_windows(now):
            key = window_key(dt)
            if self.storage.window_fired(key):
                continue
            if dry:
                self.storage.mark_window(key)
                continue
            start, end = window_bounds(dt)
            count = await self.pipeline.publish_range(start, end)
            self.storage.mark_window(key)
            total += count
            if count:
                log.info("Догон окна %s: %s постов", key, count)
        return total

    def skip_history(self, hours: int = 1) -> int:
        before = (datetime.now(MSK) - timedelta(hours=hours)).strftime(ISO)
        return self.storage.skip_old_pending(before)

    def start(self) -> None:
        self.scheduler.add_job(
            self.collect_job,
            IntervalTrigger(minutes=15),
            id="collect",
            max_instances=1,
            coalesce=True,
        )
        for hour in WINDOW_HOURS:
            self.scheduler.add_job(
                self.publish_window,
                CronTrigger(hour=hour, minute=0),
                args=[hour],
                id=f"publish_{hour}",
                max_instances=1,
                coalesce=True,
            )
        self.scheduler.start()

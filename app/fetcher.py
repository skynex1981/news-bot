"""Загрузчик RSS-лент."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import feedparser
import httpx
from bs4 import BeautifulSoup

from app.sources import Source

MSK = ZoneInfo("Europe/Moscow")
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)


@dataclass
class RawNews:
    source: str
    title: str
    url: str
    summary: str
    image_url: str
    published_at: str | None


def clean_html(text: str) -> str:
    if not text:
        return ""
    soup = BeautifulSoup(text, "lxml")
    result = re.sub(r"\s+", " ", soup.get_text(" ")).strip()
    return result


def extract_image(entry) -> str:
    for enc in entry.get("enclosures", []) or []:
        if str(enc.get("type", "")).startswith("image"):
            url = enc.get("href") or enc.get("url") or ""
            if url:
                return url
    for key in ("media_content", "media_thumbnail"):
        for media in entry.get(key, []) or []:
            if isinstance(media, dict) and media.get("url"):
                return media["url"]
    for key in ("summary", "content"):
        raw = entry.get(key)
        if isinstance(raw, list):
            raw = raw[0].get("value", "") if raw else ""
        if raw and "<img" in raw:
            soup = BeautifulSoup(raw, "lxml")
            img = soup.find("img")
            if img and img.get("src"):
                return img["src"]
    return ""


def parse_date(entry) -> str | None:
    for key in ("published_parsed", "updated_parsed"):
        tm = entry.get(key)
        if tm:
            dt = datetime(*tm[:6], tzinfo=timezone.utc).astimezone(MSK)
            return dt.strftime("%Y-%m-%dT%H:%M:%S")
    return None


async def fetch_source(client: httpx.AsyncClient, source: Source) -> list[RawNews]:
    resp = await client.get(source.url, headers={"User-Agent": UA})
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)
    items: list[RawNews] = []
    for entry in feed.entries:
        title = clean_html(entry.get("title", ""))
        link = entry.get("link", "") or ""
        if not title or not link:
            continue
        summary = clean_html(entry.get("summary", "") or "")
        items.append(
            RawNews(
                source=source.name,
                title=title,
                url=link,
                summary=summary[:1500],
                image_url=extract_image(entry),
                published_at=parse_date(entry),
            )
        )
    return items

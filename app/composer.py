"""Сборка текста поста для Telegram."""

from __future__ import annotations

import html


def escape(text: str) -> str:
    return html.escape(text, quote=False)


def build_post(title: str, summary: str, url: str, source: str) -> str:
    parts = [f"<b>{escape(title)}</b>"]
    if summary:
        parts.append(escape(summary[:600]))
    parts.append(f'🔗 <a href="{html.escape(url)}">{escape(source)}</a>')
    return "\n\n".join(parts)

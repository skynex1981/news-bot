"""Загрузка настроек из .env."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"
load_dotenv(ENV_FILE)


def _env(name: str, default: str | None = None, required: bool = True) -> str:
    value = os.getenv(name, default)
    if value is None or value.strip() == "":
        if required:
            raise RuntimeError(f"Не заполнена переменная {name} в файле {ENV_FILE}")
        return ""
    return value.strip()


@dataclass(frozen=True)
class Config:
    bot_token: str
    channel_id: str
    admin_id: int
    deepseek_api_key: str
    deepseek_base_url: str
    deepseek_model: str
    telegram_api_base: str
    timezone: str
    post_delay: float
    data_dir: Path
    db_path: Path


def load_config() -> Config:
    # DATA_DIR задаётся на хостингах (Bothost: /app/data — это постоянный том).
    data_env = os.getenv("DATA_DIR", "").strip()
    data_dir = Path(data_env) if data_env else BASE_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    db_path = data_dir / "bot.db"
    seed_db = BASE_DIR / "seed" / "bot.db"
    if not db_path.exists() and seed_db.exists():
        # Первый запуск на PaaS: забираем базу с историей публикаций из архива.
        shutil.copy2(seed_db, db_path)

    return Config(
        bot_token=_env("BOT_TOKEN"),
        channel_id=_env("CHANNEL_ID"),
        admin_id=int(_env("ADMIN_ID")),
        deepseek_api_key=_env("DEEPSEEK_API_KEY", required=False),
        deepseek_base_url=_env("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        deepseek_model=_env("DEEPSEEK_MODEL", "deepseek-chat"),
        telegram_api_base=_env(
            "TELEGRAM_API_BASE", "https://api.telegram.org", required=False
        ),
        timezone=_env("TIMEZONE", "Europe/Moscow"),
        post_delay=float(_env("POST_DELAY_SECONDS", "2.5")),
        data_dir=data_dir,
        db_path=db_path,
    )

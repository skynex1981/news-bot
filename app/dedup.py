"""Нормализация заголовков и поиск дублей."""

from __future__ import annotations

import hashlib
import re

STOPWORDS = {
    "в", "во", "на", "по", "с", "со", "и", "а", "но", "о", "об", "от", "до",
    "для", "из", "к", "ко", "у", "за", "под", "над", "при", "про", "через",
    "что", "как", "это", "не", "ни", "же", "ли", "бы", "или", "так", "там",
    "его", "ее", "их", "он", "она", "они", "мы", "вы", "я", "ты",
    "будет", "будут", "может", "могут", "стал", "стала", "стали",
}


SPEAKER = re.compile(r"^\s*([А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+)?)\s*:\s*")


def strip_speaker(title: str) -> str:
    """Снимает префикс «Имя Фамилия:» из заголовков пресс-релизов.

    Агентские ленты Стройкомплекса дублируют одну новость с префиксом
    («Владимир Ефимов: ...») и без него. Без нормализации дубли не склеиваются,
    а фильтр оценивает два варианта по-разному.
    """
    match = SPEAKER.match(title)
    if not match:
        return title
    if len(match.group(1).split()) < 2:
        return title
    rest = title[match.end():].strip()
    if len(rest) < 15:
        return title
    return rest[0].upper() + rest[1:]


def normalize(title: str) -> str:
    text = title.lower().replace("ё", "е")
    text = re.sub(r"[^a-zа-я0-9\s]", " ", text)
    words = [w for w in text.split() if w and w not in STOPWORDS]
    return " ".join(words)


def fingerprint(title: str) -> str:
    return hashlib.sha1(normalize(title).encode("utf-8")).hexdigest()


def tokens(title: str) -> set[str]:
    return {w for w in normalize(title).split() if len(w) >= 4}


def similar(a: str, b: str, threshold: float = 0.75) -> bool:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    inter = ta & tb
    if len(inter) < 3:
        return False
    if len([w for w in inter if len(w) >= 6]) < 2:
        return False
    return (len(inter) / len(ta | tb)) >= threshold

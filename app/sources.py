"""Список источников новостей."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    kind: str = "rss"


SOURCES: list[Source] = [
    Source("РИА Новости", "https://ria.ru/export/rss2/archive/index.xml"),
    Source("ТАСС", "https://tass.ru/rss/v2.xml"),
    Source("Лента.ру", "https://lenta.ru/rss/news"),
    Source("Интерфакс", "https://www.interfax.ru/rss.asp"),
    Source("РБК", "https://rssexport.rbc.ru/rbcnews/news/30/full.rss"),
    Source("Известия", "https://iz.ru/xml/rss/all.xml"),
    Source("Коммерсантъ", "https://www.kommersant.ru/RSS/news.xml"),
    Source("Ведомости", "https://www.vedomosti.ru/rss/rubric/realty"),
    Source("Российская газета", "https://rg.ru/xml/index.xml"),
    Source("Строительная газета", "https://stroygaz.ru/rss/"),
    Source("Стройкомплекс Москвы", "https://stroi.mos.ru/news/rss"),
]

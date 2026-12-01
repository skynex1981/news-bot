"""Второй слой фильтрации — DeepSeek по смыслу."""

from __future__ import annotations

import json
import logging
import re

from openai import AsyncOpenAI

from app.config import Config

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """Ты — редактор новостного канала о строительстве и недвижимости в России.
Реши, подходит ли новость для публикации. Ответь строго JSON:
{"keep": true или false, "reason": "краткая причина"}

ПРАВИЛА:
1. Подходит, если речь о строительстве, проектировании, реконструкции или реновации
   ОБЪЕКТА недвижимости: ЖК, жилые дома, здания, больницы, музеи, театры, парки культуры,
   кластеры, кампусы, институты, колледжи, гостиницы, клубы, кинотеатры, заводы, офисы,
   торговые центры, кварталы под реновацию.
2. НЕ подходит: дороги, мосты, развязки, тоннели, метро, путепроводы, эстакады, набережные.
   НЕ подходит ремонт или восстановление жилых домов (крыши, фасады, подъезды, коммуникации),
   капремонт жилья.
2а. НЕ подходит вообще и всегда: склады, складские комплексы, логистические и распределительные
   центры, сортировочные центры, фулфилмент, дарксторы, оптовые базы, центры и склады запчастей,
   ангары для хранения, терминалы. Это не наш профиль, даже если это новое строительство.
3. НЕ подходит, если объект уже открыт или введён в эксплуатацию, либо написано
   «открылся», «открывается», «скоро откроется», «планируется к открытию».
4. Подходит стадия: проект, планирование, разрешение на строительство, начало стройки,
   готовность до 50% включительно. Готовность больше 50% — НЕ подходит. Если готовность
   не указана — подходит.
5. Школы и детсады подходят ТОЛЬКО если это Москва или ТиНАО (Троицкий и Новомосковский
   округа, Троицк, Щербинка). Московские районы (Черёмушки, Хамовники, Сокол и подобные)
   считаются Москвой. Школы и детсады в других регионах — НЕ подходят.
6. Капремонт и реконструкция нежилых зданий (клуб, кинотеатр, гостиница, музей, институт,
   колледж) — подходит.
7. Новость должна быть именно о возведении или проектировании зданий, а не о политике,
   экономике, спорте, происшествиях или открытии готовых объектов.
"""


def _parse_json(raw: str) -> dict:
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        return {}
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}


class LLMFilter:
    def __init__(self, config: Config):
        self.enabled = bool(config.deepseek_api_key)
        self.model = config.deepseek_model
        self.client = (
            AsyncOpenAI(
                api_key=config.deepseek_api_key,
                base_url=config.deepseek_base_url,
                timeout=60,
            )
            if self.enabled
            else None
        )

    async def check(self, title: str, summary: str) -> tuple[bool, str]:
        if not self.enabled or self.client is None:
            return True, "LLM отключён"
        user_content = f"Заголовок: {title}\nТекст: {summary[:800]}"
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                temperature=0,
                max_tokens=200,
            )
            raw = (response.choices[0].message.content or "").strip()
            data = _parse_json(raw)
            if "keep" not in data:
                return True, f"LLM ответ непонятен: {raw[:80]}"
            return bool(data["keep"]), str(data.get("reason", ""))
        except Exception as exc:  # noqa: BLE001
            log.warning("LLM недоступен: %s", exc)
            return True, f"LLM ошибка: {exc}"

"""Роутер дел My Shop (вызывается из skills.handle): дешёвые проверки, тяжёлые модули — по требованию."""
from __future__ import annotations

import re

HINT = re.compile(r"подписчик|просмотр|статистик|аналитик|прирост|охват|лучш\w+\s+(видео|пост|публикац)|"
                  r"опубликуй|опубликовать|выложи|залей|загрузи|публикац|загрузил|опубликовал|"
                  r"клиент|^ответ\s*\d|^черновик\s*\d|^отправь\s+(ответ|черновик)", re.I)


def handle(text: str, low: str, state: dict) -> str | None:
    # jarvis-business 02.12: продажи/CRM, SEO, упаковка YouTube, Instagram API — у каждого свой дешёвый HINT
    for mod, fn in (("sales_plus", "handle"), ("sales_ops", "handle"), ("sales", "handle"), ("seo", "handle"), ("yt_pack", "handle"),
                    ("insta", "handle2"), ("yt_edit", "handle"), ("content", "handle"), ("wa_business", "handle"), ("studio", "handle"), ("chat_bridges", "handle"),
                    ("tg_business", "style_handle")):
        try:
            __import__(mod)
        except ImportError:
            continue
        m = __import__(mod)
        rx = getattr(m, "HINT", None) or getattr(m, "IG", None)
        if fn == "style_handle" or rx is None or rx.search(low):
            r = getattr(m, fn)(text, low, state)
            if r:
                return r
    if not HINT.search(low):
        return None
    import tg_clients
    r = tg_clients.handle(text, low, state)
    if r:
        return r
    import publish
    r = publish.handle(text, low, state)
    if r:
        return r
    if "@" not in text:
        import social
        return social.handle(text, low)
    return None

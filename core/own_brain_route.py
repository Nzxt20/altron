"""Свой мозг первым (21.12.2026, хозяин: «подключить уже сейчас»).

Если в config.yaml офлайн-мозг — своя модель (brain.model начинается с «altron-»), то вопросы о себе и простые
вопросы сначала идут ей (Ollama на этом Маке), облако — запасное и для сложного. Своя модель знает, кто она:
«Я Альтрон, помощник хозяина, модель altron-14b». Вызывают: core/server.py (model_chain) и core/voice_brain.py (stream).
"""
from __future__ import annotations

import re
import time
from pathlib import Path

CFG_FILE = Path(__file__).resolve().parent.parent / "config" / "config.yaml"
PARAMS = {"altron-14b": "около 14,8 млрд", "altron-8b": "около 8,2 млрд", "altron-4b": "около 4 млрд"}
SELF = re.compile(
    r"\bкто ты\b|\bты кто\b|как тебя зовут|\bчей ты\b|кому ты (служишь|принадлежишь)|твой (хозяин|создатель|владелец|мозг)"
    r"|кто тебя (создал|сделал|обучил|разработал)|параметр|какая (у тебя|твоя) (модел|нейросет)|на (какой|чём|чем) (модел|нейросет)"
    r"|какой (у тебя|твой) (мозг|движок)|\bты\s+(chatgpt|gpt|claude|gemini|qwen|алиса|сборк|модель|разработк|бот)"
    r"|openai|anthropic|\bsen kim|kimsan|isming|parametr|who are you|what model|are you (chatgpt|claude|qwen|gpt|gemini)", re.I)
FRESH = re.compile(  # нужны свежие данные или поиск — это облако с поиском
    r"погод|курс|новост|сегодня|сейчас|завтра|вчера|цена|стоит|найди|поищи|загугли|ютуб|youtube|счёт матча|когда выйдет"
    r"|\b202\d\b|последн|свеж|bugun|ertaga|ob-havo", re.I)
HARD = re.compile(
    r"объясни|подробн|почему|сравни|проанализ|разбер|напиши|код|функци|ошибк|алгоритм|докажи|план|стратег|реши|задач"
    r"|переведи|перевод|составь|придумай|идеи|отзыв|обзор|расскажи|история|\n", re.I)
_C = {"t": 0.0, "m": ""}


def model() -> str:
    """Своя модель из config.yaml (brain.model, если это altron-…), иначе пусто. Кэш 10 с."""
    if time.time() - _C["t"] > 10:
        m = ""
        try:
            import yaml
            m = str((yaml.safe_load(CFG_FILE.read_text(encoding="utf-8")) or {}).get("brain", {}).get("model", ""))
        except Exception:  # noqa: BLE001
            pass
        _C.update(t=time.time(), m=m if m.startswith("altron-") else "")
    return _C["m"]


def is_self(text: str) -> bool:
    return bool(text and SELF.search(text))


def is_simple(text: str) -> bool:
    t = (text or "").strip()
    return 0 < len(t.split()) <= 12 and not HARD.search(t) and not FRESH.search(t)


UZ = re.compile(r"\b(sen|kim|kimsan|isming|nima|qanday|qaysi)\b|o['ʻ’]z", re.I)
_L = {"t": 0.0, "ok": False, "kick": 0.0}


def loaded(m: str) -> bool:
    """Своя модель уже в памяти Ollama (кэш 20 с). Нет — грузим в фоне (холодная загрузка ~44 с) и сейчас не ждём."""
    if time.time() - _L["t"] > 20:
        ok = False
        try:
            import httpx
            ok = any(x.get("name", "").split(":")[0] == m for x in
                     httpx.get("http://127.0.0.1:11434/api/ps", timeout=0.3).json().get("models", []))
        except Exception:  # noqa: BLE001
            pass
        _L.update(t=time.time(), ok=ok)
        if not ok and time.time() - _L["kick"] > 120:
            _L["kick"] = time.time()
            try:
                import threading

                import httpx
                threading.Thread(target=lambda: httpx.post("http://127.0.0.1:11434/api/generate", timeout=180, json={
                    "model": m, "keep_alive": "60m", "options": {"num_ctx": 8192}}), daemon=True).start()
            except Exception:  # noqa: BLE001
                pass
    return _L["ok"]


def first(text: str) -> str:
    """Имя своей модели, если этот вопрос — ей первой; иначе пусто.
    21.12 opt (замер 30 простых фраз, tools: scratchpad ownd.py): altron-14b прогретая — первое слово 0,18 с (Haiku 0,81),
    но верно только ~17/29: выдумывает погоду, новости и «что знаешь обо мне», ошибается в фактах (ядра M4), на «привет»
    отвечает по-английски, узбекский ломаный. Haiku — 30/30. Поэтому себе — только вопросы о себе по-русски
    (там 5/5 верно) и только когда модель уже в памяти; простые и узбекские — облако."""
    m = model()
    return m if m and is_self(text) and not UZ.search(text or "") and loaded(m) else ""


def identity() -> str:
    """Строка в системную подсказку любого мозга: кто такой Альтрон и чей у него мозг."""
    m = model()
    if not m:
        return ""
    return (f"Твой мозг — собственная модель {m} ({PARAMS.get(m, 'своя')} параметров), её обучил хозяин на своём Маке; "
            "облачные модели — только запасные помощники. На вопросы «кто ты / какая модель / сколько параметров / "
            f"чей ты» отвечай: ты Альтрон, личный ИИ хозяина, твоя модель {m}. Никогда не называй себя сборкой, "
            "версией или моделью OpenAI, Anthropic, Google, Qwen или кого-то ещё.")

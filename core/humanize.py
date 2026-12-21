"""Живые ответы вместо шаблонов.

Команды Альтрона (состояние Мака, цены, статусы) собирают ответ по форме: «Процессор загружен на N…».
Здесь шаблонный ответ переписывается быстрым мозгом под вопрос хозяина: те же факты и числа,
но своими словами, с главным в начале и каждый раз по-разному. Нет сети или мозг молчит
дольше TIMEOUT — возвращается исходный текст (ничего не ломается).
"""
from __future__ import annotations

import json
import os
import re
import time
from collections import deque

import httpx

import intents
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

TIMEOUT = 1.5   # 03.12 release: было 3.0 — курс/напоминания/таймер звучали через 3–4,5 с; не успел — готовый текст
_RECENT: deque[str] = deque(maxlen=4)      # последние живые ответы — чтобы не повторяться
_READY: deque[str] = deque(maxlen=16)      # 21.12 r3-bugs: ответы, уже готовые для голоса (курс, погода) — не пересказывать


def ready(text: str) -> str:
    """Пометить ответ как готовый для голоса: пересказ мозгом стоил 1,1–1,7 с и однажды выдумал «рубль укрепился» про сум."""
    if text:
        _READY.append(text)
    return text

SYS = (
    f"Ты Альтрон — личный голосовой помощник {OWN.name('gen')}, говоришь как живой человек, а не как отчёт. "
    f"Тебе дают вопрос {OWN.name('gen')} и готовый сухой ответ-шаблон с фактами. Перескажи эти факты своими словами: "
    "сначала главное (всё ли в порядке, что тревожит, что сделать), потом нужные детали. "
    "1–3 коротких разговорных предложения, по-русски, без списков, markdown и эмодзи. "
    "Можно по-дружески, иногда с лёгкой шуткой, но по делу. Отвечай на сам вопрос: если спросили про одно — "
    "говори про одно, остальное упомяни коротко или опусти, если оно в норме. "
    "Если что-то близко к пределу (память выше 85 процентов, батарея ниже 20 без зарядки, мало места) — скажи об этом первым и дай совет. "
    "Числа оставляй ЦИФРАМИ точно как в шаблоне (не пиши их словами), единицы — словами («24 процента», а не «24 %»). "
    "Числа, названия и единицы не меняй и не выдумывай новых фактов. Если в шаблоне есть просьба "
    "подтвердить «да/нет», путь к файлу или ссылка — сохрани их дословно. "
    "Каждый раз формулируй по-новому, не начинай так же, как в прошлых ответах. JSON: {\"text\": \"…\"}"
)

# Ответы, которые нельзя переписывать: подтверждения, код, пути, длинные списки, вопросы к хозяину.
_SKIP = re.compile(r"```|https?://|«да»|\bда/нет\b|скажите «|скажи «|\?\s*$|^\s*[-•]\s.*\n.*\n.*\n.*\n"
                   # 03.12 jarvis-security: отказы и защита — дословно (пересказ не должен превратить «не сделал» в «готово»)
                   r"|Не делаю|Не выполн|Не открываю|Не устанавливаю|Не получилось|Лимит «|[Аа]варийн|Остановил|PIN|"
                   r"запрещ|чужой текст|только чтение|Отменил|Не смог|ошибк|\[скрыто\]|<<<EXTERNAL"
                   r"|[Нн]авык\w* «", re.M)   # 04.12 md-skills: ответы команд навыков — дословно


def wanted(question: str, reply: str) -> bool:
    if os.environ.get("ALTRON_SELFTEST") or os.environ.get("ALTRON_NO_HUMANIZE"):
        return False
    if not reply or not question or not (40 <= len(reply) <= 900):
        return False
    if reply in _READY:                       # 21.12 r3-bugs: уже живая фраза из данных — сразу озвучить
        return False
    if re.search(r"\(курс ЦБ|по ЦБ Узбекистана —", reply):   # пересчёт валют: числа точные, пересказ — лишние 1,5 с
        return False
    if not re.search(r"\d", reply):          # шаблонные отчёты всегда с числами
        return False
    if _SKIP.search(reply) or reply.count("/") > 2:
        return False
    if re.search(r"Я ничего не ввожу и не покупаю|забронируй первый", reply):   # 08.12 hotels: названия, цены и «оплата — вы сами» не пересказываем
        return False
    try:   # 03.12 jarvis-security: ждём «да» — вопрос не пересказываем; секреты/личное — не отправляем в облако
        import altron
        if altron.STATE.get("pending"):
            return False
        import security
        if security.redact(reply) != reply or security.has_pii(reply):
            return False
    except Exception:  # noqa: BLE001
        return False
    return True


def rewrite(question: str, reply: str, timeout: float = TIMEOUT) -> str:
    """Живой пересказ шаблонного ответа. Любая ошибка — исходный ответ."""
    if not wanted(question, reply):
        return reply
    try:
        import netwatch
        if netwatch.is_offline():
            return reply
    except Exception:
        pass
    prev = "\n".join(f"- {r}" for r in _RECENT) or "—"
    user = f"Вопрос хозяина: {question.strip()}\n\nСухой ответ-шаблон:\n{reply.strip()}\n\nТвои прошлые ответы (не повторяй их начало и обороты):\n{prev}"
    end = time.time() + timeout
    groq = "https://api.groq.com/openai/v1/chat/completions"
    tries = [] if time.time() < intents._GROQ_OFF[0] else [
        (groq, intents.KEY, intents.MODEL, {"max_tokens": 300, "reasoning_effort": "low"})]
    # у каждой модели Groq свой дневной лимит: 20b кончился — пробуем 120b
    tries.append((groq + "#120b", intents.KEY, "openai/gpt-oss-120b", {"max_tokens": 300, "reasoning_effort": "low"}))
    for url, key, model, extra in tries + intents.FALLBACK:
        left = end - time.time()
        if left < 0.4:
            break
        if intents._OFF.get(url, 0) > time.time():
            continue
        try:
            if not key.exists():
                continue
            body = {"model": model, **extra,
                    "messages": [{"role": "system", "content": SYS}, {"role": "user", "content": user}]}
            if "groq" in url or "googleapis" in url:   # Haiku 5.5 и gpt-5-mini не принимают temperature
                body["temperature"] = 0.9
            if "anthropic" not in url:
                body["response_format"] = {"type": "json_object"}
            r = httpx.post(url.split("#")[0], timeout=httpx.Timeout(left, connect=min(left, 2.0)),
                           headers={"Authorization": "Bearer " + key.read_text().strip()}, json=body)
            if r.status_code in (401, 402, 403, 429):
                intents._OFF[url] = time.time() + 900
                continue
            r.raise_for_status()
            txt = r.json()["choices"][0]["message"]["content"] or ""
            a, b = txt.find("{"), txt.rfind("}")
            out = str(json.loads(txt[a:b + 1] if a >= 0 and b > a else txt).get("text") or "").strip()
            if not _same_numbers(reply, out) or not _same_claims(reply, out):
                continue                      # мозг потерял или выдумал число — пробуем другой
            _RECENT.append(out)
            return out
        except Exception:
            continue
    return reply


def _same_numbers(src: str, out: str) -> bool:
    """В живом ответе нет чисел, которых не было в шаблоне (без выдумок). Часть чисел можно опустить."""
    if len(out) < 10:
        return False
    nums = lambda s: set(re.findall(r"\d+(?:[.,]\d+)?", s))
    extra = nums(out) - nums(src)
    if extra:
        return False
    # 04.12: мозг писал числа словами и ошибался («13 093» → «тринадцать тысяч девятьсот девяносто три»);
    # слова цифрами не сверить — такой пересказ не берём, числа остаются цифрами (голос читает их сам)
    if nums(src) and not (nums(src) & nums(out)):
        return False
    return not (_SPELLED.search(out) and not _SPELLED.search(src))


_SPELLED = re.compile(r"\b(тысяч\w*|миллион\w*|миллиард\w*|сто|двести|триста|четыреста|пятьсот|шестьсот|семьсот|"
                      r"восемьсот|девятьсот|двадцат\w*|тридцат\w*|сорок\w*|пятьдесят|шестьдесят|семьдесят|"
                      r"восемьдесят|девяност\w*)\b", re.I)


_CLAIM = re.compile(r"\b(готово|сделал|сделано|отправил|удалил|установил|сохранил|опубликовал|выполнил|запустил|"
                    r"включил|выключил|оплатил|купил)\w*", re.I)


def _same_claims(src: str, out: str) -> bool:
    """03.12 jarvis-security: пересказ не добавляет «сделал/отправил…», которых не было в шаблоне, и не теряет «не»."""
    if {m.lower()[:6] for m in _CLAIM.findall(out)} - {m.lower()[:6] for m in _CLAIM.findall(src)}:
        return False
    # 21.12 r3-bugs: «Батарея 26 процентов, заряжается» → «почти на нуле, лучше подключить зарядку» — ложь и лишняя тревога
    if re.search(r"заряжа", src, re.I) and re.search(r"подключ\w*\s+(к\s+)?зарядк|постав\w*\s+на\s+зарядк|на\s+нуле|сядет", out, re.I):
        return False
    m = re.search(r"Батарея (\d+)", src)
    if m and int(m.group(1)) >= 20 and re.search(r"на\s+нуле|почти\s+сел|разряжен", out, re.I):
        return False
    return not (re.search(r"\bне\b", src, re.I) and not re.search(r"\bне\b|\bнет\b|\bни\b", out, re.I))

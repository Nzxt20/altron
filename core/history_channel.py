"""Канал про историю: тема → сценарий-рассказ → озвучка → картинки → монтаж → готовый ролик + превью + описание.

Фразы в чате:
  «ролик про историю: <тема>» / «история: <тема>» / «сделай исторический ролик про <тема>»  → в фоне, потом уведомление
  «разбери пример <ссылка>» / «стиль истории из <ссылка>»  → берёт темп и стиль из ролика-примера
  «темы для истории» → 10 идей роликов;  «стиль истории» → текущие настройки
Готовое: videos/history/<тема>/final.mp4, thumb.jpg, publish.md (название, описание с источниками картинок, теги).
Картинки: Wikimedia Commons (общественное достояние / CC — авторы в описании), иначе — сгенерированные
(Pollinations), иначе — заставка с текстом. Голос: Edge TTS (бесплатно). Мозг: FreeLLMAPI → Gemini → OpenRouter → Ollama.
Из ролика-примера берём только цифры (длина кадра, слов в минуту, длина, формат) и описание стиля — не его материал.
Руками: venv/bin/python core/history_channel.py make "<тема>" | style <url> | topics
"""
from __future__ import annotations

import asyncio
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import editor  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "memory" / "history"
OUT = ROOT / "videos" / "history"
STYLE_F = MEM / "style.json"
SHORT_SEC = 40   # длина Shorts, с (05.12: было 60–100, хиты ниши 28–45 с)
UA = {"User-Agent": "AltronHistoryBot/1.0 (personal non-commercial video tool)"}
# 06.12: Wikimedia отвечала 429 безымянному боту; их правила просят контакт в User-Agent. хозяин разрешил указать ссылку
# на канал (не почту). Только для сайтов Wikimedia/Wikipedia — остальным сервисам контакт не отправляем.
WM_UA = {"User-Agent": "AltronHistoryBot/1.0 (https://www.youtube.com/@MyHistoryChannel) python-httpx"}
VOICES = {"ru": "ru-RU-DmitryNeural", "uz": "uz-UZ-SardorNeural", "en": "en-US-AndrewMultilingualNeural"}
# 04.12 хозяин: Guy тоже «унылый» → выбрал энергичные №2, 4, 5. Голос один на ролик, ролики чередуют голоса.
EN_VOICES = [("en-US-AndrewMultilingualNeural", 12, "+4Hz"), ("en-US-EricNeural", 16, "+6Hz"),
             ("en-US-BrianMultilingualNeural", 12, "+4Hz")]
PITCH = {v: p for v, _, p in EN_VOICES}
BOOST = {v: b for v, b, _ in EN_VOICES}
DEFAULT_STYLE = {"lang": "en", "lang_lock": True, "fmt": "9:16", "seconds": 60, "wpm": 140, "shot": 3.5, "transition": "fade",
                 "mood": "epic", "subs": True, "img_source": "gen", "facts": True,
                 "art": "detailed digital illustration in graphic-novel style, cinematic lighting, rich colors, "
                        "vertical 9:16 composition, historically accurate details, no text",
                 "notes": "Рассказчик-документалист: сильный крючок в первые 10 секунд (загадка или шокирующий факт), "
                          "дальше история по порядку с конкретными датами, именами и деталями, напряжение растёт, "
                          "в конце — неожиданный вывод и вопрос зрителю. Простые слова, короткие предложения."}
log = editor.log


def style() -> dict:
    s = dict(DEFAULT_STYLE)
    if STYLE_F.exists():
        s.update(json.loads(STYLE_F.read_text(encoding="utf-8")))
    if s.get("fmt") == "9:16":   # 05.12 хозяин «да, сократить»: Shorts 28–45 с (цель 40, жёсткий максимум 59) — по аудиту ниши
        s["seconds"] = min(int(s.get("seconds") or SHORT_SEC), SHORT_SEC)
        s["minutes"] = round(s["seconds"] / 60, 1)
    return s


def slug(t: str) -> str:
    return re.sub(r"[^\w\-]+", "_", t.strip().lower())[:50].strip("_") or "video"


# ---------- мозг ----------
# 03.12 (хозяин: «мало тратить токенов API»): учёт расхода на ролик — вызовы мозга, токены (оценка ~4 символа = 1 токен),
# платные/бесплатные картинки. Пишется в result.json["cost"] и memory/history/cost.jsonl.
COST: dict = {}
PRICE = {"claude-sonnet": (3.0, 15.0), "claude-haiku": (1.0, 5.0), "claude-opus": (5.0, 25.0), "gpt-": (1.25, 10.0)}   # $ за 1M ток.
IMG_USD = {"low": 0.011, "medium": 0.042, "high": 0.167}   # gpt-image, 1024x1536 (оценка)


def cost_reset() -> None:
    COST.clear()
    COST.update({"brain_calls": 0, "in_tok": 0, "out_tok": 0, "paid_usd": 0.0, "models": {}, "img_web": 0, "img_gen_paid": 0,
                 "img_gen_free": 0, "img_reused": 0})


VOICE_USD_CHAR = {"openai": 0.000015, "elevenlabs": 0.0001}   # оценка: gpt-4o-mini-tts ≈ $0.015/мин; ElevenLabs Flash ≈ 0.5 кредита/знак


def usage_usd(model: str, in_tok: int, out_tok: int) -> float:
    """21.12 аудит #350: цена вызова по токенам — единственное место, цены из PRICE. Бесплатные (Gemini, free/ollama/openrouter) = 0."""
    m = str(model or "").split(":", 1)[-1] if str(model).startswith(("eyes:", "judge:")) else str(model or "")
    pr = next((v for k, v in PRICE.items() if k in m), None)
    if not pr or m.startswith(("free", "ollama", "openrouter")) or "gemini" in m:
        return 0.0
    return in_tok / 1e6 * pr[0] + out_tok / 1e6 * pr[1]


def cost_add(what: str, usd: float, **extra) -> None:
    """21.12 аудит #350: платные шаги вне мозга (судья роликов, голоса OpenAI/ElevenLabs) — отдельной строкой в cost.jsonl,
    чтобы месячный бюджет и недельный отчёт видели весь расход. extra: in_tok/out_tok (настоящие токены из ответа API),
    est=True — сумма по оценке. Нулевая сумма пишется, только если есть токены (бесплатная Gemini — токены видны)."""
    if usd <= 0 and not (extra.get("in_tok") or extra.get("out_tok")):
        return
    if extra.get("est"):
        extra["note"] = "оценка"
    try:
        with (MEM / "cost.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": time.strftime("%F %T"), "dir": what, "paid_usd": round(max(usd, 0.0), 5), "extra": True, **extra},
                                ensure_ascii=False) + "\n")
    except OSError:
        pass


def _cost_brain(model: str, prompt_chars: int, out_chars: int, usage: dict | None = None) -> None:
    """usage — {"prompt_tokens","completion_tokens"} из ответа API (#350); нет — оценка ~4 символа = 1 токен (счёт est_calls)."""
    if not COST:
        cost_reset()
    u = usage or {}
    if u.get("prompt_tokens") or u.get("completion_tokens"):
        i, o = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
    else:
        i, o = prompt_chars // 4, out_chars // 4
        COST["est_calls"] = COST.get("est_calls", 0) + 1
    COST["brain_calls"] += 1
    COST["in_tok"] += i
    COST["out_tok"] += o
    COST["models"][model] = COST["models"].get(model, 0) + 1
    usd = usage_usd(model, i, o)
    if usd:
        COST["paid_usd"] = round(COST["paid_usd"] + usd, 4)


def brain(prompt: str, max_tokens: int = 6000, system: str = "", chain: str = "story") -> str:
    import open_brain
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    for attempt in range(3):
        try:
            out, model = open_brain.chat(chain, msgs, max_tokens=max_tokens, temperature=0.7, timeout=240)
            log(f"  мозг: {model}")
            try:   # #350: настоящие токены из ответа модели (open_brain.last_usage), иначе оценка по знакам
                _u = open_brain.last_usage()
            except Exception:  # noqa: BLE001
                _u = None
            _cost_brain(str(model), len(prompt) + len(system), len(out or ""), usage=_u)
            return out
        except open_brain.Busy as e:
            if attempt == 2:
                raise
            log(f"  мозги заняты, жду {min(e.wait, 120):.0f} с")
            time.sleep(min(e.wait, 120))
    return ""


def parse_json(text: str):
    try:
        return _parse_json_raw(text)
    except json.JSONDecodeError:   # 21.12 bug-hunt: «<think>…</think>{…}», два объекта подряд, «{'a': 1}» — падало; запасной разбор
        try:
            import llm_pool
            return llm_pool.parse_json(re.sub(r"<think>.*?</think>", "", text or "", flags=re.S))
        except Exception:  # noqa: BLE001
            pass
        raise


def _parse_json_raw(text: str):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    text = re.sub(r"^```\w*|```$", "", text.strip(), flags=re.M)
    a = min([i for i in (text.find("{"), text.find("[")) if i >= 0] or [0])
    b = max(text.rfind("}"), text.rfind("]"))
    raw = text[a:b + 1]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:   # 03.12: мозг пропустил запятую / лишняя запятая — чиним сами, без второго платного вызова
        fixed = re.sub(r",\s*([}\]])", r"\1", raw)
        fixed = re.sub(r'(["}\]0-9el])\s*\n\s*(")', r"\1,\n\2", fixed)
        fixed = re.sub(r'(\})\s*(\{)', r"\1,\2", fixed)
        try:
            return json.loads(fixed)
        except json.JSONDecodeError:   # 04.12: кавычки внутри текста (IS-2 "Josef Stalin", 12") — экранируем
            return json.loads(_inner_quotes(fixed))


def _inner_quotes(raw: str) -> str:
    """Кавычка внутри строки, после которой не идёт , } ] : — это часть текста, а не конец строки."""
    out, ins, i = [], False, 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and ins:
            out.append(raw[i:i + 2]); i += 2; continue
        if ch == '"':
            if not ins:
                ins = True
            else:
                j = i + 1
                while j < len(raw) and raw[j] in " \t\r\n":
                    j += 1
                if j < len(raw) and raw[j] not in ",}]:":
                    out.append('\\"'); i += 1; continue
                ins = False
        out.append(ch); i += 1
    return "".join(out)


# ---------- стиль из ролика-примера ----------
def _ref_one(url: str, tmp: Path) -> dict:
    url = re.sub(r"[?&]si=[^&]+", "", url)
    for p in tmp.glob("ref.*"):
        p.unlink()
    meta = json.loads(editor.run([str(editor.BIN / "yt-dlp"), "-J", "--no-playlist", url], timeout=120).stdout)
    cut = ["--download-sections", "*0-360"] if (meta.get("duration") or 0) > 400 else []   # Shorts — целиком
    editor.run([str(editor.BIN / "yt-dlp"), "-q", "--no-warnings", "-f", "bv*[height<=720]+ba/b", "--no-playlist",
                *cut, "-o", str(tmp / "ref.%(ext)s"), "--merge-output-format", "mp4", url], timeout=900)
    ref = next(tmp.glob("ref.*"))
    d = editor.duration(ref)
    e = subprocess.run([editor.FF, "-v", "info", "-i", str(ref), "-vf", "select='gt(scene,0.3)',showinfo", "-an",
                        "-f", "null", "-"], capture_output=True, text=True, timeout=1200).stderr
    cuts = len(re.findall(r"pts_time:", e))
    import shorts
    tr = shorts.transcribe(ref, tmp, "auto")
    text = " ".join(s["text"] for s in tr["segments"])
    speech = sum(s["end"] - s["start"] for s in tr["segments"]) or d
    for p in tmp.glob("ref.*"):
        p.unlink()
    w, h = meta.get("width") or 16, meta.get("height") or 9
    return {"url": url, "title": meta.get("title", ""), "dur": meta.get("duration") or d, "vertical": h > w,
            "shot": d / max(1, cuts + 1), "wpm": len(text.split()) / (speech / 60) if text else 0,
            "lang": tr.get("language", ""), "text": text}


def analyze(urls) -> dict:
    """Скачивает примеры (до 6 мин каждый) в низком качестве, меряет темп и описывает стиль. Файлы потом удаляются.
    Из примеров берём только цифры и описание манеры — не их материал."""
    urls = [urls] if isinstance(urls, str) else list(urls)
    tmp = MEM / "ref"
    tmp.mkdir(parents=True, exist_ok=True)
    refs = []
    for u in urls:
        try:
            refs.append(_ref_one(u, tmp))
            log(f"  пример: {refs[-1]['title'][:50]} · кадр {refs[-1]['shot']:.1f} с · {refs[-1]['wpm']:.0f} слов/мин")
        except Exception as e:  # noqa: BLE001
            log(f"  пример {u}: {str(e)[:120]}")
    if not refs:
        raise RuntimeError("не смог скачать ни один пример")
    med = lambda xs: sorted(xs)[len(xs) // 2]  # noqa: E731
    shots = [r["shot"] for r in refs if r["shot"] < 15] or [5.0]   # один долгий проезд камерой — не в счёт
    wpms = [r["wpm"] for r in refs if r["wpm"] > 60]
    langs = [r["lang"] for r in refs if r["lang"] in ("ru", "uz", "en")]
    st = style()
    vertical = sum(r["vertical"] for r in refs) * 2 >= len(refs)
    st.update({"ref_urls": [r["url"] for r in refs], "ref_title": "; ".join(r["title"] for r in refs)[:300],
               "fmt": "9:16" if vertical else "16:9", "shot": round(max(2.0, min(10.0, med(shots))), 1),
               "wpm": int(max(110, min(145, med(wpms)))) if wpms else st["wpm"],   # хозяин: быстрее 145 — непонятно
               "seconds": int(max(30, min(1500, med([r["dur"] for r in refs])))),
               "lang": st["lang"] if st.get("lang_lock") else (max(set(langs), key=langs.count) if langs else st["lang"])})
    st["minutes"] = round(st["seconds"] / 60, 1)
    sample = "\n\n---\n\n".join(f"[{r['title']}]\n{r['text'][:1500]}" for r in refs)
    st["notes"] = brain(
        "Вот расшифровки нескольких коротких YouTube-роликов про историю. Опиши их ОБЩИЙ СТИЛЬ так, чтобы другой автор мог "
        "писать свои сценарии в той же манере (но о других темах и своими словами): как устроен крючок в первые 2–3 секунды, "
        "тон рассказчика, длина предложений, как подаются цифры и факты, как держит внимание, как заканчивает. "
        "6–8 коротких пунктов по-русски, без пересказа содержания.\n\n" + sample[:6000], max_tokens=800).strip() or st["notes"]
    MEM.mkdir(parents=True, exist_ok=True)
    STYLE_F.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    return st


# ---------- сценарий ----------
_WM_STOP = {"the", "a", "an", "of", "and", "in", "on", "at", "to", "for", "from", "by", "with", "his", "her", "its", "their",
            "how", "why", "what", "who", "when", "where", "which", "this", "that", "was", "were", "did", "does", "not", "it",
            "is", "are", "be", "into", "one", "all", "only", "real", "really", "true", "truth", "secret", "story", "history",
            "explained", "minute", "seconds", "here", "s", "vs", "versus", "myth", "years", "year", "days", "hours", "minutes",
            "times", "people", "first", "last", "most", "never", "still", "made", "became", "nearly", "almost", "without"}
# слова-ярлыки темы: в названии/вводной статьи их может не быть («Cicero Spy Case» → статья «Elyesa Bazna»)
_WM_SOFT = {"case", "incident", "affair", "mystery", "theft", "disaster", "crash", "event", "story", "spy", "legend",
            "ww1", "ww2", "wwi", "wwii", "happened"}


def _wapi(lang: str, params: dict) -> dict:
    """Запрос к API Википедии (в проверке подменяется фикстурой)."""
    import httpx
    js: dict = {}
    for i in range(3):   # 21.12 канал: «too busy», 429/5xx и ПУСТОЙ ответ (5 запросов разом) — сбой, а не «статьи нет»: повтор с паузой
        try:
            r = httpx.get(f"https://{lang}.wikipedia.org/w/api.php", headers=WM_UA, timeout=30, params=dict(params, format="json"))
            js = r.json() if r.status_code < 400 and r.content.strip() else {}
        except (httpx.HTTPError, ValueError):
            js = {}
        if js and "error" not in js:
            return js
        if i < 2:
            time.sleep(2 * (i + 1))
    if not js:
        raise RuntimeError("Википедия не ответила (пусто/429/5xx) — сбой сети, повторим позже")
    return js


def _wnorm(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", t or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower().replace("ё", "е")


def _whas(tok: str, text: str) -> bool:
    """Слово темы есть в тексте: с начала слова; длинное — по основе (missiles→missile, Anatoly→Anatoli), не внутри слова
    («Cicero» ≠ «LoCicero»)."""
    if re.search(r"\d", tok):   # модель техники: «T-90A» ищем как «T-90…», «2A7» как «2…» (Leopard 2), но «P-38» ≠ «P-380»
        return bool(re.search(r"(?<![^\W_])" + re.escape(re.sub(r"(?<=\d)[a-z][a-z0-9]*$", "", tok)) + r"(?!\d)", text))
    stem = tok if len(tok) <= 5 else tok[:max(5, len(tok) - 2)]
    return bool(re.search(r"(?<![^\W_])" + re.escape(stem) + (r"(?![^\W_])" if stem == tok else ""), text))


def _wyear(y: str, text: str) -> bool:
    """Год темы в тексте: «1944» или в промежутке «1943–44»."""
    return bool(re.search(r"(?<!\d)" + y + r"(?!\d)", text) or (len(y) == 4 and re.search(r"(?<!\d)" + y[:3] + r"0s", text)) or
                (len(y) == 4 and re.search(r"(?<!\d)" + y[:2] + r"\d\d\s*[–\-]\s*" + y[2:] + r"(?!\d)", text)))


def research(topic: str, tech: bool = False) -> dict:
    """Статья Википедии по теме (англ., иначе рус.) — основа фактов сценария. {} — не нашли.
    21.12 src-wiki: раньше бралась первая статья, где совпало хоть одно слово (Cicero → «Lisa LoCicero», Garbo → «Greta Garbo»),
    и сверка фактов шла по чужой статье. Теперь: несколько запросов (тема, тема без ярлыков + год/контекст), из кандидатов —
    лучшая по совпадению имён темы и года в названии/вводной; сомнение → {} и research.last["doubt"]=True (ролик не собирать)."""
    research.last = {"doubt": False, "why": ""}
    head = re.split(r"[:—–(?]", topic)[0].strip() or topic   # «Dancing Plague of 1518: When…» → «Dancing Plague of 1518»
    tail = topic[len(head):]
    head = re.split(r"\s+vs\.?\s+", head, flags=re.I)[0].strip() or head   # «IS-2 vs Tiger» → ищем IS-2
    yr = re.search(r"\((?:c\.\s*)?(\d{3,4})(?:\s*(?:BC|AD|г\.?))?[^)]*\)", topic) or re.search(r"(?<!\d)(1\d{3}|20\d{2})(?!\d)", topic) \
        or re.search(r"(?<!\d)(\d{2,4})\s*(?:BC|AD)\b", topic)
    year = yr.group(1) if yr else ""
    latin = " ".join(re.findall(r"[A-Za-z0-9À-ɏ][A-Za-z0-9À-ɏ.'\-]*", head))
    ctx = [w for w in re.findall(r"[^\W_]{4,}", _wnorm(tail)) if w not in _WM_STOP and not w.isdigit()][:8]
    tried = errs = 0
    for lang, q in (("en", latin or head), ("ru", head)):
        toks = []
        for w in re.findall(r"[^\W_][\w\-.]*", _wnorm(q)):
            w = w.strip(".-")
            parts = [w] if re.search(r"\d", w) else re.split(r"[\-.]", w)
            toks += [x for x in parts if (len(x) >= 2 or re.search(r"\d", x)) and x not in _WM_STOP and x != year]
        names = [t for t in dict.fromkeys(toks) if t not in _WM_SOFT]
        soft = [t for t in dict.fromkeys(toks) if t in _WM_SOFT]
        if not names:
            names, soft = soft, []
        core = " ".join(names)
        qs = list(dict.fromkeys(x for x in (q, f"{core} {year}".strip(), " ".join(names[:2]),
                                            " ".join(names[:2] + (soft + ctx)[:1])) if x))
        try:
            cands, per = [], []
            for qq in qs:
                hits = _wapi(lang, {"action": "query", "list": "search", "srsearch": qq, "srlimit": 10 if tech else 6})
                if "error" in hits:
                    errs += 1
                    continue
                tried = True
                per.append([h["title"] for h in hits.get("query", {}).get("search", [])])
            cands = [t for row in zip(*[r + [""] * (10 - len(r)) for r in per]) for t in row if t]   # по очереди из каждого запроса
            cands = list(dict.fromkeys(cands))[:40]
            if not cands:
                continue
            back, intro = {}, {}
            for i in range(0, len(cands), 20):   # вводные — пачками по 20 (предел API)
                q_ = _wapi(lang, {"action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1, "exlimit": 20,
                                  "titles": "|".join(cands[i:i + 20]), "redirects": 1}).get("query", {})
                back.update({r["to"]: r["from"] for r in q_.get("redirects", []) + q_.get("normalized", [])})
                intro.update({p["title"]: p.get("extract", "") for p in q_.get("pages", {}).values() if "missing" not in p})
            tw = re.compile(r"battleship|warship|\bship|cruiser|destroyer|carrier|submarine|u-boat|aircraft|bomber|fighter|"
                            r"airship|tank|vehicle|locomotive|rocket|missile|\bgun\b|rifle|howitzer|helicopter|"
                            r"линкор|корабл|самол|танк|подлод|ракет", re.I)
            scored = []
            for title, ex in intro.items():
                if re.search(r"^(List of|Lists of|Список)|\(disambiguation\)|\(значения\)", title) or \
                        re.search(r"\b(?:may|might|can|could|also|most (?:often|commonly)|commonly|usually|generally) refers? to\b|"
                                  r"may also be|может означать", ex[:300]):   # страница неоднозначности («Bismarck most often refers to…»)
                    continue
                tn, ti = _wnorm(title), _wnorm(title + "\n" + ex[:2500])
                cov = sum(_whas(t, ti) for t in names) / len(names)
                anchor = _whas(names[0], ti)
                in_title = sum(_whas(t, tn) for t in names) / len(names)
                y_in = bool(year) and _wyear(year, ti)
                c_in = sum(_whas(w, ti) for w in ctx + soft)
                rank = cands.index(back.get(title, title)) if back.get(title, title) in cands else 39
                sc = 10 * cov + 3 * in_title + 3 * y_in + min(c_in, 4) - 0.05 * rank + (2 if tech and tw.search(title + " " + ex[:300]) else 0)
                bare = re.sub(r"^the |\s*\([^)]*\)$", "", tn).strip()
                sc += 3 * in_title + 3 * _whas(names[0], tn) + (6 if tn == bare == re.sub(r"^the ", "", _wnorm(q)).strip() else
                                                                3 if bare == re.sub(r"^the ", "", _wnorm(q)).strip() else 0)
                # статья про фильм/книгу/игру/фамилию с тем же именем («B-17 Flying Fortress (video game)», «Miracle in the Andes»)
                if not re.search(r"film|movie|novel|book|game|album|song", _wnorm(topic)) and (
                        re.search(r"\((?:\d{4} )?(?:[\w ]+ )?(?:film|video game|game|band|album|song|novel|tv series|book|surname|"
                                  r"given name|name|footballer|musician|play|opera|comics?|magazine|ep|soundtrack)\)", tn) or
                        re.search(r"^[^.]{0,150}?\b(?:is|was) an? (?:[\w\-]+ ){0,4}(?:book|novel|film|documentary|video game|album|"
                                  r"song|band|television series|surname|given name|memoir)\b", _wnorm(ex[:300]))):
                    sc -= 8
                # главное имя в заголовке и ВСЕ слова заголовка есть в теме («Vespasian» для «Vespasian's Urine Tax») — тогда
                # остальные имена можно искать во всём тексте; «Duluth Air Defense Sector» / «Maya stelae» так не пройдут
                sub = _whas(names[0], tn) and all(w in _wnorm(topic) for w in re.findall(r"[^\W_]+", bare) if w not in _WM_STOP)
                scored.append((sc, title, cov, anchor and (cov >= 1 or _whas(names[0], tn)), sub, y_in, c_in))
            scored.sort(reverse=True)
            fetched = 0
            for sc, title, cov, anchor, a_title, y_in, c_in in scored:
                # главное имя во вводной обязательно; остальные — во вводной, либо главное имя в заголовке (тогда все — в тексте)
                if not anchor or (cov < (1.0 if len(names) <= 2 else 0.5) and not a_title):   # a_title = заголовок ⊂ темы
                    continue
                if len(names) == 1 and not (c_in if ctx else y_in if year else True):
                    continue   # одно имя («Garbo») и ни года, ни контекста во вводной — это может быть тёзка
                fetched += 1
                if fetched > 3:
                    break
                page = next(iter(_wapi(lang, {"action": "query", "prop": "extracts", "explaintext": 1, "titles": title,
                                              "redirects": 1}).get("query", {}).get("pages", {}).values()), {})
                text = re.sub(r"\n==+ (See also|References|External links|Notes|Further reading|Литература|Примечания|Ссылки) ==+.*",
                              "", page.get("extract", ""), flags=re.S)
                full = _wnorm(title + "\n" + text)
                if year and not y_in and not _wyear(year, full):
                    continue   # год темы нигде в статье — статья про другое
                if not all(_whas(t, full) for t in names):
                    continue
                if len(text) > 800:
                    log(f"  источник выбран: «{title}» (имена {cov:.0%}, год {'да' if y_in else '—'}, контекст {c_in})")
                    return {"title": title, "url": f"https://{lang}.wikipedia.org/wiki/{title.replace(' ', '_')}",
                            "text": text[:14000]}
        except Exception as e:  # noqa: BLE001
            errs += 1   # 21.12 канал: сбой сети посреди выбора — не «нет источника»
            log(f"  википедия: {str(e)[:80]}")
    if tried and not errs:   # Википедия ответила, но надёжной статьи нет; сбой сети/«too busy» — не сомнение, повторим позже
        research.last = {"doubt": True, "why": "нет статьи, где совпали имена и год темы"}
    return {}


research.last = {"doubt": False, "why": ""}


_STOP = {"the", "that", "with", "when", "from", "how", "why", "what", "this", "into", "were", "was", "and", "for", "its", "who",
         "about", "after", "before", "story", "history", "really", "truth", "secret", "minute"}


def _keys(text: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[A-Za-zА-Яа-яЁё0-9][\w\-]{2,}", text or "")} - _STOP


def _title_ok(new: str, old: str) -> bool:
    """Новое название сохраняет главное из старого (имя/событие/год), а не одну деталь из середины."""
    a, b = _keys(new), _keys(old)
    return not b or len(b - a) <= 1   # фактчек правит ошибку (год, цифру), а не пишет новое название


TITLE_MAX = 55   # правило в запросах: 25–55 знаков
_TAIL_STOP = {"of", "an", "a", "the", "to", "in", "on", "and", "for", "with", "at", "by", "from", "his", "her", "its", "who"}


def clean_title(t: str, text: str = "") -> str:
    """21.12 аудит #352/#353: перед выкладкой — без «Explained» (широкие обзоры у нас проваливаются), один год
    (тот, что в тексте ролика), не длиннее 55 знаков (обрезка по словам, без висящих предлогов)."""
    t = re.sub(r"\s+", " ", t or "").strip()
    t = re.sub(r"\s*\bExplained\b\s*", " ", t, flags=re.I)
    t = re.sub(r"\s+([:?.!,])", r"\1", t).strip(" :—–-")
    years = list(dict.fromkeys(re.findall(r"\b(1[0-9]{3}|20[0-9]{2})\b", t)))
    if len(years) > 1:
        keep = max(years, key=lambda y: (text.count(y), -years.index(y)))
        for y in years:
            if y != keep:
                t = re.sub(rf"\s*\b{y}\b", "", t, count=1)
        t = re.sub(r"\s+([:?.!,])", r"\1", re.sub(r"\s+", " ", t)).strip(" :—–-")
    if len(t) > TITLE_MAX:
        t = re.sub(r"\s+\(?\b(1[0-9]{3}|20[0-9]{2})\)?$", "", t)   # хвостовой год — первым
    if len(t) > TITLE_MAX:
        ws = t[:TITLE_MAX + 1].split(" ")[:-1] or [t[:TITLE_MAX]]
        while len(ws) > 2 and ws[-1].lower().strip(":,.—–-") in _TAIL_STOP:
            ws.pop()
        t = " ".join(ws).rstrip(" :,—–-")
    return t


def fix_title(sc: dict, topic: str) -> dict:
    """Название должно начинаться с темы: «September 11 2001: Why the Fourth Plane Missed» про весь день — не годится."""
    head = re.split(r"[:—–(]", topic)[0].strip() or topic
    hk = _keys(head)
    t = sc.get("title", "")
    if hk and len(_keys(t) & hk) < max(1, min(2, len(hk) - 1)):
        tail = re.split(r"[:—–]", t, maxsplit=1)[-1].strip() if re.search(r"[:—–]", t) else ""
        sc["title"] = (head + (": " + tail if tail and _keys(tail) & _keys(topic) else ""))[:90]
        log(f"  название поправлено по теме: {sc['title']}")
    return sc


CYR = re.compile(r"[А-Яа-яЁё]")


def _card_lang(sc: dict, st: dict) -> bool:
    """Надписи на кадрах — на языке канала (хозяин 04.12: на англ. канале вышли карточки «ВТОРОЙ УДАР», «ПОГИБЛИ»).
    Фактчек и мозг иногда пишут label/value по-русски → переводим; не вышло — карточку убираем. True — что-то менял."""
    if st.get("lang") != "en":
        return False
    bad = [s for s in sc.get("scenes", []) if isinstance(s.get("fact"), dict)
           and CYR.search(f"{s['fact'].get('label', '')} {s['fact'].get('value', '')}")]
    for k in ("title", "thumb", "header", "question"):
        if isinstance(sc.get(k), str) and CYR.search(sc[k]):
            bad.append(k)
    if not bad:
        return False
    items = [{"i": i, "label": s["fact"].get("label", ""), "value": s["fact"].get("value", "")}
             for i, s in enumerate(sc["scenes"]) if s in bad]
    extra = {k: sc[k] for k in bad if isinstance(k, str)}
    try:
        raw = brain("Translate these on-screen captions of an English YouTube Short into short natural English "
                    "(1-3 words for label; keep numbers, write units in English, e.g. '2 977 человек' -> '2,977 people'). "
                    "Return JSON only: {\"cards\": [{\"i\": 0, \"label\": \"...\", \"value\": \"...\"}], "
                    "\"fields\": {\"name\": \"english text\"}}\n\n"
                    + json.dumps({"cards": items, "fields": extra}, ensure_ascii=False), max_tokens=1500)
        j = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        for c in j.get("cards", []):
            f = sc["scenes"][int(c["i"])].get("fact")
            if isinstance(f, dict):
                f.update(label=str(c.get("label", "")), value=str(c.get("value", "")))
        for k, v in (j.get("fields") or {}).items():
            if k in extra and isinstance(v, str):
                sc[k] = v
    except Exception as e:  # noqa: BLE001
        log(f"  перевод надписей: {str(e)[:80]}")
    n = 0
    for s in sc.get("scenes", []):
        f = s.get("fact")
        if isinstance(f, dict) and CYR.search(f"{f.get('label', '')} {f.get('value', '')}"):
            s["fact"] = None
            n += 1
    log(f"  надписи на кадрах переведены на английский{f', {n} карточек убрано' if n else ''}")
    return True


def factcheck(sc: dict, src: dict) -> dict:
    """Проверка сценария по статье: неверные даты/цифры/имена исправляются, сомнительное убирается."""
    if not src:
        return sc
    lines = "\n".join(f"{i}. {x['text']}" + (f"  [карточка: {x['fact'].get('label')} = {x['fact'].get('value')}]"
                                             if isinstance(x.get("fact"), dict) else "")
                      + (f"  [визуал: {json.dumps(x['viz'], ensure_ascii=False)}]" if isinstance(x.get("viz"), dict) else "")
                      for i, x in enumerate(sc["scenes"]))
    raw = brain(f"Ты фактчекер исторического канала. Источник — статья «{src['title']}»:\n\n{src['text'][:SRC_CHARS]}\n\n"
                f"Сценарий (по сценам):\n{lines}\n\nНайди сцены, где дата, число, имя, место или событие НЕ совпадает с "
                "источником или выдумано. Исправь их по источнику (тот же язык, та же длина, тот же стиль). Карточку тоже исправь "
                "или убери (null). Верни ТОЛЬКО JSON: {\"fixes\": [{\"i\": номер, \"text\": \"исправленный текст\", "
                "\"fact\": {\"label\": \"...\", \"value\": \"...\"} или null, \"viz\": исправленный визуал целиком (если в нём "
                "неверная цифра/дата/координата; иначе не пиши)}], \"title\": \"исправленное название или пусто\"}. "
                "Если всё верно — {\"fixes\": []}. Название меняй, только если в нём фактическая ошибка.", max_tokens=3000,
                chain="story_check")   # 03.12 экономия: проверка по готовому источнику — дешёвой моделью
    try:
        j = parse_json(raw)
        for f in j.get("fixes", []):
            i = int(f.get("i", -1))
            if 0 <= i < len(sc["scenes"]) and f.get("text"):
                sc["scenes"][i]["text"] = f["text"]
                sc["scenes"][i]["fact"] = f.get("fact") if isinstance(f.get("fact"), dict) else None
            if 0 <= i < len(sc["scenes"]) and isinstance(f.get("viz"), dict) and isinstance(sc["scenes"][i].get("viz"), dict):
                sc["scenes"][i]["viz"] = f["viz"]
        if j.get("title") and _title_ok(j["title"], sc.get("title", "")):   # 03.12: фактчек не уводит название в деталь
            sc["title"] = j["title"][:90]
        log(f"  фактчек: исправлено сцен {len(j.get('fixes', []))}")
    except Exception as e:  # noqa: BLE001
        log(f"  фактчек не разобрался: {e}")
    return sc


# Правила крючка и удержания (сжато из MIT-скиллов coreyhaines31/marketingskills: social, marketing-psychology, copywriting;
# полные тексты — memory/history/skills/). хозяин 02.12: «секреты, которые вы не знали», цепляющее начало.
HOOKS = """КРЮЧОК И УДЕРЖАНИЕ (обязательно):
- 06.12 хозяин: ГЛАВНЫЙ формат — как наш хит F-11F. Первая фраза (НА ЯЗЫКЕ ОЗВУЧКИ, для англ. канала — по-английски) — парадокс + вопрос, ≤8 слов, «This/A [object] [did impossible thing]. How?/Why?»:
  «This jet shot itself down. How?», «This submarine sank a train. How?», «A toilet sank this submarine.», «He fought World War Two until 1974. Why?».
  Объект называй словом для поиска (jet, tank, submarine, pilot, soldier). Годы и имена — уже во 2-й сцене. Другие типы ниже — только если парадокса в теме нет.
- Сцена 1 (первые 2–3 секунды) — крючок одной-двумя короткими фразами, БЕЗ вступлений. Типы на выбор (примеры — только форма, факты бери из темы):
  секрет («One detail was kept secret for 40 years.»), опровержение мифа («Everything you know about X is wrong.»),
  шоковая цифра («2,700 men. One ship. 38 minutes.»), загадка-вопрос («Why did the loser of the trials win the war?»).
  Крючок обещает тайну/поворот, который раскроется только в конце (открытая петля).
- Сцена 2 — сразу ставка: почему это важно и что было на кону. Никакой «Это история о…».
- Ролик короткий (~40 с): один поворот в середине («но самое странное было дальше» своими словами), без лишнего контекста.
- ПЕТЛЯ: фраза-разгадка перед последней сценой повторяет образ/слова крючка, чтобы ролик пересматривали по кругу.
- Последняя сцена — разгадка обещанной тайны + один вопрос зрителю для комментариев.
- Живой разговорный тон, как рассказчик, а не учебник: короткие фразы, глаголы, конкретика (имена, цифры, места).
- Запрещены штампы ИИ: «It's not X, it's Y», «In a world», «delve», «Let's dive in», «buckle up», «game-changer», риторические «Imagine…».
SEO (аудит ниши 05.12): title — главный ключ (имя объекта/события; слово для поиска — tank, submarine, pilot, Rome — в первых 3 словах),
25–55 символов, с интригой, без кликбейт-лжи, без «#shorts» и без года в начале (год — только если он и есть крючок);
description — 1 предложение с главной поисковой фразой и интригой; tags — 5–8: имя объекта, объект+год, поисковая фраза."""


SRC_CHARS = 6000   # 03.12 экономия: 6000 символов статьи хватает на 100-секундный шортс (было 9000)


def script(topic: str, st: dict, src: dict | None = None, motion: bool = False, story: bool = False) -> dict:
    secs = st.get("seconds") or st.get("minutes", 8) * 60
    words = int(secs / 60 * st["wpm"])
    short = st["fmt"] == "9:16"
    lang = {"ru": "русском", "uz": "узбекском (латиница)", "en": "английском"}[st["lang"]]
    prompt = f"""Напиши сценарий ролика для YouTube-канала, который рассказывает и объясняет историю.
Тема: {topic}
Язык озвучки: на {lang}. Длина текста: около {words} слов (≈{secs} секунд){' — это YouTube Shorts: первая фраза — крючок, без вступлений и приветствий' if short else ''}.
Стиль рассказчика:
{st['notes']}
{HOOKS if short else ''}
{('ИСТОЧНИК (бери факты отсюда: даты, имена, места, цифры; ничего не выдумывай сверх него и общеизвестного): статья «' + src['title'] + '»:' + chr(10) + src['text'][:SRC_CHARS] + chr(10)) if src else ''}
Ролик должен быть ИНФОРМАТИВНЫМ: в каждой сцене — конкретный исторический факт (год, имя, место, число, причина или
последствие), а не общие слова и не «эмоции ради эмоций». Структура: крючок (самый поразительный факт) → контекст
(когда, где, зачем это появилось) → как это было устроено / как развивались события → поворотный момент →
последствия и что с этим стало потом → короткий итог-вывод. Объясняй «почему», а не только «что».
УДЕРЖАНИЕ И РЕКОМЕНДАЦИИ (03.12, хозяин): в крючке пообещай развязку, которая раскроется только в конце («…и вот чем это кончилось»); в середине — одна фраза-мостик, чтобы досмотрели («но самое странное было дальше»). ПОСЛЕДНЯЯ сцена — отдельная, короткая (до 3 секунд речи): один вопрос зрителю для комментариев по теме ролика + призыв на языке озвучки по смыслу «Ставь лайк и подпишись, чтобы не пропустить новую историю» (англ.: "Like and subscribe for a new story every day."). Призыв — только в последней сцене, один раз, без fact.
Текст озвучки — только на языке озвучки, ни одного английского слова. Название, текст превью, описание и теги — тоже на языке озвучки. Правила: только проверенные исторические факты (даты, имена, места); если факт спорный — так и скажи; не выдумывай цитаты.
Раздели текст на сцены по {'1–2 предложения' if short else '2–4 предложения'}. Для каждой сцены дай 2–3 запроса (queries) для поиска ФОТО в архивах
(Wikimedia Commons, Openverse) НА АНГЛИЙСКОМ. Запрос — это то, что ФИЗИЧЕСКИ ВИДНО на снимке: предмет, животное, человек,
здание, место, техника — простыми существительными, 2–3 слова (например "tabby cat portrait", "CIA headquarters Langley",
"veterinary operating table 1960s", "USS Iowa battleship", "Amir Timur statue", "Kremlin Moscow"). Имя собственное — только
если это сам снимаемый объект (корабль, человек, здание, город). НЕЛЬЗЯ в запросах: прозвище или кодовое название
события/операции ("Acoustic Kitty", "The Thing bug", "Operation Mincemeat"), слова how it worked, diagram, declassified,
memo, secret, story, history, explained, photograph. ПЕРВЫЙ запрос — самый общий и надёжный (такое фото точно есть в
архиве: "tabby cat", "Kremlin Moscow", "1960s taxi"), следующие — точнее. У каждой сцены свои запросы (не повторяй запросы
других сцен): каждой сцене нужна своя картинка, и на ней должно быть то, о чём говорит сцена. Главные герои ролика
(предмет, животное, техника, а у организации — её здание, например "CIA headquarters") должны быть в запросах большинства сцен.
И одно описание кадра на английском для генерации, если картинку не найдём (prompt: подробное описание кадра на
английском: что, где, ракурс, эпоха, детали; без имён реальных людей и без лиц крупным планом).
Если событие было раньше ~1850 года (фотографии ещё не было), запросы — это гравюры, миниатюры, картины, старые карты,
музейные предметы и сами древние стены/руины ("medieval pig illumination", "Falaise castle engraving", "medieval court
miniature", "14th century gauntlet museum"), а не современные сцены: никаких фестивалей, реконструкторов, улиц, магазинов.
В ПЕРВОЙ сцене (крючок) первый запрос — главный герой ролика: сам человек по имени ("Eddie Chapman") или главный предмет истории, а не случайный портрет или вид.
Для сцен насилия (казнь, расправа, убийство, операция) запросы — место события, толпа, оружие, памятник или здание; не тела, не раны, не кровь, не нагота (даже на классических картинах).
В запросах нет нацистской символики (swastika, Nazi flag, Iron Cross award и т.п.) — таких кадров на канале нет.
В ПЕРВОЙ сцене fact — место и год события (например {{"label": "Pacific Ocean", "value": "1944"}}).
Если тема — конкретный корабль, машина, здание или человек, в 1–2 сценах дай запрос с точным названием самого объекта (например "USS Iowa BB-61").
Если в сцене есть яркая цифра или факт — добавь "fact": {{"label": "короткая подпись 1–3 слова", "value": "ЦИФРА С ЕДИНИЦЕЙ"}}
(например {{"label": "{'barrel length' if st['lang'] == 'en' else 'длина ствола'}", "value": "{'20 meters' if st['lang'] == 'en' else '20 метров'}"}}); в остальных сценах fact не пиши.
label и value карточки — ТОЛЬКО на языке озвучки ({lang}): это надпись на кадре, зритель канала её читает.
Название — про тему ролика целиком (главное имя/событие темы в начале), а не про одну деталь из середины.
Название (05.12, по данным канала и ниши): 25–55 символов, «Имя/событие: парадокс или вопрос» с конкретной цифрой или деталью (как «Pig War 1859: One Dead Pig Nearly Started a War», «This Jet Shot Itself Down. How?»). Хорошо работает вопрос «Why…?» или «…. Why?» (хиты ниши: «This tank used to hit itself. Why?» 2,9 млн). Запрещены скучные слова Explained, Story of, History of, Everything — такие ролики на канале не смотрят. Превью (thumb): 2–4 слова шока/вопроса, не повторяй название. Первая фраза озвучки — сам парадокс, без вступлений.
Верни ТОЛЬКО JSON:
{{"title": "название ролика (25–55 символов, парадокс/вопрос, честное — без преувеличений и неправды)", "thumb": "текст на превью, 2–4 слова",
"description": "описание для YouTube, 1 предложение с главной поисковой фразой", "tags": ["..."], "mood": "одно слово под тему для музыки: epic (техника, сила, битва), triumph (победа, рекорд, подвиг), dark (война, катастрофа, зло), tense (погоня, напряжение, тайная операция), mystery (загадка, нераскрытое, шпионы), sad (трагедия, гибель, потеря), funny (курьёз, нелепая история), calm (изобретение, наука, природа)",
"scenes": [{{"text": "текст озвучки", "queries": ["...", "..."], "prompt": "...", "fact": {{"label": "...", "value": "..."}}}}]}}"""
    if st["lang"] == "en" and st.get("seo", True):   # SEO-агент: реальные запросы зрителей YouTube по теме
        try:
            import seo
            kw = seo.yt_keywords(topic)
            if kw:
                log(f"  SEO: {len(kw)} запросов YouTube ({', '.join(kw[:3])}…)")
                prompt += ("\nЛюди на YouTube реально ищут по этой теме (подсказки поиска): " + "; ".join(kw) +
                           ".\nСамую подходящую фразу поставь в начало title и в первую строку description, остальные подходящие — в tags. "
                           "Не вставляй фразы, которые не про этот ролик.")
        except Exception as e:  # noqa: BLE001
            log(f"  SEO-подсказки не получены: {str(e)[:60]}")
    if motion:
        import motion as mo
        prompt += "\n" + mo.prompt_addon(story) + ("\nИтоговый JSON: те же поля + " + ("\"look\", \"assets\"" if story else "\"subject\"") +
                                                  ", \"header\", а в каждой сцене \"viz\" (вместо queries/prompt/fact).")
    for attempt in range(3):
        raw = brain(prompt, max_tokens=8000)
        try:
            j = parse_json(raw)
            if j.get("scenes"):
                j["scenes"] = [s for s in j["scenes"] if s.get("text", "").strip()]
                got = sum(len(s["text"].split()) for s in j["scenes"])
                if got < words * 0.75 and attempt < 2:   # мозг любит писать коротко — просим ещё раз, длиннее
                    log(f"  сценарий короткий ({got} из ~{words} слов), прошу длиннее")
                    prompt += f"\n\nВАЖНО: прошлый вариант был {got} слов — слишком коротко. Нужно не меньше {words} слов."
                    continue
                if st["lang"] != "en":   # мозг иногда вставляет английские слова в озвучку — переписать такие сцены
                    for s in j["scenes"]:
                        if re.search(r"\b[A-Za-z]{3,}\b", s["text"]) and not re.search(r"\b[IVXLC]+\b", s["text"]):
                            fix = brain("Перепиши текст без единого английского слова (имена и термины — на языке текста), "
                                        f"смысл и длину сохрани. Верни только текст.\n\n{s['text']}", max_tokens=500).strip()
                            if fix and not re.search(r"\b[A-Za-z]{4,}\b", fix):
                                s["text"] = fix
                if st["lang"] == "en":   # 06.12: крючок Оноды вышел по-русски — английский канал, кириллицы быть не должно
                    for s in j["scenes"]:
                        for key in ("text", "thumb"):
                            if isinstance(s.get(key), str) and re.search(r"[А-Яа-яЁё]", s[key]):
                                fix = brain("Translate to natural spoken English for a YouTube Short, keep it short and punchy. "
                                            f"Return only the text.\n\n{s[key]}", max_tokens=300).strip().strip('"')
                                if fix and not re.search(r"[А-Яа-яЁё]", fix):
                                    s[key] = fix
                    for key in ("title", "thumb", "description"):
                        if isinstance(j.get(key), str) and re.search(r"[А-Яа-яЁё]", j[key]):
                            fix = brain(f"Translate to English, same style. Return only the text.\n\n{j[key]}", max_tokens=300).strip().strip('"')
                            if fix and not re.search(r"[А-Яа-яЁё]", fix):
                                j[key] = fix
                return j
        except Exception as e:  # noqa: BLE001
            log(f"  сценарий не разобрался ({e}), ещё раз")
    raise RuntimeError("мозг не смог написать сценарий")


def topics(n: int = 10) -> str:
    st = style()
    return brain(f"Предложи {n} тем для роликов YouTube-канала, который рассказывает историю (язык канала: {st['lang']}). "
                 "Темы, которые цепляют: загадки, повороты судьбы, великие битвы, империи, история Центральной Азии и мира. "
                 "Каждая — одна строка: цепляющее название — почему зайдёт (5–8 слов). По-русски.", max_tokens=900)


# ---------- озвучка ----------
CTA_RE = re.compile(r"subscribe|like and|подпиш|лайк", re.I)


async def _tts(text: str, voice: str, rate: str, path: Path) -> list[dict]:
    import edge_tts
    words, audio = [], bytearray()
    pitch = PITCH.get(voice, "+0Hz")
    if CTA_RE.search(text):   # 05.12 хозяин: «лайк и подпишись» — чуть энергичнее остального ролика
        rate = f"{int(rate.strip('%+') or 0) + 6:+d}%"
        pitch = f"{int(pitch.strip('Hz+') or 0) + 4:+d}Hz"
    c = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    async for ch in c.stream():
        if ch["type"] == "audio":
            audio.extend(ch["data"])
        elif ch["type"] == "WordBoundary":
            s = ch["offset"] / 1e7
            words.append({"w": ch["text"], "s": s, "e": s + ch["duration"] / 1e7})
    path.write_bytes(bytes(audio))
    return words


def _local_tts(text: str, lang: str, rate: int, path: Path) -> bool:
    """Запасной голос без интернета: Piper (ru, Дмитрий) → macOS say (Milena). Темп — через atempo."""
    raw = path.with_suffix(".raw.wav")
    ok = False
    model = ROOT / "voice" / "piper" / "ru_RU-dmitri-medium.onnx"
    if lang == "ru" and model.exists():
        try:
            import wave
            from piper import PiperVoice
            if "v" not in _PIPER:
                _PIPER["v"] = PiperVoice.load(str(model))
            with wave.open(str(raw), "wb") as w:
                _PIPER["v"].synthesize_wav(text, w)
            ok = raw.exists() and raw.stat().st_size > 2000
        except Exception as e:  # noqa: BLE001
            log(f"  piper: {e}")
    if not ok and lang in ("ru", "en"):
        aiff = path.with_suffix(".aiff")
        subprocess.run(["say", "-v", "Milena" if lang == "ru" else "Daniel", "-o", str(aiff), text], check=False)
        if aiff.exists():
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@22050", str(aiff), str(raw)], check=False)
            aiff.unlink(missing_ok=True)
            ok = raw.exists()
    if not ok:
        return False
    tempo = max(0.75, min(1.4, 1 + rate / 100))
    editor.run([editor.FF, "-v", "error", "-y", "-i", str(raw), "-af", f"atempo={tempo:.3f}", "-ar", "44100", str(path)])
    raw.unlink(missing_ok=True)
    return True


_PIPER: dict = {}


ELEVEN_VOICE = "nPczCjzI2devNBz1zQrb"   # Brian — глубокий голос рассказчика (готовый голос ElevenLabs)
ELEVEN_RESERVE = 6000                    # столько символов в месяц не трогаем — это голос самого Альтрона
_ELEVEN: dict = {}


def _eleven_left() -> int:
    import httpx
    if "left" not in _ELEVEN:
        try:
            k = (ROOT / "config" / "elevenlabs.key").read_text().strip()
            j = httpx.get("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": k}, timeout=15).json()
            _ELEVEN["left"] = int(j["character_limit"]) - int(j["character_count"])
        except Exception:  # noqa: BLE001
            _ELEVEN["left"] = 0
    return _ELEVEN["left"]


def _eleven(text: str, rate: int, path: Path) -> list[dict] | None:
    """ElevenLabs Flash v2.5 (полцены) с метками символов → слова для субтитров. None — нельзя/не вышло."""
    import base64
    import httpx
    if _eleven_left() - len(text) // 2 < ELEVEN_RESERVE:
        return None
    try:
        k = (ROOT / "config" / "elevenlabs.key").read_text().strip()
        r = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVEN_VOICE}/with-timestamps",
                       params={"output_format": "mp3_44100_128"}, headers={"xi-api-key": k}, timeout=120,
                       json={"text": text, "model_id": "eleven_flash_v2_5",
                             "voice_settings": {"stability": 0.45, "similarity_boost": 0.8,
                                                "speed": max(0.7, min(1.2, 1 + rate / 100))}})
        if r.status_code != 200:
            log(f"  elevenlabs: {r.status_code} {r.text[:100]}")
            _ELEVEN["left"] = 0
            return None
        j = r.json()
        path.write_bytes(base64.b64decode(j["audio_base64"]))
        _ELEVEN["left"] -= len(text) // 2
        _cc = r.headers.get("character-cost")   # #350: ElevenLabs сообщает настоящий расход знаков в заголовке ответа
        _ch = int(_cc) if str(_cc or "").isdigit() else len(text)
        cost_add("voice:elevenlabs", _ch * VOICE_USD_CHAR["elevenlabs"], chars=_ch, **({} if str(_cc or "").isdigit() else {"est": True}))
        al = j.get("alignment") or {}
        words, cur, s0, e0 = [], "", 0.0, 0.0
        for ch, a, b in zip(al.get("characters", []), al.get("character_start_times_seconds", []),
                            al.get("character_end_times_seconds", [])):
            if ch.isspace():
                if cur:
                    words.append({"w": cur, "s": s0, "e": e0})
                cur = ""
                continue
            if not cur:
                s0 = a
            cur, e0 = cur + ch, b
        if cur:
            words.append({"w": cur, "s": s0, "e": e0})
        return words
    except Exception as e:  # noqa: BLE001
        log(f"  elevenlabs: {str(e)[:80]}")
        return None


OAI_VOICE = "ash"   # хозяин 02.12: голос скучный → эмоциональный рассказчик (OpenAI gpt-4o-mini-tts с указаниями по эмоциям)
OAI_STYLE = ("You are a viral YouTube Shorts storyteller. Voice: energetic, emotional, gripping, never flat or robotic. "
             "Open with a punchy, surprised hook. Sound genuinely amazed at shocking facts and numbers (a 'wow, really?' energy), "
             "lean in with suspense before reveals, use a short dramatic pause before the twist, vary pitch and pace, "
             "smile on light moments, and end with a confident, curious question to the viewer. Clear American English.")


def _align(text: str, ww: list[dict]) -> list[dict]:
    """Слова сценария (с верным написанием) ← время слов из распознавания."""
    import difflib
    toks = [x.strip("«»\"()") for x in text.split() if x.strip("«»\"()")]
    norm = lambda x: re.sub(r"\W", "", x).lower()
    a, b = [norm(x) for x in toks], [norm(x["w"]) for x in ww]
    tm: list = [None] * len(toks)
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for j in range(blk.size):
            tm[blk.a + j] = (ww[blk.b + j]["s"], ww[blk.b + j]["e"])
    end = ww[-1]["e"] if ww else 0.0
    out, i = [], 0
    while i < len(toks):   # несовпавшие слова — равномерно между соседями
        if tm[i]:
            out.append({"w": toks[i], "s": tm[i][0], "e": tm[i][1]}); i += 1; continue
        j = i
        while j < len(toks) and not tm[j]:
            j += 1
        s0 = out[-1]["e"] if out else 0.0
        e0 = tm[j][0] if j < len(toks) else end
        step = max(0.05, (e0 - s0) / (j - i))
        for k in range(i, j):
            out.append({"w": toks[k], "s": s0 + (k - i) * step, "e": s0 + (k - i + 1) * step})
        i = j
    return out


def _local_words(path: Path) -> list[dict]:
    try:
        import mlx_whisper
        r = mlx_whisper.transcribe(str(path), path_or_hf_repo="mlx-community/whisper-large-v3-turbo",
                                   language="en", word_timestamps=True, verbose=None)
        return [{"w": w["word"].strip(), "s": w["start"], "e": w["end"]} for sg in r.get("segments", []) for w in sg.get("words", [])]
    except Exception as e:  # noqa: BLE001
        log(f"  локальный whisper: {str(e)[:80]}")
        return []


def _openai_tts(text: str, rate: int, path: Path) -> list[dict] | None:
    """Голос OpenAI с манерой рассказчика (~$0.015/мин, бюджет хозяина $10/мес на всё) + метки слов локально. None — не вышло."""
    import httpx
    try:
        k = (ROOT / "config" / "openai.key").read_text().strip()
        h = {"Authorization": f"Bearer {k}"}
        r = httpx.post("https://api.openai.com/v1/audio/speech", headers=h, timeout=120, json={
            "model": "gpt-4o-mini-tts", "voice": style().get("oai_voice", OAI_VOICE), "input": text,
            "instructions": style().get("oai_style", OAI_STYLE), "response_format": "mp3",
            "speed": max(0.8, min(1.25, 1 + rate / 100))})
        if r.status_code != 200:
            log(f"  openai tts: {r.status_code} {r.text[:100]}")
            return None
        path.write_bytes(r.content)
        cost_add("voice:openai", len(text) * VOICE_USD_CHAR["openai"], chars=len(text), est=True)   # #350: ответ — mp3 без usage, только оценка
        ww = _local_words(path)   # метки слов — локальный whisper на Mac (бесплатно)
        return _align(text, ww) if ww else spread(text, editor.duration(path) - 0.1)
    except Exception as e:  # noqa: BLE001
        log(f"  openai tts: {str(e)[:80]}")
        return None


EDGE_OFF = {"fails": 0, "until": 0.0}   # 21.12 #342: предохранитель Edge TTS
TTS_LAST = {"engine": ""}   # каким голосом озвучена последняя фраза — в ролике голос должен быть один


def tts(text: str, voice: str, rate: str, path: Path, only: str = "") -> list[dict]:
    """Английский: эмоциональный OpenAI → Edge TTS (бесплатно) → ElevenLabs → локальный голос.
    only — только этот голос (повтор сцены тем же голосом, что и весь ролик)."""
    if voice.startswith("en") and style().get("tts", "openai") == "openai" and only in ("", "openai"):
        w = _openai_tts(text, int(rate.strip("%") or 0), path)
        if w and path.exists() and path.stat().st_size > 2000:
            TTS_LAST["engine"] = "openai"
            return w
    if only in ("", "edge") and (only == "edge" or time.time() >= EDGE_OFF["until"]):
        for attempt in range(3):
            try:
                w = asyncio.run(asyncio.wait_for(_tts(text, voice, rate, path), 45))   # 03.12: Edge зависал на 10+ мин
                if path.exists() and path.stat().st_size > 2000:
                    TTS_LAST["engine"] = "edge"
                    EDGE_OFF["fails"] = 0
                    return w
            except Exception as e:  # noqa: BLE001
                log(f"  edge: {str(e)[:60]}")
                time.sleep(3 + 5 * attempt)
        EDGE_OFF["fails"] += 1
        if EDGE_OFF["fails"] >= 2 and only != "edge":   # 21.12 аудит #342: Edge лежит — не долбить его на каждой сцене (530 отказов в логе)
            EDGE_OFF["until"] = time.time() + 20 * 60
            log("  edge: два отказа подряд — 20 минут озвучиваю запасным голосом без попыток Edge")
    lang = voice[:2]
    if lang == "en" and only in ("", "eleven"):
        w = _eleven(text, int(rate.strip("%") or 0), path)
        if w:
            TTS_LAST["engine"] = "eleven"
            return w
    if only in ("", "local") and _local_tts(text, lang, int(rate.strip("%") or 0), path):
        TTS_LAST["engine"] = "local"
        return []
    raise RuntimeError("озвучка не получилась ни одним голосом")


def spread(text: str, dur: float) -> list[dict]:
    """Слова сценария по времени пропорционально длине (для запасного голоса без меток слов) — имена пишутся верно."""
    toks = [x.strip("«»\"()") for x in text.split() if x.strip("«»\"()")]
    weights = [len(x) + 2 + (6 if re.search(r"[.!?…]$", x) else 3 if x.endswith(",") else 0) for x in toks]
    k, t, out = (dur - 0.1) / max(1, sum(weights)), 0.05, []
    for x, wt in zip(toks, weights):
        out.append({"w": x, "s": t, "e": t + k * (len(x) + 2)})
        t += k * wt
    return out


def _punct(words: list[dict], text: str) -> list[dict]:
    """Edge отдаёт слова без знаков препинания — вернём точки, чтобы субтитры делились по фразам."""
    toks = text.split()
    k = 0
    for w in words:
        while k < len(toks) and re.sub(r"\W", "", toks[k]).lower() != re.sub(r"\W", "", w["w"]).lower():
            k += 1
        if k < len(toks):
            w["w"] = toks[k].strip("«»\"()")
            k += 1
    return words


# ---------- картинки ----------
GENERIC = {"photo", "photograph", "painting", "image", "picture", "portrait", "historical", "history", "scene", "view",
           "century", "the", "with", "from", "during", "battle", "ship", "tank", "army", "navy", "war", "world", "military"}


YEAR = re.compile(r"\b(1[0-9]{3}|20[0-3][0-9])\b")


def _qkeys(query: str) -> list[str]:
    return [w.lower() for w in re.findall(r"[A-Za-z0-9\-]{3,}", query) if w.lower() not in GENERIC and not YEAR.fullmatch(w)]


ERA_WORDS = [(r"world war ii|\bwwii\b|\bww2\b|second world war|\bblitz\b|air raid|luftwaffe|\bnazi", (1933, 1950)),
             (r"world war i\b|\bwwi\b|first world war|great war\b", (1914, 1918)),
             (r"vietnam war", (1955, 1975)), (r"cold war", (1947, 1991)), (r"korean war", (1950, 1953))]


def _era_ok(text: str, year: int | None, era: int | None, tech: bool = False) -> int:
    """0 — не годится (снимок старше события: «самолёты Второй мировой» в ролике про 2001), 1 — годится, 2 — точно та эпоха."""
    if not era:
        return 1
    low = (text or "").lower()
    for rx, (a, b) in ERA_WORDS:   # снимок без даты, но с приметой другой эпохи («after an air raid» в ролике про 1666)
        if re.search(rx, low) and not a - 3 <= era <= b + 3 and not (tech and era < a):
            return 0
    if era < 1850 and re.search(r"reenact|re-enact|festival|tourists?\b|\bcaf[eé]\b|restaurant|souvenir|selfie|\bparade\b|"
                                r"car park|traffic|for sale|\bshop\b|t-shirt|cosplay", low):
        return 0   # 07.12: современная жизнь (фестиваль, реконструкторы, кафе) в ролике про время до фотографии
    if era < 1830 and re.search(r"\bphoto|photograph|fox photos|press agency", low) and \
            not re.search(r"monument|memorial|museum|statue|relief|plaque|painting|engraving|map|plan\b|ruins? of|site", low):
        return 0   # фотографий до 1830-х не было — значит это снимок другого времени
    ys = [year] if year else [int(y) for y in YEAR.findall(text or "") if 1500 <= int(y) <= 2035]
    if not ys:
        return 1
    y = ys[0]
    if y < era - 3:
        return 0
    if y <= era + (25 if tech else 3):   # техника служит годами; событие — снимки тех же дней
        return 2
    return 1   # современное фото (мемориал, музей) — можно, но после снимков эпохи


def commons(query: str, n: int = 4, era: int | None = None, tech: bool = False) -> list[dict]:
    """Wikimedia Commons: только свободные лицензии; по теме (≥2 ключевых слова запроса в названии/описании/категориях)
    и по эпохе (дата снимка не раньше события)."""
    import httpx
    keys = _qkeys(query)
    try:
        r = httpx.get("https://commons.wikimedia.org/w/api.php", headers=WM_UA, timeout=20, params={
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 15,
            "gsrsearch": f"{query} filetype:bitmap", "prop": "imageinfo", "iiprop": "url|size|extmetadata",
            "iiurlwidth": 2000, "iiextmetadatafilter": "LicenseShortName|Artist|DateTimeOriginal|ImageDescription|Categories"})
        pages = sorted(r.json().get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    except Exception:  # noqa: BLE001
        return []
    res = []
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata", {})
        lic = md.get("LicenseShortName", {}).get("value", "")
        if ii.get("width", 0) < 700 or not lic_ok(lic):   # 21.12 аудит #359: «cc|pd» пропускал любую строку, в т.ч. CC BY-SA
            continue
        desc = re.sub(r"<[^>]+>", " ", md.get("ImageDescription", {}).get("value", ""))[:600]
        text = (p["title"] + " " + desc + " " + md.get("Categories", {}).get("value", "")).lower()
        hit = sum(k in text for k in keys)
        if keys and hit < min(2, len(keys)):   # не по теме — пропустить (гаубица вместо линкора)
            continue
        dm = YEAR.search(re.sub(r"<[^>]+>", " ", md.get("DateTimeOriginal", {}).get("value", "")))
        ok = _era_ok(p["title"] + " " + desc, int(dm.group(1)) if dm else None, era, tech)
        if not ok:
            continue
        artist = _cut(re.sub(r"<[^>]+>", " ", md.get("Artist", {}).get("value", "")), 80)   # #374: без переносов, по словам
        res.append({"url": ii.get("thumburl") or ii["url"], "page": ii.get("descriptionurl", ""), "rank": (ok, hit),
                    "desc": ((f"[taken {dm.group(1)}] " if dm else "") + p["title"].replace("File:", "") + ". " + re.sub(r"\s+", " ", desc))[:170],
                    "credit": f"{_cut(p['title'].replace('File:', ''), 70)} — {artist or 'Wikimedia Commons'} ({lic})"})
    res.sort(key=lambda x: x["rank"], reverse=True)
    return res[:n]


def _cut(s: str, n: int) -> str:
    """21.12 аудит #374: подпись без переносов строк и не на полуслове («(Original text: US Ai»)."""
    s = re.sub(r"\s+", " ", s or "").strip()
    if len(s) <= n:
        return s
    s = s[:n + 1].rsplit(" ", 1)[0] if " " in s[:n + 1] else s[:n]
    s = s.rstrip(" ,;:—–-(")
    if s.count("(") > s.count(")"):   # незакрытая скобка — убираем хвост с ней
        s = s[:s.rfind("(")].rstrip(" ,;:—–-")
    return s + "…"


def lic_ok(lic: str) -> bool:
    """21.12 аудит #359: только общественное достояние, CC0 и CC BY. BY-SA (производная — на тех же условиях, а ролик под
    обычной лицензией YouTube), NC/ND, GFDL и «fair use» — нет."""
    low = (lic or "").lower()
    if re.search(r"by[- ]?sa|share[- ]?alike|\bnc\b|-nc|\bnd\b|-nd|gfdl|fair use|non[- ]free|copyright", low):
        return False
    return bool(re.search(r"public domain|\bpd\b|cc0|cc[- ]zero|cc[- ]by\b|cc[- ]by[- ]\d|no restrictions", low))


def openverse(query: str, n: int = 4, era: int | None = None, tech: bool = False) -> list[dict]:
    """Openverse (Flickr, музеи, NASA, гос. архивы США и др.): только CC0 / общественное достояние / CC BY / CC BY-SA."""
    import httpx
    keys = _qkeys(query)
    try:
        r = httpx.get("https://api.openverse.org/v1/images/", headers=UA, timeout=20, params={
            "q": query, "license": "cc0,pdm,by", "page_size": 20, "mature": "false"})   # #359: без BY-SA
        rows = r.json().get("results", []) if r.status_code == 200 else []
    except Exception:  # noqa: BLE001
        return []
    res, titles = [], set()
    for x in rows:
        if (x.get("width") or 0) and x["width"] < 700 or str(x.get("title")) in titles:
            continue
        titles.add(str(x.get("title")))
        text = (str(x.get("title", "")) + " " + " ".join(t.get("name", "") for t in x.get("tags") or [])).lower()
        hit = sum(k in text for k in keys)
        if keys and hit < min(3, len(keys)):   # Openverse слабее по точности — строже по словам
            continue
        ok = _era_ok(str(x.get("title", "")), None, era, tech)
        if not ok:
            continue
        lic = ("Public domain" if x.get("license") in ("pdm", "cc0") else f"CC {str(x.get('license', '')).upper()} "
               f"{x.get('license_version', '')}").strip()
        res.append({"url": x["url"], "page": x.get("foreign_landing_url", ""), "rank": (ok, hit),
                    "desc": (("" if YEAR.search(text) else "[undated upload, probably present-day] ") + str(x.get("title", ""))
                             + ". tags: " + ", ".join(t.get("name", "") for t in (x.get("tags") or [])[:8]))[:190],
                    "credit": f"{_cut(str(x.get('title') or 'photo'), 70)} — {_cut(str(x.get('creator') or x.get('source') or 'unknown'), 60)} ({lic})"})
    res.sort(key=lambda x: x["rank"], reverse=True)
    return res[:n]


TOYISH = re.compile(r"lego|minifig|playmobil|minecraft|action.figure|cosplay|video.game|screenshot|plush|toy\b", re.I)


NAZI_SYM = re.compile(r"swastika|hakenkreuz|\bnsdap\b|reichsadler|reichskriegsflagge|\bss[- ]runes?\b|nazi (flags?|banners?|"
                      r"emblems?|insignia|awards?|medals?|badges?|decorations?|propaganda|rall(y|ies)|salutes?|party|uniforms?|"
                      r"symbols?)|(awards?|orders|medals|decorations|insignia|flags?) of (nazi germany|the third reich)|"
                      r"third reich (awards?|medals?|flags?|insignia)|hitler|eisernes kreuz|ritterkreuz|knight'?s cross|"
                      r"iron cross.{0,25}(1939|194\d|nazi|third reich|wehrmacht)|(1939|194\d).{0,25}iron cross|"
                      r"reichs(mark|bank|pfennig)|deutsches reich.{0,30}(193[3-9]|194[0-5])", re.I)   # купюры и марки рейха — со свастикой
GORE = re.compile(r"thoracotom|laparotom|autops|necrops|dissection|cadaver|corpse|\blijken\b|dead bod(y|ies)|open wound|"
                  r"amputat|surgical incision|human remains|mass grave|mutilat|dismember|disembowel|decapitat|behead|"
                  r"severed head|lynch|\bnudes?\b|\bnaked\b|\bnudity\b|verminkt|lichamen|leichnam|\bleichen\b|cadavre", re.I)
DRAWN = re.compile(r"\blogo\b|\bicons?\b|clip.?art|\bemblem\b|coat of arms|\bflag of\b|\bvector\b|pictogram|smart-servier", re.I)
DRAWN_OK = re.compile(r"photo|scan|painting|portrait|engraving|drawing|\bmap\b|memo|document|letter|page|manuscript|newspaper", re.I)


def _not_toy(it: dict) -> bool:
    """06.12 хозяин: только реалистичные фото — портрет из LEGO, игрушки, скриншоты игр и косплей не берём.
    07.12: и ничего со свастикой / нацистской символикой в названии или описании (правило канала: свастик в кадре нет),
    без кровавых кадров (операции, трупы) и без рисованной графики (логотипы, эмблемы, клипарт, png-значки)."""
    text = " ".join(str(it.get(k) or "") for k in ("desc", "credit", "page", "url"))
    if TOYISH.search(text) or NAZI_SYM.search(text) or GORE.search(text) or DRAWN.search(text):
        return False
    return not (re.search(r"\.(png|gif|svg)\b", str(it.get("desc") or "") + " " + str(it.get("url") or ""), re.I)
                and not DRAWN_OK.search(str(it.get("desc") or "")))


def _web_search1(query: str, n: int = 4, era: int | None = None, tech: bool = False) -> list[dict]:
    """Настоящие фото из интернета: Commons первым, если мало — Openverse."""
    got = [x for x in commons(query, n + 2, era, tech) if _not_toy(x)][:n]
    if len(got) < n:
        seen = {g["url"] for g in got}
        got += [x for x in openverse(query, n + 2, era, tech) if x["url"] not in seen and _not_toy(x)][:n - len(got)]
    return got


WM_GATE = ROOT / "cache" / "wikimedia_gate"   # общий для всех процессов сборки «светофор» скачивания с Wikimedia
_WM_COOL = {"until": 0.0}


def web_search(query: str, n: int = 4, era: int | None = None, tech: bool = False) -> list[dict]:
    """07.12: длинный запрос (4–6 слов) в Commons/Openverse часто даёт ноль → сцена остаётся без своей картинки.
    Пусто — пробуем короче: первые 3 слова, потом первые 2 (смысл дальше проверяет vet_candidates)."""
    got = _web_search1(query, n, era, tech)
    if not got:
        w = query.split()
        for m in (3, 2):
            if len(w) > m:
                got = _web_search1(" ".join(w[:m]), n, era, tech)
                if got:
                    break
    return got


def _wm_wait(gap: float = 2.5) -> None:
    """06.12: Wikimedia отвечала 429 (слишком часто качаем, несколько сборок сразу) → настоящие фото не скачивались и ролик
    шёл на генерацию/чёрные карточки. Не чаще одного файла в ~2.5 с на все процессы."""
    try:
        WM_GATE.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(40):
            last = WM_GATE.stat().st_mtime if WM_GATE.exists() else 0
            left = gap - (time.time() - last)
            if left <= 0:
                break
            time.sleep(min(left, gap) + 0.05 * (hash(str(path_seed())) % 7))
        WM_GATE.touch()
    except Exception:  # noqa: BLE001
        pass


def path_seed() -> int:
    import os
    return os.getpid()


def download(url: str, path: Path) -> bool:
    import httpx
    wm = "wikimedia.org" in url
    try:
        if wm and time.time() < _WM_COOL["until"]:   # Wikimedia только что отказала — не стоим в очереди, берём другие источники
            return False
        for attempt in range(2 if wm else 1):
            if wm:
                _wm_wait()
            r = httpx.get(url, headers=WM_UA if wm else UA, timeout=60, follow_redirects=True)
            if r.status_code == 429 and wm and attempt < 1:   # просят подождать — ждём один раз, сколько сказано (не больше 20 с)
                try:
                    wait = float(r.headers.get("retry-after") or 10)
                except ValueError:
                    wait = 10.0
                time.sleep(min(max(wait, 5.0), 20.0))
                continue
            break
        if r.status_code != 200 or len(r.content) < 15000:
            if wm and r.status_code == 429:
                _WM_COOL["until"] = time.time() + 180   # 3 минуты не трогаем Wikimedia в этом процессе
                log("  Wikimedia: 429 (слишком часто) — 3 минуты беру фото из других источников")
            return False
        path.write_bytes(r.content)
        from PIL import Image
        Image.open(path).verify()
        return True
    except Exception:  # noqa: BLE001
        path.unlink(missing_ok=True)
        return False


_AI_PER_VIDEO: dict[str, int] = {}


def _openai_image(prompt: str, path: Path, fmt: str) -> bool:
    """Платно (~$0.01 за кадр), только если хозяин разрешил: memory/history/openai_images_ok."""
    import base64
    import httpx
    if not (MEM / "openai_images_ok").exists():
        return False
    import datetime
    import json as _j
    cnt = MEM / "openai_images_count.json"      # экономия (01.12, просьба хозяина): не больше N платных кадров в день
    day = datetime.date.today().isoformat()
    try:
        c = _j.loads(cnt.read_text()) if cnt.exists() else {}
    except Exception:  # noqa: BLE001
        c = {}
    cap = int(style().get("openai_images_per_day", 60))
    vid = str(path.parent)                       # и не больше N платных кадров на ролик — остальное архив/повтор
    per_vid = int(style().get("web_gen_per_video", 2) if style().get("img_source") == "web" else style().get("openai_images_per_video", 6))
    if c.get(day, 0) >= cap or _AI_PER_VIDEO.get(vid, 0) >= per_vid:
        return False
    try:
        k = (ROOT / "config" / "openai.key").read_text().strip()
        r = httpx.post("https://api.openai.com/v1/images/generations", headers={"Authorization": f"Bearer {k}"}, timeout=180,
                       json={"model": style().get("img_model", "gpt-image-2.5-flare"), "prompt": prompt[:3000], "n": 1,
                             "quality": style().get("img_quality", "low"),
                             "size": "1024x1536" if fmt == "9:16" else "1536x1024"})
        if r.status_code != 200:
            log(f"  openai image: {r.status_code} {r.text[:100]}")
            return False
        path.write_bytes(base64.b64decode(r.json()["data"][0]["b64_json"]))
        cnt.write_text(_j.dumps({day: c.get(day, 0) + 1}))
        _AI_PER_VIDEO[vid] = _AI_PER_VIDEO.get(vid, 0) + 1
        if COST:
            COST["img_gen_paid"] += 1
            COST["paid_usd"] = round(COST["paid_usd"] + IMG_USD.get(str(style().get("img_quality", "low")), 0.04), 4)
        return True
    except Exception as e:  # noqa: BLE001
        log(f"  openai image: {str(e)[:80]}")
        return False


PG_GATE = ROOT / "cache" / "pollinations_gate"   # общий для всех сборок «светофор» бесплатной генерации


def _free_image(url: str, path: Path) -> bool:
    """07.12: бесплатная генерация даёт 1 картинку в 45 с на адрес (ответ 402 FREE_LIMIT). Раньше при отказе сразу
    сдавались → чёрная карточка. Теперь очередь на все сборки и до двух повторов через указанное в ответе время."""
    import httpx
    for attempt in range(3):
        try:
            left = 46 - (time.time() - (PG_GATE.stat().st_mtime if PG_GATE.exists() else 0))
            if 0 < left <= 46:
                time.sleep(left)
            PG_GATE.parent.mkdir(parents=True, exist_ok=True)
            PG_GATE.touch()
            r = httpx.get(url, headers=UA, timeout=120, follow_redirects=True)
            if r.status_code == 200 and len(r.content) > 15000:
                path.write_bytes(r.content)
                from PIL import Image
                Image.open(path).verify()
                return True
            m = re.search(r"Retry after (\d+)s", r.text[:400]) if r.status_code in (402, 429, 503) else None
            if not m:
                return False
            time.sleep(min(int(m.group(1)) + 2, 50))
        except Exception:  # noqa: BLE001
            path.unlink(missing_ok=True)
            return False
    return False


def generated(prompt: str, path: Path, fmt: str) -> bool:
    from urllib.parse import quote
    if _openai_image(prompt, path, fmt):
        return True
    w, h = (1920, 1080) if fmt == "16:9" else (1080, 1920)
    pk = ROOT / "config" / "pollinations.key"   # бесплатный ключ с enter.pollinations.ai (без него — лимит)
    if pk.exists():
        import httpx
        try:
            r = httpx.get(f"https://gen.pollinations.ai/image/{quote(prompt[:300])}", timeout=120, follow_redirects=True,
                          params={"width": w, "height": h, "model": "flux", "nologo": "true"},
                          headers={"Authorization": f"Bearer {pk.read_text().strip()}"})
            if r.status_code == 200 and len(r.content) > 15000:
                path.write_bytes(r.content)
                if COST:
                    COST["img_gen_free"] += 1
                return True
        except Exception:  # noqa: BLE001
            pass
    if not _free_image(f"https://image.pollinations.ai/prompt/{quote(prompt[:300])}?width={w}&height={h}&nologo=true&model=flux",
                       path):
        return False
    if COST:
        COST["img_gen_free"] += 1
    from PIL import Image
    im = Image.open(path).convert("RGB")   # срезать полоску снизу с водяным знаком
    im.crop((0, 0, im.width, int(im.height * 0.93))).save(path, quality=92)
    return True


def title_card(text: str, path: Path) -> Path:
    return editor.thumbnail(None, text[:60], path, (1920, 1080))


def _take(it: dict, p: Path, used: set, credits: list, have: bool = False) -> bool:
    if it["url"] in used or not (have or download(it["url"], p)):   # have — файл уже скачан (запасной кадр проверки зрением)
        return False
    used.add(it["url"])
    credits.append(it["credit"] + (f" {it['page']}" if it.get("page") else ""))
    if COST:
        COST["img_web"] += 1
    return True


NO_FACE = ("no identifiable real person, no close-up faces, people only from behind or far away, "
           "no swastika or other Nazi symbols, no blood, no text, no captions, no watermark")


def _fill(st: dict, k: int, got: list, need: int) -> list:
    """07.12: добрать кадры сцены до need повтором. Сначала своя картинка сцены вторым показом, потом другие картинки
    ролика, показанные реже всего. Одна картинка — не чаще 2 раз за ролик, пока есть другие."""
    uses: dict = st.setdefault("_uses", {})
    own, out = list(got), list(got)
    while len(out) < need and uses:
        prev = out[-1] if out else st.get("_last")
        ring = sorted(uses)
        order = sorted(uses, key=lambda p: (uses[p] >= 2, uses[p] < 2 and p not in own, p == prev and p not in own,
                                            uses[p], (ring.index(p) + k * 7) % len(ring)))
        p = order[0]
        uses[p] += 1
        out.append(p)
        if not own and COST:
            COST["img_reused"] += 1
    return out


def _spares(st: dict, k: int, used: set) -> list:
    """Свободные проверенные фото ГЛАВНОГО ГЕРОЯ ролика (кот, корабль, человек): запас по теме + помеченные судьёй
    кандидаты других сцен — уже пройденных (все лишние) и будущих (кроме первых двух, они нужны самой сцене)."""
    allc = st.get("_cands") or {}
    pool = [it for it in (st.get("_pool") or []) if it["url"] not in used]
    wait = sum(1 for j, c in allc.items() if j > k and not c)   # сцены дальше совсем без фото — им запас нужнее
    out = pool[:max(0, len(pool) - wait)]
    for j, lst in allc.items():
        if j != k:
            out += [it for i, it in enumerate(lst) if it.get("_subj") and it["url"] not in used and (j < k or i >= 2)]
    return out


def images_web(scene: dict, k: int, need: int, d: Path, fmt: str, used: set, credits: list, st: dict) -> list[Path]:
    """03.12 (хозяин): настоящие фото — основной путь. 07.12: в ролик идут только фото, прошедшие проверку смыслом
    (vet_candidates: запросы сцены → запасные зрительные запросы от мозга); «сырой поиск» без проверки убран.
    Мало/пусто → свободные проверенные фото главного героя ролика → реалистичная генерация по prompt (с лимитом) →
    повтор уже показанной (не чаще 2 раз за ролик, пока есть другие)."""
    got: list[Path] = list(st.pop("_keep", None) or [])   # повтор после проверки зрением: годные кадры сцены остаются,
    tag = st.get("_tag", "")                               # новые файлы — под другим именем (старые не затираем)
    uses: dict = st.setdefault("_uses", {})     # путь → сколько раз картинка показана в ролике
    srcs: dict = st.setdefault("_srcs", {})     # сцена → откуда её картинка (own/requery/subj/same/gen/reuse/card)
    by_url: dict = st.setdefault("_by_url", {})  # адрес → файл этой сборки
    cands = (st.get("_cands") or {}).get(k) or []
    src, same = "", []

    def take(it: dict) -> bool:
        ok = st.get("_eye_ok")   # повтор после проверки зрением: только запасные кадры, которые судья уже видел
        p = ok.get(it["url"]) if ok is not None else d / f"img_{k:03d}{tag}_{len(got)}.jpg"
        if not p or not _take(it, p, used, credits, have=ok is not None):
            return False
        by_url[it["url"]] = p
        st.setdefault("_cred", {})[p] = credits[-1]
        got.append(p)
        return True

    for it in cands:
        if len(got) >= need:
            break
        if it["url"] in by_url:   # это фото уже показано другой сценой (крючок берёт главного героя) — здесь вторым показом
            if by_url[it["url"]] not in got:
                same.append(by_url[it["url"]])
        elif take(it):
            src = src or ("requery" if it.get("_rq") else "own")
    for it in _spares(st, k, used):   # не хватает — свободные проверенные фото главного героя ролика
        if len(got) >= need:
            break
        if take(it):
            src = src or "subj"
    if not got and not same:   # ничего настоящего и проверенного — реалистичная генерация по описанию кадра (лимит внутри)
        p = d / f"img_{k:03d}{tag}_0.jpg"
        base = scene.get("prompt") or scene.get("queries", ["historical scene"])[0]
        if generated(f"{base}. {st.get('art_photo') or st['art']}. {NO_FACE}", p, fmt):
            got.append(p)
            src = "gen"
            st.setdefault("_gen", set()).add(p)
    for p in got:
        uses[p] = uses.get(p, 0) + 1
    for p in same:
        if len(got) < need and uses.get(p, 0) < 2:
            uses[p] = uses.get(p, 0) + 1
            got.append(p)
            src = src or "same"
    out = _fill(st, k, got, need)   # повтор — только из картинок этой сборки, каждая не чаще 2 раз, пока есть другие
    if not out:   # в ролике ещё нет ни одной картинки: генерация ещё раз, карточка с текстом — самый крайний случай
        p = d / f"img_{k:03d}{tag}_0.jpg"
        base = scene.get("prompt") or scene.get("queries", ["historical scene"])[0]
        if generated(f"{base}, photorealistic, cinematic, historical. {NO_FACE}", p, fmt):
            uses[p] = 1
            out, src = [p] * need, "gen"
            st.setdefault("_gen", set()).add(p)
    if not out:
        out = [title_card(scene["text"].split(".")[0], d / f"img_{k:03d}_card.jpg")]
        src = "card"
    srcs[k] = src or "reuse"
    st["_last"] = out[-1]
    return out


def _scene_cands(queries: list, era: int | None, tech: bool, freq: dict | None = None, memo: dict | None = None) -> list[dict]:
    """Кандидаты сцены: по одному из каждого запроса по кругу — общий запрос не вытесняет точные. Запрос, общий для
    нескольких сцен («tabby cat» в пяти сценах), ищем один раз и берём больше результатов — чтобы хватило всем."""
    memo = memo if memo is not None else {}
    rows = []
    for q in (queries or [])[:3]:
        key = str(q).strip().lower()
        if not key:
            continue
        if key not in memo:
            memo[key] = web_search(str(q), min(12, 4 * (freq or {}).get(key, 1)), era, tech)
        rows.append(memo[key])
    out, seen = [], set()
    for i in range(max([len(r) for r in rows] or [0])):
        for r in rows:
            if i < len(r) and r[i]["url"] not in seen:
                seen.add(r[i]["url"])
                out.append(r[i])
    return out


def _share(lists: dict, skip: set, cap: int = 6) -> dict:
    """Одно фото — одной сцене: по кругу каждая сцена берёт свой следующий ещё не занятый кандидат
    (сцена 0 не забирает всех котов у сцены 7)."""
    out, seen, pos = {k: [] for k in lists}, set(skip), {k: 0 for k in lists}
    moved = True
    while moved:
        moved = False
        for k, v in lists.items():
            while pos[k] < len(v) and v[pos[k]]["url"] in seen:
                pos[k] += 1
            if pos[k] < len(v) and len(out[k]) < cap:
                seen.add(v[pos[k]]["url"])
                out[k].append(v[pos[k]])
                pos[k] += 1
                moved = True
    return out


def _vet(topic: str, era: int | None, scenes: list, flat: list) -> tuple | None:
    """Один дешёвый вызов мозга: какие кандидаты [(сцена, фото)] показывают то, о чём сцена. Ответ: (номера по сценам,
    лучший первым; номера фото с главным героем ролика). None — мозг не ответил."""
    by: dict[int, list] = {}
    for n, (k, it) in enumerate(flat):
        by.setdefault(k, []).append(f"  {n}. {str(it.get('desc') or it['credit'])[:150]}")
    blocks = []
    for k in sorted(by, key=lambda x: (x < 0, x)):
        head = ("WHOLE VIDEO (keep only photos of the main subject of the video)" if k < 0 else
                f"SCENE {k}. Narration: \"{str(scenes[k].get('text', ''))[:150]}\" Wanted in frame: {str(scenes[k].get('prompt') or '')[:120]}")
        blocks.append(head + "\n" + "\n".join(by[k]))
    prompt = (f"YouTube Short about: {topic}" + (f" (year {era})" if era else "") + "\nBelow, for each scene, are candidate archive "
              "photos (number. file title / description / tags). Pick the photos that may be shown during that scene.\n\n"
              + "\n\n".join(blocks) + "\n\n"
              "For every candidate ask: what is the MAIN subject of this photo, judging by its title and description? KEEP it only "
              "if that main subject is what its scene (or the video as a whole) is literally about: the same or the same kind of "
              "object, animal or vehicle, the named building or place itself, the named person, the event. A generic photo of "
              "the right thing is fine (any tabby cat for a spy-cat story, the CIA headquarters building for a CIA scene).\n"
              "REJECT: a match by one word or tag only (a band, concert, bar, guitar, horse, parrot, product or person that "
              "just has the same name or tag; a river-boat taxi in Bangkok for a car taxi in Washington; a dog for a cat); photos "
              "from the wrong country or city for the scene; photos whose main subject is something else that merely is at "
              "that place or from that era (children, tourists, a crowd, a wedding, a cathedral or another building nearby, an "
              "unrelated pilot, soldier or official); a portrait of a DIFFERENT person than the one the scene or video is "
              "about (wrong name, wrong sex, wrong era); anything that shows or probably shows a swastika or other Nazi "
              "symbols (flags, banners, armbands, awards and medals of Nazi Germany such as the 1939 Iron Cross, insignia, "
              "propaganda posters, rallies); graphic images — corpses, mutilated or hanging bodies, severed heads, open wounds, "
              "blood, surgery close-ups, human remains — and nudity, EVEN IF it is a classical painting or engraving (for a "
              "scene of violence keep the place of the event, the crowd, a weapon or a monument instead); "
              "logos, emblems, clip art, icons, diagrams and other drawn graphics instead of a photo or period artwork; modern "
              "unrelated photos, and a present-day photo of an ordinary house, street or office even at the right address; toys "
              "and games; art from another century or another story. SCENE 0 is the hook of the video: keep for it only photos "
              "of the main subject of the video itself (the very person named in the topic, the very object or animal of the "
              "story). If unsure — reject.\n"
              + (f"THIS STORY HAPPENED IN {era} — BEFORE PHOTOGRAPHY. Keep only: period or period-style artwork (engravings, "
                 "woodcuts, illuminated miniatures, paintings, old maps, manuscripts), museum objects and artifacts, and photos "
                 "of the actual historic building, ruin or landscape with no modern people, cars or signs in it; for an animal "
                 "or plain object of the story a neutral photo of just that animal or object is fine. Reject every present-day "
                 "photo of people (festival crowds, reenactors in costume, tourists, farmers), streets with cafes, cars or "
                 "signs, product photos, modern houses and huts.\n" if era and era < 1850 else "") +
              "[taken YEAR] is when the photo was made; [undated upload, probably present-day] is a recent snapshot from a "
              "photo-sharing site. A photo made decades after the story (or undated) is fine only for a landmark building, a "
              "museum object, an animal or a plain object; reject such later photos of people (a policeman, soldier, worker, "
              "crowd of today), of ordinary houses and streets, and of rebuilt or converted buildings that no longer look "
              "like they did then.\n"
              "ORDER the kept photos of each scene best first. Best = shows what the narration of that scene says; and when "
              "the narration mentions the main subject of the video (its animal, object, vehicle, person, or its "
              "organization), a photo of that main subject (the organization — its building) goes FIRST, context photos "
              "(a city view, a street, a desk) after it.\n"
              "Also list under \"subject\" every kept photo that shows the MAIN SUBJECT of the video itself (the very person, "
              "the animal or object of the story, the building of its organization) — such a photo could be shown in any scene.\n"
              "Return ONLY JSON: {\"<scene number or all>\": [numbers to KEEP for it, best first], \"subject\": [numbers]}, for "
              "example {\"0\": [3, 1], \"2\": [14], \"all\": [40], \"subject\": [3, 40]}. Leave out scenes with nothing to keep.")
    for attempt in range(2):
        try:
            raw = brain(prompt, max_tokens=3000, chain="story_check")   # 07.12: при 600 Haiku тратила всё на раздумья и
            j = parse_json(raw)                                           # отвечала пусто → судила слабая Gemini
            subj = j.pop("subject", []) if isinstance(j, dict) else []
            nums = [x for v in j.values() for x in (v if isinstance(v, list) else [v])] if isinstance(j, dict) else list(j)
            order = list(dict.fromkeys(int(x) for x in nums if str(x).strip().isdigit() and int(x) < len(flat)))
            return order, {int(x) for x in (subj if isinstance(subj, list) else []) if str(x).strip().isdigit()} & set(order)
        except Exception as e:  # noqa: BLE001
            log(f"  проверка фото не разобралась ({attempt + 1}/2): {str(e)[:60]}")
    return None


def visual_queries(topic: str, scenes: list, ids: list, era: int | None = None) -> dict:
    """07.12: у сцены нет проверенного фото (запрос назвал прозвище события, а не то, что видно на снимке) — один дешёвый
    вызов мозга на все такие сцены ролика: по тексту сцены и prompt даёт 2–3 общих зрительных запроса."""
    lines = "\n".join(f"{k}: {str(scenes[k].get('text', ''))[:160]} | frame: {str(scenes[k].get('prompt') or '')[:160]}" for k in ids)
    try:
        raw = brain(f"YouTube Short about: {topic}\nNo archive photo was found for the scenes below. For EACH scene give 2-3 short "
                    "English search queries for a photo archive (Wikimedia Commons). A query names what is PHYSICALLY VISIBLE in a "
                    "fitting photo — an object, animal, building, place, vehicle or kind of person — in 2-3 plain nouns. The first "
                    "query is the most general one that surely exists in an archive (e.g. \"tabby cat\", \"CIA headquarters\", "
                    "\"operating table\", \"1960s taxi\"). No event nicknames or code names, no words like diagram, declassified, "
                    "memo, secret, how it worked, photograph. No Nazi symbols or awards (swastika, Nazi flag, Iron Cross). For a "
                    "scene of violence ask for the place of the event, the crowd, a weapon or a monument — never bodies, "
                    "wounds, blood or nudity. "
                    + (f"The story happened in {era}, before photography: ask for engravings, woodcuts, illuminated "
                       "miniatures, paintings, old maps, museum objects and the historic buildings themselves (e.g. "
                       "\"medieval pig illumination\", \"Falaise castle engraving\"), never modern scenes (festivals, "
                       "reenactors, streets, shops). " if era and era < 1850 else "") +
                    "Different scenes get different queries. The main visible subjects "
                    "of the video (its animal, object, vehicle, person by name, or the building of its organization, e.g. \"CIA "
                    "headquarters\") should appear in the queries of most scenes — whenever the scene mentions or implies them.\n"
                    f"Scenes (number: narration | planned frame):\n{lines}\n\n"
                    "Return ONLY JSON: {\"<scene number>\": [\"query\", \"query\"]}", max_tokens=2000, chain="story_check")
        j = parse_json(raw)
        return {int(k): [str(q)[:60] for q in v][:3] for k, v in j.items() if str(k).strip().isdigit() and isinstance(v, list)}
    except Exception as e:  # noqa: BLE001
        log(f"  запасные запросы не получены: {str(e)[:60]}")
        return {}


def vet_candidates(topic: str, scenes: list, era: int | None, tech: bool, pool: list) -> tuple[dict, list]:
    """03.12: одна дешёвая проверка смысла всех найденных фото ролика: лошадь по кличке «Mary Celeste», попугай «Amazon»
    или фреска XVI века в ролике про 1872 — отсеиваются. 07.12: мозг не ответил → фото из сети не берём совсем
    (непроверенная картинка в ролик не попадает); сцены без своего фото → запасные зрительные запросы от мозга
    (visual_queries) → поиск и проверка ещё раз; крючок (сцена 0) получает фото главного героя ролика."""
    freq: dict = {}
    for sc in scenes:
        for q in sc.get("queries", [])[:3]:
            freq[str(q).strip().lower()] = freq.get(str(q).strip().lower(), 0) + 1
    memo: dict = {}
    cands = _share({k: _scene_cands(sc.get("queries", []), era, tech, freq, memo) for k, sc in enumerate(scenes)}, set())
    pool = [it for it in pool if it["url"] not in {x["url"] for lst in cands.values() for x in lst}]
    flat = [(k, it) for k, lst in list(cands.items()) + [(-1, pool)] for it in lst]
    out: dict[int, list] = {k: [] for k in cands}
    newpool, tried = [], {it["url"] for _, it in flat}
    if flat:
        res = _vet(topic, era, scenes, flat)
        if res is None:
            log("  проверка фото не ответила — непроверенные фото не беру (будет генерация или повтор)")
            return out, []
        keep, subj = res
        for n in keep:   # в порядке судьи: лучший кадр сцены — первым
            k, it = flat[n]
            if k < 0:
                newpool.append(dict(it, _subj=True))
            else:
                out[k].append(dict(it, _subj=True) if n in subj else it)
        log(f"  проверка фото по смыслу: оставил {len(keep)} из {len(flat)}, с главным героем {len(subj) + len(newpool)}")
    if 0 in out and not (out[0] and out[0][0].get("_subj")):   # крючок показывает главного героя ролика, а не случайный кадр
        hero = next((it for it in out[0] if it.get("_subj")), None)
        if hero:
            out[0].remove(hero)
        elif newpool:
            hero = newpool.pop(0)
        else:   # фото героя нашлось только для другой сцены — крючок покажет его первым, та сцена — вторым показом
            hero = next((it for k in sorted(out) if k for it in out[k] if it.get("_subj")), None)
        if hero:
            out[0].insert(0, hero)
    empty = [k for k in sorted(out) if not out[k]]
    if empty:
        qs = visual_queries(topic, scenes, empty, era)
        more = _share({k: _scene_cands(qs.get(k, []), era, tech, None, memo) for k in empty}, tried)
        flat2 = [(k, it) for k, lst in more.items() for it in lst]
        keep2, subj2 = (_vet(topic, era, scenes, flat2) or ([], set())) if flat2 else ([], set())
        done = set()
        for n in keep2:
            k, it = flat2[n]
            out[k].append(dict(it, _rq=True, _subj=n in subj2))
            done.add(k)
        log(f"  запасные запросы: сцен без фото {len(empty)} ({'; '.join(str(k) + ': ' + ', '.join(qs.get(k, [])) for k in empty)[:300]}) → "
            f"найдено {len(flat2)}, прошло проверку {len(keep2)}, сцен закрыто {len(done)}")
    return out, newpool


def topic_pool(topic: str, src: dict | None, era: int | None, tech: bool) -> list[dict]:
    """Запас настоящих фото по теме целиком — на случай, если по запросу сцены ничего не нашлось."""
    head = re.split(r"[:—–(]", topic)[0].strip() or topic
    qs = [head] + ([src["title"]] if src and src.get("title") and src["title"].lower() != head.lower() else [])
    out, seen = [], set()
    for q in qs:
        for it in web_search(q, 8, era, tech):
            if it["url"] not in seen:
                seen.add(it["url"])
                out.append(it)
    return out[:14]


def images_for(scene: dict, k: int, need: int, d: Path, fmt: str, used: set, credits: list, st: dict | None = None) -> list[Path]:
    got: list[Path] = []
    st = st or style()
    if st.get("img_source") == "web":
        return images_web(scene, k, need, d, fmt, used, credits, st)
    if st.get("img_source") == "gen":
        base = scene.get("prompt") or scene.get("queries", ["historical scene"])[0]
        angles = ["", ", close-up detail shot", ", wide establishing shot", ", low angle dramatic view", ", over-the-shoulder view"]
        if st.get("archival", True):   # 01.12 экономия: архивное фото пробуем в каждой сцене   # настоящие фото эпохи — исторично
            for q in scene.get("queries", [])[:2]:
                it = next((x for x in commons(q, 3) if x["url"] not in used), None)
                p = d / f"img_{k:03d}_a.jpg"
                if it and download(it["url"], p):
                    used.add(it["url"])
                    credits.append(it["credit"] + (f" {it['page']}" if it["page"] else ""))
                    got.append(p)
                    break
        for j in range(len(got), need):
            p = d / f"img_{k:03d}_{j}.jpg"
            for attempt in range(2):
                if generated(f"{base}{angles[j % len(angles)]}. {st['art']}", p, fmt):
                    got.append(p)
                    break
                time.sleep(5)
        if len(got) >= need:
            return got
    for q in scene.get("queries", [])[:3]:
        for it in commons(q):
            if it["url"] in used or len(got) >= need:
                continue
            p = d / f"img_{k:03d}_{len(got)}.jpg"
            if download(it["url"], p):
                used.add(it["url"])
                credits.append(it["credit"] + (f" {it['page']}" if it["page"] else ""))
                got.append(p)
        if len(got) >= need:
            break
    tries = 0
    while len(got) < need and tries < need + 1:
        p = d / f"img_{k:03d}_{len(got)}.jpg"
        pr = (scene.get("prompt") or scene.get("queries", ["historical scene"])[0]) + \
             (", cinematic, dramatic light, highly detailed" if tries == 0 else f", different angle {tries}")
        if generated(pr, p, fmt):
            got.append(p)
        tries += 1
    if not got:
        old = sorted(d.glob("img_*.jpg"))
        got.append(old[(k * 7) % len(old)] if old else title_card(scene["text"].split(".")[0], d / f"img_{k:03d}_0.jpg"))
    return got


# ---------- проверка зрением (07.12) ----------
EYE_WHY = {"nazi": "нацистская символика", "gore": "кровь/трупы/нагота", "wrong": "не тот человек или предмет",
           "modern": "современный вид", "logo": "логотип/клипарт", "text": "страница текста"}


def _eye_sheets(paths: list, d: Path, cell: int = 512, cols: int = 3, per: int = 9) -> list[Path]:
    """Листы картинок ролика с номерами в жёлтой плашке (по 9 на лист) — для одного вызова зрения."""
    from PIL import Image, ImageDraw, ImageFont
    font = None
    for f in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc", "DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(f, 44)
            break
        except OSError:
            continue
    font = font or ImageFont.load_default()
    out = []
    for s in range(0, len(paths), per):
        part = paths[s:s + per]
        sh = Image.new("RGB", (cols * cell, ((len(part) + cols - 1) // cols) * cell), (20, 20, 20))
        dr = ImageDraw.Draw(sh)
        for i, p in enumerate(part):
            x, y = (i % cols) * cell, (i // cols) * cell
            try:
                im = Image.open(p).convert("RGB")
                im.thumbnail((cell - 8, cell - 8))
                sh.paste(im, (x + (cell - im.width) // 2, y + (cell - im.height) // 2))
            except Exception:  # noqa: BLE001
                pass
            dr.rectangle([x + 4, y + 4, x + 88, y + 58], fill=(255, 220, 0))
            dr.text((x + 12, y + 6), str(s + i + 1), fill=(0, 0, 0), font=font)
        f = d / f"eyes_sheet{len(out) + 1}.jpg"
        sh.save(f, "JPEG", quality=82)
        out.append(f)
    return out


def _eyes(sheets: list, prompt: str, max_tokens: int = 3000, order: tuple = ("haiku", "gemini", "or")) -> tuple[str, str, float]:
    """Один вызов зрения по листам: Haiku (платно, ~$0,005 за лист; лимит 3000 — иначе всё уйдёт на раздумья и ответ
    пустой) → бесплатная Gemini → бесплатная модель OpenRouter. Ответ: (текст, модель, цена в $).
    07.12: бесплатная Gemini первой не годится — в сборке пропустила гравюру с повешенными телами (в повторе нашла)."""
    import base64
    import httpx
    import llm_pool as LP
    import screen
    content = [{"type": "text", "text": prompt}] + [
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(Path(f).read_bytes()).decode()}}
        for f in sheets]
    ways = {"gemini": (LP.GEMINI_URL, "gemini.key", LP.GEMINI_MODEL), "haiku": (screen.CLAUDE_URL, "anthropic.key", screen.CLAUDE[-1]),
            "or": (LP.OR_URL, "openrouter.key", LP.OR_VISION)}
    last = ""
    for w in order:
        url, kf, model = ways[w]
        key = LP._key(kf)
        if not key:
            continue
        try:
            body = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": content}]}
            if not model.startswith("claude"):
                body["temperature"] = 0.1
            r = httpx.post(f"{url}/chat/completions", timeout=120, headers={"Authorization": f"Bearer {key}"}, json=body)
            if r.status_code == 200:
                j = r.json()
                out = (j["choices"][0]["message"].get("content") or "").strip()
                if out:
                    u = j.get("usage") or {}
                    i, o = int(u.get("prompt_tokens") or len(prompt) // 4 + 2800 * len(sheets)), int(u.get("completion_tokens") or len(out) // 4)
                    paid = COST.get("paid_usd", 0.0)
                    _cost_brain(f"eyes:{model}", i * 4, o * 4, usage=u)   # #350: настоящие токены, если есть
                    return out, model, round(COST.get("paid_usd", 0.0) - paid, 4)
            last = f"{model}: {r.status_code}"
        except Exception as e:  # noqa: BLE001
            last = f"{model}: {str(e)[:60]}"
    raise RuntimeError(last or "нет ключей зрения")


def _eye_prompt(topic: str, era: int | None, lines: list) -> str:
    old = bool(era and era < 1850)
    return (f"You check the pictures chosen for a YouTube Short about real history. Topic: {topic}."
            + (f" The story happened in {era}." if era else "") + "\n"
            "The image(s) are contact sheets; every picture has its NUMBER in a yellow box at its top-left corner.\n"
            "Narration spoken while each picture is on screen:\n" + "\n".join(lines) + "\n\n"
            "LOOK at every picture and list the numbers that must be REMOVED from the video. Remove a picture only for one of "
            "these reasons, judged by what is actually VISIBLE in it:\n"
            "- nazi: a swastika or other Nazi symbols are visible (flag, banner, armband, eagle with swastika, SS runes, "
            "medal or banknote with a swastika). Look closely at small details: German aircraft of 1933-45 usually carry "
            "a swastika on the tail fin — inspect the tail fin of every such aircraft; also flags, armbands, uniforms.\n"
            "- gore: blood, corpses, hanged or mutilated bodies, severed heads, open wounds, human remains; nudity — "
            "EVEN IF it is an old engraving or painting.\n"
            "- wrong: clearly NOT what the narration is about — a different kind of object, animal, vehicle or place; or a "
            "person who obviously cannot be the person of the story (wrong sex, wrong age, wrong century by clothes).\n"
            + ("- modern: the picture looks present-day although the story is old — a modern or freshly renovated house, "
               "block of flats or office (new brick, plastic windows, tidy new roof), modern cars, road signs, shop signs, "
               "street lamps, people in modern clothes, tourists, a modern colour snapshot of an ordinary building or street"
               + (", ANY photograph of living people (the story is from before photography)" if old else "") + ".\n"
               if era and era < 1980 else "") +
            "- logo: a logo, emblem, clip art, icon, diagram, map pin or other drawn computer graphic instead of a photo "
            "or period artwork.\n"
            "- text: the picture is mostly a page of text — a document, book page, newspaper page, book cover, screenshot.\n"
            "KEEP everything else. Do NOT remove a picture for being black-and-white, old, blurry, grainy, generic or "
            "boring. A real period photo (also an early colour photo from the 1930s-40s), an engraving, painting, old map, "
            "a museum object, an animal, a landscape, a ruin or famous landmark without modern things in view all stay. "
            "A portrait of the right kind of person for the era stays (you do not need to recognise the face). "
            "If you are not sure — keep.\n"
            "Pictures marked [illustration] are realistic illustrations made for this video on purpose: remove such a "
            "picture only for nazi or gore.\n"
            'Answer ONLY JSON: {"remove": [{"n": 4, "why": "modern", "note": "3-6 words what you see"}]} — "why" is one of '
            + ", ".join(k for k in EYE_WHY if k != "modern" or (era and era < 1980)) + '. Nothing to remove → {"remove": []}.')


def _eye_flags(raw: str, n_max: int) -> list:
    """Ответ судьи → [(номер, причина, заметка)]; причина не из списка («размыто», «скучно») — не повод убирать."""
    j = parse_json(raw)
    out = []
    for x in (j.get("remove") or [] if isinstance(j, dict) else j):
        n, why = (int(x.get("n") or 0), str(x.get("why", "")).strip().lower()) if isinstance(x, dict) else (0, "")
        if 1 <= n <= n_max and why in EYE_WHY:
            out.append((n, why, str(x.get("note", ""))[:60]))
    return out


def eye_check(topic: str, scenes: list, per: list, d: Path, used: set, credits: list, st: dict) -> dict:
    """07.12: проверка ЗРЕНИЕМ уже выбранных картинок (судья по смыслу видит только название и описание файла, не пиксели:
    современный вид здания, свастика на хвосте самолёта, гравюра с телами). per — [[нужно кадров, картинки сцены], …].
    Лист всех разных картинок с номерами + по одному запасному кадру на сцену (следующий проверенный кандидат или фото
    героя — скачан заранее, чтобы замена тоже была просмотрена) → один вызов зрения Haiku (+ бесплатное второе мнение
    Gemini только про свастику и кровь) → забракованные убираются (адрес
    остаётся в used), их сцены подбираются ещё раз через images_web: просмотренный запасной кадр → генерация → повтор.
    Один круг; зрение не ответило → ролик собирается как раньше."""
    first: dict = {}
    for k, (_, imgs) in enumerate(per):
        for p in imgs:
            first.setdefault(p, k)
    paths = [p for p in first if not Path(p).stem.endswith("_card")][:27]
    rep: dict = {"checked": len(paths), "removed": [], "model": "", "usd": 0.0}
    if not paths:
        return rep
    alts: dict = {}   # файл запасного кадра → (сцена, фото)
    busy: set = set()
    for k in range(len(per)):
        if len(paths) + len(alts) >= 36:
            break
        free = [it for it in list((st.get("_cands") or {}).get(k) or []) + _spares(st, k, used)
                if it["url"] not in used and it["url"] not in busy]
        for it in free[:2]:
            p = d / f"img_{k:03d}a_0.jpg"
            if download(it["url"], p):
                alts[p] = (k, it)
                busy.add(it["url"])
                break
    allp = paths + list(alts)
    gen = st.get("_gen") or set()   # свои сгенерированные картинки — запасной путь; их судим только за грубое (nazi/gore)
    lines = [f"{n + 1}. \"{str(scenes[alts[p][0] if p in alts else first[p]].get('text', ''))[:140]}\""
             + (" [illustration]" if p in gen else "") for n, p in enumerate(allp)]
    bad: dict = {}
    alt_bad: set = set()
    try:
        sheets, prompt = _eye_sheets(allp, d.parent), _eye_prompt(topic, st.get("_era"), lines)
        raw, rep["model"], rep["usd"] = _eyes(sheets, prompt, order=("gemini", "haiku", "or") if st.get("eyes") == "free"
                                              else ("haiku", "gemini", "or"))
        flags = _eye_flags(raw, len(allp))
        if rep["model"].startswith("claude"):   # второе мнение бесплатной Gemini — только грубое: на пробе Haiku пропустил
            try:                                # 2 мелкие свастики из 4 на хвостах самолётов, Gemini нашла все
                seen = {n for n, _, _ in flags}
                more = [f for f in _eye_flags(_eyes(sheets, prompt, order=("gemini",))[0], len(allp))
                        if f[1] in ("nazi", "gore") and f[0] not in seen]
                flags += more
                rep["second"] = len(more)
            except Exception:  # noqa: BLE001
                pass
        for n, why, note in flags:
            p = allp[n - 1]
            if p in alts:
                alt_bad.add(p)
            elif p not in gen or why in ("nazi", "gore"):
                bad[p] = (why, note)
    except Exception as e:  # noqa: BLE001
        log(f"  проверка зрением не ответила ({str(e)[:80]}) — картинки остаются как есть")
        rep["error"] = str(e)[:120]
        return rep
    if len(bad) >= 3 and len(bad) * 2 > len(paths):   # судья бракует больше половины — похоже на его ошибку: убираем только грубое
        soft = [p for p, (w, _) in bad.items() if w not in ("nazi", "gore")]
        log(f"  проверка зрением: бракует {len(bad)} из {len(paths)} — слишком много, {len(soft)} мягких замечаний не применяю")
        rep["ignored"] = len(soft)
        for p in soft:
            bad.pop(p)
    for p in alt_bad:   # забракованный запасной кадр больше никто не возьмёт
        used.add(alts[p][1]["url"])
    rep.update(spare=len(alts), spare_bad=len(alt_bad))
    uses, by_url, srcs = st.setdefault("_uses", {}), st.setdefault("_by_url", {}), st.setdefault("_srcs", {})
    redo = [k for k, (_, imgs) in enumerate(per) if any(p in bad for p in imgs)]
    for k in redo:   # показы сцен, которые подбираем заново, снимаем со счёта
        for p in per[k][1]:
            if p in uses:
                uses[p] = max(0, uses[p] - 1)
    for p in bad:
        uses.pop(p, None)
        for u in [u for u, f in by_url.items() if f == p]:
            by_url.pop(u)
        c = (st.get("_cred") or {}).get(p)
        if c in credits:
            credits.remove(c)
    ok = {it["url"]: p for p, (_, it) in alts.items() if p not in alt_bad}   # просмотренные запасные кадры: адрес → файл
    for k in redo:
        need, old = per[k]
        keep = [p for p in dict.fromkeys(old) if p not in bad and Path(p).name.startswith(f"img_{k:03d}")]
        was = srcs.get(k, "")
        st.update(_keep=keep, _tag="v", _eye_ok=ok, _last=per[k - 1][1][-1] if k else None)
        per[k][1] = images_web(scenes[k], k, need, d, st["fmt"], used, credits, st)
        if keep and was:   # у сцены осталась своя годная картинка — её метка источника прежняя
            srcs[k] = was
    st.pop("_tag", None)
    st.pop("_eye_ok", None)
    for p, (why, note) in bad.items():
        k = first[p]
        rep["removed"].append({"scene": k + 1, "file": Path(p).name, "why": why, "note": note, "now": srcs.get(k, "")})
    log(f"  проверка зрением ({rep['model']}, ${rep['usd']}): картинок {len(paths)} + запасных {len(alts)}, убрано {len(bad)}"
        + (f", запасных забраковано {len(alt_bad)}" if alt_bad else "")
        + ("".join(f"; сцена {x['scene']}: {EYE_WHY[x['why']]} ({x['note']}) → {x['now']}" for x in rep["removed"])[:400] if bad else ""))
    return rep


# ---------- конвейер ----------
TECH = re.compile(r"battleship|warship|\bship\b|cruiser|destroyer|aircraft carrier|carrier\b|submarine|u-boat|aircraft|airplane|"
                  r"\bplane\b|bomber|fighter jet|\bjet\b|airship|zeppelin|\btank\b|panzer|tiger|maus|locomotive|rocket|missile|"
                  r"\bgun\b|cannon|howitzer|helicopter|\b(?:mig|su|tu|il|yak|b|f|me|bf)-?\d+|линкор|корабл|крейсер|эсминец|авианос|"
                  r"самол[её]т|бомбардиров|истребител|танк|подлод|подводн\w+ лодк|ракет|пушк|орудие|вертол[её]т|паровоз", re.I)
EVENT = re.compile(r"\bwar\b|battle of|olympic|plague|revolution|empire|dynasty|king|queen|emperor|massacre|treaty|"
                   r"войн|битв|олимпи|чума|революц|импер|царь|король", re.I)


def is_tech(topic: str) -> bool:
    """Тема про конкретную машину (корабль, самолёт, танк, подлодка…)? Тогда моушн с 3D-моделью, иначе — фото-стиль."""
    if TECH.search(topic):
        # «Emu War», «Battle of …» без машины в названии — событие; «Battleship Bismarck: the hunt…» — техника
        return not (EVENT.search(topic) and not re.search(r"battleship|warship|submarine|u-boat|bomber|\btank\b|линкор|подлод", topic, re.I))
    if EVENT.search(topic) or len(topic.split()) > 4:
        return False
    src = research(topic, tech=True)   # короткое имя («Bismarck», «Maus») → смотрим, про что статья
    return bool(src) and bool(TECH.search(src.get("title", "") + " " + src.get("text", "")[:300]))


def make(topic: str, visual: str | None = None, engine: str | None = None) -> dict:
    st = style()
    if engine:   # 04.12 mcp-apps: «ролик про X в блендере» — движок на один раз
        st = dict(st, engine=engine)
    if st.get("engine") == "blender" and visual in (None, "motion"):   # 05.12: танки → кино-рецепт Firefly (blender_fast)
        import blender_engine
        if blender_engine.firefly_topic(topic):
            return blender_engine.firefly(topic, bg=False)
    topic = en_topic(topic)   # 03.12: «11 сентября, как это всё происходило» → английская тема для англ. канала
    vis = visual or st.get("visual", "photo")
    if vis == "auto":   # правило хозяина: моушн+3D — только про технику; войны, события, люди, спорт — фото-стиль
        vis = "motion" if is_tech(topic) else "photo"
        log(f"стиль по теме: {'моушн (техника)' if vis == 'motion' else 'фото (событие/люди)'}")
    story = vis == "story"     # «story» — 3D-история: несколько моделей, действие, ✓/✗ (странные правдивые истории войны)
    motion = vis in ("motion", "story")   # «motion» — моушн-графика (core/motion.py)
    if motion:   # моушн-шортс: 05.12 — как все Shorts, ~40 с (было 60–100)
        st = dict(st, seconds=min(st.get("motion_seconds") or SHORT_SEC, SHORT_SEC))
    d = OUT / (slug(topic) + ("_story" if story else "_motion" if motion else ""))
    d.mkdir(parents=True, exist_ok=True)
    sf = d / "script.json"
    t0 = time.time()
    cost_reset()
    src = None
    if sf.exists():
        sc = json.loads(sf.read_text(encoding="utf-8"))
        log(f"сценарий уже есть: {len(sc['scenes'])} сцен")
        if not sc.get("source"):   # 21.12 аудит #333: сценарий без источника = выдуманная история (Ada Blackjack)
            raise RuntimeError("нет источника у готового сценария — ролик не собираю (текст мог быть выдуман)")
    else:
        log(f"история «{topic}»: пишу сценарий ({st.get('seconds', 0)} с, {st['wpm']} слов/мин, {st['fmt']}"
            f"{', моушн-графика' if motion else ''})…")
        src = research(topic, tech=motion and not story)
        log(f"  источник: {src.get('title', 'не нашёл')}")
        if not src or not src.get("url"):   # 21.12 аудит #333: без источника мозг выдумывает факты — не собираем вообще
            if research.last.get("doubt"):   # 21.12 src-wiki: Википедия ответила, но статьи именно про тему нет → hold в карте
                raise RuntimeError("нет надёжного источника по теме (" + research.last.get("why", "") + ") — ролик не собираю")
            raise RuntimeError("нет источника по теме — ролик не собираю (без источника текст выдумывается)")
        sc = script(topic, st, src, motion=motion, story=story)
        if story:
            sc["look"] = "story"
        sc = factcheck(sc, src)
        sc = fix_title(sc, topic)
        if src:
            sc["source"] = src["url"]
        sf.write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
    if _card_lang(sc, st):
        sf.write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
    voice = VOICES[st["lang"]]
    if st["lang"] == "en":   # 04.12: энергичный голос, по ролику — свой из трёх (стабильно для одной темы)
        import zlib
        voice = EN_VOICES[zlib.crc32(slug(topic).encode()) % len(EN_VOICES)][0]
    # темп речи как у примера: меряем первую сцену и подгоняем rate
    probe_w = tts(sc["scenes"][0]["text"], voice, "+0%", d / "probe.mp3")
    pdur = (probe_w[-1]["e"] if probe_w else editor.duration(d / "probe.mp3")) / 60
    real = (len(probe_w) or len(sc["scenes"][0]["text"].split())) / max(0.05, pdur)
    rate = int(max(-30, min(10, (st["wpm"] / max(60, real) - 1) * 100)))
    if motion:   # моушн: пробная фраза бывает быстрой, а сцены с цифрами и так медленные → не тянуть голос (T-90: −23% = 135 с)
        rate = max(rate, -8)
    rate = min(25, max(rate, 0) + BOOST.get(voice, 0)) if voice in BOOST else rate   # 04.12 хозяин: бодрее, как в выбранных пробах (+12…16%)
    (d / "probe.mp3").unlink(missing_ok=True)
    log(f"озвучка: {voice}, темп {rate:+d}% ({len(sc['scenes'])} сцен)…")
    words, parts, durs, t, cards = [], [], [], 0.0, []
    base = ""   # 04.12: один голос на весь ролик — сцена другим голосом переозвучивается основным (с паузами), иначе ошибка
    for k, s in enumerate(sc["scenes"]):
        p = d / f"voice_{k:03d}.mp3"
        w = tts(s["text"], voice, f"{rate:+d}%", p)
        base = base or TTS_LAST["engine"]
        for wait in (20, 45, 90):
            if TTS_LAST["engine"] == base:
                break
            log(f"  сцена {k + 1} озвучена другим голосом ({TTS_LAST['engine']}), повторяю голосом {base} через {wait} с")
            time.sleep(wait)
            try:
                w = tts(s["text"], voice, f"{rate:+d}%", p, only=base)
            except RuntimeError:
                pass
        if TTS_LAST["engine"] != base:
            raise RuntimeError(f"разные голоса в одном ролике ({base} / {TTS_LAST['engine']}) — соберу позже")
        w = _punct(w, s["text"])
        dd = editor.duration(p) + 0.5   # пауза между сценами
        if not w:
            w = spread(s["text"], dd - 0.35)
        words += [{"w": x["w"], "s": x["s"] + t, "e": x["e"] + t} for x in w]
        f = s.get("fact") or {}
        if st.get("facts", True) and not motion and isinstance(f, dict) and f.get("value"):
            cards.append({"s": t + 0.2, "e": t + dd - 0.1, "label": str(f.get("label", "")), "value": str(f["value"])})
        parts.append(p)
        durs.append(dd)
        t += dd
    lst = d / "voice_list.txt"
    for k, p in enumerate(parts):   # каждая сцена + её пауза → один голос
        editor.run([editor.FF, "-v", "error", "-y", "-i", str(p), "-af", f"afade=t=in:d=0.015,areverse,silenceremove=start_periods=1:start_threshold=-55dB,afade=t=in:d=0.04,areverse,apad=whole_dur={durs[k]:.3f}",
                    "-ar", "44100", "-ac", "1", str(p.with_suffix(".wav"))])
    lst.write_text("".join(f"file '{p.with_suffix('.wav').name}'\n" for p in parts), encoding="utf-8")
    voice_f = d / "voice.wav"
    editor.run([editor.FF, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(voice_f)])
    if motion:
        import ue_video
        if st.get("engine") == "unreal" or st.get("unreal_vehicles"):   # 06.12: вся техника (и танки) через Unreal; нет модели → фото-ролик
            # 05.12 mcp-apps: техника в Unreal (core/ue_video.py), запасной — Blender; прочее — как было
            import ue_video as mo
        elif st.get("engine") == "blender":   # 04.12 mcp-apps: Blender-движок (core/blender_engine.py), судья тот же
            import blender_engine as mo
        else:
            import motion as mo
        log(f"голос готов: {t / 60:.1f} мин. Моушн-графика ({'Unreal/Blender' if mo.__name__ == 'ue_video' else 'Blender' if mo.__name__ == 'blender_engine' else 'three.js'})…")
        r = mo.build(sc, durs, voice_f, words, d, mood=sc.get("mood", st["mood"]), subs=st["subs"],
                     title=sc.get("thumb") or sc["title"])
        credits = r.get("credits", [])
        # 04.12 хозяин: «много раз исправляю — те же ошибки». Судья по docs/VIDEO_GUIDE.md: хоть один пункт провален → не выходит
        try:
            import video_judge
            jp = video_judge.check(Path(r["video"]), d, sc.get("title", topic), voice)
        except Exception as e:  # noqa: BLE001
            jp = [f"[JUDGE] ошибка судьи: {str(e)[:80]}"]
        if jp:
            r.setdefault("qc", {})["ok"] = False
            r["qc"]["problems"] = list(r["qc"].get("problems", [])) + jp
            log("  судья VIDEO_GUIDE: НЕ пропущен — " + "; ".join(jp)[:300])
        else:
            log("  судья VIDEO_GUIDE: все пункты пройдены")
        return _finish(sc, d, r, credits, st, t, t0, parts, lst, motion=True)
    log(f"голос готов: {t / 60:.1f} мин. Картинки…")
    imgd = d / "img"
    imgd.mkdir(exist_ok=True)
    shots, used, credits = [], set(), []
    if st.get("img_source") == "web":   # 03.12: эпоха ролика — чтобы не было снимков старше события
        f0 = (sc["scenes"][0].get("fact") or {}) if sc.get("scenes") else {}
        ym = YEAR.search(str(f0.get("value", "")) if isinstance(f0, dict) else "") or YEAR.search(topic) or YEAR.search(sc.get("title", ""))
        tech = TECH.search(topic) is not None and not EVENT.search(topic)
        st = dict(st, _era=int(ym.group(1)) if ym else None, _tech=tech)
        if src is None:
            src = research(topic)
        st["_pool"] = topic_pool(topic, src, st["_era"], tech)
        st["_cands"], st["_pool"] = vet_candidates(topic, sc["scenes"], st["_era"], tech, st["_pool"])
        log(f"  фото из интернета: эпоха {st['_era'] or '?'}, запас по теме {len(st['_pool'])}")
    per: list = []   # сцена → [нужно кадров, её картинки]
    for k, s in enumerate(sc["scenes"]):
        need = max(1, min(6, round(durs[k] / st["shot"])))
        per.append([need, images_for(s, k, need, imgd, st["fmt"], used, credits, st)])
        if k % 5 == 0:
            log(f"  картинки: сцена {k + 1}/{len(sc['scenes'])}")
    eyes = None   # 07.12: проверка зрением выбранных картинок, забракованные заменяются (один круг)
    if st.get("img_source") == "web" and st.get("eyes", True):
        for _try in range(2):   # 21.12 аудит #358: сбой проверки = не выпуск без проверки (символика, трупы, «не тот человек»)
            try:
                eyes = eye_check(topic, sc["scenes"], per, imgd, used, credits, st)
                if isinstance(eyes, dict) and eyes.get("error"):   # зрение не ответило (ошибка поймана внутри)
                    raise RuntimeError(eyes["error"])
                break
            except Exception as e:  # noqa: BLE001
                log(f"  проверка зрением сломалась ({str(e)[:80]})" + (" — повтор через 30 с" if not _try else ""))
                if _try:
                    raise RuntimeError(f"[EYES] проверка картинок зрением не прошла: {str(e)[:80]} — соберу позже") from e
                time.sleep(30)
    for k, (need, imgs) in enumerate(per):
        for j in range(need):   # картинок меньше, чем нужно — повторяем с другим движением камеры
            shots.append({"img": str(imgs[j % len(imgs)]), "d": durs[k] / need})
    if st.get("_srcs"):   # 07.12: у скольких сцен своя картинка по теме (свой запрос / запасной запрос / генерация по prompt)
        sr = [st["_srcs"].get(k, "") for k in range(len(sc["scenes"]))]
        own = sum(x in ("own", "requery", "gen") for x in sr)   # subj — фото главного героя из запаса, same/reuse — повтор
        log(f"  картинки по сценам: своя у {own} из {len(sr)} ({' '.join(sr)}); "
            f"показов одной картинки макс. {max(st.get('_uses', {}).values() or [0])}")
        (d / "img_src.json").write_text(json.dumps({"scenes": sr, "own": own, "total": len(sr),
                                                    "max_uses": max(st.get("_uses", {}).values() or [0]),
                                                    **({"eyes": eyes} if eyes else {})}, ensure_ascii=False), encoding="utf-8")
    # 06.12: без интернета ролик собирался целиком из чёрных карточек с текстом и считался готовым.
    # Больше четверти кадров — карточки → сборку останавливаем, видеокарта повторит позже.
    n_cards = sum(1 for x in shots if Path(x["img"]).stem.endswith("_card"))
    if shots and n_cards * 4 > len(shots):
        raise RuntimeError(f"нет картинок: {n_cards} из {len(shots)} кадров — чёрные карточки (нет интернета или фото не скачались)")
    log(f"монтаж: {len(shots)} кадров…")
    r = editor.render(shots, voice_f, words, d, st["fmt"], mood=sc.get("mood", st["mood"]), subs=st["subs"],
                      title=sc.get("thumb") or sc["title"], transition=st["transition"], cards=cards,
                      sub_look=st.get("sub_look", ""))
    return _finish(sc, d, r, credits, st, t, t0, parts, lst)


CTA = {"en": "👍 Like & subscribe — a new history story every day. What story should we cover next? Tell us in the comments!",
       "ru": "👍 Ставь лайк и подпишись — каждый день новая история. О чём рассказать дальше? Напиши в комментариях!",
       "uz": "👍 Layk bosing va obuna bo'ling — har kuni yangi tarix. Keyingi video nima haqida bo'lsin? Izohda yozing!"}


def _niche(sc: dict, motion: bool = False) -> str:
    """Нишевый хэштег (аудит 05.12): всего 3–5 — #history #shorts + ниша + конкретный объект."""
    if motion:
        return "#militaryhistory"
    t = (sc.get("topic", "") + " " + sc.get("title", "") + " " + " ".join(sc.get("tags", []))).lower()
    for rx, h in ((r"\brom(e|an)", "#ancientrome"), (r"egypt|pharaoh|pyramid", "#ancientegypt"),
                  (r"ancient|bronze age|greek|maya|babylon", "#ancienthistory"), (r"cold war|soviet|kgb|cia", "#coldwar"),
                  (r"ww2|ww ii|world war (ii|2|two)|nazi|hitler|1939|194[0-5]", "#ww2history"),
                  (r"myster|vanish|unsolved|disappear|unexplained", "#historymystery")):
        if re.search(rx, t):
            return h
    return "#weirdhistory"


def _hashtag(sc: dict) -> str:
    """Третий хэштег по теме ролика (первый конкретный тег): YouTube показывает до трёх над названием."""
    # 21.12 аудит #375: только короткое имя предмета (1–2 слова, без годов и «Explained/Mystery/Solved») —
    # склейки вроде #BattleOfStalingradExplained никто не ищет
    junk = {"explained", "mystery", "solved", "story", "history", "facts", "truth", "secret", "the", "of", "and", "why", "how"}
    head = re.split(r"[:—–(]", sc.get("topic", "") or "")[0]
    for t in list(sc.get("tags", [])) + [head]:
        ws = [w for w in re.findall(r"[A-Za-z0-9]+", str(t)) if w.lower() not in junk and not re.fullmatch(r"\d{3,4}s?", w)]
        h = "".join(w[:1].upper() + w[1:] for w in ws)
        if 1 <= len(ws) <= 2 and 3 < len(h) <= 20 and h.lower() not in (
                "shorts", "history", "militaryhistory", "weirdhistory", "ww2history", "coldwar", "historymystery",
                "ancientrome", "ancientegypt", "ancienthistory"):
            return " #" + h
    return ""


def _credits_text(credits: list, room: int) -> str:
    """Атрибуция всех фото в описании: если длинно — без названий файлов (автор, лицензия, ссылка остаются)."""
    full = "; ".join(dict.fromkeys(credits))
    if len(full) <= room:
        return full
    short = "; ".join(dict.fromkeys(re.sub(r"^.*? — ", "", c) for c in credits))
    if len(short) <= max(200, room):
        return short
    out = []   # #374: режем по целым подписям, а не посреди слова
    for c in dict.fromkeys(re.sub(r"^.*? — ", "", c) for c in credits):
        if len("; ".join(out + [c])) > max(200, room) - 2:
            break
        out.append(c)
    return "; ".join(out) + " …"


def _finish(sc: dict, d: Path, r: dict, credits: list, st: dict, t: float, t0: float, parts: list, lst: Path,
            motion: bool = False) -> dict:
    sf = d / "script.json"
    for p in list(d.glob("voice_*.mp3")) + list(d.glob("voice_*.wav")) + [lst]:
        p.unlink(missing_ok=True)
    tags = ", ".join(sc.get("tags", [])[:15])
    sc["upload"] = {"file": r["video"], "thumb": r["thumb"], "title": sc["title"][:90],
                    "description": (sc.get("description", "") + "\n\n" + CTA.get(st.get("lang", "en"), CTA["en"])
                                    + ("\n\n#history #shorts " + _niche(sc, motion) + _hashtag(sc) if st["fmt"] == "9:16" else "")
                                    + ("\n\nSource: " + sc["source"] if sc.get("source") else "")
                                    + ("\n\n" + editor.MUSIC_CREDIT if getattr(editor, "LAST_MUSIC", None) else "")
                                    + (("\n\n" if motion else "\n\nImages: ") + _credits_text(credits, 4800 - len(sc.get("description", "")) - 700)
                                       if credits else ""))[:4800],
                    "tags": sc.get("tags", [])[:8]}
    sf.write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
    cred = "\n".join(f"• {c}" for c in dict.fromkeys(credits))
    (d / "publish.md").write_text(
        f"# {sc['title']}\n\n{sc.get('description', '')}\n\n"
        + ((f"Авторы (3D-модели):\n{cred}\n\n" if motion else f"Источники изображений (Wikimedia Commons, Openverse):\n{cred}\n\n")
           if cred else "")
        + f"Теги: {tags}\n\nФайл: {r['video']}\nПревью: {r['thumb']}\n", encoding="utf-8")
    r.update({"title": sc["title"], "minutes": round(t / 60, 1), "seconds": round(t), "build_min": round((time.time() - t0) / 60, 1),
              "cost": dict(COST)})
    try:
        with (MEM / "cost.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": time.strftime("%F %T"), "dir": d.name, "motion": motion, **COST}, ensure_ascii=False) + "\n")
    except OSError:
        pass
    (d / "result.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"готово за {r['build_min']} мин: {r['video']} · {'OK' if r['qc']['ok'] else r['qc']['problems']}")
    if COST:
        log(f"  расход: мозг {COST['brain_calls']} выз., ~{COST['in_tok']}+{COST['out_tok']} ток.; фото из сети {COST['img_web']}, "
            f"генерация платно {COST['img_gen_paid']} / бесплатно {COST['img_gen_free']}; ≈ ${COST['paid_usd']}")
    return r


# ---------- автопилот: тема из очереди → ролик → выкладка ----------
AUTO_FLAG = MEM / "autopilot_on"
QUEUE_F = MEM / "topics.json"
ACCOUNT_F = MEM / "account.txt"   # имя канала истории в youtube-mcp (после «подключи канал истории»)
LAST_F = MEM / "autopilot_last.txt"
PUBLISH_UTC = 15   # 15:00 UTC = 10:00 Нью-Йорк, 20:00 Ташкент — хорошее время для англоязычных Shorts


def _web_topics() -> str:
    """Свежие реальные темы из интернета: Википедия «в этот день» на ближайшие 3 дня + избранная статья дня."""
    import datetime
    import httpx
    out = []
    for k in range(3):
        d = datetime.date.today() + datetime.timedelta(days=k)
        try:
            j = httpx.get(f"https://en.wikipedia.org/api/rest_v1/feed/onthisday/events/{d.month:02d}/{d.day:02d}",
                          headers=WM_UA, timeout=20).json()
            out += [f"{e['year']}: {e['text'][:160]}" for e in j.get("events", []) if int(e.get("year", 3000)) < 1990]
        except Exception:  # noqa: BLE001
            pass
    try:
        d = datetime.date.today()
        j = httpx.get(f"https://en.wikipedia.org/api/rest_v1/feed/featured/{d.year}/{d.month:02d}/{d.day:02d}", headers=WM_UA,
                      timeout=20).json()
        out += [j.get("tfa", {}).get("normalizedtitle", "")] + [x.get("normalizedtitle", "") for x in j.get("mostread", {}).get("articles", [])[:20]]
    except Exception:  # noqa: BLE001
        pass
    import random
    random.shuffle(out)
    return "; ".join(x for x in out if x)[:6000]


def queue() -> dict:
    q = json.loads(QUEUE_F.read_text(encoding="utf-8")) if QUEUE_F.exists() else {"queue": [], "done": []}
    if not q["queue"]:
        st = style()
        lang = {"en": "English", "ru": "Russian", "uz": "Uzbek"}[st["lang"]]
        web = _web_topics()   # хозяин 02.12: темы брать из интернета (Википедия: «в этот день» + избранные статьи)
        raw = brain(f"Give 15 topics for viral YouTube Shorts about history ({lang} audience). Use mostly these REAL events and "
                    f"articles from Wikipedia (pick the most surprising, story-like ones; skip events after 1990 and fresh tragedies): "
                    f"{web}\nMix: about 6 topics about one specific military machine (tank, jet, ship, submarine) and the rest "
                    "events, people, inventions. Also allowed: military machines and their "
                    "strange stories, famous battles with a twist, ancient empires, inventions, short historical parables "
                    "with a moral. Each topic is concrete (names, years). Do not repeat these: "
                    + "; ".join(q["done"][-60:]) + f"\nReturn ONLY a JSON array of strings in {lang}.", max_tokens=2500)
        try:
            got = parse_json(raw)
        except Exception:  # noqa: BLE001 — 03.12: ответ оборвался на середине (лимит слов) → берём целые строки, а не «нет тем»
            got = [json.loads(f'"{x}"') for x in re.findall(r'"((?:[^"\\\n]|\\.){15,})"\s*(?:,|\])', raw or "")]
        q["queue"] = [t for t in got if isinstance(t, str) and t not in q["done"]][:15]
        MEM.mkdir(parents=True, exist_ok=True)
        QUEUE_F.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
    return q


def upload(folder: Path, privacy: str = "private", publish_at: str | None = None) -> str:
    """Выкладка на канал истории (не на My Shop). Без подключённого канала — не выкладывает."""
    import yt_upload
    acc = ACCOUNT_F.read_text().strip() if ACCOUNT_F.exists() else ""
    if not acc:
        return "Канал истории ещё не подключён: скажите «подключи канал истории»."
    _sc = json.loads((folder / "script.json").read_text(encoding="utf-8"))
    up = _sc.get("upload")
    if not up:
        return "В этой папке нет готового ролика."
    if not _sc.get("source") and not (folder / "approved_by_user.txt").exists():   # 21.12 аудит #333
        return "Не выкладываю: у ролика нет источника (NO_SOURCE) — текст мог быть выдуман."
    if (folder / "upload_unknown.txt").exists():   # 21.12 аудит #338: прошлая загрузка оборвалась по таймауту — возможен дубль
        return "Не выкладываю повторно (UPLOAD_UNKNOWN): прошлая загрузка оборвалась, ролик мог уже попасть на канал."
    title = clean_title(up["title"], json.dumps(_sc.get("scenes", ""), ensure_ascii=False) + " " + str(_sc.get("description", "")))
    if title != up["title"]:   # 21.12 аудит #352/#353
        log(f"  название поправлено перед выкладкой: «{up['title']}» → «{title}»")
    cmd = [yt_upload.NODE, str(yt_upload.CLI), "upload-video", "--video-path", up["file"], "--title", re.sub(r"[<>]", "", title),
           "--description", re.sub(r"[<>]", "", up["description"]), "--made-for-kids=false", "--category-id", "27",
           "--account", acc, "--privacy-status", "private" if publish_at else privacy, "--wait", "--json"]
    try:   # 03.12: только настоящие фото (без генерации) — отметка «ИИ-кадры» не нужна; при сомнении — ставим
        cs = json.loads((folder / "result.json").read_text(encoding="utf-8")).get("cost") or {}
        synth = "_motion" in folder.name or "_story" in folder.name or not cs or ( cs.get("img_gen_paid", 0) + cs.get("img_gen_free", 0) > 0)
    except (OSError, ValueError):
        synth = True
    if synth:
        cmd.append("--contains-synthetic-media")   # реалистичные ИИ-кадры реальных событий — YouTube требует отметку
    for t in up["tags"]:
        cmd += ["--tags", re.sub(r"[<>,]", "", t)[:60]]
    if publish_at:
        cmd += ["--publish-at", publish_at]
    if publish_at or privacy != "private":
        cmd.append("--confirm")   # хозяин включил автопилот / сказал «да»
    if Path(up["thumb"]).exists() and Path(up["thumb"]).stat().st_size < 2_000_000:
        cmd += ["--thumbnail-path", up["thumb"]]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, env=yt_upload.env(), timeout=1800)
    except subprocess.TimeoutExpired:   # 21.12 аудит #338: ролик мог загрузиться — повтор дал бы дубль на канале
        (folder / "upload_unknown.txt").write_text(time.strftime("%F %T") + " таймаут загрузки 30 мин\n", encoding="utf-8")
        return "Не получилось выложить (UPLOAD_UNKNOWN): таймаут 30 мин, ролик мог загрузиться — проверьте канал."
    m = re.search(r'"(?:videoId|video_id|id)"\s*:\s*"([\w-]{11})"', r.stdout) or re.search(r"youtu\.be/([\w-]{11})", r.stdout)
    if r.returncode or not m:
        err = re.sub(r"(ya29\.|1//)[\w.-]+", "***", (r.stderr or r.stdout)[-300:])
        return f"Не получилось выложить (код {r.returncode}): {err.strip()}"
    url = f"https://youtu.be/{m.group(1)}"
    (folder / "uploaded.txt").write_text(f"{url} {publish_at or privacy} {time.strftime('%F %T')}\n", encoding="utf-8")
    return url


PUBLISH_SLOTS_UTC = [13, 15, 17, 19, 21]   # 18/20/22/00/02 по Ташкенту — утро-вечер в США
PER_DAY_F = MEM / "per_day.txt"          # сколько роликов в день (по умолчанию 5)
SLOTS_F = MEM / "slots.json"             # уже занятые времена публикации


def per_day() -> int:
    try:
        return max(1, min(10, int(PER_DAY_F.read_text().strip())))
    except (OSError, ValueError):
        return 5


def next_slot() -> str:
    """Ближайшее свободное время публикации (минимум через 3 часа, чтобы хозяин успел посмотреть)."""
    import datetime as dt
    used = set(json.loads(SLOTS_F.read_text()) if SLOTS_F.exists() else [])
    try:   # 03.12: не ставить два ролика на одну минуту — учитываем видеокарту и всё, что уже стоит на канале
        import videomap
        used |= videomap._taken(videomap.load())
    except Exception:  # noqa: BLE001
        pass
    now = dt.datetime.now(dt.timezone.utc)
    for day in range(0, 14):
        base = (now + dt.timedelta(days=day)).replace(minute=0, second=0, microsecond=0)
        for h in PUBLISH_SLOTS_UTC[:per_day()]:
            slot = base.replace(hour=h)
            iso = slot.strftime("%Y-%m-%dT%H:%M:%SZ")
            if slot - now >= dt.timedelta(hours=3) and iso not in used:
                used.add(iso)
                keep = sorted(u for u in used if u >= (now - dt.timedelta(days=2)).strftime("%Y-%m-%dT%H"))
                SLOTS_F.write_text(json.dumps(keep))
                return iso
    return (now + dt.timedelta(days=1)).strftime("%Y-%m-%dT15:00:00Z")


MIX_F = MEM / "mix.json"


def _mix_load() -> dict:
    day = time.strftime("%Y-%m-%d")
    try:
        m = json.loads(MIX_F.read_text())
        return m if m.get("date") == day else {"date": day, "motion": 0, "photo": 0}
    except (OSError, ValueError):
        return {"date": day, "motion": 0, "photo": 0}


def _mix_add(kind: str) -> None:
    m = _mix_load()
    m[kind] = m.get(kind, 0) + 1
    MIX_F.write_text(json.dumps(m))


def _mix_need() -> str:
    m, st = _mix_load(), style()
    if m["motion"] < int(st.get("motion_per_day", 2)):
        return "motion"
    return "photo"


def _tech_topic(q: dict) -> str | None:
    """Тема про конкретную машину (танк, самолёт, корабль, подлодка) для моушн-ролика с 3D."""
    raw = brain("Give 8 topics for viral YouTube Shorts about ONE specific military machine each (tank, fighter jet, "
                "bomber, battleship, submarine, helicopter) with a surprising story or secret. The machine name must come "
                "first, e.g. 'Su-57: ...'. Do not repeat: " + "; ".join(q["done"][-60:])
                + "\nReturn ONLY a JSON array of English strings.", max_tokens=700)
    try:
        ts = [t for t in parse_json(raw) if isinstance(t, str) and t not in q["done"]]
    except Exception:  # noqa: BLE001
        return None
    q["queue"] = ts[1:] + q["queue"]
    return ts[0] if ts else None


def auto_once() -> str:
    """Один ролик автопилота: тема → ролик → выкладка с публикацией по расписанию (до неё видео приватное)."""
    q = queue()
    if not q["queue"]:
        return "автопилот: нет тем"
    kind = _mix_need()   # хозяин 02.12: в день 2 моушн-3D (техника) + 3 обычных (события, люди)
    pick = next((t for t in q["queue"] if (TECH.search(t) is not None and is_tech(t)) == (kind == "motion")), None)
    if pick is None and kind == "motion":
        pick = _tech_topic(q)
    topic = pick or q["queue"][0]
    if topic in q["queue"]:
        q["queue"].remove(topic)
    q["done"].append(topic)
    QUEUE_F.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
    vis = "motion" if (pick and kind == "motion") else ("photo" if pick else None)
    r = make(topic, vis)
    _mix_add("motion" if r.get("video", "").find("_motion/") > 0 else "photo")
    if not r["qc"]["ok"]:
        return f"автопилот: «{r['title']}» собран с замечаниями {r['qc']['problems']} — не выкладываю, проверьте сами."
    folder = Path(r["video"]).parent
    if style().get("approve", True):   # хозяин: сначала показать, выкладывать после «давай»
        to_review(folder, r["title"])
        return f"автопилот: «{r['title']}» готов и отправлен вам на проверку."
    if uploads_24h() >= per_day():
        _pend(folder)
        return f"автопилот: «{r['title']}» готов, за сутки уже {per_day()} загрузок — выложу позже сам."
    slot = next_slot()
    url = upload(folder, publish_at=slot)
    if not url.startswith("http"):
        if _limited(url):
            _free_slot(slot)
            _pend(folder)
            return f"автопилот: «{r['title']}» готов, YouTube пока не даёт выкладывать (лимит загрузок) — выложу сам позже."
        return f"автопилот: «{r['title']}» готов, но {url}"
    return f"автопилот: «{r['title']}» загружен {url}, станет публичным {slot} (до этого приватный — можно проверить в Studio)"


REVIEW_F = MEM / "review.json"   # ролики автопилота, которые ждут «давай» хозяина (хозяин 01.12: сначала показать)


def _review() -> list[str]:
    try:
        return [d for d in json.loads(REVIEW_F.read_text()) if Path(d).exists() and not (Path(d) / "uploaded.txt").exists()]
    except (OSError, ValueError):
        return []


def preview(folder: Path) -> Path:
    """Лёгкая копия для телефона/Telegram (до ~25 МБ)."""
    src, out = folder / "final.mp4", folder / "preview.mp4"
    if out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
        return out
    dur = max(10.0, editor.duration(src))
    br = max(600, int(25 * 8192 / dur - 160))
    editor.run([editor.FF, "-v", "error", "-y", "-i", str(src), "-c:v", "libx264", "-preset", "medium", "-b:v", f"{br}k",
                "-maxrate", f"{br}k", "-bufsize", f"{2 * br}k", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)])
    return out


def to_review(folder: Path, title: str) -> str:
    """Готовый ролик — в список «на проверку» + показать хозяину (Telegram-бот и уведомление на Маке)."""
    lst = _review()
    if str(folder) not in lst:
        lst.append(str(folder))
    REVIEW_F.write_text(json.dumps(lst, ensure_ascii=False))
    n = lst.index(str(folder)) + 1
    msg = (f"Новый ролик для канала истории №{n}: «{title}». Посмотрите. Выложить — скажите «выложи ролики истории» "
           f"(или «выложи ролик истории {n}»), убрать — «пропусти ролик истории {n}».")
    try:
        import tg_bot
        tg_bot.push(msg, [str(preview(folder))])
    except Exception as e:  # noqa: BLE001
        log(f"  telegram: {str(e)[:80]}")
    editor.notify(f"Ролик истории готов: {title}"[:200])
    return msg


def publish_reviewed(which: int | None = None) -> str:
    """«Давай» хозяина: выложить ролики из списка проверки (по расписанию; при лимите YouTube — позже сам)."""
    lst = _review()
    if not lst:
        return "Роликов на проверке нет."
    pick = [lst[which - 1]] if which and 0 < which <= len(lst) else lst
    out = []
    for d in pick:
        folder = Path(d)
        title = json.loads((folder / "script.json").read_text(encoding="utf-8")).get("title", folder.name)
        lst.remove(d)
        slot = next_slot()
        url = upload(folder, publish_at=slot)
        if url.startswith("http"):
            out.append(f"«{title}» загружен {url}, публикация {slot}")
        else:
            _free_slot(slot)
            _pend(folder)
            out.append(f"«{title}»: YouTube пока не даёт (лимит) — выложу сам позже")
    REVIEW_F.write_text(json.dumps(lst, ensure_ascii=False))
    return "\n".join(out)


def skip_reviewed(which: int | None = None) -> str:
    lst = _review()
    if not lst:
        return "Роликов на проверке нет."
    gone = [lst.pop(which - 1)] if which and 0 < which <= len(lst) else lst[:]
    if not which:
        lst = []
    REVIEW_F.write_text(json.dumps(lst, ensure_ascii=False))
    return f"Убрал из очереди: {len(gone)} (на канал не пойдут, файлы остались на диске)."


RUNS_F = MEM / "runs.json"   # когда запускались ролики автопилота
PENDING_F = MEM / "upload_pending.json"   # готовые ролики, которые YouTube не принял (лимит) — повтор позже


def _limited(err: str) -> bool:
    return bool(re.search(r"rate_limited|uploadLimitExceeded|quotaExceeded|as many videos", err))


def _free_slot(slot: str) -> None:
    try:
        used = [u for u in json.loads(SLOTS_F.read_text()) if u != slot]
        SLOTS_F.write_text(json.dumps(used))
    except (OSError, ValueError):
        pass


def _pend_load() -> dict:
    try:
        return json.loads(PENDING_F.read_text())
    except (OSError, ValueError):
        return {"dirs": [], "next_try": 0}


def _pend(folder: Path) -> None:
    p = _pend_load()
    if str(folder) not in p["dirs"]:
        p["dirs"].append(str(folder))
    p["next_try"] = max(p.get("next_try", 0), time.time() + 3 * 3600)
    PENDING_F.write_text(json.dumps(p, ensure_ascii=False))


def uploads_24h() -> int:
    """Сколько загрузок за сутки (по uploaded.txt). 21.12 аудит #344: квота проекта Google общая с автовыкладкой
    телефонного канала — считаем обе (yt_upload.shared_uploads_24h)."""
    try:
        import yt_upload
        return yt_upload.shared_uploads_24h(ROOT)
    except Exception:  # noqa: BLE001
        pass
    t = time.time() - 86400
    return sum(1 for f in (ROOT / "videos" / "history").glob("*/uploaded.txt") if f.stat().st_mtime > t)


def retry_pending() -> str:
    """Повторная выкладка роликов, которые YouTube не принял из-за лимита."""
    p = _pend_load()
    out = []
    while p["dirs"]:
        d = Path(p["dirs"][0])
        if (d / "uploaded.txt").exists() or not (d / "script.json").exists():
            p["dirs"].pop(0)
            continue
        if uploads_24h() >= per_day():
            p["next_try"] = time.time() + 3600
            break
        slot = next_slot()
        url = upload(d, publish_at=slot)
        if not url.startswith("http"):
            _free_slot(slot)
            p["next_try"] = time.time() + (3 * 3600 if _limited(url) else 6 * 3600)
            out.append(f"повтор выкладки не удался: {url[:150]}")
            break
        p["dirs"].pop(0)
        out.append(f"автопилот: отложенный ролик загружен {url}, станет публичным {slot}")
    PENDING_F.write_text(json.dumps(p, ensure_ascii=False))
    return "\n".join(out) or "автопилот: отложенных роликов нет или ещё рано"


WEEKLY_F = MEM / "weekly_sent.txt"


def weekly_report() -> str:
    """Отчёт за 7 дней (хозяин 02.12: ничего не проверяю, раз в неделю смотрю отчёт): сколько вышло, просмотры, расход, проблемы."""
    import datetime
    t0 = time.time() - 7 * 86400
    made = [f.parent for f in (ROOT / "videos" / "history").glob("*/final.mp4") if f.stat().st_mtime > t0]
    ups = [f for f in (ROOT / "videos" / "history").glob("*/uploaded.txt") if f.stat().st_mtime > t0]
    ids = {i for f in ups for i in re.findall(r"youtu\.be/([\w-]{11})", f.read_text())}
    views, top, subs = None, [], None   # 21.12 аудит #347: нет статистики — «нет данных», а не 0
    try:
        import yt_dash
        acc = ACCOUNT_F.read_text().strip()
        vs = [v for v in yt_dash.videos(acc, 50) if v["id"] in ids]
        views = sum(v["views"] for v in vs)
        top = sorted(vs, key=lambda v: -v["views"])[:3]
        subs = yt_dash.channel(acc).get("subs")
    except Exception as e:  # noqa: BLE001
        log(f"  отчёт: статистика не пришла ({str(e)[:60]})")
    try:
        cnt = json.loads((MEM / "openai_images_count.json").read_text())
    except (OSError, ValueError):
        cnt = {}
    days = {(datetime.date.today() - datetime.timedelta(days=k)).isoformat() for k in range(7)}
    imgs = sum(v for d, v in cnt.items() if d in days)
    pend = len(_pend_load()["dirs"])
    month = time.strftime("%Y-%m")
    budget = float(style().get("budget_usd_month", 10))
    lines = [f"📊 Канал истории за неделю: собрано {len(made)}, выложено {len(ups)} (план {7 * per_day()}).",
             "Просмотры новых роликов: " + (str(views) if views is not None else "нет данных (статистика YouTube не пришла)")
             + (f", подписчиков: {subs}" if subs is not None else "") + ".",
             # 21.12 аудит #348: расход — по счёту cost.jsonl (модели, картинки, судья, платные голоса), а не «картинки × $0.011»
             f"Расход за неделю ≈ ${spent(7):.2f}, с начала месяца ≈ ${spent(0, month):.2f} из ${budget:.0f}; картинок сгенерировано {imgs}."]
    if top:
        lines.append("Лучшие: " + "; ".join(f"«{v['title'][:45]}» — {v['views']}" for v in top))
    if pend:
        lines.append(f"Ждут выкладки (лимит YouTube): {pend}.")
    if len(ups) < 7 * per_day() * 0.6:
        lines.append("⚠️ Вышло заметно меньше плана — проверьте вход в YouTube и лимит загрузок.")   # #381: вход не истекает
    lines.append("Подробно: http://127.0.0.1:7777/dashboard")
    return "\n".join(lines)


def spent(days: int = 7, month: str = "") -> float:
    """Расход по cost.jsonl: за последние days дней или за месяц month («2026-12»)."""
    cut = time.strftime("%F %T", time.localtime(time.time() - days * 86400)) if days else ""
    tot = 0.0
    try:
        for x in (MEM / "cost.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(x)
            except ValueError:
                continue
            t = str(r.get("t", ""))
            if (month and t.startswith(month)) or (not month and t >= cut):
                tot += float(r.get("paid_usd") or 0)
    except OSError:
        pass
    return round(tot, 2)


_WEEKLY_TRY = [0.0]


def _weekly_week(now: float | None = None) -> str:
    """Неделя последнего прошедшего воскресенья 20:00 (ISO): отчёт за неё уходит при первом запуске после этого часа."""
    import datetime
    n = datetime.datetime.fromtimestamp(now if now is not None else time.time())
    sun = (n - datetime.timedelta(days=(n.weekday() - 6) % 7)).replace(hour=20, minute=0, second=0, microsecond=0)
    if sun > n:
        sun -= datetime.timedelta(days=7)
    return sun.strftime("%G-%V")


def _weekly_tick() -> None:
    # 21.12 аудит #347: раньше — только вс 20:00–24:00 (демон молчал — неделя пропадала), отметка ставилась ДО отправки
    week = _weekly_week()
    if WEEKLY_F.exists() and WEEKLY_F.read_text().strip() >= week:
        return
    if time.time() - _WEEKLY_TRY[0] < 3600:   # не вышло — повтор не чаще раза в час
        return
    _WEEKLY_TRY[0] = time.time()
    txt = weekly_report()
    sent = False
    try:
        import tg_bot
        tg_bot.push(txt)
        sent = True
    except Exception:  # noqa: BLE001
        pass
    try:
        editor.notify("Отчёт за неделю: " + txt[:160])
        sent = True
    except Exception:  # noqa: BLE001
        pass
    if sent:
        WEEKLY_F.write_text(week)


def seo_refresh(apply: bool = False) -> str:
    """Уже выложенные ролики: новое название, первая строка описания и теги под реальные запросы YouTube.
    Без apply — только готовит варианты (seo_new в script.json); с apply — меняет на YouTube. Один раз на ролик."""
    import seo
    import yt_upload
    acc = ACCOUNT_F.read_text().strip() if ACCOUNT_F.exists() else ""
    out = []
    for f in sorted(OUT.glob("*/uploaded.txt")):
        sf = f.parent / "script.json"
        if not sf.exists():
            continue
        sc = json.loads(sf.read_text(encoding="utf-8"))
        up = sc.get("upload") or {}
        if sc.get("seo_done") or not up.get("title"):
            continue
        vid = re.search(r"youtu\.be/([\w-]{11})", f.read_text()).group(1)
        new = sc.get("seo_new")
        if not new:
            kw = seo.yt_keywords(sc.get("topic") or up["title"])
            if not kw:
                out.append(f"{vid}: подсказок нет, пропуск")
                continue
            body, _, tail = up["description"].partition("\n\n")
            ask = lambda: brain(
                    "Улучши SEO готового ролика YouTube Shorts про историю. Факты не меняй и не добавляй, без кликбейт-лжи.\n"
                    f"Сейчас title: {up['title']}\nСейчас description: {body}\nСейчас tags: {', '.join(up.get('tags', []))}\n"
                    f"Люди реально ищут на YouTube: {'; '.join(kw)}\n"
                    "Правила: title 25–55 символов, без года в начале и без #shorts, главный поисковый ключ в первых 3 словах, интрига сохраняется; "
                    "description — 1 предложение с ключом; tags — 5–8, подходящие поисковые фразы + широкие. Фразы не про этот ролик (игры, песни, фильмы) не бери. "
                    'Язык английский. Верни ТОЛЬКО JSON: {"title": "...", "description": "...", "tags": ["..."]}', max_tokens=900)
            j = None
            for _ in range(2):
                try:
                    j = parse_json(ask())
                    if j.get("title") and j.get("tags"):
                        break
                except Exception as e:  # noqa: BLE001
                    log(f"  SEO {vid}: ответ не разобрался ({str(e)[:40]})")
                    j = None
            if not j:
                out.append(f"{vid}: мозг не ответил, пропуск")
                continue
            new = {"title": j["title"][:90], "description": (j["description"].strip() + ("\n\n" + tail if tail else ""))[:4800],
                   "tags": [re.sub(r"[<>,]", "", t)[:60] for t in j["tags"]][:8]}
            sc["seo_new"] = new
            sf.write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
        if not apply:
            out.append(f"{vid}: {up['title']}  →  {new['title']}")
            continue
        cmd = [yt_upload.NODE, str(yt_upload.CLI), "update-video", "--video-id", vid, "--title", new["title"],
               "--description", new["description"], "--json"] + (["--account", acc] if acc else [])
        for t in new["tags"]:
            cmd += ["--tags", t]
        r = subprocess.run(cmd, capture_output=True, text=True, env=yt_upload.env(), timeout=120)
        if r.returncode == 0:
            sc["seo_old"] = {k: up.get(k) for k in ("title", "description", "tags")}
            sc["upload"].update(new)
            sc["seo_done"] = time.strftime("%F %T")
            sf.write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
            out.append(f"{vid}: ок — {new['title']}")
        else:
            out.append(f"{vid}: ошибка {r.returncode} {(r.stderr or r.stdout)[:150]}")
    return "\n".join(out) or "нечего обновлять"


def tick() -> None:
    """Зовёт демон yt_channel каждые 5 минут: с 8:00 до 23:00 — до per_day() роликов в день,
    не чаще раза в 100 минут и только когда другой ролик не собирается (Мак не перегружаем)."""
    if not AUTO_FLAG.exists():
        return
    try:
        _weekly_tick()
    except Exception as e:  # noqa: BLE001
        log(f"отчёт за неделю: {str(e)[:80]}")
    try:   # 03.12: есть видеокарта — канал ведёт она (темы, время, выкладка); старый автопилот по очереди не нужен
        import videomap
        if videomap.tick():
            return
    except Exception as e:  # noqa: BLE001
        log(f"видеокарта: {str(e)[:120]}")
        return
    if not 8 <= time.localtime().tm_hour < 23:
        return
    if subprocess.run(["pgrep", "-f", r"python -u [^ ]*(history_channel|videomap)\.py (make|auto|retry|batch|vm)"], capture_output=True).returncode == 0:   # 21.12 #335: pgrep не знает \S
        return
    pend = _pend_load()
    if pend["dirs"]:   # сначала выложить то, что YouTube не принял; новые ролики не делаем, пока очередь не пуста
        if time.time() >= pend.get("next_try", 0):
            pend["next_try"] = time.time() + 3600
            PENDING_F.write_text(json.dumps(pend, ensure_ascii=False))
            _bg("retry")
        return
    if uploads_24h() >= per_day() or len(_review()) >= per_day():   # не копим непросмотренные ролики
        return
    runs = json.loads(RUNS_F.read_text()) if RUNS_F.exists() else []
    today = time.strftime("%F")
    if len([r for r in runs if r.startswith(today)]) >= per_day():
        return
    if runs and time.time() - time.mktime(time.strptime(runs[-1], "%Y-%m-%d %H:%M:%S")) < 100 * 60:
        return
    runs = (runs + [time.strftime("%F %T")])[-60:]
    RUNS_F.write_text(json.dumps(runs))
    _bg("auto")


def connect_channel() -> str:
    """Вход во второй канал (бренд-аккаунт) через youtube-mcp login; новое имя канала запоминается."""
    import threading
    import yt_upload

    def names() -> list[str]:
        r = subprocess.run([yt_upload.NODE, str(yt_upload.CLI), "list-accounts", "--json"], capture_output=True, text=True,
                           env=yt_upload.env(), timeout=60)
        try:
            j = json.loads(r.stdout)
            return j.splitlines() if isinstance(j, str) else [x if isinstance(x, str) else x.get("name", "") for x in j]
        except ValueError:
            return re.findall(r'"([^"]+)"', r.stdout)
    before = set(names())

    def bg() -> None:
        subprocess.run([yt_upload.NODE, str(yt_upload.CLI), "login"], env=yt_upload.env(), capture_output=True, timeout=900)
        new = [n for n in names() if n and n not in before and n != yt_upload.MAIN_ACCOUNT]
        if new:
            MEM.mkdir(parents=True, exist_ok=True)
            ACCOUNT_F.write_text(new[0])
            editor.notify(f"Канал истории подключён: {new[0]}")
        else:
            editor.notify("Новый канал не появился. В окне Google выберите канал истории (не My Shop).")
    threading.Thread(target=bg, daemon=True).start()
    return ("Открываю вход Google. Выберите аккаунт, затем КАНАЛ ИСТОРИИ (не My Shop) и разрешите доступ. "
            "Канал запомню сам.")


def brand_avatar() -> str:
    """Аватарка канала истории: OpenAI рисует эмблему → 800x800 → ~/Desktop/History Shorts/avatar.png."""
    from PIL import Image
    d = MEM / "brand"
    d.mkdir(parents=True, exist_ok=True)
    raw = d / f"avatar_raw_{int(time.time())}.png"
    flag = MEM / "openai_images_ok"
    had = flag.exists()
    flag.touch()
    try:
        ok = _openai_image("Round emblem logo for a YouTube history channel called History Shorts: an aged golden laurel wreath "
                           "around a vintage battleship and an ancient Greek helmet, embossed bronze and gold metal, deep navy "
                           "background, strong contrast, clean bold shapes readable at small size, centered, no text, no letters",
                           raw, "9:16")
    finally:
        if not had:
            flag.unlink(missing_ok=True)
    if not ok:
        return "Не получилось нарисовать аватарку (OpenAI отказал)."
    im = Image.open(raw).convert("RGB")
    w, h = im.size
    s_ = min(w, h)
    im = im.crop(((w - s_) // 2, (h - s_) // 2, (w - s_) // 2 + s_, (h - s_) // 2 + s_)).resize((800, 800), Image.LANCZOS)
    out = Path.home() / "Desktop" / "History Shorts"
    out.mkdir(parents=True, exist_ok=True)
    im.save(out / "avatar.png")
    im.save(d / "avatar_800.png")
    return "Аватарка готова: Рабочий стол → History Shorts → avatar.png"


# ---------- вход из чата ----------
# ---------- 03.12: одна фраза — весь цикл («найди 5 лучших историй, сделай ролики и поставь на YouTube») ----------
BATCH_F = MEM / "batch.json"
_NUMW = {"один": 1, "одну": 1, "одна": 1, "две": 2, "два": 2, "двух": 2, "пару": 2, "три": 3, "трёх": 3, "трех": 3, "тройку": 3,
         "четыре": 4, "пять": 5, "пяток": 5, "пятёрку": 5, "пятерку": 5, "шесть": 6, "семь": 7, "восемь": 8, "девять": 9,
         "десять": 10, "десяток": 10}
_B_FIND = re.compile(r"найд\w+|найт\w+|подбер\w+|подыщ\w+|поищ\w+|придум\w+|предлож\w+|выбер\w+|nayd\w+|podber\w+", re.I)
_B_SUBJ = re.compile(r"истори[ийюя]\b|историю\b|тем[ыу]?\b[^.!?]{0,30}истори|иде[ийюя]\b[^.!?]{0,40}истори|istori\w*", re.I)
_B_QUAL = re.compile(r"бомб\w+|вирусн\w+|лучш\w+|интересн\w+|сильн\w+|топ\w*|крут\w+|залет\w+|нов\w+|в\s+фоне|для\s+канал\w*|"
                     r"канал\w*|ролик\w*|шортс\w*|видео|youtube|ютуб\w*|ютюб\w*|\d+", re.I)
_B_NOT = re.compile(r"браузер|чат[аеу]?\b|поиск[аеу]?\b|звонк|покуп|болезн|сообщен|safari|chrome|хром|git|команд|"
                    r"переписк|заказ|платеж|платёж|версий|файл|расскажи", re.I)
_B_MAKE = re.compile(r"(сдела\w+|смонтир\w+|собер\w+|сним\w+|созда\w+|запил\w+|sdela\w+)[^.!?]{0,40}(ролик\w*|шортс\w*|видео|rolik\w*)|"
                     r"(ролик\w*|шортс\w*|видео)[^.!?]{0,20}(сдела\w+|смонтир\w+|собер\w+)", re.I)
_B_UP = re.compile(r"(выло[жш]\w+|выклад\w+|постав\w+|зале[йи]\w*|загруз\w+|опублику\w+|закин\w+)[^.!?]{0,40}(youtube|ютуб\w*|ютюб\w*|канал\w*)|"
                   r"на\s+(youtube|ютуб\w*|ютюб\w*)", re.I)


def batch_parse(text: str) -> dict | None:
    """Фраза про «найди N историй (+ сделай ролики, + выложи)» → {"n": 1..10, "make": bool, "upload": bool}; иначе None."""
    low = (text or "").lower().replace("ё", "е")
    if not _B_FIND.search(low) or not _B_SUBJ.search(low) or _B_NOT.search(low):
        return None
    mk, up = bool(_B_MAKE.search(low)), bool(_B_UP.search(low))
    if not (mk or up or _B_QUAL.search(low)):
        return None
    n = None
    m = re.search(r"(?<![\w.,])(\d{1,2})(?![\w.,:]*\d)", low)
    if m:
        n = int(m.group(1))
    else:
        n = next((v for w in re.findall(r"[а-я]+", low) if (v := _NUMW.get(w))), None)
    return {"n": max(1, min(10, n or 5)), "make": mk or up, "upload": up or (mk and not style().get("approve", True))}


def pick_topics(n: int) -> list[dict]:
    """n самых сильных тем из очереди канала (очередь сама пополняется из Википедии): [{"topic": …, "ru": короткое имя вслух}]."""
    q = queue()
    pool = [t for t in q["queue"] if t not in q["done"]]
    if len(pool) < n:                       # в очереди мало — добрать свежих
        q["queue"] = []
        QUEUE_F.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
        pool += [t for t in queue()["queue"] if t not in pool]
    if not pool:
        return []
    best: list[dict] = []
    try:
        raw = brain(f"From this list pick the {n} strongest topics for viral YouTube Shorts about history (shocking hook, "
                    "clear story, strong visuals), best first. Return ONLY a JSON array of objects "
                    '{"i": <index in the list>, "ru": "<short Russian name of the topic, 3-6 words>"}.\n'
                    + "\n".join(f"{i}. {t}" for i, t in enumerate(pool)), max_tokens=700)
        for o in parse_json(raw):
            i = int(o["i"])
            if 0 <= i < len(pool) and pool[i] not in [b["topic"] for b in best]:
                best.append({"topic": pool[i], "ru": str(o.get("ru") or pool[i])[:70]})
    except Exception:  # noqa: BLE001 — мозг не ответил: первые по очереди
        pass
    for t in pool:
        if len(best) >= n:
            break
        if t not in [b["topic"] for b in best]:
            best.append({"topic": t, "ru": t[:70]})
    return best[:n]


def _plural(n: int, one: str, few: str, many: str) -> str:
    return one if n % 10 == 1 and n % 100 != 11 else few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many


_CNT = ["ноль", "одну", "две", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять", "десять"]


def room_today() -> int:
    """Сколько роликов YouTube ещё примет сегодня (дневной лимит канала минус уже выложенные и ждущие выкладки)."""
    return max(0, per_day() - uploads_24h() - len(_pend_load()["dirs"]))


def _names(tp: list[dict]) -> str:
    return "; ".join(f"{k + 1}) {b['ru']}" for k, b in enumerate(tp))


def batch_start(tp: list[dict], upload_it: bool = True) -> str:
    """Запустить цикл в фоне и вернуть короткий ответ голосом."""
    n = len(tp)
    MEM.mkdir(parents=True, exist_ok=True)
    BATCH_F.write_text(json.dumps({"topics": tp, "upload": upload_it, "t": time.time()}, ensure_ascii=False, indent=1), encoding="utf-8")
    _bg("batch")
    head = f"Нашёл {_CNT[n]} {_plural(n, 'тему', 'темы', 'тем')}: {_names(tp)}. Делаю ролики в фоне"
    if not upload_it:
        return head + ", скажу, когда будут готовы."
    room = room_today()
    if room >= n:
        return head + ", скажу, когда выложу."
    if room == 0:
        return head + f". Дневной лимит выкладки YouTube на сегодня исчерпан, поэтому все {n} встанут в очередь на завтра. Скажу, когда закончу."
    return head + (f". Сегодня YouTube примет ещё {room}, остальные {n - room} поставлю в очередь на завтра. Скажу, когда выложу.")


def _publish(folder: Path, title: str) -> tuple[str, str]:
    """Готовый ролик → канал. Итог: ("up", ссылка) | ("queued", причина) | ("fail", что не так)."""
    if uploads_24h() + len(_pend_load()["dirs"]) >= per_day():
        _pend(folder)
        return "queued", "дневной лимит"
    slot = next_slot()
    url = upload(folder, publish_at=slot)
    if url.startswith("http"):
        return "up", url
    _free_slot(slot)
    if _limited(url):
        _pend(folder)
        return "queued", "лимит YouTube"
    return "fail", url


def say_later(text: str) -> None:
    """Сказать голосом, как только Альтрон свободен (через напоминания — они переживают перезапуск)."""
    try:
        import skills
        with skills._locked():
            items = skills._load()
            items.append({"at": time.time(), "text": text})
            skills._save(items)
    except Exception as e:  # noqa: BLE001
        log(f"голосовое уведомление не поставилось: {str(e)[:80]}")


def batch_run(job: dict, make_fn=None, publish_fn=None, tell=None) -> str:
    """Весь цикл по списку тем: ролик → проверка качества → выкладка (или очередь на завтра). Возвращает итог одной фразой."""
    make_fn, publish_fn = make_fn or make, publish_fn or _publish
    up, queued, ready, bad = [], [], [], []
    for b in job.get("topics", []):
        topic = b["topic"]
        try:
            q = json.loads(QUEUE_F.read_text(encoding="utf-8")) if QUEUE_F.exists() else {"queue": [], "done": []}
            if topic in q["queue"]:
                q["queue"].remove(topic)
            if topic not in q["done"]:
                q["done"].append(topic)
            QUEUE_F.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
            r = make_fn(topic)
            if not r["qc"]["ok"]:
                bad.append(b["ru"])
                log(f"пачка: «{topic}» собран с замечаниями {r['qc'].get('problems')} — не выкладываю")
                continue
            if not job.get("upload", True):
                ready.append(b["ru"])
                continue
            kind, info = publish_fn(Path(r["video"]).parent, r.get("title", topic))
            log(f"пачка: «{topic}» → {kind} {info}")
            (up if kind == "up" else queued if kind == "queued" else bad).append(b["ru"])
        except Exception as e:  # noqa: BLE001 — один ролик не получился: остальные делаем
            bad.append(b["ru"])
            log(f"пачка: «{topic}» не получился: {str(e)[:200]}")
    n = len(job.get("topics", []))
    parts = []
    if up:
        parts.append(f"выложил {len(up)} из {n}")
    if ready:
        parts.append(f"готово {len(ready)} из {n}, не выкладывал")
    if queued:
        parts.append(f"{len(queued)} в очереди на завтра из-за дневного лимита YouTube, выложу сам")
    if bad:
        parts.append(f"{len(bad)} не получилось: {', '.join(bad)[:120]}")
    msg = "Ролики про историю: " + ("; ".join(parts) if parts else "тем не было") + "."
    (tell or say_later)(msg)
    return msg


def batch_command(text: str) -> str | None:
    """«найди 5 лучших бомбезных историй, сделай ролики и поставь на YouTube» → темы, фоновые ролики, выкладка.
    «найди интересные истории» → только темы и вопрос «сделать?»; «да» в течение 5 минут запускает цикл."""
    low = (text or "").lower().strip(" .!?,")
    pend = state_pending.get("batch")
    if pend and time.time() - pend["t"] < 300:
        if re.fullmatch(r"(да|da|ha|yes|давай|делай|сделай|запускай|да,? делай|да,? давай)", low):
            state_pending.pop("batch")
            return batch_start(pend["topics"], True)
        if re.fullmatch(r"(нет|не надо|отмена|yoq|no)", low):
            state_pending.pop("batch")
            return "Хорошо, ролики не делаю."
    job = batch_parse(text)
    if not job:
        return None
    tp = pick_topics(job["n"])
    if not tp:
        return "Сейчас не получилось подобрать темы: источники не ответили. Попробуйте через пару минут."
    if job["make"]:
        return batch_start(tp, job["upload"])
    state_pending["batch"] = {"topics": tp, "t": time.time()}
    n = len(tp)
    return (f"Нашёл {_CNT[n]} {_plural(n, 'тему', 'темы', 'тем')} для канала истории: {_names(tp)}. "
            "Сделать ролики и выложить на YouTube? Скажите «да».")


def selftest_batch() -> bool:
    """Проверка цикла без мозга, рендера и выкладки: всё настоящее подменено, файлы — во временной папке."""
    import tempfile
    g = globals()
    keep = {k: g[k] for k in ("QUEUE_F", "BATCH_F", "PENDING_F", "SLOTS_F", "pick_topics", "_bg", "uploads_24h", "per_day",
                              "upload", "next_slot", "say_later")}
    tmp = Path(tempfile.mkdtemp(prefix="hist-batch-"))
    started, said, made, uploaded = [], [], [], []
    try:
        g.update(QUEUE_F=tmp / "topics.json", BATCH_F=tmp / "batch.json", PENDING_F=tmp / "pend.json", SLOTS_F=tmp / "slots.json",
                 pick_topics=lambda n: [{"topic": f"Topic {i}", "ru": f"тема {i}"} for i in range(n)],
                 _bg=lambda *a: started.append(a), uploads_24h=lambda: 3 + len(uploaded), per_day=lambda: 5,
                 upload=lambda folder, privacy="private", publish_at=None: uploaded.append(folder) or "https://youtu.be/AAAAAAAAAAA",
                 next_slot=lambda: "2026-12-04T15:00:00Z", say_later=said.append)
        p1 = batch_parse("Найди 5 лучших бомбезных историй, сделай ролики и поставь на YouTube")
        p2 = batch_parse("найди три интересные истории")
        ok = (p1 == {"n": 5, "make": True, "upload": True} and p2 is not None and p2["n"] == 3 and not p2["make"]
              and batch_parse("найди 25 историй для канала")["n"] == 10
              and batch_parse("найди историю браузера") is None and batch_parse("расскажи историю про кота") is None
              and batch_parse("найди файл отчёта") is None)
        r = batch_command("Альтрон, найди 4 лучших бомбезных истории, сделай ролики и поставь на YouTube")
        job = json.loads(g["BATCH_F"].read_text(encoding="utf-8"))
        ok = ok and started == [("batch",)] and len(job["topics"]) == 4 and r.startswith("Нашёл четыре темы") \
            and "очередь на завтра" in r and "/" not in r

        def fake_make(topic: str) -> dict:
            d = tmp / slug(topic)
            d.mkdir(exist_ok=True)
            made.append(topic)
            return {"video": str(d / "final.mp4"), "title": topic, "qc": {"ok": topic != "Topic 3", "problems": ["тест"]}}
        msg = batch_run(job, make_fn=fake_make)
        ok = ok and len(made) == 4 and len(uploaded) == 2 and len(_pend_load()["dirs"]) == 1 \
            and "выложил 2 из 4" in msg and "1 в очереди на завтра" in msg and "1 не получилось" in msg and said == [msg]
        r2 = batch_command("в фоне сам найди интересные истории")
        ok = ok and r2.startswith("Нашёл пять тем") and len(started) == 1
        r3 = batch_command("да")
        return bool(ok and len(started) == 2 and r3.startswith("Нашёл пять тем") and batch_command("да") is None)
    finally:
        g.update(keep)
        state_pending.pop("batch", None)


URL = re.compile(r"https?://\S+")
state_pending: dict = {}


def _bg(*args: str) -> None:
    lg = ROOT / "logs" / "history.log"
    lg.parent.mkdir(exist_ok=True)
    with lg.open("a", encoding="utf-8") as fh:
        subprocess.Popen(["nice", "-n", "10", sys.executable, "-u", str(Path(__file__)), *args, "--notify"],
                         stdout=fh, stderr=subprocess.STDOUT, cwd=str(ROOT), start_new_session=True)


def short_ask(t: str) -> bool:
    """03.12: перехват ролика — только короткая понятная просьба. Длинное поручение (пути, «Задача: 1) … 2) …»,
    ссылки на папки *_motion/) — не тема ролика, а работа для агента."""
    return (len(t) <= 220 and "\n" not in t.strip() and len(t.split()) <= 30
            and not re.search(r"(?:^|\s)[~.]?/\w|\.py\b|\.json\b|\.txt\b|--\w|\b\d\)\s|задача\s*:", t, re.I))


_HIST_HINT = re.compile(r"истори|\b1\d{3}\b|\b20[0-2]\d\b|войн|битв|сражен|танк|линкор|корабл|крейсер|подлод|самол[её]т|"
                        r"истребител|бомбардир|импер|цар[ья]|корол|катастроф|крушени|теракт|атак|революц|загадк|тайн|"
                        r"\d{1,2}\s+(январ|феврал|март|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр)", re.I)
_NOT_HIST = re.compile(r"телефон|смартфон|iphone|айфон|samsung|самсунг|xiaomi|phone\s*arena|обзор|распаков|рилс|reels|инстаграм|"
                       r"из\s+папк|смонтируй|монтаж|капкат|capcut|магазин|товар|реклам", re.I)


def video_ask(t: str) -> str | None:
    """«Сделай ролик про 11 сентября… надо уложиться в шортс» → тема для канала истории (а не агент «сделай сам»)."""
    low = t.lower().replace("ё", "е")
    if not short_ask(t) or _NOT_HIST.search(low):
        return None
    m = re.search(r"(?:сделай|сними|смонтируй|создай|запили|собери|подготовь)\w*\s+(?:мне\s+)?(?:нов\w+\s+)?(?:исторический\s+)?"
                  r"(?:ролик|шортс\w*|шорц\w*|шорт\w*|видео)\w*\s+(?:про|о|об|на\s+тему)\s+(.{3,})", t, re.I)
    if not m:
        return None
    shorts = re.search(r"шорт|шорц|shorts|ютуб|youtube|канал", low)
    if not (shorts or _HIST_HINT.search(m.group(1))):
        return None
    topic = re.split(r"[.!?]\s|\.$|\s+(?:ну,?\s+)?(?:надо|нужно|чтобы|уложи)", m.group(1).strip())[0]
    topic = re.sub(r"\s+(?:в|для)\s+(?:шортс\w*|шорц\w*|шорт\w*|ютуб\w*|youtube)\b.*$", "", topic, flags=re.I).strip(" ,.:«»\"")
    return topic if 3 <= len(topic) <= 120 else None


def en_topic(topic: str) -> str:
    """Тема по-русски → короткая английская тема для англоязычного канала (дешёвая модель)."""
    if not re.search(r"[А-Яа-яЁё]", topic) or style().get("lang") != "en":
        return topic
    try:
        out = brain("Turn this video request into one concise English YouTube Shorts topic about history "
                    "(format 'Event or Name (year): short hook', max 90 chars). Return only the topic.\n\n" + topic,
                    max_tokens=80, chain="story_check").strip().strip('"«»').splitlines()[0]
        return out[:110] if len(out) > 5 and not re.search(r"[А-Яа-яЁё]", out) else topic
    except Exception:  # noqa: BLE001
        return topic


def quick(text: str) -> str | None:
    """Раньше роутера и агента: видеокарта и короткая просьба «сделай ролик/шортс про <история>»."""
    t = (text or "").strip()
    t = re.sub(r"^(привет,?\s*)?(альтрон|altron)[,!\s]*", "", t, flags=re.I)
    try:   # 05.12: агент роста канала (отчёт / анализ) — раньше видеокарты
        import yt_growth
        r = yt_growth.command(t)
        if r:
            return r
    except Exception as e:  # noqa: BLE001
        log(f"рост: {str(e)[:120]}")
    try:
        import videomap
        r = videomap.command(t)
        if r:
            return r
    except Exception as e:  # noqa: BLE001
        log(f"видеокарта: {str(e)[:120]}")
    topic = video_ask(t)
    if topic:
        _bg("make", topic)
        return (f"Делаю шортс для канала истории про «{topic}»: сценарий по фактам → озвучка → настоящие фото из архивов (для техники — 3D-модель) → "
                "монтаж и субтитры. Минут 10–15, сообщу. Выкладывать сам не буду, пока не скажете.")
    return None


def command(text: str) -> str | None:
    t = (text or "").strip()
    low = t.lower()
    rq = quick(t)
    if rq:
        return rq
    rb = batch_command(re.sub(r"^(привет,?\s*)?(альтрон|altron)[,!\s]*", "", t, flags=re.I))
    if rb:
        return rb
    u = URL.search(t)
    if u and re.search(r"пример|стил|образец|как\s+у|в\s+таком\s+стиле|primer|stil", low) and re.search(r"истори|istor|пример|primer", low):
        _bg("style", *URL.findall(t))
        return "Разбираю ролик-пример: темп, длину кадров, скорость речи и манеру рассказа. Минут 5–10 — сообщу."
    if re.search(r"(сделай|нарисуй|создай)\s+(нов\w+\s+)?аватар\w*", low) and re.search(r"истори|канал", low):
        return brand_avatar()
    if re.search(r"(подключи|привяжи|войди\s+в)\s+(второй\s+)?канал\s+(истори|про\s+истори)", low):
        return connect_channel()
    if re.search(r"(включи|запусти)\s+автопилот\s+(истори|канала\s+истори)", low):
        MEM.mkdir(parents=True, exist_ok=True)
        AUTO_FLAG.touch()
        acc = ACCOUNT_F.read_text().strip() if ACCOUNT_F.exists() else ""
        return (f"Автопилот истории включён: {per_day()} шортсов в день на английском, сам делаю и загружаю на канал "
                f"{acc or '(сначала скажите «подключи канал истории»)'}; публикация в 18/20/22/00/02 по Ташкенту, "
                "до этого ролики приватные — можно проверить. Выключить: «выключи автопилот истории».")
    m3 = re.search(r"(выложи|выкладывай|одобр\w*|пропусти|убери)\s+(все\s+)?(ролик\w*|шортс\w*)\s+(про\s+)?истори\w*(\s+(\d+))?", low)
    if m3 and (_review() or not m3.group(1).startswith("выложи") or re.match(r"(ролики|шортсы)", m3.group(3))):
        n = int(m3.group(6)) if m3.group(6) else None
        return skip_reviewed(n) if m3.group(1) in ("пропусти", "убери") else publish_reviewed(n)
    if re.search(r"(ролик\w*|шортс\w*)\s+(истори\w*\s+)?на\s+проверк", low):
        lst = _review()
        return ("На проверке: " + "; ".join(f"{k + 1}. {json.loads((Path(d) / 'script.json').read_text(encoding='utf-8')).get('title', '')}"
                                           for k, d in enumerate(lst))) if lst else "Роликов на проверке нет."
    if re.search(r"(выключи|останови)\s+автопилот\s+(истори|канала\s+истори)", low):
        AUTO_FLAG.unlink(missing_ok=True)
        return "Автопилот истории выключен."
    m2 = re.search(r"(выложи|опубликуй|загрузи)\s+(последн\w+\s+)?(ролик|шортс\w*)\s+(про\s+)?истори\w*", low)
    if m2:
        dirs = sorted([p for p in OUT.glob("*") if (p / "script.json").exists() and not (p / "uploaded.txt").exists()
                       and "upload" in (p / "script.json").read_text(encoding="utf-8")], key=lambda p: p.stat().st_mtime)
        if not dirs:
            return "Нет готовых невыложенных роликов про историю."
        state_pending.update({"dir": str(dirs[-1]), "t": time.time()})
        return f"Выложить «{dirs[-1].name}» на канал истории (публично в 20:00 Ташкента)? Скажите «да» или «нет»."
    if state_pending.get("dir") and time.time() - state_pending.get("t", 0) < 300 and re.fullmatch(r"\s*(да|da|ha|yes)[\s.!]*", low):
        d = Path(state_pending.pop("dir"))
        url = upload(d, publish_at=next_slot())
        return f"Загружено: {url}" if url.startswith("http") else url
    mv = re.search(r"(?:стиль|визуал)\s+(?:для\s+)?истори\w*\s*[:—-]?\s*(моушн|motion|инфограф\w*|фото|картинк\w*|обычн\w*|авто\w*|сам\w*)", low)
    if mv:
        vis = ("photo" if re.match(r"фото|картинк|обычн", mv.group(1)) else
               "auto" if re.match(r"авто|сам", mv.group(1)) else "motion")
        s = style()
        s["visual"] = vis
        STYLE_F.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        return {"motion": "Стиль канала истории: моушн-графика (3D-модель, инфографика, выноски) для всех тем.",
                "auto": "Стиль канала истории: сам выбираю по теме — техника (корабли, самолёты, танки, подлодки) → моушн "
                        "с 3D-моделью; войны, события, люди, спорт → обычный фото-стиль.",
                "photo": "Стиль канала истории: обычный (фото и иллюстрации)."}[vis]
    if (short_ask(t) and re.search(r"(?<![\w/])(моушн|motion|инфографик)\w*(?![\w/.])", low)
            and re.search(r"шортс|шорт|ролик|видео|сделай|сними", low)):
        mt = re.search(r"(?:[:—]|\s-\s)\s*(.{3,})$", t) or re.search(r"\b(?:про|о|об|about)\s+(?!истори)(.{3,})$", t, re.I)
        if mt:
            topic = mt.group(1).strip(" .:«»\"")
            _bg("make", topic, "--motion")
            return (f"Делаю моушн-шортс про «{topic}»: сценарий → озвучка → 3D-модель и инфографика → звук и субтитры. "
                    f"Обычно 5–15 минут; готовое будет в videos/history/{slug(topic)}_motion/ — сообщу.")
    if re.search(r"^(темы|идеи)\s+(для\s+)?(истори|исторического)", low):
        return topics()
    if re.search(r"^стиль\s+истори", low):
        s = style()
        return (f"Канал про историю: язык {s['lang']}, формат {s['fmt']}, ~{s.get('seconds', 60)} с, {s['wpm']} слов/мин, "
                f"визуал: {({'motion': 'моушн-графика', 'auto': 'по теме (техника → моушн, события → фото)'}).get(s.get('visual'), 'фото')}, "
                f"кадр ~{s['shot']} с" + (f", пример: {s.get('ref_title')}" if s.get("ref_title") else ", примера ещё нет")
                + f".\nМанера:\n{s['notes']}")
    m = re.search(r"(?:(?:шортс\w*|шорт\w*)\s+(?:про|по)\s+истори\w*|ролик\s+(?:про|по)\s+истори\w*|истори[яю]|исторический\s+ролик|видео\s+(?:про|по)\s+истори\w*)"
                  r"\s*(?:про|о|об|:|—|-)?\s*(.{3,})", t, re.I)
    if m and short_ask(t) and len(m.group(1)) <= 120 and re.search(r"сделай|сними|сделать|ролик|видео|шортс|^истори", low):
        topic = m.group(1).strip(" .:«»\"")
        _bg("make", topic)
        s = style()
        return (f"Делаю ролик про «{topic}»: сценарий → озвучка → картинки → монтаж (~{s.get('seconds', 60)} с, {s['fmt']}). "
                f"Обычно 5–30 минут; готовое будет в videos/history/{slug(topic)}/ — сообщу.")
    return None


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, arg = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else "")
    try:
        if cmd == "make":
            r = make(arg, "story" if "--story" in sys.argv else "motion" if "--motion" in sys.argv else None,
                     engine="unreal" if "--unreal" in sys.argv else "blender" if "--blender" in sys.argv else None)
            msg = f"Ролик про историю готов: {r['title']} ({r['minutes']} мин)" + ("" if r["qc"]["ok"] else " — есть замечания")
        elif cmd == "style":
            s = analyze([a for a in sys.argv[2:] if not a.startswith("--")])
            msg = f"Стиль взят из примеров: {s['wpm']} слов/мин, кадр ~{s['shot']} с, ~{s['seconds']} с, {s['fmt']}"
        elif cmd == "auto":
            msg = auto_once()
        elif cmd == "retry":
            msg = retry_pending()
        elif cmd == "batch":
            msg = batch_run(json.loads(BATCH_F.read_text(encoding="utf-8")))
        elif cmd == "topics":
            msg = topics()
        else:
            sys.exit(__doc__)
        log(msg)
        if "--notify" in sys.argv:
            editor.notify(msg[:200])
    except Exception as e:  # noqa: BLE001
        log(f"ошибка: {e}")
        if "--notify" in sys.argv:
            editor.notify(f"Ролик про историю не получился: {e}"[:200])
        sys.exit(1)

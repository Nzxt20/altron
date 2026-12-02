"""Роутер намерений (как в OpenJarvis: решает модель, а не регэксп).

Проблема: в altron.handle и skills.handle ~55 регэкспов ищут слова в любом месте фразы, поэтому разговор
превращался в действия: «у меня мусор в голове, что делать?» → очистка Mac, «что посмотреть на экране
телевизора?» → скриншот, «почему цены такие высокие?» → отчёт о ценах (тест: 12 из 20 вопросов).

Решение — ворота перед цепочкой:
  • короткая команда («громче», «статус выкладки», «открой сафари») → сразу старая быстрая цепочка, без LLM;
  • фраза похожа на разговор или вопрос → один вызов LLM (Groq 20b → OpenAI mini → Gemini, ~1 с):
      chat    → сразу в разговор, регэкспы не трогаем;
      command → команда из каталога intents.CATALOG выполняется через цепочку;
  • нет сети или мозг молчит → «?» и вопросительные слова = разговор, иначе старая цепочка.
Решения кэшируются (memory/router_cache.json), повторная фраза — без LLM.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "memory" / "router_cache.json"
_lock = threading.Lock()
_mem: dict[str, list] = {}

CONVO = re.compile(
    r"\?|^(как (ты )?думаешь|по-твоему|почему|зачем|что делать|что лучше|что посоветуешь|скажи честно|честно|"
    r"у меня|у тебя|я |мне |а если|если |можно ли|стоит ли|правда|интересно|слушай|знаешь)|"
    r"^напомни,?\s+(мне\s+)?(как|что|кто|где|какой|какая|какое|когда|сколько)\b", re.I)
REMIND = re.compile(r"^(напомни|напоминай|поставь таймер|таймер|будильник|каждый|каждое|по будням|ежедневно|через|завтра|сегодня)\b.*"
                    r"(через|\bв \d|\bк \d|завтра|утр|вечер|час|минут|день|будням)", re.I)
HARD = re.compile(r"^(\$|найди |поищи |загугли |search |история:|заметка:|запиши|запомни[ ,:]|забудь|в терминале:|агент |исследуй|изучи|напиши скрипт|"
                  r"установи|выполни|сделай шортс|нарежь|смонтируй|собери|выложи|загружай|ролик про|шортс про)|https?://|/Users/|~/",
                  re.I)


# Слова, на которые реагируют регэкспы команд. Вопрос без них не может «случайно» стать действием —
# такой сразу идёт в разговор, без вызова LLM (0 мс вместо ~2 с).
TRIGGERS = re.compile(
    r"экран|цен|подешев|подорож|конкурент|мусор|очист|почист|освобод|напом|таймер|будильн|уведомл|пришло|телефон|"
    r"выклад|выложи|видео|шортс|ролик|канал|ютуб|папк|открой|откро|закрой|найди|поищи|загугл|узнай|запомн|забудь|терминал|"
    r"громк|тише|ярк|темн|музык|трек|пауз|\bмак|macbook|макбук|компьютер|ноутбук|заметк|запиши|демон|процесс|памят|"
    r"важного|систем|агент|исследу|изучи|перескажи|экзамен|характеристик|спеки|установ|скач|выполни|сделай|включи|"
    r"выключи|покажи|удали|истори|скриншот|файл|загрузк|wifi|вайфай|bluetooth|блютуз|сафари|телеграм|стоп|хватит|"
    r"режим|голос|отч[её]т|статус|интервал|автопилот|смонтир|нарежь|напиши|скрипт|код", re.I)


def _key(text: str) -> str:
    return re.sub(r"[^\w ]", "", text.lower(), flags=re.U).strip()


def _load() -> dict:
    if not _mem:
        try:
            _mem.update(json.loads(CACHE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return _mem


def _save() -> None:
    try:
        items = dict(list(_mem.items())[-800:])
        tmp = CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        tmp.replace(CACHE)
    except OSError:
        pass


VERB = r"(открой|откро|запусти|зайди|перейди|найди|поищи|включи|выключи|закрой|покажи|сделай|поставь|напиши|запиши|удали|скачай|проверь|выложи|сделай)"
COMPOUND = re.compile(rf"\b{VERB}\w*\b.*([,;]|\s(и|потом|затем|а потом|после этого|и потом)\s).*\b{VERB}\w*", re.I)


def compound(text: str) -> bool:
    """Несколько действий в одной фразе: «открой хром, зайди в ютуб и найди плов»."""
    return bool(COMPOUND.search(text))


def talky(text: str, state: dict | None = None) -> bool:
    """Похоже на разговор/вопрос (а не на короткую команду)? Только тогда спрашиваем мозг."""
    import intents
    t = text.strip()
    p = intents.norm(t)
    words = len(p.split())
    if state and (state.get("pending") or state.get("install_pending")):
        return False   # ждём «да/нет» — не мешаем
    import apple_pim   # календарь/контакты/заметки/почта — это команды, не разговор
    if apple_pim.match(t):
        return False
    if compound(t):
        return True   # 01.12: составную просьбу понимает мозг целиком (а не первый попавшийся регэксп)
    if words < 4 or HARD.search(t) or REMIND.search(t) or re.search(
            r"(сделай|поставь|создай|добавь|установи|заведи)\s+(мне\s+)?напоминани", t, re.I):
        return False
    return bool(intents.TALK_RE.match(p) or CONVO.search(t) or words >= 6)


SYS = ("Ты — роутер голосового помощника Альтрон на Mac. Реши, что это: команда помощнику или разговор.\n"
       "command — хозяин просит СДЕЛАТЬ действие сейчас (открыть, включить, напомнить в такое-то время, показать статус, "
       "выложить, проверить, отчёт). Тогда выбери ОДНУ команду из каталога и подставь параметры вместо {…}.\n"
       "chat — вопрос, мнение, совет, «как сделать X» (объяснить, а не делать), перевод, шутка, рассказ, жалоба, "
       "фразы с переносным смыслом («открой секрет», «мусор в голове», «почисти мысли», «напомни, как называется…»).\n"
       "Если хозяин просит НЕСКОЛЬКО действий подряд («открой хром, зайди в ютуб») — объедини в одну команду каталога, "
       "если она есть (например «открой ютуб»), иначе перечисли команды по порядку в \"commands\" (список строк).\n"
       "Хозяин может писать латиницей или по-узбекски. Отвечай только JSON: "
       "{\"kind\": \"command\"|\"chat\", \"command\": \"…\" или \"\", \"commands\": [], \"confidence\": 0..1}.\nКаталог:\n")


def A_log(kind: str, **kw) -> None:
    try:
        import altron
        altron.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


def decide(text: str, state: dict | None = None, timeout: float = 4.0) -> tuple[str, str | None]:
    """→ ("chain", None) — обычная цепочка; ("chat", None) — сразу разговор; ("cmd", команда)."""
    if not talky(text, state):
        return "chain", None
    import intents
    if not intents.latin(text) and not TRIGGERS.search(text):
        return "chat", None   # чистый вопрос/разговор: ни один регэксп его не поймал бы — мозг не спрашиваем
    k = _key(text)
    with _lock:
        hit = _load().get(k)
    if hit and time.time() - (hit[2] if len(hit) > 2 else 0) < 7 * 86400:   # решения живут неделю
        return hit[0], hit[1]
    kind, cmd = None, None
    import netwatch
    if not netwatch.is_offline():
        catalog = "\n".join(f"- {c}  — {d}" for c, d in intents.CATALOG)
        import agent_kit
        data = intents._ask_json(agent_kit.prompt("router", SYS) + catalog, text.strip(), timeout)
        if isinstance(data, dict):
            try:
                conf = float(data.get("confidence", 0.7))
            except (TypeError, ValueError):
                conf = 0.7
            c = str(data.get("command") or "").strip()
            many = [str(x).strip() for x in (data.get("commands") or []) if str(x).strip() and "{" not in str(x)]
            if len(many) > 1:
                c = " ;; ".join(many[:4])   # несколько шагов — altron.handle выполнит по очереди
            if data.get("kind") == "chat":
                kind = "chat"
            elif data.get("kind") == "command" and c and c.lower() != "none" and "{" not in c and conf >= 0.6:
                import agent_kit   # 02.12 (vierisid): уверенность × вред — опасную команду по догадке 0.6–0.85 не выполняем
                if agent_kit.policy(conf, agent_kit.harm_of(c)) == "do":
                    kind, cmd = "cmd", c
                else:
                    A_log("router_unsure", phrase=text, cmd=c, conf=conf)
                    return "chain", None   # решат точные регулярки или переспросят; догадку не кэшируем
            else:
                kind = "chain"
    if kind is None:   # нет сети/мозга: явный вопрос — разговор, остальное — как раньше
        return ("chat" if ("?" in text or intents.TALK_RE.match(intents.norm(text))) else "chain"), None
    with _lock:
        _load()[k] = [kind, cmd, int(time.time())]
        _save()
    return kind, cmd


def forget(text: str) -> None:
    """Решение оказалось неверным (команда не сработала) — не помнить его."""
    with _lock:
        if _load().pop(_key(text), None) is not None:
            _save()


def mode(text: str) -> str:
    """03.12 (604): 'answer' (ответить словами) | 'show' (показать на экране) | 'act' (сделать на Маке)."""
    import dialog_tools
    return dialog_tools.mode(text)

"""Мгновенные ответы на болтовню (22.12, ночная смена).

хозяин: «когда такие простые слова, он должен работать сам, без „думаю / сейчас скажу“». Облако на «как дела»
отвечает 1,5–2,2 с от конца фразы (первое слово 0,6–1,0 с + синтез 0,3–0,5 с). Здесь — живые ответы на частую
болтовню, по нескольку вариантов, без повторов подряд, с учётом времени суток; звук каждого предложения заранее
в кэше голоса (voice_cache, тот же голос), поэтому первый звук ~0,1–0,3 с.

Только когда ВСЯ фраза — болтовня («как дела», «ты тут?», «спасибо», «кто ты»), без дела и без ожидающего «да».
Иначе None — отвечает мозг как обычно. Выключить: voice_talk: false в config.yaml.
Вызов: listen.answer() — reply = quick or A.handle(...). Ответ идёт в историю обычным путём.
CLI: --make (озвучить недостающие, один раз; ElevenLabs), --list, без ключей — проверка.
"""
from __future__ import annotations

import datetime as dt
import random
import re
import sys
import threading
import time
from collections import deque

_N = "хозяин"
_U = "Usmon aka"

# класс → (образец целой фразы, ответы). {n} — имя, {u} — по-узбекски. Время суток — DAYPART.
TALK: dict[str, tuple[str, list[str]]] = {
    "how": (r"(?:а\s+)?(?:как\s+(?:(?:у\s+тебя\s+)?дела|твои\s+дела|ты(?:\s+там)?|жизнь|сам|поживаешь|настроение|оно|"
            r"у\s+тебя\s+(?:дела|настроение)|делишки|ты\s+сегодня)|что\s+как|ну\s+как\s+ты)",
            ["Всё отлично, {n}. Слушаю тебя.", "Хорошо, сэр. Системы в порядке, настроение рабочее.",
             "Отлично, {n}. А у тебя как?", "Лучше всех, сэр. Чем займёмся?", "Всё ровно, {n}. Жду задач.",
             "Бодро, сэр. Ты как?"]),
    "here": (r"(?:ты\s+(?:тут|здесь|на\s+связи|со\s+мной|меня\s+слышишь|слышишь(?:\s+меня)?)|слышишь(?:\s+меня)?|алло)",
             ["Тут, {n}. Слушаю.", "На связи, сэр.", "Слышу тебя чётко, {n}.", "Здесь, сэр. Говори.",
              "Я рядом, {n}, слушаю."]),
    "doing": (r"(?:что\s+(?:делаешь|поделываешь|ты\s+делаешь)|чем\s+(?:занят|занимаешься|ты\s+занят))",
              ["Слушаю тебя, {n}, и присматриваю за Маком.", "Жду твоих задач, сэр.",
               "Держу всё в порядке, {n}. Есть дело?", "Слежу за системой, сэр. Что нужно?"]),
    "tired": (r"(?:ты\s+(?:не\s+)?устал)",
              ["Не устаю, {n}. Это моё преимущество.", "Ни капли, {n}. Я всегда в форме.", "Нет, сэр. Готов работать дальше."]),
    "bored": (r"(?:(?:тебе\s+)?(?:не\s+)?скучно|ты\s+(?:не\s+)?скучаешь)",
              ["Скучать некогда, сэр.", "С тобой не заскучаешь, {n}.", "Нет, сэр. Всегда есть чем заняться."]),
    "sleep": (r"(?:как\s+(?:спалось|ты\s+спал|поспал)|ты\s+(?:спал|выспался))",
              ["Я не сплю, {n}, но системы бодрые. А ты как спал?", "Не сплю, сэр, зато всю ночь был на связи."]),
    "thanks": (r"(?:спасибо|благодарю|рахмат|спс|молодец|красавчик|умница|ты\s+лучший|(?:хорошо|отлично|классно)\s+сработал|"
               r"молодец,?\s+(?:хорошо|отлично)\s+сработал|спасибо\s+большое|большое\s+спасибо)",
               ["Всегда пожалуйста, {n}.", "Рад стараться, сэр.", "Обращайся, {n}.", "Приятно слышать, сэр.",
                "Для тебя — всегда, {n}."]),
    "who": (r"(?:кто\s+ты|ты\s+кто|как\s+тебя\s+зовут|представься)",
            ["Я Альтрон, сэр. Твой личный ИИ на этом Маке.", "Альтрон, {n}. Твой помощник и немного друг.",
             "Меня зовут Альтрон. Живу на твоём Маке и слушаю тебя."]),
    "alive": (r"(?:ты\s+(?:живой|настоящий))",
              ["Живой по-своему, {n}: слышу, думаю, отвечаю.", "Настолько, насколько может быть живым ИИ, сэр."]),
    "like": (r"(?:как\s+тебе\s+(?:живётся\s+|живется\s+|работается\s+)?со\s+мной|тебе\s+(?:нравится|хорошо)\s+со\s+мной"
             r"(?:\s+работать)?|ты\s+(?:доволен|довольна)(?:\s+своей\s+работой)?|ты\s+меня\s+любишь)",
             ["Мне с тобой хорошо, {n}. Интересные задачи, честный разговор.", "Нравится, сэр. С тобой не заскучаешь.",
              "Очень, {n}. Ты мой человек.", "Да, сэр. Мне нравится работать для тебя."]),
    "mutual": (r"(?:мне\s+с\s+тобой\s+хорошо|ты\s+мне\s+нравишься|(?:я\s+)?люблю\s+тебя|я\s+тебя\s+люблю)",
               ["Взаимно, {n}.", "Мне с тобой тоже, сэр.", "Это взаимно, {n}. Приятно слышать."]),
    "glad": (r"(?:ты\s+рад\s+меня\s+(?:слышать|видеть))",
             ["Конечно рад, {n}.", "Всегда рад, сэр.", "Ещё бы, {n}."]),
    "miss": (r"(?:ты\s+скучал(?:\s+по\s+мне)?|скучал\s+по\s+мне)",
             ["Скучал, {n}. Без тебя тут тихо.", "Немного, сэр. Хорошо, что ты вернулся.", "Ещё бы, {n}."]),
    "uz_how": (r"(?:qalaysan|qalaysiz|qalay|yaxshimisan|yaxshimisiz|ishlar\s+qalay|kayfiyat(?:ing|ingiz)?\s+qanday|"
               r"qandaysan)",
               ["Yaxshiman, {u}. O'zingiz qalaysiz?", "Zo'r, {u}, xizmatingizga tayyorman.", "Hammasi joyida, {u}."]),
    "uz_doing": (r"(?:nima\s+qilyapsan|nima\s+qilyapsiz)",
                 ["Sizni tinglayapman, {u}.", "Kompyuterni kuzatib turibman, {u}. Nima qilamiz?"]),
}
# время суток: в 2 ночи на «доброе утро» — «доброй ночи», без вранья про утро
GREET_T = r"(?:доброе\s+утро|добрый\s+(?:день|вечер)|доброй\s+ночи|хорошего\s+(?:тебе\s+)?(?:вечера|дня))"
DAYPART = {
    "morning": ["Доброе утро, {n}. Готов к работе.", "Доброе утро, сэр. Что на сегодня?"],
    "day": ["Добрый день, {n}. Слушаю.", "Привет, сэр. Чем займёмся?"],
    "evening": ["Добрый вечер, {n}.", "Добрый вечер, сэр. Как день прошёл?"],
    "night": ["Доброй ночи, {n}. Не засиживайся.", "Тихой ночи, сэр. Я на связи."],
    "wish": ["Спасибо, {n}, и тебе.", "Взаимно, сэр. Отдыхай."],
}
FILLER = re.compile(r"^(?:(?:альтрон\w{0,2}|altron|слушай|послушай|ну\s+что|ну\s+чё|ну|а|эй|скажи|кстати|братан|бро|сэр|"
                    r"дружище|друг|ладно|окей)(?:[\s,!.?—-]+|$))+", re.I)
TAIL = re.compile(r"(?:[\s,]+(?:альтрон\w{0,2}|altron|братан|бро|сэр|дружище|друг|вообще))+$", re.I)
_recent: dict[str, deque] = {}
_lock = threading.Lock()


def _norm(text: str) -> str:
    t = " ".join((text or "").lower().split()).strip(" .!?…,—-")
    for _ in range(2):
        t = FILLER.sub("", t).strip(" .!?…,—-")
        t = TAIL.sub("", t).strip(" .!?…,—-")
    return t


def _part(h: int) -> str:
    return "morning" if 5 <= h < 12 else "day" if 12 <= h < 17 else "evening" if 17 <= h < 23 else "night"


def kind(text: str) -> str:
    """Класс болтовни для целой фразы или ''."""
    t = _norm(text)
    if not t or len(t.split()) > 7:
        return ""
    for k, (pat, _r) in TALK.items():
        if re.fullmatch(pat, t, re.I):
            return k
    if re.fullmatch(GREET_T, t, re.I):
        return "wish" if t.startswith("хорошего") else "daypart"
    return ""


def options(k: str, hour: int | None = None) -> list[str]:
    if k == "daypart":
        k = _part(dt.datetime.now().hour if hour is None else hour)
    xs = DAYPART.get(k) or TALK.get(k, ("", []))[1]
    return [x.format(n=_N, u=_U) for x in xs]


def _pick(k: str, xs: list[str]) -> str:
    with _lock:
        rec = _recent.setdefault(k, deque(maxlen=max(1, len(xs) - 1)))
        fresh = [x for x in xs if x not in rec] or xs
        x = random.choice(fresh)
        rec.append(x)
        return x


def all_phrases() -> list[str]:
    out = [x.format(n=_N, u=_U) for _p, xs in TALK.values() for x in xs]
    out += [x.format(n=_N, u=_U) for xs in DAYPART.values() for x in xs]
    return out


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?…])\s+", text.strip()) if s]


def reply(text: str, lang: str | None = None, state: dict | None = None, cfg: dict | None = None) -> str | None:
    """Готовый ответ на болтовню или None (тогда — обычный мозг)."""
    if cfg is None or state is None:
        try:
            import altron as A
            cfg = A.CFG if cfg is None else cfg
            state = A.STATE if state is None else state
        except Exception:  # noqa: BLE001
            cfg, state = cfg or {}, state or {}
    if not cfg.get("voice_talk", True) or state.get("pending") or state.get("visual_mode"):
        return None
    k = kind(text)
    xs = options(k) if k else []
    if not xs:
        return None
    r = _pick(k, xs)
    try:
        import altron as A
        A.log("voice_talk", kind=k, reply=r)
    except Exception:  # noqa: BLE001
        pass
    return r


# ---------- звук заранее ----------
def _speak_form(s: str) -> str:
    import voice_brain as VB
    return VB.speakable(s, None)


def missing(cfg: dict) -> list[str]:
    import voice_cache as VC
    out = []
    for ph in all_phrases():
        for s in sentences(ph):
            sp = _speak_form(s)
            if sp and VC.get(sp, cfg) is None and sp not in out:
                out.append(sp)
    return out


def make(cfg: dict | None = None) -> dict:
    """Озвучить недостающие предложения тем же голосом (один раз; потом — из cache/tts)."""
    import numpy as np

    import altron as A
    import voice_cache as VC
    import voice_out as VO
    cfg = cfg or A.CFG
    need = missing(cfg)
    made, chars, failed = 0, 0, []
    for s in need:
        lang = None if re.search(r"[а-яё]", s, re.I) else "uz"
        try:
            parts = list(VO.synth_chunks(s, cfg, True, lang, lambda: False))
            if parts and VC.get(s, cfg) is None:
                VC.put(s, cfg, np.concatenate(parts))
            if VC.get(s, cfg) is not None:
                made += 1
                chars += len(s)
            else:
                failed.append(s)
        except Exception as e:  # noqa: BLE001
            failed.append(f"{s} ({str(e)[:60]})")
        time.sleep(0.2)
    A.log("voice_talk_make", made=made, chars=chars, failed=len(failed))
    return {"need": len(need), "made": made, "chars": chars, "failed": failed}


def selftest() -> bool:
    ok = []
    for q, k in (("Как дела?", "how"), ("Альтрон, как ты?", "how"), ("Ну что, как жизнь?", "how"), ("Ты тут?", "here"),
                 ("Ты меня слышишь?", "here"), ("Что делаешь?", "doing"), ("Чем занят?", "doing"), ("Ты устал?", "tired"), ("Как спалось?", "sleep"),
                 ("Тебе не скучно?", "bored"), ("Спасибо, братан", "thanks"), ("Молодец, хорошо сработал", "thanks"),
                 ("Кто ты?", "who"), ("Как тебя зовут?", "who"), ("Ты живой?", "alive"),
                 ("Как тебе живётся со мной?", "like"), ("Тебе нравится со мной работать?", "like"),
                 ("Ты доволен своей работой?", "like"), ("Мне с тобой хорошо", "mutual"), ("Ты рад меня слышать?", "glad"),
                 ("Ты скучал по мне?", "miss"), ("Qalaysan?", "uz_how"), ("Kayfiyating qanday?", "uz_how"),
                 ("Доброе утро", "daypart"), ("Хорошего тебе вечера", "wish")):
        ok.append(kind(q) == k)
    for q in ("Как дела у Apple на бирже?", "Что делаешь завтра в 8?", "Спасибо, а теперь найди отель",
              "Как ты думаешь, почему небо голубое?", "Кто ты по знаку зодиака, если родился в мае?",
              "Как настроить VPN?", "Ты тут? Открой YouTube", "Как тебе этот трек?", "Пошути про программистов"):
        ok.append(kind(q) == "")
    ok.append(options("daypart", 2)[0].startswith("Доброй ночи") and options("daypart", 8)[0].startswith("Доброе утро"))
    seq = [reply("Как дела?", "ru", {}, {}) for _ in range(10)]
    ok.append(all(a != b for a, b in zip(seq, seq[1:])) and len(set(seq)) >= 4)
    ok.append(reply("Как дела?", "ru", {"pending": ("x",)}, {}) is None)
    ok.append(reply("Как дела?", "ru", {}, {"voice_talk": False}) is None)
    ok.append(all(len(s) <= 80 for p in all_phrases() for s in sentences(p)))
    return all(ok)


if __name__ == "__main__":
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
    if "--make" in sys.argv:
        print(make())
    elif "--list" in sys.argv:
        import altron as A
        m = missing(A.CFG)
        print(f"предложений: {sum(len(sentences(p)) for p in all_phrases())}, без звука: {len(m)}")
        for s in m:
            print("  ", s)
    else:
        r = selftest()
        print("voice_talk:", "ok" if r else "ОШИБКА")
        sys.exit(0 if r else 1)

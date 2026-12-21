"""Альтрон учится новым действиям на Mac.

Просьба про Mac не подошла ни под одну команду → мозг (Groq gpt-oss-20b, не голосовой 120b) предлагает
короткий AppleScript или безопасную shell-команду → Альтрон говорит, что сделает, и ждёт «да» →
выполняет. «Запомни это» → навык (фраза → скрипт) в memory/mac_skills.jsonl, дальше без мозга.

Опасное не генерируется и не выполняется вообще: удаление, sudo, отправка сообщений/почты, покупки,
пароли и связка ключей, настройки безопасности, загрузка и запуск кода из сети.
"""
from __future__ import annotations

import difflib
import json
import re
import subprocess
import time

import httpx

import altron as A

SKILLS = A.MEM / "mac_skills.jsonl"
MODEL = "openai/gpt-oss-20b"
TRIGGER = re.compile(r"^(сделай|включи|выключи|открой|закрой|покажи|поставь|переключи|нажми|запусти|сверни|разверни|"
                     r"перемести|скрой|спрячь|убери|увеличь|уменьши|измени|смени|очисти буфер|отключи|верни)\b")
MACISH = re.compile(r"(окн|вкладк|экран|приложени|программ|мак|mac|finder|файндер|док|dock|папк|файл|рабочий стол|"
                    r"звук|громк|яркост|клавиатур|подсветк|обои|тем[ауы]|тёмн|светл|режим|буфер|курсор|мыш|трекпад|"
                    r"панел|меню|уведомлен|finder|сафари|safari|хром|chrome|календар|заметк|напоминан|фото|музык)", re.I)
# Запрещено в любом виде (проверяется и у сгенерированного, и у сохранённого навыка)
BLOCK = re.compile(r"\brm\b|rmdir|unlink|sudo|\bsu\b|\b(delete|trash|empty|erase|format|halt|restart|reboot|"
                   r"shutdown|send|deliver|purchase|buy|order|pay|mail|messages|imessage|login|logout|kill\w*)\b|"
                   r"корзин|удал|diskutil|csrutil|spctl|tccutil|security\s|keychain|password|passwd|пароль|launchctl|"
                   r"defaults\s+(write|delete)|log out|отправ|купи|оплат|curl|wget|ssh|scp|\bnc\b|ftp|chmod|chown|"
                   r"mkfs|\bdd\b|crontab|do shell script|telegram|whatsapp|credential|token|>\s*/|"
                   r"\|\s*(sh|bash|zsh|python)", re.I)
SHELL_OK = {"open", "say", "screencapture", "shortcuts", "pmset", "caffeinate", "mdfind", "ls", "date",
            "osascript", "networksetup", "pbcopy", "pbpaste"}
PROMPT = """Ты помощник, который управляет macOS (Sonoma и новее) на MacBook хозяина.
Хозяин просит: «{ask}».
Предложи ОДНО короткое действие. Ответь ТОЛЬКО JSON:
{{"say": "что сделаю, 3–8 слов по-русски", "kind": "applescript" или "shell", "script": "код"}}
или, если нельзя/опасно/непонятно: {{"cannot": "коротко почему, по-русски"}}.
Правила: никакого удаления файлов, sudo, rm, отправки сообщений или почты, покупок, паролей, связки ключей,
настроек безопасности, загрузки из интернета, «do shell script». Shell — только: open, say, screencapture,
shortcuts, pmset displaysleepnow, caffeinate, mdfind, ls, date, networksetup -get…, pbcopy, pbpaste.
AppleScript — короткий (до 10 строк), например через System Events или приложения."""


def norm(s: str) -> str:
    return re.sub(r"[^\w ]", "", re.sub(r"^(альтрон|altron)[,\s]*", "", s.lower())).strip()


def load() -> list[dict]:
    if not SKILLS.exists():
        return []
    return [json.loads(l) for l in SKILLS.read_text(encoding="utf-8").splitlines() if l.strip()]


def safe(kind: str, script: str) -> str | None:
    """None — можно; иначе причина отказа."""
    if not script or len(script) > 1500:
        return "слишком длинно"
    if BLOCK.search(script):
        return "это опасное действие, такое я не делаю"
    if kind == "shell":
        for part in re.split(r"[;&|]+|\n", script):
            first = part.strip().split(" ")[0] if part.strip() else ""
            if first and first not in SHELL_OK:
                return f"команда «{first}» не из разрешённых"
            if first == "pmset" and "displaysleepnow" not in part:
                return "pmset — только для выключения экрана"
    elif kind != "applescript":
        return "непонятный тип"
    return None


def execute(kind: str, script: str) -> str:
    why = safe(kind, script)
    if why:
        return f"Не выполню: {why}."
    import guard
    stop = guard.check("mac_script", script)
    if stop:
        return stop
    cmd = ["osascript", "-e", script] if kind == "applescript" else ["/bin/zsh", "-c", script]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
    except subprocess.TimeoutExpired:
        return "Не успел: действие зависло."
    if r.returncode != 0:
        err = r.stderr.strip()
        if "-1719" in err or "-25211" in err or "assistive" in err.lower():
            return "Нужен «Универсальный доступ» для Altron в настройках конфиденциальности."
        if "-1743" in err:
            return "Нужно разрешить Альтрону управлять этим приложением (Конфиденциальность → Автоматизация)."
        return "Не получилось: " + (err[-160:] or "ошибка")
    out = r.stdout.strip()
    return "Готово." + (f" {out[:200]}" if out else "")


def _groq(model: str, prompt: str) -> dict:
    gq = A.CFG.get("groq") or {}
    key = A.ROOT / gq.get("key_file", "config/groq.key")
    r = httpx.post(f"{gq['url']}/chat/completions", timeout=20,
                   headers={"Authorization": f"Bearer {key.read_text().strip()}"},
                   json={"model": model, "max_tokens": 600, "temperature": 0.2, "reasoning_effort": "low",
                         "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return json.loads(r.json()["choices"][0]["message"]["content"])


def _ollama(prompt: str) -> dict:
    import offline_gate; offline_gate.check()  # днём при интернете qwen3:8b не грузим
    c = A.CFG["brain"]
    r = httpx.post(c["url"].replace("/v1", "") + "/api/chat", timeout=60, json={
        "model": c["model"], "stream": False, "think": False, "format": "json", "keep_alive": "10m",
        "options": {"temperature": 0.2, "num_predict": 400},
        "messages": [{"role": "user", "content": prompt + " /no_think"}]})
    r.raise_for_status()
    return json.loads(r.json()["message"]["content"])


def _cloud(prompt: str) -> dict:
    import intents
    import claude_fast   # 03.12 brain: ключ из config/, папки ключей или ANTHROPIC_API_KEY
    k = claude_fast.key()
    if not k:
        raise RuntimeError("нет ключа Anthropic")
    r = httpx.post("https://api.anthropic.com/v1/chat/completions", timeout=6,
                   headers={"Authorization": f"Bearer {k}"},
                   json={"model": "claude-sonnet-5-5", "max_tokens": 600, "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    txt = r.json()["choices"][0]["message"]["content"] or ""
    a, b = txt.find("{"), txt.rfind("}")
    return json.loads(txt[a:b + 1])


def _any(prompt: str) -> dict | None:
    import intents
    return intents._ask_json("Отвечай только JSON.", prompt, 12.0)


def propose(ask: str) -> dict | None:
    """Claude Sonnet → Groq gpt-oss-20b → Haiku/Gemini/OpenAI → офлайн qwen3:8b."""
    prompt = PROMPT.format(ask=ask)
    # 01.12 (стенд): раньше только Groq → Ollama; Groq без лимита + офлайн выключен = «мозг сейчас занят». Теперь облако:
    # Claude Sonnet (точнее всех пишет AppleScript, ~1,5 с) → Groq → Haiku/Gemini/OpenAI → офлайн.
    end = time.time() + 7   # 02.12: голос не ждёт дольше ~7 с (было до 16 с)
    for name, fn in (("claude-sonnet-5-5", lambda: _cloud(prompt)), (MODEL, lambda: _groq(MODEL, prompt)),
                     ("cloud", lambda: _any(prompt)), ("offline", lambda: _ollama(prompt))):
        if time.time() > end:
            break
        try:
            out = fn()
            if isinstance(out, dict) and (out.get("script") or out.get("cannot")):
                A.log("mac_learn_model", model=name)
                return out
        except Exception as e:  # noqa: BLE001 — лимит / нет сети: следующий
            A.log("mac_learn_error", model=name, error=str(e)[:160])
    return None


def handle(t: str, low: str, state: dict) -> str | None:
    # «запомни это» — сохранить последнее выполненное действие как навык
    if re.fullmatch(r"(запомни|сохрани) (это|это действие|как навык|этот навык)[.!]*", low):
        last = state.get("last_mac_action")
        if not last or time.time() - last["t"] > 600:
            return None   # не про навык — пусть обработает обычное «запомни»
        try:   # 04.12 night (fix-memory): проверки (selftest/стенд) не сохраняют навыков Мака
            import brain
            if brain.learning_off():
                return "Проверочный режим: навык не сохраняю."
        except Exception:  # noqa: BLE001
            pass
        SKILLS.parent.mkdir(parents=True, exist_ok=True)
        items = [x for x in load() if x["phrase"] != last["phrase"]]   # та же фраза — заменить, не дублировать
        items.append({"phrase": last["phrase"], "kind": last["kind"], "script": last["script"],
                      "say": last["say"], "saved": time.strftime("%Y-%m-%d %H:%M")})
        SKILLS.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items), encoding="utf-8")
        state.pop("last_mac_action", None)
        A.log("mac_skill_saved", phrase=last["phrase"])
        return f"Запомнил: «{last['phrase']}» теперь делаю сразу."
    m = re.match(r"^(забудь|удали) (навык|действие)\s+(.+)", low)
    if m:
        items = load()
        keep = [x for x in items if norm(m.group(3)) not in x["phrase"]]
        SKILLS.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in keep), encoding="utf-8")
        return "Забыл этот навык." if len(keep) < len(items) else "Такого навыка нет."
    if re.fullmatch(r"(какие|мои) (навыки|выученные действия)[?]*|чему ты научился на маке", low):
        sk = load()
        return ("Выученные действия: " + "; ".join(s["phrase"] for s in sk[-20:]) + ".") if sk else "Пока не выучил ни одного."
    # уже выученный навык — сразу, без мозга
    n = norm(t)
    best = max(load(), key=lambda s: difflib.SequenceMatcher(None, n, norm(s["phrase"])).ratio(), default=None)
    if best and difflib.SequenceMatcher(None, n, norm(best["phrase"])).ratio() >= 0.86:
        A.log("mac_skill_run", phrase=best["phrase"])
        return execute(best["kind"], best["script"])
    return None


def propose_new(t: str, state: dict) -> str | None:
    """Новая просьба про Mac (ядро зовёт это последним, когда ни одна команда и intents не подошли)."""
    low = t.lower().strip(" .!?")
    low = re.sub(r"^(альтрон|altron)[,\s]*", "", low)
    n = norm(t)
    if not (TRIGGER.search(low) and MACISH.search(low)):
        return None
    plan = propose(t)
    if not plan:
        return "Не смог придумать, как это сделать: мозг сейчас занят. Попробуйте чуть позже."
    if plan.get("cannot") or not plan.get("script"):
        return f"Так не умею: {plan.get('cannot') or 'не придумал, как'}."
    kind, script, say = plan.get("kind", "applescript"), plan["script"], plan.get("say", "сделаю это")
    why = safe(kind, script)
    if why:
        A.log("mac_learn_blocked", ask=t[:100], why=why)
        return f"Не буду: {why}."

    def run() -> str:
        out = execute(kind, script)
        A.log("mac_learn_done", ask=t[:100], ok=out.startswith("Готово"), out=out[:150])   # для ночного самоулучшения
        if out.startswith("Готово"):
            state["last_mac_action"] = {"phrase": n, "kind": kind, "script": script, "say": say, "t": time.time()}
            out += " Скажите «запомни это», и в следующий раз сделаю сразу."
        return out
    A.log("mac_learn_propose", ask=t[:100], lang=kind, script=script[:300])
    import guard
    key = "learn:" + n
    if guard.decision(key) == "always_approve":
        return guard.ask(state, say, run, key=key, risk="medium")
    state["pending"] = (say, run, time.time(), key, "medium")
    return f"Сделаю так: {say[0].lower() + say[1:]}. Делать? Скажите «да» или «нет»."   # 21.12: было «Я экран выключится…»

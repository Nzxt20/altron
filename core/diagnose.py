"""Диагностика окружения Альтрона (дополняет doctor.py, который чинит память): preflight, аналитика ошибок,
«почему молчишь», безопасный режим, мастер ключей (02.12.2026, по OpenClaw doctor/preflight, moltis, OpenJarvis telemetry).

    preflight()           → [(что, ок?, подсказка)] — сеть, Ollama, ключи (только имена), диск, демоны, последний selftest
    errors(hours)         → частые ошибки из logs/*.jsonl, сгруппированные по виду
    why_silent()          → последняя услышанная фраза → что с ней случилось по журналу
    safe_mode(on)         → memory/safe_mode.flag: автономные дела (ночная работа, проактивность, фон) не идут
    keys_wizard()         → каких ключей не хватает и куда их положить (+ проверка формата)
    command(text, state)  → «диагностика», «почему молчишь», «ошибки за день», «безопасный режим вкл/выкл»,
                            «мастер настройки», «проверь ключ gemini»
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "logs"
CONF = ROOT / "config"
SAFE = ROOT / "memory" / "safe_mode.flag"
KEYS = {   # файл → (для чего, как выглядит, обязательный?)
    "groq.key": ("быстрый мозг голоса", r"^gsk_\w{20,}$", True),
    "gemini.key": ("запасной мозг и зрение", r"^AIza[\w-]{30,}$", False),
    "openrouter.key": ("бесплатные модели OpenRouter", r"^sk-or-[\w-]{20,}$", False),
    "freellmapi.key": ("свой пул бесплатных моделей", r"^\S{8,}$", False),
    "anthropic.key": ("Claude для агента и сценариев", r"^sk-ant-[\w-]{20,}$", False),
    "openai.key": ("картинки и запасной мозг", r"^sk-[\w-]{20,}$", False),
    "elevenlabs.key": ("голос ElevenLabs", r"^\S{20,}$", False),
}


def safe_mode(on: bool | None = None) -> bool:
    if on is True:
        SAFE.parent.mkdir(parents=True, exist_ok=True)
        SAFE.write_text(str(int(time.time())), encoding="utf-8")
    elif on is False:
        SAFE.unlink(missing_ok=True)
    return SAFE.exists()


def _key_ok(name: str) -> tuple[bool, str]:
    p = CONF / name
    if not p.exists():
        return False, "нет файла"
    v = p.read_text(encoding="utf-8").strip()
    rx = KEYS.get(name, ("", r"^\S{8,}$", False))[1]
    return (True, "") if re.match(rx, v) else (False, "формат не похож на ключ")


def preflight() -> list[tuple[str, bool, str]]:
    rows: list[tuple[str, bool, str]] = []
    try:
        import netwatch
        on = netwatch.online(1.5)
        rows.append(("интернет", on, "" if on else "без сети работает только локальный мозг"))
    except Exception as e:  # noqa: BLE001
        rows.append(("интернет", False, str(e)[:60]))
    try:
        import model_router
        loc = model_router.local_models()
        rows.append(("Ollama (локальный мозг)", bool(loc), f"{__import__('ru_plural').pl(len(loc), 'модель', 'модели', 'моделей')}" if loc else "не отвечает"))
    except Exception as e:  # noqa: BLE001
        rows.append(("Ollama", False, str(e)[:60]))
    for k, (what, _, need) in KEYS.items():
        ok, why = _key_ok(k)
        if ok or need:
            rows.append((f"ключ {k} ({what})", ok, why))
    free = shutil.disk_usage(str(ROOT)).free / 1e9
    rows.append(("место на диске Altron", free > 5, f"{free:.0f} ГБ свободно"))
    home = shutil.disk_usage(str(Path.home())).free / 1e9
    rows.append(("место на Маке", home > 10, f"{home:.0f} ГБ свободно"))
    try:
        import supervisor
        ps = supervisor.procs()
        down = [d["name"] for d in supervisor.daemons() if not supervisor.is_off(d["name"]) and not supervisor.running(d, ps)]
        rows.append(("демоны", not down, ("не работают: " + ", ".join(down)) if down else "все работают"))
    except Exception as e:  # noqa: BLE001
        rows.append(("демоны", False, str(e)[:60]))
    try:
        rep = sorted((ROOT / "reports").glob("selftest-*.md"))[-1]
        txt = rep.read_text(encoding="utf-8")
        m = re.search(r"Прошло (\d+) из (\d+)", txt)
        fails = len(re.findall(r"\| ❌ \|", txt))
        rows.append((f"самопроверка {rep.stem[9:]}", fails == 0,
                     (f"{m.group(1)}/{m.group(2)}" if m else "") + (f", упало {fails}" if fails else "")))
    except (IndexError, OSError):
        rows.append(("самопроверка", False, "отчёта нет"))
    if safe_mode():
        rows.append(("безопасный режим", True, "ВКЛЮЧЁН: автономные дела не идут"))
    return rows


def _rows(hours: float = 24):
    since = time.time() - hours * 3600
    days = {(dt.date.today() - dt.timedelta(days=i)).isoformat() for i in range(int(hours // 24) + 2)}
    for p in sorted(LOGS.glob("*.jsonl")):
        if p.stem not in days:
            continue
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                r = json.loads(line)
                ts = dt.datetime.fromisoformat(str(r.get("t", ""))).timestamp()
            except ValueError:
                continue
            if ts >= since and not r.get("test"):
                yield r


def errors(hours: float = 24) -> list[tuple[str, int, str]]:
    c: Counter = Counter()
    ex: dict = {}
    for r in _rows(hours):
        k = str(r.get("kind", ""))
        if not (re.search(r"error|fail|busy|timeout|crash|loop_guard|unsure", k) or r.get("error")):
            continue
        sig = re.sub(r"\d+", "#", f"{k}: {str(r.get('error', ''))[:60]}")
        c[sig] += 1
        ex.setdefault(sig, str(r.get("error") or r.get("phrase") or "")[:100])
    return [(s, n, ex[s]) for s, n in c.most_common(8)]


HEARD = ("heard", "phrase", "meaning", "asr", "voice_in", "chat_in")
SAID = ("answer", "said", "tts", "reply", "voice_out", "speak")


def why_silent() -> str:
    rows = list(_rows(2))
    heard = [r for r in rows if r.get("kind") in HEARD]
    if not heard:
        return ("За 2 часа в журнале нет ни одной услышанной фразы — до меня не дошло. Проверьте микрофон "
                "(«как со слухом») или скажите «Альтрон» громче.")
    last = heard[-1]
    t = str(last.get("t", ""))
    after = [r for r in rows if str(r.get("t", "")) >= t and r is not last]
    errs = [r for r in after if re.search(r"error|fail|busy|timeout", str(r.get("kind", ""))) or r.get("error")]
    said = [r for r in after if r.get("kind") in SAID]
    head = f"Последняя фраза ({t[11:16]}): «{str(last.get('phrase', ''))[:80]}» → маршрут {last.get('route', '?')}"
    if errs:
        e = errs[0]
        return head + f". Дальше ошибка: {e.get('kind')}: {str(e.get('error', ''))[:120]}."
    if said:
        return head + ". Ответ был — возможно, не было слышно (громкость?) или он ушёл в окно чата."
    return head + ". Ни ответа, ни ошибки в журнале: скорее всего, мозг долго думал или задача ушла в фон."


STAGES = {"asr": "распознавание (EOU→текст)", "brain": "мозг (до первого слова, TTFT)", "first_sound": "до первого звука (TTFA)",
          "tts": "синтез голоса (TTFB)", "eou": "конец фразы (EOU)", "audio": "длина фразы"}


def latency(hours: float = 24) -> str:
    """Медиана и 90-й процентиль по стадиям голосового конвейера из записей kind=latency (listen.py)."""
    vals: dict[str, list[float]] = {}
    for r in _rows(hours):
        if r.get("kind") != "latency":
            continue
        for k, v in r.items():
            if k in STAGES and isinstance(v, (int, float)):
                vals.setdefault(k, []).append(float(v))
    if not vals:
        return "За сутки замеров скорости нет."
    rows = []
    for k, v in vals.items():
        v.sort()
        rows.append(f"• {STAGES[k]}: медиана {v[len(v) // 2]:.2f} с, 90% — {v[int(len(v) * 0.9) - 1 if len(v) > 1 else 0]:.2f} с")
    slow = max((k for k in vals if k in ("asr", "brain", "tts")), key=lambda k: sorted(vals[k])[len(vals[k]) // 2], default=None)
    n = len(next(iter(vals.values())))
    return f"Скорость ответа за сутки ({n} фраз):\n" + "\n".join(rows) + (f"\nСамое медленное: {STAGES[slow]}." if slow else "")


def keys_wizard() -> str:
    rows = []
    for k, (what, _, need) in KEYS.items():
        ok, why = _key_ok(k)
        if not ok:
            rows.append(f"• {k} — {what}{' (нужен)' if need else ''}: {why}. Положите ключ одной строкой в config/{k}.")
    return ("Ключи на месте." if not rows else "Что не настроено:\n" + "\n".join(rows)) + " Скажите «диагностика» — проверю всё."


def report() -> str:
    rows = preflight()
    bad = [r for r in rows if not r[1]]
    lines = [f"{'✅' if ok else '❌'} {name}{(' — ' + hint) if hint else ''}" for name, ok, hint in rows]
    e = errors(24)
    if e:
        lines.append("Частые ошибки за сутки: " + "; ".join(f"{s.split(':')[0]} ×{n}" for s, n, _ in e[:4]))
    return ("Всё в порядке." if not bad else f"Проблем: {len(bad)}.") + "\n" + "\n".join(lines)


def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip().lower().strip(" .!?")
    if re.match(r"^(диагностика|полная проверка|preflight|проверь окружение)$", t):
        return report()
    if re.match(r"^(почему|чего) (ты )?(молчишь|молчал|не ответил|не отвечаешь)", t):
        return why_silent()
    if re.match(r"^(ошибки|какие ошибки|разбор ошибок)( за (день|сутки|сегодня))?$", t):
        e = errors(24)
        return "За сутки ошибок нет." if not e else "Ошибки за сутки:\n" + "\n".join(f"• {s} — {__import__('ru_plural').pl(n, 'раз', 'раза', 'раз')} (пример: {x})" for s, n, x in e)
    m = re.match(r"^безопасный режим( (вкл\w*|выкл\w*|on|off))?$", t)
    if m:
        if m.group(2):
            on = safe_mode(m.group(2).startswith(("вкл", "on")))
            return ("Безопасный режим включён: ночная работа, проактивные действия и фоновые агенты на паузе." if on
                    else "Безопасный режим выключен.")
        return "Безопасный режим сейчас " + ("включён." if safe_mode() else "выключен.")
    if re.match(r"^(скорость ответа|как (со )?скорост\w*|задержк\w*( голоса)?|замеры скорости)$", t):
        return latency(24)
    if re.match(r"^(мастер настройки|настройка ключей|чего не хватает|онбординг)$", t):
        return keys_wizard()
    m = re.match(r"^проверь ключ (\w+)$", t)
    if m:
        name = next((k for k in KEYS if k.startswith(m.group(1)[:4])), f"{m.group(1)}.key")
        ok, why = _key_ok(name)
        return f"Ключ {name}: " + ("на месте и похож на настоящий." if ok else why + f". Файл: config/{name}.")
    return None


def selftest() -> bool:
    import tempfile
    global LOGS, SAFE, CONF
    old = LOGS, SAFE, CONF
    d = Path(tempfile.mkdtemp())
    LOGS, SAFE, CONF = d / "logs", d / "safe.flag", d / "conf"
    LOGS.mkdir()
    CONF.mkdir()
    try:
        now = dt.datetime.now().isoformat(timespec="seconds")
        (LOGS / f"{dt.date.today().isoformat()}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in [
            {"t": now, "kind": "meaning", "phrase": "открой хром", "route": "skill"},
            {"t": now, "kind": "tool_error", "error": "timeout 30"},
            {"t": now, "kind": "tool_error", "error": "timeout 31"},
            {"t": now, "kind": "latency", "asr": 0.5, "brain": 2.0, "first_sound": 2.6}]), encoding="utf-8")
        (CONF / "groq.key").write_text("gsk_" + "a" * 30)
        ok = errors(1)[0][1] == 2 and "ошибка" in why_silent() and _key_ok("groq.key")[0] and not _key_ok("gemini.key")[0]
        ok = ok and "мозг" in latency(1) and "Самое медленное: мозг" in latency(1)
        ok = ok and "gemini.key" in keys_wizard() and bool(command("безопасный режим вкл")) and safe_mode() \
            and bool(command("безопасный режим выкл")) and not safe_mode() and command("как дела") is None
    finally:
        LOGS, SAFE, CONF = old
    return bool(ok)

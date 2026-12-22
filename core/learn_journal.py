"""22.12 «Учусь на каждом запросе» — локальный журнал уроков для своего мозга (altron-14b / altron-4b).

Что пишется: каждый запрос хозяина — в memory/learn/ГГГГ-ММ-ДД.jsonl (папка 0700, файлы 0600),
ключи и пароли вычищает security.redact. Наружу ничего не уходит, телеметрии нет.
Текст ответа хранится ТОЛЬКО у своего мозга (модель altron-*). Любой другой источник — Claude, GPT, Gemini,
Grok, запасные и неизвестные — только вопрос и пометка маршрута «облако» (учим выбор: что своему мозгу по силам).

Что идёт в обучение (tools/learn_night.py, ночью):
  • ответ своего мозга, который хозяин принял (не переспросил, не поправил; «спасибо/правильно» — вес ×2);
  • исправление хозяина («нет, правильно так: …») — его слова становятся ответом.

Выключатель: «учись на моих запросах» / «не учись на моих запросах» (по умолчанию включено; испорченный файл
настройки = выключено). «Забудь последний урок» — откат на прошлую ЖИВУЮ версию мозга (если ночью была новая)
или вычёркивание последнего урока; текст урока стирается из журнала и из ночных наборов.
Публичная модель на Hugging Face этих файлов не видит никогда.

22.12 ревью Codex #35–45: атомарная запись, «сломано = выключено», только свой мозг хранит текст,
откат на сохранённую прежнюю живую версию с проверкой, общий замок с ночным уроком, стирание текста при «забудь».
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "memory" / "learn"
SETTINGS = DIR / "settings.json"
FORGOT = DIR / "forgotten.json"
VERSIONS = DIR / "versions.json"
CLOUD = re.compile(r"anthropic|claude|openai|gpt-(?!oss)|\bo\d\b|gemini|google|xai|grok|codex|fallback|free", re.I)
OWN = re.compile(r"^(?:[\w.-]+[:/])?altron-\d+b\b", re.I)
THANKS = re.compile(r"^\W*(спасибо|благодарю|правильно|верно|точно|отлично|супер|молодец|да,? (так|верно|правильно)|"
                    r"rahmat|to'g'ri|togri)\b", re.I)
FIX = re.compile(r"^\W*(?:нет|не так|неправильно|неверно|ошибаешься|ты ошиб\w+|не то)\b[\s,.!:—-]*"
                 r"(?:(?:правильно|на самом деле|верно|правильный ответ)\s*(?:будет|так|это)?\s*[:—-]?\s*)?(.*)$", re.I | re.S)
_LOCK = threading.Lock()
_PEND: dict = {}          # последний ответ своего мозга, ждёт реакции хозяина
_SEEN: dict = {}          # хэш(вопрос+ответ) → время: голос и чат могут сообщить один обмен дважды (живёт 60 с)
_TESTRUN = bool(re.search(r"selftest|bench|pytest|(?:^|/)tests?/|chk_|audit", " ".join(__import__("sys").argv[:1])))   # стенды не учат


class Broken(Exception):
    """Файл политики есть, но не читается — учёбу не включаем, исключения не теряем."""


@contextlib.contextmanager
def lock():
    """Общий межпроцессный замок: «забудь», выключатель и ночное включение версии не перебивают друг друга."""
    _dir()
    with open(DIR / ".lock", "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _atomic(p: Path, text: str) -> None:
    _dir()
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)


def _read_json(p: Path, default):
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Broken(f"{p.name}: {e}") from e


def on() -> bool:
    try:
        return bool(_read_json(SETTINGS, {"on": True}).get("on", True))
    except (Broken, AttributeError):
        return False                                   # испорчено — не учимся, пока хозяин не включит снова


def set_on(v: bool) -> None:
    with lock():
        _atomic(SETTINGS, json.dumps({"on": bool(v), "at": int(time.time())}))


def _dir() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(DIR, 0o700)


def _write(row: dict) -> None:
    _dir()
    p = DIR / f"{time.strftime('%Y-%m-%d')}.jsonl"
    with _LOCK:
        new = not p.exists()
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        if new:
            os.chmod(p, 0o600)


def _clean(text: str) -> str | None:
    """Вычистить секреты; None — нельзя писать вовсе (секрет, проверка, стенд)."""
    try:
        import brain
        import security
        if brain.learning_off(text) or brain.secret_kind(text) == "secret" or os.environ.get("ALTRON_BENCH"):
            return None
        return security.redact(text).strip()
    except Exception:  # noqa: BLE001
        return None


def kind(provider: str, model: str) -> str:
    """own — только модель altron-*, без облачных/запасных признаков; всё остальное — «облако» (только маршрут)."""
    pm = f"{provider}:{model}"
    if CLOUD.search(pm) or not OWN.search(model or ""):
        return "cloud"
    return "own"


def reply(q: str, a: str, provider: str = "", model: str = "") -> None:
    """Ответ на запрос хозяина. Свой мозг — урок-кандидат; остальное — только маршрут, без текста ответа."""
    if _TESTRUN or not q or not a or a.startswith(("⚠", "Ошибка")) or not on():
        return
    qc = _clean(q)
    if not qc:
        return
    src = kind(provider, model)
    ac = _clean(a) if src == "own" else ""
    if src == "own" and not ac:
        return
    now = time.time()
    key = hashlib.sha256(f"{qc}\x00{ac or src}".encode()).hexdigest()[:16]
    with _LOCK:
        for k in [k for k, t in _SEEN.items() if now - t > 60]:
            _SEEN.pop(k, None)
        if key in _SEEN:
            return
        _SEEN[key] = now
    row = {"id": uuid.uuid4().hex[:12], "t": int(now), "type": "turn", "src": src, "model": (model or "")[:60] if src == "own" else "",
           "q": qc[:1500]}
    if src == "own":
        row["a"] = ac[:3000]
    _write(row)
    with _LOCK:
        _PEND.clear()
        if src == "own":
            _PEND.update(id=row["id"], q=qc, t=now)


def _jac(a: str, b: str) -> float:
    x, y = set(re.findall(r"\w{3,}", a.lower())), set(re.findall(r"\w{3,}", b.lower()))
    return len(x & y) / max(1, len(x | y))


def user(text: str) -> None:
    """Реплика хозяина: реакция на прошлый ответ своего мозга (принял / поправил / переспросил)."""
    with _LOCK:
        p = dict(_PEND)
        _PEND.clear()
    if not p or not text or time.time() - p.get("t", 0) > 600 or not on():
        return
    m = FIX.match(text.strip())
    if m and (m.group(1) or "").strip() and not text.strip().endswith("?"):
        fix = _clean(m.group(1).strip())
        if fix:
            _write({"id": p["id"], "t": int(time.time()), "type": "label", "label": "corrected", "fix": fix[:1500]})
            return
    if m:
        lab = "rejected"
    elif THANKS.search(text):
        lab = "thanked"
    elif _jac(text, p["q"]) >= 0.6:
        lab = "rejected"          # переспросил то же самое — ответ не устроил
    else:
        lab = "accepted"          # пошёл дальше — молча принял (так задано: «не переспросил, не поправил»)
    _write({"id": p["id"], "t": int(time.time()), "type": "label", "label": lab})


def rows(since: float = 0) -> list[dict]:
    """Все ходы с итоговой пометкой. Исключения не читаются — пусто (ничего не учим)."""
    try:
        gone = set(_read_json(FORGOT, []))
    except Broken:
        return []
    turns: dict[str, dict] = {}
    if not DIR.exists():
        return []
    for f in sorted(DIR.glob("20*.jsonl")):
        for line in f.read_text(encoding="utf-8").split("\n"):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("type") == "turn" and r.get("t", 0) >= since:
                turns[r["id"]] = r
            elif r.get("type") == "label" and r.get("id") in turns:
                turns[r["id"]]["label"] = r["label"]
                turns[r["id"]]["rev"] = r.get("t", 0)
                if r.get("fix"):
                    turns[r["id"]]["fix"] = r["fix"]
    return [r for r in turns.values() if r["id"] not in gone]


def lessons(since: float = 0) -> tuple[list[dict], list[dict]]:
    """(уроки ответа, уроки маршрута) в формате messages для mlx_lm."""
    ans, route = [], []
    for r in rows(since):
        lab = r.get("label")
        if r["src"] == "own" and lab in ("accepted", "thanked") and r.get("a"):
            for _ in range(2 if lab == "thanked" else 1):
                ans.append({"id": r["id"], "messages": [{"role": "user", "content": r["q"]},
                                                        {"role": "assistant", "content": r["a"]}]})
        elif r["src"] == "own" and lab == "corrected" and r.get("fix"):
            ans += [{"id": r["id"], "messages": [{"role": "user", "content": r["q"]},
                                                 {"role": "assistant", "content": r["fix"]}]}] * 2
        need = "облако" if r["src"] == "cloud" or lab in ("rejected", "corrected") else \
               "сам" if r["src"] == "own" and lab in ("accepted", "thanked") else ""
        if need:
            route.append({"id": r["id"], "messages": [
                {"role": "system", "content": "Оцени запрос: ответишь сам или нужно облако? Одно слово: сам / облако."},
                {"role": "user", "content": r["q"]}, {"role": "assistant", "content": need}]})
    return ans, route


def versions() -> list[dict]:
    try:
        return _read_json(VERSIONS, [])
    except Broken:
        return []


def save_versions(vs: list[dict]) -> None:
    _atomic(VERSIONS, json.dumps(vs, ensure_ascii=False, indent=1))


def erase(ids: set[str]) -> int:
    """Стереть текст уроков: строки из дневных журналов и из ночных наборов (cache/own-brain/learn/*/train.jsonl)."""
    n = 0
    files = list(DIR.glob("20*.jsonl")) + list((ROOT / "cache" / "own-brain" / "learn").glob("*/train.jsonl"))
    for f in files:
        try:
            lines = f.read_text(encoding="utf-8").split("\n")
        except OSError:
            continue
        keep = []
        for line in lines:
            hit = False
            if line.strip():
                try:
                    hit = json.loads(line).get("id") in ids
                except ValueError:
                    pass
            n += hit
            if not hit:
                keep.append(line)
        if len(keep) != len(lines):
            _atomic(f, "\n".join(keep))
    return n


def _ollama() -> str:
    import shutil as _sh
    return next((x for x in ("~/.ollama/bin/ollama", _sh.which("ollama") or "",
                             "/opt/homebrew/bin/ollama", "/Applications/Ollama.app/Contents/Resources/ollama")
                 if x and Path(x).exists()), "ollama")


def _digest(host: str, name: str) -> str:
    import httpx
    try:
        for m in httpx.get(f"http://{host}/api/tags", timeout=10).json().get("models", []):
            if m["name"] in (name, name + ":latest"):
                return m.get("digest", "")
    except Exception:  # noqa: BLE001
        pass
    return ""


def forget_last() -> str:
    """«Забудь последний урок»: была ночная версия — откат на сохранённую прежнюю живую; нет — вычеркнуть урок.
    Текст урока стирается из журнала и ночных наборов."""
    import subprocess
    with lock():
        vs = versions()
        live = [v for v in vs if v.get("live") and v.get("prev")]
        last = max(live, key=lambda v: v.get("t", 0)) if live else None
        prev = next((v for v in vs if last and v["tag"] == last["prev"]), None)
        if last and prev:
            name, host = last.get("name", "altron-14b"), last.get("host", "127.0.0.1:11434")
            r = subprocess.run([_ollama(), "cp", prev["tag"], name], capture_output=True, text=True, timeout=300,
                               env={**os.environ, "OLLAMA_HOST": host})
            want = _digest(host, prev["tag"])
            if r.returncode or (want and _digest(host, name) != want):
                return "Не получилось откатить мозг: " + (r.stderr or "версия не совпала")[:120]
            ids = set(last.get("ids", []))
            try:
                _atomic(FORGOT, json.dumps(sorted(set(_read_json(FORGOT, [])) | ids), ensure_ascii=False))
            except Broken:
                return "Файл исключений повреждён — откат сделан, но урок не вычеркнут. Скажите ещё раз позже."
            last["live"], prev["live"] = False, True
            save_versions(vs)
            erase(ids)
            return f"Забыл последний урок: вернул мозг от {prev.get('date', 'прошлой ночи')}."
        rs = [r for r in rows() if r["src"] == "own" and r.get("label") in ("accepted", "thanked", "corrected")]
        if not rs:
            return "Новых уроков нет — забывать нечего."
        last_r = sorted(rs, key=lambda r: r.get("rev", r["t"]))[-1]   # при равенстве — последний в журнале
        try:
            _atomic(FORGOT, json.dumps(sorted(set(_read_json(FORGOT, [])) | {last_r["id"]}), ensure_ascii=False))
        except Broken:
            return "Файл исключений повреждён — ничего не меняю."
        erase({last_r["id"]})
        return "Забыл последний урок: «" + last_r["q"][:60] + "» — стёр и учиться на нём не буду."


CMD_OFF = re.compile(r"^\W*(не учись|перестань учиться|выключи учёбу|выключи учебу)( на моих (запросах|вопросах))?\W*$", re.I)
CMD_ON = re.compile(r"^\W*(учись|включи учёбу|включи учебу)( на моих (запросах|вопросах))( снова| дальше)?\W*$", re.I)
CMD_FORGET = re.compile(r"^\W*(забудь|отмени|откати) последн\w+ урок\w*\W*$", re.I)


def command(text: str) -> str | None:
    t = re.sub(r"^\W*(альтрон|altron)[,!\s]+", "", (text or "").strip(), flags=re.I)
    if CMD_FORGET.match(t):
        return forget_last()
    if CMD_OFF.match(t):
        set_on(False)
        return "Хорошо, на ваших запросах больше не учусь. Включить — «учись на моих запросах»."
    if CMD_ON.match(t):
        set_on(True)
        return "Учусь на ваших запросах: всё остаётся на этом Маке."
    return None


def stats() -> dict:
    rs = rows()
    a, r = lessons()
    c: dict[str, int] = {}
    for x in rs:
        k = f"{x['src']}:{x.get('label', '-')}"
        c[k] = c.get(k, 0) + 1
    return {"turns": len(rs), "answer_lessons": len(a), "route_lessons": len(r), "by": c, "on": on()}


if __name__ == "__main__":
    print(json.dumps(stats(), ensure_ascii=False, indent=1))

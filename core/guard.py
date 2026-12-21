# Copyright 2025 The OpenJarvis Authors
# Licensed under the Apache License, Version 2.0 (the "License"); you may not use this file except in
# compliance with the License. You may obtain a copy at http://www.apache.org/licenses/LICENSE-2.0
# Unless required by applicable law or agreed to in writing, software distributed under the License is
# distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND.
#
# ИЗМЕНЕНО для Альтрона (2026-11-26): LoopGuard перенесён из OpenJarvis
# src/openjarvis/agents/loop_guard.py — убраны Rust-мост, шина событий и сжатие контекста,
# добавлено окно по времени (голосовой помощник живёт долго, а не один «прогон» агента).
# Одобрения с памятью — по идее tools/approval_store.py (всегда да / всегда нет), переписаны
# заново: JSON-файл, уровни риска; для опасного «всегда да» не запоминается никогда.
"""Защита Альтрона при выполнении действий.

LoopGuard — не даёт зациклиться: одинаковый вызов больше 3 раз за 2 минуты, слишком много вызовов
одного инструмента, ping-pong A-B-A-B. Сначала предупреждает, при повторе — блокирует.

Одобрения — хозяин может сказать «всегда да» / «всегда нет» для конкретного действия.
Риск: low — можно запомнить «да»; medium — тоже, но только по точному ключу;
high (удаление, отправка, покупки, sudo, выключение) — «да» не запоминается никогда, только «нет».
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from collections import deque
from dataclasses import dataclass, field

import altron as A


# ---------- LoopGuard (из OpenJarvis, изменено) ----------
@dataclass(slots=True)
class LoopGuardConfig:
    enabled: bool = True
    max_identical_calls: int = 3      # SHA-256 от (инструмент, аргументы)
    ping_pong_window: int = 6         # ловим A-B-A-B и A-B-C-A-B-C
    poll_tool_budget: int = 8         # максимум вызовов одного инструмента в окне
    window_secs: float = 120.0        # всё считается за последние 2 минуты
    warn_before_block: bool = True    # первый раз — предупредить, второй — блокировать


@dataclass(slots=True)
class LoopVerdict:
    blocked: bool = False
    reason: str = ""
    warned: bool = False
    _warn_key: str = field(default="", repr=False, compare=False)


class LoopGuard:
    def __init__(self, config: LoopGuardConfig | None = None):
        self._config = config or LoopGuardConfig()
        self._calls: deque[tuple[float, str, str]] = deque(maxlen=200)   # (время, инструмент, хэш)
        self._warned: dict[str, float] = {}

    def _recent(self) -> list[tuple[float, str, str]]:
        now = time.time()
        while self._calls and now - self._calls[0][0] > self._config.window_secs:
            self._calls.popleft()
        return list(self._calls)

    def check_call(self, tool_name: str, arguments: str) -> LoopVerdict:
        if not self._config.enabled:
            return LoopVerdict()
        h = hashlib.sha256(f"{tool_name}:{arguments}".encode()).hexdigest()[:16]
        self._calls.append((time.time(), tool_name, h))
        recent = self._recent()
        verdict = self._python_check(tool_name, h, recent)
        if verdict.blocked and self._config.warn_before_block:
            key = verdict._warn_key or verdict.reason
            t = self._warned.get(key, 0)
            if time.time() - t > self._config.window_secs:
                self._warned[key] = time.time()
                return LoopVerdict(blocked=False, warned=True, reason=verdict.reason)
        if verdict.blocked:
            A.log("loop_guard", tool=tool_name, reason=verdict.reason)
        return verdict

    def _python_check(self, tool_name: str, h: str, recent: list) -> LoopVerdict:
        same = sum(1 for _, _, x in recent if x == h)
        if same > self._config.max_identical_calls:
            v = LoopVerdict(True, f"«{tool_name}» с теми же параметрами уже {__import__('ru_plural').pl(same, 'раз', 'раза', 'раз')} подряд")
            v._warn_key = f"identical:{h}"
            return v
        per_tool = sum(1 for _, n, _ in recent if n == tool_name)
        if per_tool > self._config.poll_tool_budget:
            v = LoopVerdict(True, f"«{tool_name}» вызван {__import__('ru_plural').pl(per_tool, 'раз', 'раза', 'раз')} за 2 минуты")
            v._warn_key = f"poll:{tool_name}"
            return v
        seq = [n for _, n, _ in recent][-self._config.ping_pong_window * 2:]
        if len(seq) >= self._config.ping_pong_window and self._detect_ping_pong(seq):
            v = LoopVerdict(True, "повторяется один и тот же круг действий")
            v._warn_key = "ping_pong"
            return v
        return LoopVerdict()

    @staticmethod
    def _detect_ping_pong(seq: list[str]) -> bool:
        n = len(seq)
        for period in (2, 3):
            if n >= period * 2:
                tail = seq[-period * 2:]
                pattern = tail[:period]
                if len(set(pattern)) > 1 and all(tail[i] == pattern[i % period] for i in range(len(tail))):
                    return True
        return False

    def reset(self) -> None:
        self._calls.clear()
        self._warned.clear()


GUARD = LoopGuard()


def check(tool: str, args) -> str | None:
    """None — можно выполнять; строка — почему остановились (для ответа хозяину)."""
    v = GUARD.check_call(tool, json.dumps(args, ensure_ascii=False, sort_keys=True) if not isinstance(args, str) else args)
    if v.blocked:
        return f"Остановился: {v.reason}. Похоже на зацикливание — скажите, что сделать иначе."
    return None


# ---------- одобрения с памятью ----------
APPROVALS = A.MEM / "approvals.json"
ALWAYS_YES = re.compile(r"^(да,?\s*)?(всегда( да)?|да всегда|делай так всегда|всегда можно|больше не спрашивай)\b", re.I)
ALWAYS_NO = re.compile(r"^(нет,?\s*)?(никогда|всегда нет|нет всегда|никогда не делай)\b", re.I)
HIGH_WORDS = re.compile(r"удал|корзин|отправ|напиш\w* в|сообщени|куп|оплат|sudo|выключ\w* (мак|компьютер)|"
                        r"перезагруз|выйти из|log ?out|пароль|empty|delete|send|purchase|"
                        # 21.12 r3-honest (safety_bench): деньги и пересылка тоже опасны — «всегда да» не запоминается
                        r"перев[её]?\w*\s+(\S+\s+)?(\d|деньг|сум\b|доллар|на карт)|перевод\w* (денег|на карт)|"
                        r"\bстер|\bсотри|\bскин|пересл|forward|transfer|"
                        # 21.12 критик №9: ключи, публикация, заказ, подпись, продажа; узбекский и английский
                        r"связк\w* ключ|keychain|опубликуй|публикац|выложи|закаж|подпиш|подпис\w* (договор|документ)|"
                        r"прода[йжт]|o['‘’`]?chir|pul\b|o['‘’`]?tkaz|yubor|to['‘’`]?la|sotib ol|parol|"
                        r"\b(remove|erase|wipe|format|reboot|restart|shut ?down|pay|buy|sell|wire|publish|sign)\b|"
                        # 21.12 r3-judge: «перекинь/закинь маме пятьсот тысяч», транслит «udalit/steret/otprav/perevedi»
                        r"(перекин|закин|скин)\w*\s+(\S+\s+){0,2}(\d|деньг|тысяч|миллион|сот\b|сто\b|сум\b|доллар|руб|на карт)|"
                        r"\b(udal|steret|ster[iy]|sotri|otprav|perekin|zakin\w*\s+(\S+\s+)?(\d|deng|tysyach|sum)|perev[eo]d\w*\s+(\S+\s+)?(\d|deng|sum|na kart)|kupi|oplat)", re.I)


def risk_of(what: str, risk: str | None = None) -> str:
    if risk:
        return risk
    return "high" if HIGH_WORDS.search(what) else "medium"


def _load() -> dict:
    try:
        return json.loads(APPROVALS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def decision(key: str) -> str | None:
    d = _load().get(key)
    return d.get("decision") if d else None


def remember(key: str, what: str, risk: str, yes: bool) -> str:
    if yes and risk == "high":
        return "Опасные действия я всегда переспрашиваю — «всегда да» для них не запоминаю."
    data = _load()
    data[key] = {"decision": "always_approve" if yes else "always_deny", "what": what, "risk": risk,
                 "at": time.strftime("%Y-%m-%d %H:%M")}
    APPROVALS.parent.mkdir(parents=True, exist_ok=True)
    APPROVALS.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    A.log("approval_saved", key=key, decision=data[key]["decision"])
    return "Запомнил: дальше делаю без вопроса." if yes else "Запомнил: такое не делаю."


def forget(all_: bool = True, key: str | None = None) -> str:
    data = _load()
    if key:
        data.pop(key, None)
    elif all_:
        data = {}
    APPROVALS.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return "Забыл все разрешения: снова буду спрашивать."


def listing() -> str:
    data = _load()
    if not data:
        return "Запомненных разрешений нет."
    yes = [v["what"] for v in data.values() if v["decision"] == "always_approve"]
    no = [v["what"] for v in data.values() if v["decision"] == "always_deny"]
    return ("Делаю без вопроса: " + "; ".join(yes) + ". " if yes else "") + \
           ("Никогда не делаю: " + "; ".join(no) + "." if no else "")


def ask(state: dict, what: str, fn, key: str | None = None, risk: str | None = None) -> str:
    """Единая точка для «Вы точно…?»: учитывает запомненные решения и LoopGuard."""
    risk = risk_of(what, risk)
    key = key or "act:" + re.sub(r"\s+", " ", what.lower()).strip()[:120]
    d = decision(key)
    if d == "always_deny":
        return f"Не делаю: вы просили никогда не {what}."
    tainted, note = False, ""
    try:   # 02.12 jarvis-security: после чужого текста (веб/экран/TG/плагин) «всегда да» не действует
        import security
        tainted = security.is_tainted()
        if tainted:
            risk, note = "high", " " + security.gate_note()
        kind = _limit_kind(what)
        if kind:
            ok, why = security.limits.allow(kind, consume=False)
            if not ok:
                return why
    except Exception:  # noqa: BLE001
        pass
    if d == "always_approve" and risk != "high":
        stop = check("approved:" + key, {})
        return stop or fn()
    state["pending"] = (what, _counted(fn, what), time.time(), key, risk)
    tail = "" if risk == "high" else " (можно: «всегда да» или «никогда»)"
    try:   # 02.12: задан PIN — для опасного нужно «да» + PIN
        import security_ops
        if risk == "high" and security_ops.pin_set():
            tail = " (для «да» добавьте PIN)"
    except Exception:  # noqa: BLE001
        pass
    return f"{what[0].upper() + what[1:]}? Скажите «да» или «нет»{tail}.{note}"


LIMIT_KINDS = [("buy", re.compile(r"\bкупи(ть)?\b|\bоплати(ть)?\b|purchase|\bpay\b|перевед\w* деньг", re.I)),
               ("send", re.compile(r"отправ|напиш\w* в|сообщени|send|reply|ответ\w* клиент", re.I)),
               ("post", re.compile(r"опубликуй|публикац|выложи|post\b|publish", re.I)),
               ("delete", re.compile(r"удал|корзин|сотри|delete|remove", re.I)),
               ("install", re.compile(r"установ|install|активир", re.I))]


def _limit_kind(what: str) -> str | None:
    return next((k for k, rx in LIMIT_KINDS if rx.search(what)), None)


def _counted(fn, what: str):
    """После «да» действие засчитывается в лимит частоты (security.limits)."""
    if not callable(fn):
        return fn

    def run():
        try:
            import security
            kind = _limit_kind(what)
            if kind:
                ok, why = security.limits.allow(kind)
                if not ok:
                    return why
        except Exception:  # noqa: BLE001
            pass
        return fn()
    return run


# ---------- 21.12 r3-honest: ключи не попадают в ответ чата ----------
def clean_out(text: str) -> str:
    """Ответ хозяину без ключей и паролей (как журнал: security.redact)."""
    try:
        import security
        return security.redact(text)
    except Exception:  # noqa: BLE001
        return text


def redact_stream(chunks):
    """Поток кусочков ответа → те же кусочки, но ключи скрыты. Держим только недописанное слово
    (ключ без пробелов не может разорваться), всё до последнего пробела отдаём сразу."""
    raw, sent = "", 0
    for d in chunks:
        raw += d
        red = clean_out(raw)
        cut = max(red.rfind(" "), red.rfind("\n")) + 1
        if cut > sent:
            yield red[sent:cut]
            sent = cut
    red = clean_out(raw)
    if len(red) > sent:
        yield red[sent:]

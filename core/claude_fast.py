"""Claude через родной API Anthropic (поток) — 03.12: первое слово ~1,2 с стабильно.

Замер 03.12 (11 тыс. символов системной подсказки, Haiku 5.5, по 4 раза):
  OpenAI-совместимый вход /v1/chat/completions — 1,2 / 2,6 / 3,6 / 2,1 с;
  родной /v1/messages — 1,2 / 1,2 / 1,2 / 1,3 с.
Поэтому чат (server.py) и голос (voice_brain.py) зовут Claude отсюда и первым по просьбе хозяина.
"""
from __future__ import annotations

import json
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
URL = "https://api.anthropic.com/v1/messages"
_HTTP: dict[str, httpx.Client] = {}
# 04.12 night: как выключить скрытое мышление (замер API): Haiku — disabled; Sonnet — только between_tools;
# Opus выключить нельзя (без поля). Не принял — запоминаем модель и шлём без поля.
NO_THINK = {"haiku": {"type": "disabled"}, "sonnet": {"type": "between_tools"}}
_THINK_BAD: set[str] = set()
CACHE_TTL = "1h"   # 21.12 opt: срок кэша системной подсказки ("5m" или "1h"; API проверен — принимает 1h)


class Busy(RuntimeError):
    """429/529/нет денег — модель пропустить, взять следующую."""
    def __init__(self, status: int, retry_after: str | None = None):
        super().__init__(f"Claude HTTP {status}")
        self.status, self.retry_after = status, retry_after


def _paths() -> list[Path]:
    """03.12 brain: где бывает ключ Anthropic — у нового пользователя config/anthropic.key
    или папка ключей из настроек (owner.api_dir(), config.yaml → api_dir)."""
    out = [ROOT / "config" / "anthropic.key"]
    try:
        import owner
        out.append(owner.api_dir() / "Anthropic" / "api_key.txt")
    except Exception:  # noqa: BLE001
        pass
    return out


def key() -> str:
    import os
    for p in _paths():
        try:
            k = p.read_text().strip()
            if k:
                return k.split()[0]
        except OSError:
            pass
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


def key_path() -> Path | None:
    """Файл с ключом (для модулей, которые читают ключ сами) или None."""
    for p in _paths():
        try:
            if p.read_text().strip():
                return p
        except OSError:
            pass
    return None


_WARM = {"t": 0.0}
LAST_USAGE: dict = {}   # 06.12: токены последнего запроса (кэш: cache_read_input_tokens)


def prewarm() -> None:
    """03.12 brain: открыть TLS-соединение с Anthropic заранее (пока собирается подсказка): −0,3–0,6 с к первому слову
    после простоя. Без ключа или недавно открыто — ничего. Фоном, не ждём."""
    import threading
    import time
    if time.time() - _WARM["t"] < 4 or not key():
        return
    _WARM["t"] = time.time()

    def go():
        try:
            if "c" not in _HTTP:
                _HTTP["c"] = httpx.Client(timeout=httpx.Timeout(60, connect=5, read=12), limits=httpx.Limits(keepalive_expiry=60))
            _HTTP["c"].head("https://api.anthropic.com/", timeout=5)
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=go, daemon=True).start()


def complete(msgs: list[dict], model: str = "claude-haiku-5-5", max_tokens: int = 900, timeout=None) -> str:
    """Ответ целиком (A.llm у пользователя только с ключом Anthropic). Пусто — не вышло."""
    if not key():
        return ""
    try:
        return "".join(stream(msgs, model, max_tokens, timeout)).strip()
    except Exception:  # noqa: BLE001
        return ""


def split(msgs: list[dict]) -> tuple[str, list[dict]]:
    """OpenAI-сообщения → (system, messages) для Anthropic: системные склеены, роли чередуются."""
    system = "\n\n".join(m["content"] for m in msgs if m["role"] == "system")
    out: list[dict] = []
    for m in msgs:
        if m["role"] == "system" or not str(m.get("content", "")).strip():
            continue
        role = "assistant" if m["role"] == "assistant" else "user"
        text = m["content"].replace(" /no_think", "")
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n\n" + text
        else:
            out.append({"role": role, "content": text})
    if not out or out[0]["role"] != "user":
        out.insert(0, {"role": "user", "content": "…"})
    return system, out


def stream(msgs: list[dict], model: str = "claude-haiku-5-5", max_tokens: int = 900,
           timeout: httpx.Timeout | float | None = None, think: bool = False):
    """Кусочки текста ответа. Busy — лимит/нет денег; httpx-ошибки — сеть/таймаут."""
    k = key()
    if not k:
        raise Busy(401)
    import time
    _WARM["t"] = time.time()   # соединение только что живое — prewarm не нужен
    system, conv = split(msgs)
    if "c" not in _HTTP:
        _HTTP["c"] = httpx.Client(timeout=httpx.Timeout(60, connect=5, read=12), limits=httpx.Limits(keepalive_expiry=60))
    body = {"model": model, "max_tokens": max_tokens, "messages": conv, "stream": True}
    off = None if think else NO_THINK.get(next((k for k in NO_THINK if k in model), ""))
    if off and model not in _THINK_BAD:
        # 04.12 night: Haiku 5.5 по умолчанию скрыто «думает»: первое слово 1,7–3,8 с, а на коротком лимите токенов
        # (голос, 300) мышление съедало всё → пустой ответ (stop_reason max_tokens). Без мышления — ~1,0 с стабильно.
        body["thinking"] = off
    if system:
        body["system"] = system
        first = next((m["content"] for m in msgs if m["role"] == "system"), "")
        if len(first) > 4000 and system.startswith(first):
            # 06.12: первая системная часть (характер, правила; ~10 тыс. символов) одинакова между запросами —
            # кэш Anthropic: первое слово после паузы 5–6 с → ~1 с, и дешевле. Время/память — во втором блоке, без кэша.
            rest = system[len(first):].lstrip("\n")
            # 21.12 opt: кэш на час, а не 5 мин — голосом говорят с паузами; после паузы >5 мин кэш писался заново
            # (первое слово 1,04–1,14 с против 0,6–0,9 с при попадании, замер на 12 фразах). Попадание продлевает час.
            body["system"] = [{"type": "text", "text": first, "cache_control": {"type": "ephemeral", "ttl": CACHE_TTL}}] + \
                ([{"type": "text", "text": rest}] if rest else [])
    with _HTTP["c"].stream("POST", URL, json=body, timeout=timeout or httpx.Timeout(60, connect=5, read=12),
                           headers={"x-api-key": k, "anthropic-version": "2023-06-01"}) as r:
        if r.status_code == 400 and "thinking" in body:   # модель не принимает такой «thinking» — без него
            r.read()
            if "thinking" in r.text:
                _THINK_BAD.add(model)
                yield from stream(msgs, model, max_tokens, timeout, think)
                return
        if r.status_code in (401, 402, 403, 429, 529):
            raise Busy(r.status_code, r.headers.get("retry-after"))
        r.raise_for_status()
        for line in r.iter_lines():
            if not line.startswith("data: "):
                continue
            ev = json.loads(line[6:])
            if ev.get("type") == "message_start":
                LAST_USAGE.clear()
                LAST_USAGE.update((ev.get("message") or {}).get("usage") or {})
            if ev.get("type") == "content_block_delta":
                d = (ev.get("delta") or {}).get("text") or ""
                if d:
                    yield d
            elif ev.get("type") == "error":
                raise Busy(529)


def gemini_fold(msgs: list[dict]) -> list[dict]:
    """04.12 night: Gemini flash-lite в длинной подсказке не видит «Свежие данные…» отдельным system
    (замер: 4 из 4 «нет данных о погоде»). Системные — одним блоком, свежие данные — прямо в вопрос."""
    live = [x["content"] for x in msgs if x["role"] == "system" and x["content"].startswith("Свежие данные")]
    sys_ = [x["content"] for x in msgs if x["role"] == "system" and not x["content"].startswith("Свежие данные")]
    talk = [x for x in msgs if x["role"] != "system"]
    if live and talk and talk[-1]["role"] == "user":
        talk = talk[:-1] + [{"role": "user", "content": "\n\n".join(live) + "\n\nВопрос (отвечай на том же языке, на котором он задан): "
                             + talk[-1]["content"]}]
    return ([{"role": "system", "content": "\n\n".join(sys_)}] if sys_ else []) + talk


def race(makers: list, hedge_after: float = 1.2, hedge_max: int = 3, info: dict | None = None, live_max: int = 2,
         deadline: float | None = None):
    """04.12 night: гонка за первое слово. makers — [(имя, () -> генератор кусочков)] или
    (имя, fn, {"after": с, "cancel_prev": True}) — 03.12 brain: свой порог запуска (повтор того же Claude — только
    при настоящем зависании, ≥5 с без слова) и отмена зависшего первого.
    Первый стартует сразу; следующий — если все запущенные упали/вернули пусто, или прошло hedge_after с без слова
    и сейчас работает меньше live_max (упавший запасной сразу заменяется). По таймеру — только первые hedge_max. Кто первым дал слово — тот и отвечает,
    остальные закрываются. Закрыли саму гонку («стоп») — закрываются все запросы.
    info["won"] = имя победителя, info["errors"] = [(имя, ошибка)]. Все упали — последняя ошибка."""
    import queue
    import threading
    import time
    q: queue.Queue = queue.Queue()
    stop: set[int] = set()
    info = info if info is not None else {}
    info.setdefault("errors", [])

    def run(i: int, make) -> None:
        try:
            g = make()
            for d in g:
                if i in stop:
                    g.close()
                    q.put((i, "e", RuntimeError("отменён")))
                    return
                q.put((i, "d", d))
            q.put((i, "end", None))
        except BaseException as e:  # noqa: BLE001
            q.put((i, "e", e))

    started, failed, winner, last_err = 0, set(), None, None

    def opt(j: int) -> dict:
        return makers[j][2] if len(makers[j]) > 2 else {}

    def start() -> None:
        nonlocal started
        if opt(started).get("cancel_prev"):
            stop.update(range(started))   # повтор того же запроса: зависший первый больше не ждём
        threading.Thread(target=run, args=(started, makers[started][1]), daemon=True).start()
        # r3-robust: кто и когда стартовал — в запись llm (почему запасные не подключились при медленном Claude)
        info.setdefault("started", []).append((makers[started][0], round(time.time() - t_first, 2)))
        started += 1

    if not makers:
        raise RuntimeError("нет моделей")
    t_first = time.time()
    start()
    try:
        while True:
            live = started - len(failed)
            if winner is None and deadline and time.time() - t_first > deadline:
                # 21.12 r3-bugs (Тирпиц): ни слова за deadline с — честно «заняты», а не минуты тишины
                stop.update(range(len(makers)))
                raise TimeoutError(f"модели заняты: нет ответа за {deadline:.0f} с")
            # 21.12 r3-bugs: упавший заменяется сразу (как обещает docstring) — раньше после 429 Gemini
            # лимит hedge_max не пускал следующую, и чат минутами ждал зависшую Ollama
            if winner is None and started < len(makers) and (
                    live == 0 or (time.time() - t_first >= max(hedge_after, opt(started).get("after", 0))
                                  and (started < hedge_max or failed) and live < live_max)):
                start()
                continue
            try:
                i, kind, d = q.get(timeout=0.05 if winner is None else 60)
            except queue.Empty:
                if winner is not None:
                    break   # победитель молчит минуту — конец
                continue
            if winner is None:
                if kind == "d":
                    winner = i
                    info["won"] = makers[i][0]
                    stop.update(j for j in range(len(makers)) if j != i)
                    yield d
                else:
                    failed.add(i)
                    if kind == "e":
                        last_err = d
                        info["errors"].append((makers[i][0], d))
                    if len(failed) == len(makers):
                        raise last_err or RuntimeError("все модели вернули пустой ответ")
            elif i == winner:
                if kind == "d":
                    yield d
                elif kind == "e":
                    info["errors"].append((makers[i][0], d))
                    return   # оборвался посреди ответа — что успел, то и сказал
                else:
                    return
    finally:   # 03.12 brain: гонку закрыли («стоп») — все потоки бросают свои запросы на следующем кусочке
        stop.update(range(len(makers)))


if __name__ == "__main__":
    import sys
    import time
    t = time.time()
    for i, d in enumerate(stream([{"role": "user", "content": " ".join(sys.argv[1:]) or "Скажи привет одним словом."}],
                                 max_tokens=60)):
        if i == 0:
            print(f"[первое слово {time.time() - t:.2f} с]")
        print(d, end="", flush=True)
    print()

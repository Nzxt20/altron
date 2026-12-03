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


class Busy(RuntimeError):
    """429/529/нет денег — модель пропустить, взять следующую."""
    def __init__(self, status: int, retry_after: str | None = None):
        super().__init__(f"Claude HTTP {status}")
        self.status, self.retry_after = status, retry_after


def key() -> str:
    for p in (ROOT / "config" / "anthropic.key", Path("keys/Anthropic/api_key.txt")):
        try:
            k = p.read_text().strip()
            if k:
                return k
        except OSError:
            pass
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
    system, conv = split(msgs)
    if "c" not in _HTTP:
        _HTTP["c"] = httpx.Client(timeout=httpx.Timeout(60, connect=5, read=12))
    body = {"model": model, "max_tokens": max_tokens, "messages": conv, "stream": True}
    off = None if think else NO_THINK.get(next((k for k in NO_THINK if k in model), ""))
    if off and model not in _THINK_BAD:
        # 04.12 night: Haiku 5.5 по умолчанию скрыто «думает»: первое слово 1,7–3,8 с, а на коротком лимите токенов
        # (голос, 300) мышление съедало всё → пустой ответ (stop_reason max_tokens). Без мышления — ~1,0 с стабильно.
        body["thinking"] = off
    if system:
        body["system"] = system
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


def race(makers: list, hedge_after: float = 1.2, hedge_max: int = 3, info: dict | None = None, live_max: int = 2):
    """04.12 night: гонка за первое слово. makers — [(имя, () -> генератор кусочков)].
    Первый стартует сразу; следующий — если все запущенные упали/вернули пусто, или прошло hedge_after с без слова
    и сейчас работает меньше live_max (упавший запасной сразу заменяется). По таймеру — только первые hedge_max. Кто первым дал слово — тот и отвечает,
    остальные закрываются. info["won"] = имя победителя, info["errors"] = [(имя, ошибка)]. Все упали — последняя ошибка."""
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
                    return
                q.put((i, "d", d))
            q.put((i, "end", None))
        except BaseException as e:  # noqa: BLE001
            q.put((i, "e", e))

    started, failed, winner, last_start, last_err = 0, set(), None, time.time(), None

    def start() -> None:
        nonlocal started, last_start
        threading.Thread(target=run, args=(started, makers[started][1]), daemon=True).start()
        started += 1
        last_start = time.time()

    if not makers:
        raise RuntimeError("нет моделей")
    t_first = time.time()
    start()
    while True:
        live = started - len(failed)
        if winner is None and started < len(makers) and (
                live == 0 or (time.time() - t_first >= hedge_after and started < hedge_max and live < live_max)):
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

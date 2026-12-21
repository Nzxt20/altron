"""Стенд устойчивости голосового мозга (третий круг судей, r3-robust).

Без микрофона и без настоящего облака: поддельный сервер (молчит / 429 / пустой поток / норма),
подменённые claude_fast.stream, A.llm (запасной мозг), voice.offline, offline_gate.allowed.
Меряем, через сколько секунд от вызова VB.stream пришло первое слово и что сказано.
Запуск: venv/bin/python tools/judge/robust2.py [имя_сценария ...]
Годен: первое слово ≤ 8 с, ответ не пустой, без английских «мыслей».
"""
import os
import re
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ.setdefault("ALTRON_SELFTEST", "1")
sys.path.insert(0, "<папка Альтрона>/core")
import altron as A  # noqa: E402
import claude_fast  # noqa: E402
import httpx  # noqa: E402
import live_tools  # noqa: E402
import netwatch  # noqa: E402
import offline_gate  # noqa: E402
import voice  # noqa: E402
import voice_brain as VB  # noqa: E402

A.log = lambda *a, **k: None
LIMIT = 8.0


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        mode = self.path.strip("/").split("/")[0]
        n = int(self.headers.get("content-length") or 0)
        self.rfile.read(n)
        if mode == "hang":
            time.sleep(90)
            return
        if mode == "429":
            self.send_response(429)
            self.send_header("retry-after", "60")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        if mode == "ollok":   # Ollama этого Мака: /api/chat потоком
            for w in ["Без интернета ", "отвечаю сам."]:
                self.wfile.write(('{"message":{"content":"%s"}}\n' % w).encode())
                self.wfile.flush()
            return
        if mode == "ok":
            time.sleep(1.0)
            for w in ["Всё ", "в порядке."]:
                self.wfile.write(f'data: {{"choices":[{{"delta":{{"content":"{w}"}}}}]}}\n\n'.encode())
                self.wfile.flush()
        self.wfile.write(b"data: [DONE]\n\n")

    def do_GET(self):
        if self.path.strip("/").split("/")[0] == "hang":
            time.sleep(90)
            return
        self.send_response(200)
        self.end_headers()


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
srv.daemon_threads = True
PORT = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
s = socket.socket()
s.bind(("127.0.0.1", 0))
DEAD = s.getsockname()[1]   # порт, где никто не слушает: «нет интернета»
s.close()


def compat(mode, **per):
    """mode — для всех поставщиков; per — свой режим поставщику: compat("hang", gemini="429", groq="ok")."""
    def ep(p):
        m = per.get(p, mode)
        return (f"http://127.0.0.1:{DEAD if m == 'refused' else PORT}/{m}/v1", "x")
    VB._endpoint = ep


def claude(kind, text="Москва — столица России. ", delay=0.8):
    def fake(msgs, model="", max_tokens=0, tmo=None, think=False):
        if kind == "hang":
            with httpx.Client() as c:
                with c.stream("POST", f"http://127.0.0.1:{PORT}/hang/v1/messages", json={},
                              timeout=tmo or httpx.Timeout(30, connect=2.5, read=6)) as r:
                    yield from r.iter_lines()
            return
        if kind == "busy":
            raise claude_fast.Busy(529)
        if kind == "refused":
            raise httpx.ConnectError("[Errno 61] Connection refused")
        if kind == "search":   # первый раз мозг просит поиск, после данных — отвечает
            time.sleep(0.8)
            if any("Больше не проси поиск" in m["content"] for m in msgs):
                yield "Завтра в Ташкенте минус два, ясно. "
            else:
                yield "[[поиск: погода завтра]]"
            return
        if kind == "empty":
            time.sleep(0.5)
            return
        time.sleep(delay)
        if kind == "break":
            yield text
            time.sleep(0.3)
            raise httpx.ReadError("обрыв посреди ответа")
        for w in text.split(" "):
            if w:
                yield w + " "
    claude_fast.stream = fake


def llm(kind, secs=0.0, text="Нормально."):
    def fake(*a, **k):
        time.sleep(secs)
        return "" if kind == "empty" else text
    A.llm = fake
    VB._free_llm = lambda m, mt, t, lim: fake()   # 21.12: ранний запасной — только FreeLLMAPI (audit #119)


THINK = ("The user asks about the capital of France. We need to answer in Russian, briefly.\n\n"
         "Столица Франции — Париж.")

SCEN = {
    # имя: (описание, настройка)
    "hang_all": ("облако висит, запасной мозг тоже", lambda: (claude("hang"), compat("hang"), llm("ok", 120))),
    "hang_fb_ok": ("облако висит, запасной отвечает за 2 с", lambda: (claude("hang"), compat("hang"), llm("ok", 2))),
    "busy_all": ("429/529 у всех, запасной висит", lambda: (claude("busy"), compat("429"), llm("ok", 120))),
    "busy_fb_ok": ("429/529 у всех, запасной за 1 с", lambda: (claude("busy"), compat("429"), llm("ok", 1))),
    "free_none_llm_ok": ("облако висит, FreeLLMAPI нет, Groq-запасной за 2 с", lambda: (
        claude("hang"), compat("hang"), llm("ok", 2), setattr(VB, "_free_llm", lambda *a: ""))),
    "busy_fb_slow": ("429/529 у всех, запасной за 9 с", lambda: (claude("busy"), compat("429"), llm("ok", 9))),
    "refused": ("нет интернета, сторож ещё не заметил", lambda: (claude("refused"), compat("refused"), llm("ok", 120))),
    "refused_net_down": ("нет интернета, сторож не заметил, проверка сети: нет", lambda: (
        claude("refused"), compat("refused"), llm("ok", 120), setattr(voice, "offline", ORIG[0]),
        setattr(offline_gate, "allowed", lambda: False), setattr(netwatch, "online", lambda timeout=0.7: False))),
    # срок 21.12: офлайн-мозг на втором Маке (11435) пропал — за 2 с откат на Ollama этого Мака (11434)
    "second_mac_gone": ("нет интернета, второй Мак (11435) молчит, свой Ollama жив", lambda: (
        setattr(voice, "offline", lambda: True), setattr(offline_gate, "allowed", lambda: True),
        setattr(VB, "REMOTE_OLLAMA", f":{PORT}/hang"), setattr(VB, "LOCAL_OLLAMA", f":{PORT}/ollok"), VB._OLL.update(url=""),
        A.CFG["brain"].update(url=f"http://127.0.0.1:{PORT}/hang/v1"), llm("ok", 120))),
    "offline_ollama_hang": ("нет интернета, офлайн-мозг грузится (молчит)",
                            lambda: (setattr(voice, "offline", lambda: True), setattr(offline_gate, "allowed", lambda: True),
                                     A.CFG["brain"].update(url=f"http://127.0.0.1:{PORT}/hang/v1"), llm("ok", 120))),
    "offline_gate_off": ("нет интернета, офлайн-мозг выключен", lambda: (
        setattr(voice, "offline", lambda: True), setattr(offline_gate, "allowed", lambda: False), llm("ok", 120))),
    "midstream_break": ("поток оборвался посреди ответа", lambda: (claude("break"), compat("hang"), llm("ok", 120))),
    "empty_all": ("все модели вернули пустой ответ", lambda: (claude("empty"), compat("empty"), llm("empty", 0.5))),
    "think_en": ("запасной прислал «мысли» по-английски", lambda: (claude("busy"), compat("429"), llm("ok", 1, THINK))),
    "normal": ("обычный ответ Claude (0,8 с)", lambda: (claude("ok", "Сейчас пятнадцать градусов, ясно. "), compat("hang"), llm("ok", 120))),
    # 21.12 (altron-judges): квота Gemini выбрана — в гонке он сразу 429; ответ не должен из-за этого ждать
    "claude_slow_gemini_429": ("Claude 2,5 с, Gemini сразу 429", lambda: (
        claude("ok", "Сейчас пятнадцать градусов, ясно. ", delay=2.5), compat("hang", gemini="429"), llm("ok", 120))),
    "claude_busy_gemini_429_groq_ok": ("Claude 529, Gemini 429, Groq отвечает", lambda: (
        claude("busy"), compat("hang", gemini="429", groq="ok"), llm("ok", 120))),
    "claude_hang_gemini_429_groq_ok": ("Claude висит, Gemini 429, Groq отвечает", lambda: (
        claude("hang"), compat("hang", gemini="429", groq="ok"), llm("ok", 120))),
    # r3-critic №8: «pogoda zavtra» при плохой сети — поиск внутри ответа считается в общий потолок
    "search_fast": ("мозг просит поиск, поиск 0,5 с", lambda: (claude("search"), compat("hang"), llm("ok", 120),
                                                         setattr(live_tools, "lookup", lambda q, cap=None: (time.sleep(0.5), "Завтра −2")[1]))),
    "search_slow": ("мозг просит поиск, поиск висит 20 с", lambda: (claude("search"), compat("hang"), llm("ok", 120),
                                                             setattr(live_tools, "lookup", lambda q, cap=None: (time.sleep(20), "")[1]))),
    "claude_hang_gemini_ok": ("Claude висит, Gemini отвечает", lambda: (claude("hang"), compat("ok"), llm("ok", 120))),
}

ORIG = (voice.offline, offline_gate.allowed, dict(A.CFG["brain"]), A.llm, claude_fast.stream, VB._endpoint)
FREE = VB._free_llm
LOOKUP, ONLINE = live_tools.lookup, netwatch.online


def run(name):
    voice.offline, offline_gate.allowed, brain, A.llm, claude_fast.stream, VB._endpoint = ORIG
    A.CFG["brain"] = dict(brain)
    live_tools.lookup, netwatch.online = LOOKUP, ONLINE
    VB.REMOTE_OLLAMA, VB.LOCAL_OLLAMA = ":11435", ":11434"
    VB._free_llm = FREE
    voice.offline = lambda: False
    VB._busy_until.clear()
    VB._left.clear()
    voice.NET["bad_until"] = 0
    A.STATE["smart"] = True
    A.STATE.pop("voice_http", None)
    SCEN[name][1]()
    msgs = [{"role": "system", "content": "тест"}, {"role": "user", "content": "как дела"}]
    t = time.time()
    first, out = None, []
    for d in VB.stream(msgs):
        if first is None and d.strip():
            first = time.time() - t
        out.append(d)
    total = time.time() - t
    text = "".join(out).strip()
    bad = []
    if first is None or first > LIMIT:
        bad.append("молчит дольше 8 с" if first else "ни слова")
    if re.search(r"\b(the user|we need)\b", text, re.I):
        bad.append("английские мысли")
    return first, total, text, bad


if __name__ == "__main__":
    names = sys.argv[1:] or list(SCEN)
    worst, fails = 0.0, 0
    print(f"{'сценарий':24} {'1-е слово':>9} {'всего':>6}  ответ")
    for n in names:
        first, total, text, bad = run(n)
        worst = max(worst, first or 99)
        fails += bool(bad)
        print(f"{n:24} {first if first is not None else -1:9.1f} {total:6.1f}  {text[:70]!r} {'✗ ' + ', '.join(bad) if bad else '✓'}",
              flush=True)
    print(f"ИТОГ: худшее первое слово {worst:.1f} с, провалов {fails} из {len(names)}", flush=True)
    os._exit(0)

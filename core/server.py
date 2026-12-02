"""Альтрон — локальный интерфейс. Только 127.0.0.1, в сеть не выходит.

Запуск: venv/bin/python core/server.py   →  http://127.0.0.1:7777
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

import numpy as np
import uvicorn
from fastapi import FastAPI, File, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).parent))
import no_launch  # noqa: F401,E402 — 02.12: Календарь/Почту/Контакты открыть по делу и закрыть за собой
import altron as A  # noqa: E402

UI = A.ROOT / "ui"
AUDIO = A.ROOT / "cache" / "audio"
AUDIO.mkdir(parents=True, exist_ok=True)
KBD = Path(__file__).parent / "kbd" / "kbd"
STEP = 0.03  # шаг огибающей голоса, секунд

app = FastAPI(title="Альтрон")


try:   # 03.12 jarvis-security: проверка при старте (права, ключи, claude CLI, журнал аудита) — в фоне
    import security_plus as _sp
    _sp.preflight_async()
except Exception:  # noqa: BLE001
    pass


@app.middleware("http")
async def _origin_guard(request, call_next):   # 02.12 jarvis-security: чужие сайты (CSRF) и DNS-rebinding не проходят
    try:
        import security_ops
        import security_plus   # 03.12: телефон через Tailscale — только с кодом сопряжения
        tok = request.headers.get("x-altron-token") or request.cookies.get("altron_token")
        if not security_ops.origin_ok(request.headers.get("origin"), request.headers.get("host")) and \
                not security_plus.remote_ok(request.headers.get("host") or "", tok):
            from fastapi.responses import JSONResponse
            security_ops.audit("origin_block", origin=request.headers.get("origin"), host=request.headers.get("host"),
                               path=str(request.url.path))
            return JSONResponse({"error": "forbidden origin"}, status_code=403)
    except ImportError:
        pass
    return await call_next(request)
EXAMS: dict[str, dict] = {}


class Msg(BaseModel):
    text: str


class Answer(BaseModel):
    exam_id: str
    index: int
    answer: str


class Pulse(BaseModel):
    id: str


class Toggle(BaseModel):
    smart: bool | None = None
    keyboard: bool | None = None


SETTINGS = {"keyboard": True}

import workspace  # noqa: E402  — проекты-папки, терминал во вкладке, кнопка слуха
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml
app.include_router(workspace.router)


# ---------- голос: say → wav → огибающая громкости ----------
def synth(text: str) -> dict | None:
    import voice
    vid = f"{int(time.time() * 1000)}"
    wav = AUDIO / f"{vid}.wav"
    if not voice.to_wav(text, wav, A.CFG):
        return None
    env = voice.envelope(wav, STEP)
    (AUDIO / f"{vid}.env").write_text(
        "\n".join(f"{i * STEP:.3f} {0.08 + 0.92 * e:.3f}" for i, e in enumerate(env)), encoding="utf-8")
    for old in sorted(AUDIO.glob("*"))[:-60]:  # держим только последние ответы
        old.unlink(missing_ok=True)
    return {"id": vid, "url": f"/audio/{vid}.wav", "step": STEP, "envelope": env}


def respond(text: str, reply: str, speak: bool = True) -> dict:
    A.record(A.CFG["owner"], text)
    A.record(A.CFG["name"], reply)
    out = {"reply": reply, "smart": A.STATE["smart"]}
    if speak:
        out["voice"] = synth(reply)
    return out


# ---------- API ----------
@app.get("/mini", response_class=HTMLResponse)
def mini():
    """Компактный режим для «Altron Mini»: чат + карточки действий."""
    return (UI / "mini.html").read_text(encoding="utf-8")


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    """Свой дашборд YouTube (оба канала) — данные из /api/dashboard (core/yt_dash.py)."""
    return (UI / "dashboard.html").read_text(encoding="utf-8")


@app.get("/ui/{name}")
def ui_asset(name: str):
    """Общие стиль/анимации интерфейса (altron-theme.css, altron-motion.js)."""
    p = UI / Path(name).name
    if p.suffix not in (".css", ".js") or not p.exists():
        return JSONResponse({"error": "нет"}, 404)
    return FileResponse(p, headers={"Cache-Control": "no-cache"})


@app.get("/api/vox")
def api_vox():
    """Громкость голоса Альтрона (пишет voice_out, когда говорит слух) — окно пульсирует в такт."""
    try:
        t, lv = (A.ROOT / "cache" / "vox").read_text().split()
        return {"t": float(t), "lv": float(lv), "now": time.time()}
    except (OSError, ValueError):
        return {"t": 0, "lv": 0, "now": time.time()}


@app.get("/api/scene")
def api_scene(since: float = 0):
    """Сцена во весь экран для большого чата (пишет yt_dash.open_page). Опрос заодно отмечает, что чат открыт."""
    (A.ROOT / "cache" / "ui_seen").touch()
    p = A.ROOT / "cache" / "scene.json"
    try:
        sc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return sc if sc.get("id", 0) > since and time.time() - sc["id"] < 30 else {}


@app.get("/api/dashboard")
def api_dashboard(force: int = 0):
    import yt_dash
    yt_dash.start_bg()
    return yt_dash.collect(force=bool(force))


@app.get("/", response_class=HTMLResponse)
def index():
    return (UI / "index.html").read_text(encoding="utf-8")


@app.get("/audio/{name}")
def audio(name: str):
    p = AUDIO / Path(name).name
    return FileResponse(p) if p.exists() else JSONResponse({"error": "нет"}, 404)


@app.post("/api/chat")
def chat(m: Msg):
    text = m.text.strip()
    low = re.sub(r"^(привет,?\s*)?(альтрон|altron)[,!\s]*", "", text.lower()).strip()
    if low.startswith("экзамен") or "сдай экзамен" in low:
        return respond(text, start_exam(re.sub(r".*экзамен", "", low).strip()))
    reply = A.handle(text)
    return respond(text, reply or "До связи.")


# ---------- чаты, как в ChatGPT/Claude ----------
CHATS = A.MEM / "chats"
CHATS.mkdir(parents=True, exist_ok=True)
CHAT_MARK = "\x00chat"


class Send(BaseModel):
    text: str
    chat_id: str | None = None
    speak: bool = False
    model: str = "auto"      # auto | groq:<id> | free:<id> | local:<id>
    project: str | None = None   # папка-проект нового чата (workspace.py)


def load_chat(cid: str) -> dict:
    p = CHATS / f"{Path(cid).name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"id": cid, "title": "", "messages": []}


def save_chat(c: dict) -> None:
    c["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    (CHATS / f"{c['id']}.json").write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")


@app.get("/api/chats")
def chats():
    items = []
    for p in A.real(CHATS.glob("*.json")):
        try:
            c = json.loads(p.read_text(encoding="utf-8"))
            items.append({"id": c["id"], "title": c.get("title") or "Новый чат", "updated": c.get("updated", "")})
        except (json.JSONDecodeError, KeyError):
            pass
    return {"chats": sorted(items, key=lambda x: x["updated"], reverse=True)}


@app.get("/api/chats/{cid}")
def chat_get(cid: str):
    return load_chat(cid)


@app.delete("/api/chats/{cid}")
def chat_delete(cid: str):
    (CHATS / f"{Path(cid).name}.json").unlink(missing_ok=True)
    return {"ok": True}


from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout  # noqa: E402

POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="cmd")
LONG = [(r"^(исследуй|исследование|проведи исследование)", "Исследую (это несколько минут)…"),
        (r"^(найди|поищи|загугли|узнай|search)\b", "Ищу в интернете…"),
        (r"^изучи", "Изучаю…"), (r"(очисти|почисти|что можно удалить|освободи место)", "Сканирую Mac (только чтение)…"),
        (r"(экран|на экране)", "Смотрю на экран…"), (r"^(перескажи|пересказ)", "Пересказываю…"),
        (r"(экзамен)", "Готовлю экзамен…"), (r"(отч[её]т|как там).{0,20}(мак|macbook|компьютер)", "Проверяю Mac…"),
        (r"инстаграм|instagram|телеграм|telegram", "Связываюсь…")]


def status_label(text: str) -> str:
    low = re.sub(r"^(привет,?\s*)?(альтрон|altron)[,!\s]*", "", text.lower()).strip()
    return next((lab for pat, lab in LONG if re.search(pat, low)), "")


GROQ_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3-32b", "llama-3.3-70b-versatile"]
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
GEMINI_KEY = A.ROOT / "config" / "gemini.key"
GEMINI_MODELS = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-flash-lite-latest"]
OPENROUTER_URL = "https://openrouter.ai/api/v1"
OPENROUTER_KEY = A.ROOT / "config" / "openrouter.key"
OPENROUTER_MODELS = ["baidu/ernie-5.5-flash-preview:free", "nvidia/nemotron-3-ultra-550b-a55b:free",
                     "nvidia/nemotron-3.5-lightning:free", "google/gemma-4-31b-it:free"]
OPENAI_URL = "https://api.openai.com/v1"
OPENAI_KEY = A.ROOT / "config" / "openai.key"
OPENAI_MODELS = ["gpt-6-luna", "gpt-5-mini"]   # платные, с баланса OpenAI
ANTHROPIC_URL = "https://api.anthropic.com/v1"   # 01.12: Claude (OpenAI-совместимый вход), платно
ANTHROPIC_KEY = A.ROOT / "config" / "anthropic.key"
ANTHROPIC_MODELS = ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"]
FREE_PICK = ["auto", "qwen3.5-397b", "nemotron-3-ultra-550b", "gpt-oss-120b", "qwen3.6-27b", "llama-3.3-70b",
             "mistral-small-3.2-24b", "nemotron-3.5-lightning", "gemma-4-31b-heretic"]
# Ответы каких моделей можно брать в обучение своей модели (открытые лицензии; не Claude/GPT/Gemini — запрещено их условиями)
OPEN_MODELS = re.compile(r"gpt-oss|qwen|llama|mistral|nemotron|gemma|deepseek", re.I)
TRAIN_DIR = A.ROOT / "memory" / "training"


def _ollama_models() -> list[str]:
    import httpx
    try:
        tags = httpx.get(A.CFG["brain"]["url"].replace("/v1", "") + "/api/tags", timeout=2).json()["models"]
        return [t["name"] for t in tags if "embed" not in t["name"]]
    except Exception:  # noqa: BLE001
        return []


@app.get("/api/models")
def models():
    """Модели для выбора в чате: облако Groq, бесплатные облачные (FreeLLMAPI), локальные (Ollama)."""
    groups = [{"name": "Авто", "items": [{"id": "auto", "label": "Авто (самое быстрое)"}]}]
    if (A.ROOT / (A.CFG.get("groq") or {}).get("key_file", "config/groq.key")).exists():
        groups.append({"name": "Groq — самые быстрые", "items": [{"id": f"groq:{x}", "label": x.split("/")[-1]} for x in GROQ_MODELS]})
    if GEMINI_KEY.exists():
        groups.append({"name": "Google Gemini", "items": [{"id": f"gemini:{x}", "label": x} for x in GEMINI_MODELS]})
    if ANTHROPIC_KEY.exists():
        groups.append({"name": "Claude (платно)", "items": [{"id": f"anthropic:{x}", "label": x} for x in ANTHROPIC_MODELS]})
    if OPENAI_KEY.exists():
        groups.append({"name": "OpenAI (платно)", "items": [{"id": f"openai:{x}", "label": x} for x in OPENAI_MODELS]})
    if OPENROUTER_KEY.exists():
        groups.append({"name": "OpenRouter (бесплатные)", "items": [{"id": f"openrouter:{x}", "label": x.split("/")[-1].replace(":free", "")} for x in OPENROUTER_MODELS]})
    if (A.ROOT / A.CFG["smart"]["key_file"]).exists():
        groups.append({"name": "Бесплатные облачные", "items": [{"id": f"free:{x}", "label": x} for x in FREE_PICK]})
    local = _ollama_models()
    if local:
        groups.append({"name": "Локальные — без интернета", "items": [{"id": f"local:{x}", "label": x} for x in local]})
    return {"groups": groups, "default": "auto"}


HARD = re.compile(r"объясни|подробн|почему|сравни|проанализ|разбер|напиши (код|скрипт|программ|статью|сценарий|пост)|код|"
                  r"функци|ошибк|алгоритм|докажи|план|стратег|посчитай|реши|задач|истори|перевед|переведи|составь|"
                  r"придумай|идеи|отзыв|обзор", re.I)


GROQ_BUSY: dict[str, float] = {}   # модель Groq → до какого времени пропускать (после «429»)


def is_simple(text: str) -> bool:
    """Простой вопрос (короткий, без анализа/кода) — отвечает быстрая модель и бережёт лимит большой."""
    return len(text.split()) <= 12 and not HARD.search(text) and "\n" not in text.strip()


def model_chain(choice: str, text: str = "") -> list[tuple[str, str]]:
    import netwatch
    if netwatch.is_offline():   # нет интернета: сразу офлайн-мозг, не ждать облако
        local = ("local", A.CFG["brain"]["model"])
        if choice and choice.startswith("local:"):
            return [("local", choice.split(":", 1)[1]), local] if choice != f"local:{local[1]}" else [local]
        return [local]
    gq = A.CFG.get("groq") or {}
    auto = []
    if A.STATE["smart"] and gq and (A.ROOT / gq.get("key_file", "config/groq.key")).exists():
        fast, big = ("groq", "openai/gpt-oss-20b"), ("groq", gq["model"])
        auto += [fast, big] if text and is_simple(text) else [big, fast]   # у 20b свой лимит: при 429 на 120b — сюда
    if A.STATE["smart"] and ANTHROPIC_KEY.exists():
        auto.append(("anthropic", ANTHROPIC_MODELS[0]))   # Haiku: быстрый и умный запас после Groq (~0,7 с)
    if A.STATE["smart"] and OPENAI_KEY.exists():
        auto.append(("openai", OPENAI_MODELS[0]))   # Luna: платный, но копеечный запас сразу после Groq
    if A.STATE["smart"] and GEMINI_KEY.exists():
        auto.append(("gemini", GEMINI_MODELS[0]))   # свой большой дневной лимит, ~2 с
    if A.STATE["smart"] and (A.ROOT / A.CFG["smart"]["key_file"]).exists():
        auto.append(("free", A.CFG["smart"]["model"]))
    if A.STATE["smart"] and OPENROUTER_KEY.exists():
        auto.append(("openrouter", OPENROUTER_MODELS[0]))   # ~50 запросов в день — последний облачный запасной
    import offline_gate
    if offline_gate.allowed():
        auto.append(("local", A.CFG["brain"]["model"]))
    if not choice or choice == "auto" or ":" not in choice:
        return auto
    kind, model = choice.split(":", 1)
    if kind not in ("groq", "free", "local", "gemini", "openrouter", "openai", "anthropic"):
        return auto
    return [(kind, model)] + [x for x in auto if x != (kind, model)]


def _stream_raw(kind: str, model: str, msgs: list[dict], budget: int = 1200):
    """Поток кусочков текста от выбранной модели."""
    import httpx
    if kind == "local":
        import offline_gate; offline_gate.check()  # днём при интернете qwen3:8b не грузим
        url = A.CFG["brain"]["url"].replace("/v1", "") + "/api/chat"
        with httpx.stream("POST", url, timeout=600, json={"model": model, "messages": msgs, "stream": True, "think": False,
                                                         "keep_alive": "10m", "options": {"num_predict": budget, "temperature": 0.4}}) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if line.strip():
                    d = json.loads(line).get("message", {}).get("content") or ""
                    if d:
                        yield d
        return
    if kind == "groq":
        gq = A.CFG["groq"]
        url, key = gq["url"], (A.ROOT / gq.get("key_file", "config/groq.key")).read_text().strip()
        body = {"model": model, "messages": msgs, "stream": True, "max_tokens": budget, "temperature": 0.4}
        if "gpt-oss" in model:
            body["reasoning_effort"] = "low"
        timeout = 30
    elif kind == "openrouter":
        url, key = OPENROUTER_URL, OPENROUTER_KEY.read_text().strip()
        body = {"model": model, "messages": msgs, "stream": True, "max_tokens": budget, "temperature": 0.4}
        timeout = 60
    elif kind == "openai":
        url, key = OPENAI_URL, OPENAI_KEY.read_text().strip()
        body = {"model": model, "messages": msgs, "stream": True, "max_completion_tokens": budget + 300,
                "reasoning_effort": "low"}
        timeout = 30
    elif kind == "anthropic":
        url, key = ANTHROPIC_URL, ANTHROPIC_KEY.read_text().strip()
        body = {"model": model, "messages": msgs, "stream": True, "max_tokens": budget + 300}   # без temperature (400)
        timeout = 60
    elif kind == "gemini":
        url, key = GEMINI_URL, GEMINI_KEY.read_text().strip()
        body = {"model": model, "messages": msgs, "stream": True, "max_tokens": budget, "temperature": 0.4}
        timeout = 30
    else:
        sc = A.CFG["smart"]
        url, key = sc["url"], (A.ROOT / sc["key_file"]).read_text().strip()
        body = {"model": model, "messages": msgs, "stream": True, "max_tokens": budget, "temperature": 0.4,
                "think": False, "reasoning": {"enabled": False}}
        timeout = 25   # 03.12 release: было 120 — при «All models exhausted» чат ждал зря
    think = False
    # 03.12 release: облако может «зависнуть» без единого байта (Haiku молчал 60 с) — ждём кусок ≤12 с, дальше следующая модель
    with httpx.stream("POST", f"{url}/chat/completions", timeout=httpx.Timeout(timeout, connect=5, read=12),
                      headers={"Authorization": f"Bearer {key}"}, json=body) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line.startswith("data: ") or line.endswith("[DONE]"):
                continue
            d = (json.loads(line[6:]).get("choices") or [{}])[0].get("delta", {}).get("content") or ""
            if "<think>" in d:
                think = True
            if think:
                if "</think>" in d:
                    think, d = False, d.split("</think>", 1)[1]
                else:
                    continue
            if d:
                yield d


def stream_from(kind: str, model: str, msgs: list[dict], budget: int = 1200):
    """Поток ответа модели + защита от «черновика рассуждений» (Here's a thinking process…):
    начало придерживаем; если это черновик — берём итог из него, а без итога — ошибка, и цепочка
    переходит к следующей модели (хозяин черновик не видит, в обучающие данные он не попадает)."""
    gen = _stream_raw(kind, model, msgs, budget)
    head = ""
    for d in gen:
        head += d
        if len(head) >= 160 or "\n\n" in head:
            break
    if A.DRAFT_RE.match(head):
        clean = A.undraft(head + "".join(gen))
        if not clean:
            raise RuntimeError("модель прислала черновик рассуждений вместо ответа")
        yield clean
        return
    if head:
        yield head
    yield from gen


def learn_sample(user: str, answer: str, model: str) -> None:
    """Каждый обмен в чате — пример для дообучения своей модели (только ответы открытых моделей)."""
    if model == "command" or not OPEN_MODELS.search(model) or answer.startswith(A.BRAIN_ERRORS) \
            or "недоступен" in answer or len(answer) < 2:
        return
    TRAIN_DIR.mkdir(parents=True, exist_ok=True)
    row = {"messages": [{"role": "user", "content": user}, {"role": "assistant", "content": answer}],
           "model": model, "source": "chat", "t": int(time.time())}
    with (TRAIN_DIR / f"chat-{time.strftime('%Y-%m-%d')}.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


@app.post("/api/send")
def send(m: Send):
    """Сообщение в чат. Команды выполняются сразу, обычный разговор — потоком по словам (SSE)."""
    from fastapi.responses import StreamingResponse
    import httpx
    cid = m.chat_id or f"{int(time.time() * 1000)}"
    c = load_chat(cid)
    if m.project and not c.get("project"):
        c["project"] = m.project
    text = m.text.strip()
    history = [{"role": x["role"], "content": x["content"]} for x in c["messages"]]
    c["messages"].append({"role": "user", "content": text, "t": time.time()})
    if not c["title"]:
        c["title"] = text[:48]
    def ev(obj: dict) -> str:
        return "data: " + json.dumps(obj, ensure_ascii=False) + "\n\n"

    def finish(answer: str, model: str = "command"):
        c["messages"].append({"role": "assistant", "content": answer, "t": time.time(), "model": model})
        ctx = A.STATE.get("chat_ctx") or {}
        moved = ctx.get("project") if ctx.get("id") == cid and ctx.get("project") != c.get("project") else None
        if moved:   # repo_cmd: «работай в этой папке» / клон — чат переезжает в проект
            c["project"] = moved
        save_chat(c)
        A.record(A.CFG["owner"], text)
        A.record(A.CFG["name"], answer)
        learn_sample(text, answer, model)
        out = {"done": True, "chat_id": cid, "title": c["title"]}
        if moved:
            out["project"] = moved
        import terminal
        if model != "command":
            terminal.LAST.update(answer=answer, at=time.time())   # «выполни сам» берёт команды отсюда
        pf = terminal.prefs()
        if pf.get("ding"):
            terminal.ding()
        if m.speak or pf.get("speak"):
            out["voice"] = synth(answer)
        return ev(out)

    def stream():
        yield ev({"chat_id": cid, "title": c["title"]})
        # Долгие команды (найди, исследуй, очистка…) — сразу статус с таймером, чтобы не казалось, что всё зависло.
        label = status_label(text)
        import installer
        A.STATE["chat_ctx"] = {"id": cid, "title": c["title"], "history": history[-12:],
                             "cwd": workspace.project_path(c.get("project"))}   # установщик привязывает инструменты к агенту чата
        installer.drain()
        job = POOL.submit(A.handle, text, lambda t: CHAT_MARK)
        t0 = time.time()
        shown = ""
        while True:
            try:
                reply = job.result(timeout=1.0 if label else 0.3)
                break
            except FutureTimeout:
                secs = int(time.time() - t0)
                step = installer.drain()   # шаги установки — в чат по ходу
                if step:
                    shown += step
                    yield ev({"delta": step})
                elif not shown and (label or secs >= 2):
                    yield ev({"status": label or "Думаю…", "secs": secs})
            except Exception as e:  # noqa: BLE001
                reply = f"Ошибка: {e}"
                A.log("send_error", error=str(e)[:300])
                break
        if reply != CHAT_MARK:
            tail = installer.drain()
            yield ev({"delta": tail + (reply or "До связи.")})
            yield finish(shown + tail + (reply or "До связи."))
            return
        import live_tools
        if live_tools.needs(text):
            yield ev({"status": "Ищу свежие данные в интернете…", "secs": 0})
        msgs = A.build_messages(text, history, agent=installer.chat_agent(c["title"]), light=is_simple(text))
        msgs = [{**x, "content": x["content"].replace(" /no_think", "")} for x in msgs]
        if c.get("project") and c["project"] != "general":   # чат в папке-проекте: модель знает, где работает
            msgs.insert(1, {"role": "system", "content": f"Этот чат открыт в папке проекта {workspace.project_path(c['project'])}. "
                            "Терминал и терминал-агент работают в ней."})
        simple = is_simple(text)
        import netwatch
        if simple or netwatch.is_offline():   # лёгкий запрос или офлайн (локальная модель считает каждый токен сама): память короче, запас на ответ меньше — у Groq лимит 8000 ток/мин считает и их
            msgs = [({**x, "content": x["content"][:700].rsplit("\n", 1)[0] + "\n…"}
                     if x["role"] == "system" and x["content"].startswith("Из твоей памяти") and len(x["content"]) > 700 else x)
                    for x in msgs]
        budget = 400 if simple else 1200
        buf = ""
        for kind, model in model_chain(m.model, text):
            if GROQ_BUSY.get(model, 0) > time.time():   # лимит Groq в минуту кончился — не ждать «429» каждый раз
                continue
            try:
                yield ev({"model": f"{kind}:{model}"})
                for d in live_tools.searching(lambda mm, k=kind, md=model: stream_from(k, md, mm, budget), msgs):
                    buf += d
                    yield ev({"delta": d})
                if buf.strip():
                    try:   # 01.12: чат-мозг заявил «открыл/запустил», а инструментов у него нет — честная пометка
                        import task_agent
                        if task_agent.lie(buf):
                            A.log("chat_lie", phrase=text[:120], answer=buf[:200], model=model)
                            buf += task_agent.HONEST
                            yield ev({"delta": task_agent.HONEST})
                    except Exception:  # noqa: BLE001
                        pass
                    yield finish(buf.strip(), f"{kind}:{model}")
                    return
            except Exception as e:  # noqa: BLE001 — следующая модель цепочки
                A.log("model_fallback", model=f"{kind}:{model}", reason=str(e)[:200])
                resp = getattr(e, "response", None)
                if kind == "groq" and resp is not None and resp.status_code == 429:
                    try:
                        wait = float(resp.headers.get("retry-after") or 30)
                    except ValueError:
                        wait = 30
                    GROQ_BUSY[model] = time.time() + min(max(wait, 60), 3600)   # 03.12 release: было ≥10 с — каждый 3-й ответ снова ловил 429 (+1–2 с)
                elif kind == "free":   # 03.12 release: FreeLLMAPI 429/502 «All models exhausted» — 5 мин не спрашивать
                    GROQ_BUSY[model] = time.time() + 300
                if buf:
                    yield finish(buf.strip(), f"{kind}:{model}")
                    return
        err = "Мозг недоступен: ни одна модель не ответила."
        yield ev({"delta": err})
        yield finish(err)

    return StreamingResponse(stream(), media_type="text/event-stream")


class CleanReq(BaseModel):
    ids: list[int] = []
    confirm_runtime: bool = False


@app.get("/api/cleanup/scan")
def cleanup_scan():
    import cleanup
    d = cleanup.scan()
    return {**d, "summary": cleanup.summary(d),
            "items": sorted(d["items"], key=lambda i: -i["size"])}


@app.post("/api/cleanup/delete")
def cleanup_delete(r: CleanReq):
    import cleanup
    return cleanup.delete(r.ids, r.confirm_runtime)


@app.post("/api/stop")
def stop():
    """Кнопка ■ и «стоп»: оборвать любую речь Альтрона (окно, слух, приветствие)."""
    (A.ROOT / "cache" / "stop.flag").write_text(str(time.time()))
    subprocess.run(["pkill", "-x", "afplay"], check=False)
    A.log("stop", source="ui")
    return {"ok": True}


@app.post("/api/speak")
def speak(m: Msg):
    return {"voice": synth(m.text)}


@app.post("/api/pulse")
def pulse(p: Pulse):
    """Браузер начал играть голос → подсветка клавиатуры в такт."""
    env = AUDIO / f"{Path(p.id).name}.env"
    if SETTINGS["keyboard"] and KBD.exists() and env.exists():
        subprocess.Popen([str(KBD), "play", str(env)])
    return {"ok": True}


@app.get("/api/ping")
async def ping():   # async: отвечает из цикла событий, даже если все потоки заняты ответами мозга (для сторожа)
    return {"ok": True}


@app.get("/api/status")
def status():
    import psutil
    bat = psutil.sensors_battery()
    vm = psutil.virtual_memory()
    try:
        ext = psutil.disk_usage(OWN.ext_disk() or "/")
        ext_free = round(ext.free / 2**30)
    except FileNotFoundError:
        ext_free = None
    return {
        "name": A.CFG["name"], "owner": A.CFG["owner"], "smart": A.STATE["smart"],
        "keyboard": SETTINGS["keyboard"], "owner": A.CFG.get("owner", ""), "model": (A.CFG["smart"] if A.STATE["smart"] else A.CFG["brain"])["model"],
        "battery": round(bat.percent) if bat else None, "charging": bool(bat and bat.power_plugged),
        "cpu": psutil.cpu_percent(interval=0.2), "mem": vm.percent,
        "disk_free": round(psutil.disk_usage("/").free / 2**30), "ext_free": ext_free,
        "notes": len(A.all_notes()), **_mem_stats(),
    }


_MEM = {"t": 0.0, "v": {}}


def _mem_stats() -> dict:
    """Сколько Альтрон знает (brain.db на SSD) — окно рисует столько нейронов. Кэш 15 с."""
    if time.time() - _MEM["t"] > 15:
        try:
            import brain
            st = brain.stats()
            _MEM["v"] = {"memory": sum(v["chunks"] for v in st.values()), "facts": st.get("fact", {}).get("chunks", 0)}
        except Exception:  # noqa: BLE001
            pass
        _MEM["t"] = time.time()
    return _MEM["v"]


@app.post("/api/settings")
def settings(t: Toggle):
    if t.smart is not None:
        A.STATE["smart"] = t.smart
    if t.keyboard is not None:
        SETTINGS["keyboard"] = t.keyboard
    return status()


@app.get("/api/memory")
def memory():
    p = A.OWNER / "owner.md"
    facts = [l[2:].strip() for l in p.read_text(encoding="utf-8").splitlines() if l.startswith("- ")] if p.exists() else []
    return {"facts": facts}


@app.post("/api/memory/delete")
def memory_delete(m: Msg):
    p = A.OWNER / "owner.md"
    if p.exists():
        keep = [l for l in p.read_text(encoding="utf-8").splitlines() if l[2:].strip() != m.text.strip()]
        p.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")
        A.log("forget", fact=m.text)
    return memory()


@app.get("/api/notes")
def notes():
    out = []
    for p in A.all_notes():
        txt = p.read_text(encoding="utf-8")
        title = re.search(r"^title: (.+)$", txt, flags=re.M)
        learned = re.search(r"^learned: (.+)$", txt, flags=re.M)
        out.append({"id": p.stem, "title": title.group(1) if title else p.stem,
                    "learned": learned.group(1) if learned else "", "text": txt})
    return {"notes": out}


@app.post("/api/study")
def study(m: Msg):
    return respond(f"изучи {m.text}", A.study(m.text), speak=False)


@app.post("/api/upload")
def upload(file: UploadFile = File(...)):   # def, не async: изучение файла идёт в потоке, окно не замирает
    dest = A.INBOX / Path(file.filename or "file.txt").name
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    reply = A.study(str(dest))
    if dest.exists():
        dest.rename(A.INBOX / "done" / dest.name)
    return respond(f"изучи файл {dest.name}", reply, speak=False)


WHISPER = {"model": None}
FFMPEG = next((str(p) for p in (Path.home() / ".local/bin/ffmpeg", Path("/opt/homebrew/bin/ffmpeg"),
                                Path("/usr/local/bin/ffmpeg")) if p.exists()), "ffmpeg")


def decode(path: str):
    """Любой звук из браузера (webm/ogg/wav) → 16 кГц моно float32 через ffmpeg."""
    import numpy as np
    raw = subprocess.run([FFMPEG, "-nostdin", "-loglevel", "error", "-i", path, "-f", "f32le", "-ac", "1",
                          "-ar", "16000", "-"], capture_output=True, timeout=60).stdout
    return np.frombuffer(raw, dtype=np.float32)


def whisper():
    if WHISPER["model"] is None:
        from faster_whisper import WhisperModel
        WHISPER["model"] = WhisperModel(
            A.CFG.get("whisper", "small"), device="cpu", compute_type="int8",
            download_root=str(A.ROOT / "voice" / "models"))
    return WHISPER["model"]


def _keep_models(mlx_whisper) -> None:
    """mlx-whisper помнит только одну модель: при чередовании base/small каждая грузилась заново (~1 с).
    Держим обе в памяти."""
    tr = __import__("mlx_whisper.transcribe", fromlist=["ModelHolder"])
    if getattr(tr.ModelHolder, "_altron", False):
        return
    cache: dict = {}

    def get_model(model_path, dtype):
        key = (model_path, str(dtype))
        if key not in cache:
            cache[key] = tr.load_model(model_path, dtype=dtype)
        return cache[key]
    tr.ModelHolder.get_model = staticmethod(get_model)
    tr.ModelHolder._altron = True


def recognize(audio) -> tuple[str, str]:
    """mlx-whisper на GPU (как в слухе), запасной — faster-whisper на CPU."""
    if A.CFG.get("whisper_engine", "mlx") == "mlx":
        try:
            import os
            os.environ.setdefault("HF_HOME", str(A.ROOT / "cache" / "hf"))
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            import mlx_whisper
            _keep_models(mlx_whisper)
            wake = A.CFG.get("whisper_wake", "mlx-community/whisper-base-mlx")
            lang = mlx_whisper.transcribe(audio[:16000 * 8], path_or_hf_repo=wake).get("language") or "ru"
            lang = lang if lang in ("ru", "uz", "en") else "ru"
            r = mlx_whisper.transcribe(audio, path_or_hf_repo=A.CFG.get("whisper_mlx", wake), language=lang,
                                       condition_on_previous_text=False)
            return (r.get("text") or "").strip(), lang
        except Exception as e:  # noqa: BLE001
            A.log("whisper_mlx_error", error=str(e)[:200])
    segs, info = whisper().transcribe(audio, beam_size=1, vad_filter=True)
    return " ".join(s.text.strip() for s in segs).strip(), info.language


@app.post("/api/transcribe")
def transcribe(file: UploadFile = File(...)):   # def: распознавание в потоке, не блокирует остальные запросы
    """Голос хозяина → текст. Whisper работает на этом Mac, звук никуда не уходит."""
    with tempfile.NamedTemporaryFile(suffix=Path(file.filename or "a.webm").suffix,
                                     dir=A.ROOT / "cache", delete=False) as tmp:
        shutil.copyfileobj(file.file, tmp)
    try:
        audio = decode(tmp.name)
        text, lang = recognize(audio) if len(audio) > 1600 else ("", "ru")
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    A.log("heard", lang=lang, text=text[:200])
    return {"text": text, "lang": lang}


@app.get("/api/reports")
def reports():
    items = sorted(A.real(A.REPORTS.glob("*.md")), reverse=True)[:30]
    return {"reports": [{"id": p.stem, "text": p.read_text(encoding="utf-8")} for p in items]}


@app.get("/api/log")
def log():
    p = A.LOGS / f"{dt.date.today()}.jsonl"
    lines = p.read_text(encoding="utf-8").splitlines()[-80:] if p.exists() else []
    return {"log": [json.loads(l) for l in reversed(lines) if l.strip()]}


# ---------- экзамен ----------
def start_exam(topic: str) -> str:
    hit = A.find_note(topic)
    if not hit:
        return "Экзамен пока не по чему: я ещё ничего не изучил."
    p, txt = hit
    raw = A.llm([{"role": "user", "content": (
        "По этому конспекту составь 5 вопросов для экзамена. Ответь строго JSON-списком "
        "объектов {\"q\": вопрос, \"a\": правильный ответ}, без пояснений.\n\n" + txt)}],
        max_tokens=1200, temperature=0.2)
    mt = re.search(r"\[.*\]", raw, flags=re.S)
    try:
        qa = json.loads(mt.group(0)) if mt else []
    except json.JSONDecodeError:
        qa = []
    if not qa:
        return "Не получилось составить вопросы, попробуйте ещё раз."
    eid = str(int(time.time()))
    EXAMS[eid] = {"topic": p.stem, "qa": qa, "results": []}
    return f"[exam:{eid}] Экзамен по «{p.stem}», {len(qa)} вопросов.\n\nВопрос 1: {qa[0]['q']}"


@app.post("/api/exam/answer")
def exam_answer(a: Answer):
    ex = EXAMS.get(a.exam_id)
    if not ex or a.index >= len(ex["qa"]):
        return {"reply": "Экзамен не найден."}
    item = ex["qa"][a.index]
    verdict = A.llm([{"role": "user", "content": (
        f"Вопрос: {item['q']}\nПравильный ответ: {item['a']}\nОтвет ученика: {a.answer}\n"
        "Оцени от 0 до 10 и в одном предложении объясни. Формат: «Оценка: N. ...»")}],
        max_tokens=200, temperature=0.1)
    ex["results"].append({"q": item["q"], "a": item["a"], "answer": a.answer, "verdict": verdict})
    nxt = a.index + 1
    if nxt < len(ex["qa"]):
        reply = f"{verdict}\n\nВопрос {nxt + 1}: {ex['qa'][nxt]['q']}"
        done = False
    else:
        scores = [int(s) for r in ex["results"] for s in re.findall(r"Оценка:\s*(\d+)", r["verdict"])[:1]]
        total = f"{sum(scores) / len(scores):.1f}/10" if scores else "нет оценки"
        out = A.EXAMS / f"{dt.datetime.now():%Y%m%d-%H%M}-{ex['topic']}.json"
        out.write_text(json.dumps({"topic": ex["topic"], "score": total, "results": ex["results"]},
                                  ensure_ascii=False, indent=2), encoding="utf-8")
        A.log("exam", topic=ex["topic"], score=total)
        reply = f"{verdict}\n\nЭкзамен окончен. Средняя оценка: {total}."
        done = True
    res = respond(a.answer, reply)
    res.update({"next": None if done else nxt, "exam_id": a.exam_id})
    return res


def warm_brain() -> None:
    """Подгрузить модель в память заранее, чтобы первый ответ был быстрее."""
    import httpx
    gq = A.CFG.get("groq") or {}
    if A.STATE["smart"] and (A.ROOT / gq.get("key_file", "config/groq.key")).exists():
        return   # онлайн отвечает Groq: не держим 5,5 ГБ локальной модели в памяти (голосу нужна RAM)
    try:
        httpx.post("http://127.0.0.1:11434/api/generate",
                   json={"model": A.CFG["brain"]["model"], "keep_alive": "10m"}, timeout=1800)
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    A.log("ui_start")
    import netwatch
    netwatch.start(lambda m: A.log("netwatch", msg=m))
    threading.Thread(target=warm_brain, daemon=True).start()
    __import__("yt_dash").start_bg()   # снимки YouTube раз в 30 мин для /dashboard
    __import__("live_tools").warm()    # 03.12 release: погода родного города и курс — тёплые, ответ без ожидания сети
    # По SIGTERM дождаться конца текущих ответов (до 20 с), не обрывать их.
    uvicorn.run(app, host="127.0.0.1", port=int(__import__("os").environ.get("ALTRON_PORT", 7777)), log_level="warning", timeout_graceful_shutdown=20)

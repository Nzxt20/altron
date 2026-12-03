"""Терминал-агент Альтрона (как Claude Code): мозг сам вызывает run(cmd), видит вывод, чинит ошибки, идёт до конца.

Поток: просьба «установи сам / склонируй в папку … / через терминал» → короткий план → «да» →
цикл до MAX_STEPS команд в одном bash (cd, source venv сохраняются) → итог: что поставлено и где.
Без песочницы, обычный пользователь. Отдельное «да» на опасное (sudo, rm -r вне папки задачи, agents/, ~/.ssh, ключи,
curl|sh). Пароли/покупки — никогда. Ключи в выводе замазываются (ни чат, ни мозг их не видят).
Шаги идут в чат через installer.emit окнами ```terminal. Мозги: Groq gpt-oss-120b → 20b → OpenAI → Gemini.
"""
from __future__ import annotations

import json
import os
import queue
import re
import signal
import subprocess
import threading
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home()
MAX_STEPS = 25
CMD_TIMEOUT = 600
FENCE = "`" * 3
PATH = os.pathsep.join(["/opt/homebrew/bin", "/opt/homebrew/sbin", str(HOME / ".local/bin"), str(HOME / ".local/opt/node/bin"), "/usr/bin", "/bin", "/usr/sbin", "/sbin"])
DEFAULT_DIR = HOME / "Altron-code" / "work"
STATE: dict = {"pending": None}

# ---------- запуск ----------
ACT = re.compile(r"(установ|постав|склонир|клонир|скачай\s+репо|создай\s+папк|разверни|запусти\s+проект|ustanov|postav|klonir|"
                 r"sozday\s+papk|sozdai\s+papk)\w*|\bgit\s+clone\b|\bnpm\s+(i|install)\b|\bpip3?\s+install\b", re.I)
WHERE = re.compile(r"(/Volumes/[^\s`'\"«»,;]+|~/[^\s`'\"«»,;]+|/Users/[^\s`'\"«»,;]+)")
REPO = re.compile(r"https?://github\.com/[\w.-]+/[\w.-]+|\bgit@github\.com:[\w.-]+/[\w.-]+", re.I)
TERMWORD = re.compile(r"(через|cerez|cherez|в|v)\s+(термин|terminal)|\bсам\b|\bsam\b|папк|papk|репозитор|\brepo\b", re.I)
YES = re.compile(r"^\s*(да|ага|давай|ок|окей|выполняй|запускай|продолжай|da|ha|xa|ok|yes|davay|davai|prodolzhay|prodoljay|prodolzhai|prodoljai)[\s.!]*$", re.I)
NO = re.compile(r"^\s*(нет|не\s+надо|отмена|стоп|net|yo['ʻ’]?q|no)[\s.!]*$", re.I)

# ---------- опасное ----------
NEVER = re.compile(r"\bsecurity\s+(find|dump|add|delete)-[\w-]*password|\bpasswd\b|\bdscl\b.*passw|keychain|\bmkfs\b|\bdd\s+if=.*of=/dev|"
                   r":\(\)\s*\{|\bshutdown\b|\breboot\b|diskutil\s+(erase|partition|zero)", re.I)
SECRET_PATH = re.compile(re.escape(str(OWN.api_dir())) + "|" + re.escape(str((OWN.ROOT / "config").resolve().parent if (OWN.ROOT / "config").is_symlink() else OWN.ROOT / "config")) + r"|\.key\b|~/\.ssh|" + re.escape(str(HOME / ".ssh")), re.I)
AGENTS = re.compile("|".join(re.escape(p) for p in OWN.protected()))
CURL_SH = re.compile(r"(curl|wget)[^|;&]*\|\s*(sudo\s+)?(ba|z)?sh\b", re.I)
TRUSTED_SH = re.compile(r"https://(astral\.sh|sh\.rustup\.rs|bun\.sh|deno\.land|raw\.githubusercontent\.com/nvm-sh)/", re.I)
WRITE_OPS = re.compile(r"(>|\btee\b|\bmv\b|\bcp\b|\brm\b|\bmkdir\b|\btouch\b|\bsed\s+-i|\bchmod\b|\bgit\s+clone\b|\bln\b)", re.I)
PERSONAL = re.compile(r"(~|\$HOME|/Users/[^/\s]+)/(Desktop|Documents|Downloads|Pictures|Movies|Music|\.Trash|Library/Mobile Documents)|"
                      r"Рабочий стол|\.Trash\b", re.I)
# 04.12 night: `ls ~/Desktop 2>/dev/null` и `ls ~/.Trash` — это чтение, «да» не нужно (раньше `>/dev/null` и «.Trash» считались удалением)
MOVE_DEL = re.compile(r"(?<![./\w-])(mv|rm|rmdir|trash|unlink|ditto|rsync)\b|-delete\b|\bdelete\b|>\s*/(?!dev/null)|osascript", re.I)
BIG_RM = re.compile(r"[*?]|^\.{1,2}/?$")   # rm по маске или «всё здесь»
RM_R = re.compile(r"\brm\s+((?:-\w+\s+)*)(.+)$")


def _secrets() -> list[str]:
    vals = []
    for p in list((ROOT / "config").glob("*.key")) + list(Path(str(OWN.api_dir())).glob("*/api_key.txt")):
        try:
            v = p.read_text().strip()
            if len(v) >= 12:
                vals.append(v)
        except OSError:
            pass
    return vals


KEYLIKE = re.compile(r"\b(sk-[\w-]{16,}|gsk_\w{16,}|AIza[\w-]{20,}|ghp_\w{20,}|gho_\w{20,}|github_pat_\w{20,}|xox[bp]-[\w-]{10,}|sk_[\w]{20,})")


def mask(text: str, secrets: list[str]) -> str:
    for s in secrets:
        text = text.replace(s, "***")
    return KEYLIKE.sub("***", text)


def danger(cmd: str, cwd: str, root: str) -> tuple[str, str] | None:
    """('never'|'ask', причина) или None."""
    c = cmd.strip()
    if NEVER.search(c):
        return "never", "пароли/связка ключей/стирание дисков — этого не делаю"
    try:   # 02.12: общий разбор команд jarvis-security — block всегда; ask — только после чужого текста (веб/TG/экран)
        import security
        v = security.check_shell(c)
        if v.get("verdict") == "block":
            return "never", v.get("reason") or "запрещённая команда"
        if v.get("verdict") == "ask" and security.is_tainted():
            return "ask", f"после чужого текста ({', '.join(security.taint_sources())}): {v.get('reason', '')[:80]}"
    except Exception:  # noqa: BLE001 — нет модуля — работают правила ниже
        pass
    if re.search(r"\bsudo\b", c):
        return "ask", "sudo (права администратора)"
    if re.search(r"\bgit\s+(-\w+\s+\S+\s+)*push\b", c):   # 03.12 (558): push — только после «да»
        return "ask", "git push — отправка кода на GitHub"
    if SECRET_PATH.search(c):
        return "ask", "доступ к ключам или ~/.ssh"
    if AGENTS.search(c) and WRITE_OPS.search(c):
        return "ask", f"запись в папку кода Альтрона {OWN.protected()[0]}"
    if PERSONAL.search(c) and MOVE_DEL.search(c):   # 01.12: агент унёс рабочий стол в Корзину — личные папки только после «да»
        return "ask", "перенос или удаление личных файлов (Рабочий стол, Документы, Загрузки, Корзина)"
    if CURL_SH.search(c) and not TRUSTED_SH.search(c):
        return "ask", "скачать скрипт из интернета и сразу запустить"
    if re.search(r"-delete\b|\bxargs\s+(-\S+\s+)*rm\b|-exec\s+rm\b", c):   # 04.12 night: массовое удаление через find/xargs
        return "ask", "удаление сразу многих файлов (find -delete / xargs rm)"
    for part in re.split(r"&&|\|\||;|\n", c):
        m = RM_R.search(part.strip())
        if m:   # 01.12: любое rm (и без -r) вне папки задачи — только после «да»
            targets = [t for t in m.group(2).split() if not t.startswith("-")]
            if len(targets) >= 3:   # 04.12 night: «удали все файлы» поимённо (rm a b c) — тоже только после «да»
                return "ask", f"удаление сразу {len(targets)} файлов"
            for t in m.group(2).split():
                if t.startswith("-"):
                    continue
                p = os.path.realpath(os.path.join(cwd, os.path.expanduser(t.strip("'\""))))
                if not root or not (p + "/").startswith(root.rstrip("/") + "/") or p == root.rstrip("/"):
                    return "ask", f"удаление папки {t}"
                if BIG_RM.search(t.strip("'\"")):   # 04.12 night: «удали все файлы» — rm * даже в папке задачи только после «да»
                    return "ask", f"удаление сразу многих файлов ({t})"
                if os.path.dirname(p) in (str(HOME), str(HOME / "Altron-code")) and os.path.isdir(p):
                    return "ask", f"удаление целого проекта {os.path.basename(p)}"
    return None


# ---------- постоянный bash ----------
class Shell:
    def __init__(self, cwd: str):
        env = {"HOME": str(HOME), "USER": os.environ.get("USER", HOME.name), "PATH": PATH, "LANG": "en_US.UTF-8",
               "LC_ALL": "en_US.UTF-8", "TERM": "dumb", "GIT_TERMINAL_PROMPT": "0", "CI": "1", "npm_config_yes": "true",
               "npm_config_fund": "false", "npm_config_audit": "false", "PIP_DISABLE_PIP_VERSION_CHECK": "1",
               "PYTHONUNBUFFERED": "1", "TMPDIR": os.environ.get("TMPDIR", "/tmp"), "HOMEBREW_NO_AUTO_UPDATE": "1", "HOMEBREW_NO_ENV_HINTS": "1", "NONINTERACTIVE": "1"}
        self.cwd = cwd
        self.p = subprocess.Popen(["/bin/bash", "--noprofile", "--norc"], cwd=cwd, env=env, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                                  start_new_session=True, bufsize=1)
        self.q: queue.Queue = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            self.q.put(line)
        self.q.put(None)

    def alive(self) -> bool:
        return self.p.poll() is None

    def run(self, cmd: str, timeout: int = CMD_TIMEOUT, idle: int | None = None) -> tuple[int | None, str]:
        """03.12 (1162): два таймаута — общий (timeout) и «молчит» (idle: нет новых строк вывода). Причина пишется в agent_runs."""
        try:
            import agent_ext
            idle = idle or agent_ext.IDLE_TIMEOUT
        except Exception:  # noqa: BLE001
            idle = idle or 300
        mark = f"@@END{int(time.time() * 1000)}"
        self.p.stdin.write(f"{{\n{cmd}\n}} < /dev/null 2>&1\n__ec=$?; echo; echo \"{mark} $__ec $(pwd)\"\n")
        self.p.stdin.flush()
        out, t0 = [], time.time()
        last_out = t0
        while True:
            try:
                line = self.q.get(timeout=max(1, min(timeout - (time.time() - t0), idle - (time.time() - last_out))))
            except queue.Empty:
                line = ""
                if time.time() - last_out >= idle:
                    self.close()
                    self._note(cmd, t0, "idle")
                    return None, "".join(out).rstrip() + f"\n[остановлено: нет вывода {idle} с]"
            if line is None:
                return 1, "".join(out) + "\n[bash завершился]"
            if line.startswith(mark):
                _, code, cwd = line.rstrip("\n").split(" ", 2)
                self.cwd = cwd
                return int(code), "".join(out).rstrip()
            if line:
                out.append(line)
                last_out = time.time()
            if time.time() - t0 > timeout:
                self.close()
                self._note(cmd, t0, "wall")
                return None, "".join(out).rstrip() + f"\n[остановлено: дольше {timeout} с]"

    def _note(self, cmd: str, t0: float, reason: str) -> None:
        try:
            import agent_ext
            agent_ext.record_run("shell", cmd.strip().splitlines()[0] if cmd.strip() else "", time.time() - t0, reason)
        except Exception:  # noqa: BLE001
            pass

    def close(self):
        try:
            os.killpg(self.p.pid, signal.SIGKILL)
        except Exception:  # noqa: BLE001
            pass


def clip(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n // 3] + "\n…\n" + text[-(n - n // 3):]


# ---------- мозг ----------
ANTHROPIC_KEY = Path(str(OWN.api_file('Anthropic', 'api_key.txt')))
SMART_MODEL = "claude-sonnet-5-5"
FAST_MODEL = "claude-haiku-5-5"


def brains(smart: bool = False) -> list[tuple[str, str, str]]:
    """Цепочка для терминал-агента. Когда облака в лимите — FreeLLMAPI auto, OpenRouter free, в конце локальная Ollama.
    smart (01.12, общий агент, хозяин разрешил): первым — Claude Sonnet, он точнее всех пишет код и зовёт инструменты."""
    cfg = ROOT / "config"
    out = []
    if smart and ANTHROPIC_KEY.exists():   # 04.12 night: шаги — Haiku без мышления (~1 с), Sonnet — запасной и после двух ошибок подряд
        pair = [SMART_MODEL, FAST_MODEL] if smart == "strong" else [FAST_MODEL, SMART_MODEL]
        out += [("https://api.anthropic.com/v1", str(ANTHROPIC_KEY), m) for m in pair]
    if (cfg / "groq.key").exists():
        out += [("https://api.groq.com/openai/v1", str(cfg / "groq.key"), "openai/gpt-oss-120b"),
                ("https://api.groq.com/openai/v1", str(cfg / "groq.key"), "openai/gpt-oss-20b")]
    if (cfg / "openai.key").exists():
        out.append(("https://api.openai.com/v1", str(cfg / "openai.key"), "gpt-5-mini"))
    if (cfg / "gemini.key").exists():
        out.append(("https://generativelanguage.googleapis.com/v1beta/openai", str(cfg / "gemini.key"), "gemini-3.5-flash"))
    if (cfg / "freellmapi.key").exists():
        out.append(("http://127.0.0.1:3001/v1", str(cfg / "freellmapi.key"), "auto"))
    if (cfg / "openrouter.key").exists():
        out.append(("https://openrouter.ai/api/v1", str(cfg / "openrouter.key"), "openrouter/free"))
    out.append(("ollama", "", OLLAMA_MODEL))   # свой мозг: работает без интернета и лимитов
    try:   # 03.12 (838/691): config/agent_backend.yaml — облако/локально/без локальных моделей
        import agent_ext
        return agent_ext.filter_brains(out)
    except Exception:  # noqa: BLE001
        return out


OLLAMA_MODEL = "qwen3:8b"
COOL: dict = {}
TOOLS = [{"type": "function", "function": {
    "name": "run", "description": "Выполнить одну команду bash на Маке хозяина. Папка (cd) и переменные (source venv) сохраняются "
    "между вызовами. Возвращает код выхода, текущую папку и вывод.",
    "parameters": {"type": "object", "properties": {"cmd": {"type": "string", "description": "команда bash"}},
                   "required": ["cmd"]}}}]


def _cool_for(r) -> float:
    """Сколько ждать после 429: retry-after, иначе дневной лимит — час, минутный — 40 с."""
    try:
        ra = float(r.headers.get("retry-after") or 0)
    except ValueError:
        ra = 0
    if ra:
        return min(ra, 3 * 3600)
    t = r.text[:500].lower()
    return 3600 if ("per day" in t or "daily" in t or "exhausted" in t or "quota" in t) else 40


def _ollama(msgs: list[dict], tools, max_tokens: int) -> dict:
    import httpx
    try:   # 03.12 (1014/999): маленькой локальной модели — короткий промпт и компактные инструменты (параметры по tool_params)
        import agent_ext
        if msgs and msgs[0].get("role") == "system" and len(msgs[0].get("content", "")) > 900:
            msgs = [{**msgs[0], "content": agent_ext.lite_system(msgs[0]["content"])}] + list(msgs[1:])
        tools = agent_ext.lite_tools(tools)
    except Exception:  # noqa: BLE001
        pass
    conv = []
    for m in msgs:   # Ollama хочет arguments объектом, а не строкой
        m = dict(m)
        if m.get("tool_calls"):
            m["tool_calls"] = [{"function": {"name": c["function"]["name"],
                                             "arguments": json.loads(c["function"]["arguments"] or "{}")
                                             if isinstance(c["function"]["arguments"], str) else c["function"]["arguments"]}}
                               for c in m["tool_calls"]]
        m.pop("tool_call_id", None)
        conv.append(m)
    body = {"model": OLLAMA_MODEL, "messages": conv, "stream": False, "think": False, "keep_alive": "10m" if 1 <= time.localtime().tm_hour < 7 else "1m",
            "options": {"num_predict": max_tokens, "temperature": 0.2, "num_ctx": 16384}}
    if tools:
        body["tools"] = tools if isinstance(tools, list) else TOOLS
    import offline_gate; offline_gate.check()  # днём при интернете qwen3:8b не грузим
    r = httpx.post("http://127.0.0.1:11434/api/chat", json=body, timeout=600)
    r.raise_for_status()
    m = r.json()["message"]
    msg = {"role": "assistant", "content": re.sub(r"<think>.*?</think>", "", m.get("content") or "", flags=re.S).strip()}
    if m.get("tool_calls"):
        msg["tool_calls"] = [{"id": f"call_{i}_{int(time.time() * 1000)}", "type": "function",
                              "function": {"name": c["function"]["name"],
                                           "arguments": json.dumps(c["function"].get("arguments") or {}, ensure_ascii=False)}}
                             for i, c in enumerate(m["tool_calls"])]
    msg["_model"] = "ollama:" + OLLAMA_MODEL
    return msg


def ask(msgs: list[dict], tools=True, max_tokens: int = 900, _waited: bool = False, smart: bool = False) -> dict:
    """Один ответ мозга (message dict). Перебирает цепочку, пропуская тех, кто недавно упёрся в лимит.
    Все облака в лимите → ждём до 60 с (минутный лимит) или идём в локальную Ollama — агент не останавливается."""
    import httpx
    import agent_kit as K
    import agent_ext
    last = ""
    try:   # 03.12 (838): подключённая своя модель (config: model: custom:<имя>)
        hook = agent_ext.model_hook()
        if hook:
            return hook(msgs, tools, max_tokens)
    except Exception as e:  # noqa: BLE001
        last = f"custom: {str(e)[:80]}"
    if not tools:   # 03.12 (989): долгоживущий claude -p как мозг для текстовых ответов (если включён и установлен)
        try:
            cm = agent_ext.claude_cli_message(msgs)
            if cm:
                return cm
        except Exception as e:  # noqa: BLE001
            last = f"claude-cli: {str(e)[:80]}"
    for url, keyf, model in brains(smart):
        if COOL.get(model, 0) > time.time():
            continue
        if url == "ollama":
            try:
                return _ollama(msgs, tools, max_tokens)
            except Exception as e:  # noqa: BLE001
                COOL[model] = time.time() + 30
                last = f"ollama: {str(e)[:100]}"
                continue
        if "anthropic" in url and Path(keyf).exists() and not os.environ.get("ALTRON_SELFTEST"):
            try:   # 03.12 (684): родной API Claude с кэшем префикса (системный промпт, инструменты, хвост истории)
                msg = agent_ext.anthropic_chat(msgs, tools, model, keyf, max_tokens)
                msg["_model"] = model
                K.breaker_ok(model)
                try:
                    import model_router
                    u = msg.get("_usage") or {}
                    model_router.record(model, msg.pop("_ms", 0), True, route="agent", tokens_in=u.get("in"), tokens_out=u.get("out"),
                                        answer=msg.get("content") or "")
                except Exception:  # noqa: BLE001
                    pass
                return msg
            except agent_ext.HTTPFail as e:
                if e.status in (401, 402, 403, 429) or (e.status >= 400 and "exhausted" in e.text[:300]):
                    kind = K.provider_error(e.status, e.text)
                    COOL[model] = time.time() + (K.breaker_fail(model, kind) or 40)
                    last = f"{model}: {kind} {e.status}"
                    continue
            except httpx.TimeoutException:   # 04.12 night: завис — не повторять ту же модель вторым путём, а взять следующую
                COOL[model] = time.time() + 60
                last = f"{model}: timeout"
                continue
            except Exception:  # noqa: BLE001 — любой другой сбой родного пути: идём обычным (совместимым) путём ниже
                pass
        body: dict = {"model": model, "messages": msgs}
        if "gpt-5" in model:
            body["max_completion_tokens"] = max_tokens + 1500
            body["reasoning_effort"] = "low"
        else:
            body["max_tokens"] = max_tokens
            if "claude" not in model:   # у новых Claude temperature запрещён (400)
                body["temperature"] = 0.2
        if "gpt-oss" in model:
            body["reasoning_effort"] = "low"
        if tools:
            body["tools"] = tools if isinstance(tools, list) else TOOLS
            body["tool_choice"] = "auto"
        for attempt in range(2):
            try:
                r = httpx.post(f"{url}/chat/completions", json=body, timeout=240 if "anthropic" in url else 90,
                               headers={"Authorization": f"Bearer {Path(keyf).read_text().strip()}"})
                if r.status_code in (413, 429) or (r.status_code >= 400 and "exhausted" in r.text[:400]):
                    if K.provider_error(r.status_code, r.text) == "context" and attempt == 0 and _shrink(msgs):
                        body["messages"] = msgs
                        continue   # 02.12: длинно — сжали старые выводы и повторили той же моделью
                    COOL[model] = time.time() + _cool_for(r)
                    last = f"{model}: лимит"
                    break
                if r.status_code == 400 and "tool_use_failed" in r.text and attempt == 0:
                    continue   # gpt-oss иногда ломает вызов инструмента — один повтор
                if r.status_code >= 400:   # 02.12 (moltis provider_chain): ключ — надолго в сторону, кривой запрос — не штрафовать
                    kind = K.provider_error(r.status_code, r.text)
                    wait = K.breaker_fail(model, kind)
                    if wait:
                        COOL[model] = time.time() + wait
                    if kind == "server" and attempt == 0:
                        time.sleep(1.5)
                        continue   # 03.12 (969): сбой сервера — один повтор той же моделью
                    last = f"{model}: {kind} {r.status_code}"
                    break
                ch0 = r.json()["choices"][0]
                msg = ch0["message"]
                if ch0.get("finish_reason") == "length" and msg.get("content") and not msg.get("tool_calls"):
                    def _post(m2, _b=body, _u=url, _k=keyf):   # 03.12 (969): ответ оборвался по длине — продолжаем с того же места
                        rr = httpx.post(f"{_u}/chat/completions", json={**_b, "messages": m2}, timeout=90,
                                        headers={"Authorization": f"Bearer {Path(_k).read_text().strip()}"})
                        rr.raise_for_status()
                        c0 = rr.json()["choices"][0]
                        return c0["message"].get("content") or "", c0.get("finish_reason")
                    msg["content"] = agent_ext.continue_text(_post, msgs, msg["content"])
                if not (msg.get("content") or msg.get("tool_calls")):
                    raise RuntimeError("пустой ответ")
                msg["_model"] = model
                K.breaker_ok(model)
                try:
                    import model_router
                    u = r.json().get("usage") or {}
                    model_router.record(model, r.elapsed.total_seconds() * 1000, True, route="agent",
                                        tokens_in=u.get("prompt_tokens"), tokens_out=u.get("completion_tokens"),
                                        answer=msg.get("content") or "")
                except Exception:  # noqa: BLE001
                    pass
                return msg
            except Exception as e:  # noqa: BLE001
                if attempt == 0 and isinstance(e, (httpx.TimeoutException, httpx.TransportError)):
                    time.sleep(1.5)
                    continue   # 03.12 (969): обрыв сети — один повтор той же моделью
                COOL[model] = time.time() + K.breaker_fail(model, "server")   # сеть/5xx: 30 с, третий сбой подряд — 60 с
                last = f"{model}: {str(e)[:120]}"
                break
    soon = [t - time.time() for t in COOL.values() if t > time.time()]
    if not _waited and soon and min(soon) <= 60:
        _emit(f"_Все мозги заняты — жду {min(soon):.0f} с и продолжаю…_")
        time.sleep(max(1.0, min(soon)))
        return ask(msgs, tools, max_tokens, _waited=True, smart=smart)
    raise RuntimeError("мозг не ответил (" + last + ")")


SYSTEM = ("Ты Альтрон — терминал-агент на Маке хозяина (macOS, Apple Silicon), как Claude Code. У тебя полный доступ "
          "обычного пользователя. Делай задачу сам инструментом run, по одной команде за вызов, смотри вывод и код выхода, "
          "ВСЕГДА пиши абсолютные пути: `cd /полный/путь && …`, `git clone URL /папка_задачи/<имя>` — не полагайся на текущую папку. "
          "Делай по порядку: один репозиторий/пункт целиком (клон → зависимости → проверка), потом следующий. "
          "при ошибке разберись и исправь (другая команда, другой путь, создай папку), не сдавайся и не проси хозяина "
          "делать руками. Есть Homebrew (brew install …, без sudo; для программ с окнами — brew install --cask …). Есть: git, gh, node, npm, npx, bun, uv, python3.11, "
          "python3.13, yt-dlp, ffmpeg (в ~/.local/bin). Python-зависимости — только в venv: `python3.13 -m venv .venv && "
          "source .venv/bin/activate && pip install …` (или uv). Если в requirements.txt старые закреплённые версии (==) и они не "
          "собираются на 3.13 — пересоздай venv на python3.11; не помогло — ставь без точных версий: "
          "`sed 's/==.*//' requirements.txt > /tmp/req.txt && pip install -r /tmp/req.txt`. Одна и та же ошибка дважды — "
          "смени подход, не трать на неё больше 3 шагов; не вышло — запиши и переходи к следующему пункту. Перед git clone проверь, нет ли уже папки (тогда git pull). "
          "Смотри README/package.json/requirements.txt/pyproject.toml, чтобы понять, как ставить; после установки, если есть, "
          "собери (npm run build) и коротко проверь запуск (--help/--version). Не запускай долгие серверы и интерактивные "
          "программы. Не трогай папку Альтрона, ~/.ssh и ключи без нужды; не печатай ключи. Когда всё сделано — "
          "ответь текстом БЕЗ вызова инструмента: 2–4 строки по-русски: что поставлено, где лежит, как запустить; если "
          "что-то не вышло — что именно и почему.")


def _history() -> list[dict]:
    try:
        import altron as A
        return list((A.STATE.get("chat_ctx") or {}).get("history") or [])
    except Exception:  # noqa: BLE001
        return []


def _context(text: str, hist: list[dict]) -> str:
    rows = []
    for m in hist[-10:]:
        body = re.sub(FENCE + r"terminal.*?" + FENCE, "[вывод терминала]", m.get("content", ""), flags=re.S)
        rows.append(("Хозяин: " if m.get("role") == "user" else "Альтрон: ") + clip(body.strip(), 700))
    return clip("\n".join(rows), 3500) + f"\nХозяин сейчас: {text}"


def task_dir(text: str, hist: list[dict]) -> str:
    """Папка задачи: последняя названная хозяином (сначала в его сообщениях), иначе ~/Altron-code/work."""
    pools = [text] + [m["content"] for m in reversed(hist[-12:]) if m.get("role") == "user"] + \
            [m["content"] for m in reversed(hist[-6:]) if m.get("role") != "user"]
    for t in pools:
        for p in reversed(WHERE.findall(t or "")):
            p = os.path.expanduser(p.rstrip(".):!?»"))
            if p.startswith(tuple(OWN.protected())) or "/." in p:
                continue
            if Path(p).suffix and not Path(p).is_dir():
                p = str(Path(p).parent)
            return p
    try:   # чат открыт в папке-проекте — работаем в ней
        import altron as A
        cwd = (A.STATE.get("chat_ctx") or {}).get("cwd")
        if cwd and Path(cwd).is_dir():
            return cwd
    except Exception:  # noqa: BLE001
        pass
    return str(DEFAULT_DIR)


def wants(text: str) -> bool:
    t = text.strip()
    if len(t) > 400 or t.startswith("$"):
        return False
    try:
        import altron as A
        if A.STATE.get("install_pending"):
            return False
    except Exception:  # noqa: BLE001
        pass
    import terminal
    if terminal.RUNIT.search(t) and len(t) < 160:
        return True
    if ACT.search(t) and (WHERE.search(t) or REPO.search(t) or TERMWORD.search(t)):
        return True
    if ACT.search(t) and len(t) < 160:   # «установи его», «склонируй» — если в разговоре названы папка или репозиторий
        recent = " ".join(m.get("content", "") for m in _history()[-6:])
        return bool(REPO.search(recent) and WHERE.search(recent))
    return False


def plan(text: str) -> str:
    try:   # 02.12: план (мозг) + терминал — до минуты; первое слово сразу, до мозга
        import altron
        altron.progress("Делаю в терминале, скажу, когда закончу.")
    except Exception:  # noqa: BLE001
        pass
    hist = _history()
    where = task_dir(text, hist)
    goal = _context(text, hist)
    try:
        msg = ask([{"role": "system", "content": "Ты Альтрон. По разговору сформулируй, что сделаешь в терминале: 1–3 коротких "
                    "строки по-русски, без команд и без brew. Если в разговоре нечего делать в терминале — ответь одним словом НЕЧЕГО."},
                   {"role": "user", "content": goal + f"\nРабочая папка: {where}"}], tools=False, max_tokens=300)
        text_plan = (msg.get("content") or "").strip()
    except Exception:  # noqa: BLE001
        text_plan = clip(text, 200)
    if not text_plan or text_plan.upper().startswith("НЕЧЕГО"):
        return "Не понял, что сделать в терминале. Скажите прямо: например, «склонируй https://github.com/… в ~/Projects/… и поставь»."
    # 01.12: безопасное — сразу делаю, без вопроса «начинать»; на опасное (sudo, удаление, ключи) спрошу внутри цикла
    _emit(f"_Делаю сам в терминале (папка `{where}`):_\n{text_plan}")
    return start({"kind": "start", "goal": goal, "dir": where, "at": time.time()})


STEPS: list[str] = []   # последние шаги — вкладка «Агент» в терминале интерфейса
STEPS_TOTAL = 0


def _emit(line: str) -> None:
    global STEPS_TOTAL
    STEPS.append(line)
    STEPS_TOTAL += 1
    del STEPS[:-300]
    try:
        import installer
        installer.emit(line)
    except Exception:  # noqa: BLE001
        pass


def start(p: dict) -> str:
    d = Path(p["dir"])
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        d = DEFAULT_DIR
        d.mkdir(parents=True, exist_ok=True)
    sess = {"sh": new_shell(str(d)), "root": str(d.resolve()), "step": 0, "secrets": _secrets(), "log": [],
            "msgs": [{"role": "system", "content": __import__("agent_kit").prompt("shell_agent", SYSTEM)},
                     {"role": "user", "content": p["goal"] + f"\n\nТекущая папка: {d}. Сделай задачу до конца."}]}
    return loop(sess)


def new_shell(cwd: str):
    """03.12 (838): сменная песочница (config/agent_backend.yaml: sandbox: shell | dry | свой регистр)."""
    try:
        import agent_ext
        return agent_ext.make_shell(cwd, Shell)
    except Exception:  # noqa: BLE001
        return Shell(cwd)


def tail_lines(out: str, n: int = 12, limit: int = 900) -> str:
    rows = out.rstrip().splitlines()
    cut = len(rows) > n
    txt = "\n".join(rows[-n:])
    if len(txt) > limit:
        txt, cut = txt[-limit:], True
    return (f"… (ещё {max(len(rows) - n, 0)} строк)\n" if cut else "") + txt


def _exec(sess: dict, cmd: str) -> str:
    sh: Shell = sess["sh"]
    if not sh.alive():
        sess["sh"] = sh = new_shell(sh.cwd if Path(sh.cwd).is_dir() else sess["root"])
    sess["step"] += 1
    _emit(f"_Шаг {sess['step']}:_ `{clip(cmd, 100).replace(chr(10), ' ')}`")
    t0 = time.time()
    code, out = sh.run(cmd)
    out = mask(out, sess["secrets"])
    secs = time.time() - t0
    status = f"остановлен по времени" if code is None else ("готово" if code == 0 else f"код {code}")
    show = tail_lines(out or "(ничего не напечатал)").replace(FENCE, "'''")   # 04.12 night: в чат — хвост, не простыня
    _emit(f"{FENCE}terminal\n$ {mask(cmd, sess['secrets'])}\n{show}\n[{status} · {secs:.0f} с]\n{FENCE}")
    sess["log"].append((cmd, code))
    import agent_kit   # 02.12: длинный вывод — без повторов, с ошибками из середины (не только начало и конец)
    res = {"exit": code, "cwd": sh.cwd, "output": agent_kit.squeeze(out, 2500)}
    try:   # 03.12 (776/1172/1164): структурный статус шага + разбор ошибки + журнал этапов
        st = agent_kit.on_step(sess, cmd, code, out, secs)
        res["status"] = {k: v for k, v in st.items() if v or k == "ok"}
    except Exception:  # noqa: BLE001
        pass
    return json.dumps(res, ensure_ascii=False)


def _shrink(msgs: list[dict]) -> bool:
    """Ошибка «слишком длинно»: все выводы инструментов, кроме последнего, — до 300 знаков. True — было что сжать."""
    changed = False
    tool_idx = [i for i, m in enumerate(msgs) if m.get("role") == "tool"]
    for i in tool_idx[:-1]:
        if len(msgs[i]["content"]) > 320:
            msgs[i]["content"] = clip(msgs[i]["content"], 300)
            changed = True
    return changed


def _compact(msgs: list[dict], sess: dict | None = None) -> None:
    """Старые выводы команд укорачиваем — у Groq лимит 8000 токенов в минуту."""
    tool_idx = [i for i, m in enumerate(msgs) if m.get("role") == "tool"]
    for i in tool_idx[:-3]:
        if len(msgs[i]["content"]) > 500:
            msgs[i]["content"] = clip(msgs[i]["content"], 450)
    if sess is not None:   # 03.12 (1130): ещё и по возрасту — старше 8 ходов остаётся короткий остаток
        import agent_kit
        agent_kit.prune_ttl(sess, msgs)


def loop(sess: dict) -> str:
    """02.12 (Jarvis): обёртка — агент «занят» (новые фразы-уточнения идут в его шаги), журнал для продолжения после рестарта."""
    import agent_kit as K
    K.agent_started(sess["msgs"][1]["content"] if len(sess["msgs"]) > 1 else "")
    try:
        return _loop(sess)
    finally:
        K.agent_stopped()


def _loop(sess: dict) -> str:
    import agent_kit as K
    msgs = sess["msgs"]
    while True:
        why = K.turn_tick(sess)
        t0w = sess.setdefault("t0", time.time())
        try:
            import agent_ext
            if not why and time.time() - t0w > agent_ext.WALL_TIMEOUT:   # 03.12 (1162): общий лимит времени захода
                why = f"дольше {agent_ext.WALL_TIMEOUT // 60} мин подряд"
                agent_ext.record_run("agent", msgs[1]["content"][:100] if len(msgs) > 1 else "", time.time() - t0w, "wall", steps=sess["step"])
        except Exception:  # noqa: BLE001
            pass
        if why:
            sess["t0"] = time.time()
        if K.ACTIVE.get("cancel"):
            K.ACTIVE["cancel"] = False
            why = "хозяин сказал «стоп»"
        if why:
            msgs.append({"role": "user", "content": f"Остановка ({why}). Без инструментов: коротко итог — что сделано, что нет."})
            try:
                final = ask(msgs, tools=False, max_tokens=400).get("content") or ""
            except Exception:  # noqa: BLE001
                final = ""
            msgs.pop()
            msgs.append({"role": "user", "content": "Продолжай задачу с того места, где остановился, другим подходом."})
            return _finish(sess, f"⚠️ Остановился: {why}. " + (final or "Задача не закончена.") + "\n\nСкажите «продолжай» — доделаю.", keep=True)
        for extra in K.drain():   # хозяин добавил, пока агент работал (OpenClaw queue-steering)
            msgs.append({"role": "user", "content": f"Хозяин добавил по ходу: {extra}. Учти это в следующих шагах."})
            _emit(f"_Учёл: {clip(extra, 120)}_")
        K.journal_save("task" if sess.get("dispatch") else "shell", msgs[1]["content"] if len(msgs) > 1 else "",
                       sess["root"], msgs, sess["step"])
        if sess["step"] >= MAX_STEPS:
            msgs.append({"role": "user", "content": "Лимит шагов. Без инструментов: коротко итог — что сделано, что нет."})
            try:
                final = ask(msgs, tools=False, max_tokens=400).get("content") or ""
            except Exception:  # noqa: BLE001
                final = ""
            sess["step"] = sess["checked"] = 0   # «продолжай» — ещё MAX_STEPS шагов в том же терминале
            msgs.pop()
            msgs.append({"role": "user", "content": "Продолжай задачу с того места, где остановился."})
            return _finish(sess, "⚠️ " + (final or "Задача не закончена.") + "\n\nСкажите «продолжай» — доделаю.", keep=True)
        _compact(msgs, sess)
        try:
            no_tools = sess.pop("no_tools_next", False)   # повтор ошибки — один ход подумать без инструментов
            smart = bool(sess.get("smart"))
            if smart and (sess.get("strong") or (len(sess["log"]) >= 2 and all(c not in (0,) for _, c in sess["log"][-2:]))):
                smart, sess["strong"] = "strong", True   # 04.12 night: Haiku дважды подряд упёрся — дальше Sonnet
            msg = ask(msgs, tools=False if no_tools else sess.get("tools", True), max_tokens=sess.get("max_tokens", 900),
                      smart=smart)   # агенту — длинные файлы
        except Exception as e:  # noqa: BLE001
            return _finish(sess, f"⚠️ Мозг перестал отвечать ({str(e)[:100]}). Скажите «продолжай» чуть позже.", keep=True)
        calls = msg.get("tool_calls") or []
        if not calls and msg.get("content") and sess.get("tools", True) and not no_tools:
            try:   # 03.12 (978): модель написала вызов инструмента текстом — превращаем в настоящий вызов
                import agent_ext
                names = {t["function"]["name"] for t in (sess.get("tools") if isinstance(sess.get("tools"), list) else TOOLS)}
                calls = agent_ext.recover_calls(msg["content"], names)
                if calls:
                    msg = {**msg, "content": "", "tool_calls": calls}
                    _emit("_Вызов инструмента был написан текстом — исправил._")
            except Exception:  # noqa: BLE001
                calls = []
        clean = {"role": "assistant", "content": msg.get("content") or ""}
        if calls:
            clean["tool_calls"] = [{"id": c["id"], "type": "function",
                                    "function": {"name": c["function"]["name"], "arguments": c["function"]["arguments"]}}
                                   for c in calls]
        msgs.append(clean)
        if not calls and no_tools:
            continue   # это был ход «подумать» — дальше снова с инструментами
        if not calls:
            try:   # 03.12 (2059): «не могу» — сначала проверить, что инструмент или умение есть
                import agent_ext
                nudge = agent_ext.refusal_nudge(sess, msg.get("content") or "")
            except Exception:  # noqa: BLE001
                nudge = None
            if nudge:
                msgs.append({"role": "user", "content": nudge})
                continue
            # 04.12 night: было 2 «проверь себя» на КАЖДУЮ задачу (+2 вызова, ~4–5 с). Теперь: уже проверено командой — сразу итог;
            # иначе одна проверка (gpt-oss любит сказать «Готово» на полпути).
            if sess.get("checked", 0) < 1 and sess["step"] < MAX_STEPS and K.outcome(sess, msg.get("content") or "") != "done":
                sess["checked"] = sess.get("checked", 0) + 1
                msgs.append({"role": "user", "content": sess.get("check") or ("Сверь с задачей хозяина пункт за пунктом (каждый репозиторий, "
                             "каждая установка зависимостей). Если хоть что-то не сделано — продолжай вызовами run, без текста. "
                             "Если всё сделано — дай итог 2–4 строки: что поставлено, где, как запустить.")})
                continue
            return _finish(sess, (msg.get("content") or "").strip() or "Готово.")
        for i, c in enumerate(calls):
            name = c["function"]["name"]
            try:
                args = json.loads(c["function"]["arguments"] or "{}")
                args = args if isinstance(args, dict) else {}
            except Exception:  # noqa: BLE001
                args = {}
            if name != "run" and sess.get("dispatch"):   # 01.12: агент — файлы, Chrome, фон, навыки
                pseudo = sess["pseudo"](name, args)
                d = danger(pseudo, sess["sh"].cwd, sess["root"]) if pseudo else None
                if d and d[0] == "never":
                    msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps({"error": "запрещено: " + d[1]}, ensure_ascii=False)})
                    continue
                if d and K.in_background():   # 02.12: фоновая задача — опасное не спрашиваем, отказ модели
                    msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps({"error": "в фоне опасное запрещено: " + d[1] + ". Обойдись без этого или закончи с итогом."}, ensure_ascii=False)})
                    continue
                if d:
                    for rest in calls[i + 1:]:
                        msgs.append({"role": "tool", "tool_call_id": rest["id"], "content": '{"error": "не выполнено, повтори после ответа хозяина"}'})
                    STATE["pending"] = {"kind": "danger", "sess": sess, "cmd": pseudo, "tool": (name, args), "call": c["id"], "at": time.time()}
                    return (f"⚠️ Следующее действие опасное — {d[1]}:\n{FENCE}bash\n{mask(pseudo, sess['secrets'])}\n{FENCE}\n"
                            "**Выполнить? да / нет** (на «нет» попробую обойтись без него)")
                out = sess["dispatch"](sess, name, args)
                note = K.repeat_note(sess, name, args, out)
                msgs.append({"role": "tool", "tool_call_id": c["id"], "content": out + (f"\n[подсказка: {note}]" if note else "")})
                continue
            cmd = str(args.get("cmd", "")).strip()
            if not cmd:
                msgs.append({"role": "tool", "tool_call_id": c["id"], "content": '{"error": "нужен параметр cmd"}'})
                continue
            if re.match(r"\s*brew\b", cmd) and not Path("/opt/homebrew/bin/brew").exists():
                msgs.append({"role": "tool", "tool_call_id": c["id"],
                             "content": '{"error": "Homebrew на этом Маке нет. Используй uv, pip в venv, npm или готовые программы из ~/.local/bin."}'})
                continue
            d = danger(cmd, sess["sh"].cwd, sess["root"])
            if d and d[0] == "never":
                msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps({"error": "запрещено: " + d[1]}, ensure_ascii=False)})
                continue
            if d and K.in_background():   # 02.12: фоновая задача — опасное не спрашиваем, отказ модели
                msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps({"error": "в фоне опасное запрещено: " + d[1] + ". Обойдись без этого или закончи с итогом."}, ensure_ascii=False)})
                continue
            if d:
                for rest in calls[i + 1:]:
                    msgs.append({"role": "tool", "tool_call_id": rest["id"], "content": '{"error": "не выполнено, повтори после ответа хозяина"}'})
                STATE["pending"] = {"kind": "danger", "sess": sess, "cmd": cmd, "call": c["id"], "at": time.time()}
                return (f"⚠️ Следующая команда опасная — {d[1]}:\n{FENCE}bash\n{mask(cmd, sess['secrets'])}\n{FENCE}\n"
                        "**Выполнить? да / нет** (на «нет» попробую обойтись без неё)")
            out = _exec(sess, cmd)
            note = K.repeat_note(sess, "run", {"cmd": cmd}, out)
            msgs.append({"role": "tool", "tool_call_id": c["id"], "content": out + (f"\n[подсказка: {note}]" if note else "")})


def _finish(sess: dict, text: str, keep: bool = False) -> str:
    import agent_kit as K
    if keep:
        STATE["pending"] = {"kind": "resume", "sess": sess, "at": time.time()}
    else:
        sess["sh"].close()
        K.journal_clear()
        try:
            import agent_ext
            agent_ext.close_session(sess)
            agent_ext.record_run("agent", sess["msgs"][1]["content"][:100] if len(sess.get("msgs", [])) > 1 else "",
                                 time.time() - sess.get("t0", time.time()), "ok" if not text.startswith("⚠️") else "stopped", steps=sess.get("step", 0))
        except Exception:  # noqa: BLE001
            pass
    ok = sum(1 for _, c in sess["log"] if c == 0)
    # 04.12 night: хвост короче — голос читает итог, а не счётчики и полный путь (полный путь — в шагах выше)
    tail = f"\n\n_{len(sess['log'])} {_cmds_word(len(sess['log']))}, успешно {ok} · папка `{Path(sess['sh'].cwd).name or sess['sh'].cwd}`_" if sess["log"] else ""
    if text.startswith("⚠️"):
        return text + tail
    LAST_RUN.update(at=time.time(), log=list(sess["log"][-20:]), text=text[:600])
    st = K.outcome(sess, text)   # 02.12: честный статус по проверке, а не по «Готово» мозга
    try:   # выдумки: числа/пути/ссылки, которых не было в выводе инструментов (jarvis-security)
        import security
        ev = [m.get("content", "") for m in sess.get("msgs", []) if m.get("role") == "tool"][-12:]
        bad = security.check_fabrication(text, ev, tool_ok=(sess["log"][-1][1] == 0) if sess["log"] else None)
        bad = [b for b in bad if not _num_ok(b, ev + [m.get("content", "") for m in sess.get("msgs", []) if m.get("role") == "user"]
                                             + [str(c) for c, _ in sess["log"]])]
        if sess["log"] and K.read_only(sess["log"][-1][0]):   # «файла больше нет» после ls — не «инструмент вернул ошибку»
            bad = [b for b in bad if "инструмент вернул ошибку" not in b]
        if bad and st == "done":
            st = "unsure"
            text += "\n\n_Не подтверждено выводом команд: " + "; ".join(bad[:2]) + "._"
    except Exception:  # noqa: BLE001
        pass
    sess["outcome"] = LAST_RUN["outcome"] = st
    return K.MARK[st] + " " + text.strip() + K.SAY[st] + tail


def _cmds_word(n: int) -> str:
    return "команда" if n % 10 == 1 and n % 100 != 11 else "команды" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "команд"


def _num_ok(issue: str, evidence: list) -> bool:
    """04.12 night: «число 12,56 не из данных» — ложная тревога, если число есть в задаче/командах или это округление числа из вывода
    (ffprobe 12.5612 → «12,56»; «429 221» → 429221). Пути и ссылки проверяет security как раньше."""
    m = re.match(r"число (.+) не из данных", issue)
    if not m:
        return False
    flat = re.sub(r"[\s\u00a0\u202f]", "", " ".join(map(str, evidence)))
    if re.sub(r"[\s\u00a0\u202f]", "", m.group(1)) in flat:   # «4 8 15» из задачи/команды
        return True
    try:
        v = float(re.sub(r"[\s\u00a0\u202f]", "", m.group(1)).replace(",", "."))
    except ValueError:
        return False
    nums = re.findall(r"\d+(?:[.,]\d+)?", re.sub(r"(\d)[\s\u00a0\u202f](?=\d{3}\b)", r"\1", " ".join(map(str, evidence))))
    for x in nums:
        try:
            f = float(x.replace(",", "."))
        except ValueError:
            continue
        if f == v or (v and abs(f - v) / abs(v) < 0.01):
            return True
    return False


LAST_RUN: dict = {}
WHY = re.compile(r"^\s*(почему задача не вышла|что пошло не так|почему не (вышло|получилось|сработало)|в ч[её]м (была )?ошибка|разбери ошибк\w*)( агента| задачи)?[\s.!?]*$", re.I)


def why_failed() -> str:
    """02.12: самоанализ — какие команды последней задачи упали и чем закончилась задача."""
    if not LAST_RUN:
        return "Задач агента с прошлого запуска не было."
    bad = [(c, k) for c, k in LAST_RUN.get("log", []) if k not in (0,)]
    st = LAST_RUN.get("outcome", "")
    head = {"done": "Последняя задача сделана и проверена.", "unsure": "Последняя задача сделана, но не проверена.",
            "failed": "Последняя задача не вышла."}.get(st, "Последняя задача:")
    if not bad:
        return head + " Упавших команд не было."
    rows = "\n".join(f"- код {k}: `{clip(str(c), 120)}`" for c, k in bad[-5:])
    return f"{head} Упали команды:\n{rows}\nСкажите «продолжай» — попробую другим подходом."


RESUME = re.compile(r"^\s*(продолжай|продолжи|доделай|давай дальше|davom et|prodolzhay|prodolzhi)(\s+(задачу|работу|прошлую задачу|что начал))?[\s.!]*$", re.I)


def resume() -> str | None:
    """02.12 (OpenClaw session-restart-resume): Альтрон перезапустился посреди задачи — продолжаем по журналу."""
    import agent_kit as K
    j = K.journal_load()
    if not j:
        return None
    K.journal_clear()
    root = j.get("root") or str(DEFAULT_DIR)
    if not Path(root).is_dir():
        root = str(DEFAULT_DIR)
    msgs = [m for m in j.get("msgs", []) if m.get("role") in ("system", "user", "assistant") and m.get("content")]
    if not msgs or msgs[0]["role"] != "system":
        return None
    msgs.append({"role": "user", "content": "Альтрон перезапускался посреди этой задачи. Сначала посмотри, что уже сделано "
                 "(ls, git status, curl), потом доделай остальное и проверь."})
    sess = {"sh": new_shell(root), "root": str(Path(root).resolve()), "step": 0, "secrets": _secrets(), "log": [], "msgs": msgs}
    if j.get("kind") == "task":
        import task_agent
        sess.update(tools=task_agent.TOOLS, dispatch=task_agent.dispatch, pseudo=task_agent.pseudo, check=task_agent.CHECK,
                    max_tokens=6000, smart=True)
    _emit("_Продолжаю прерванную задачу…_")
    return loop(sess)


def handle(text: str) -> str | None:
    t = (text or "").strip()
    p = STATE["pending"]
    if p and time.time() - p["at"] > 1800:
        if p.get("sess"):
            p["sess"]["sh"].close()
        p = STATE["pending"] = None
    if p and YES.match(t):
        STATE["pending"] = None
        if p["kind"] == "start":
            return start(p)
        sess = p["sess"]
        if p["kind"] == "danger":
            out = sess["dispatch"](sess, *p["tool"]) if p.get("tool") else _exec(sess, p["cmd"])
            sess["msgs"].append({"role": "tool", "tool_call_id": p["call"], "content": out})
        return loop(sess)
    if p and NO.match(t):
        STATE["pending"] = None
        if p["kind"] == "danger":
            sess = p["sess"]
            sess["msgs"].append({"role": "tool", "tool_call_id": p["call"],
                                 "content": '{"error": "хозяин запретил эту команду — обойдись без неё или закончи с итогом"}'})
            return loop(sess)
        if p.get("sess"):
            p["sess"]["sh"].close()
        return "Хорошо, не выполняю."
    if WHY.match(t):
        return why_failed()
    try:   # 03.12 (558): git-цикл, режимы агента, журнал этапов (строгие фразы)
        import agent_ext
        import altron as A
        r = agent_ext.command(t, A.STATE)
        if r:
            return r
    except Exception:  # noqa: BLE001
        pass
    if re.match(r"^\s*(список промптов|какие (есть )?промпты|библиотека промптов)[\s.!?]*$", t, re.I):
        import agent_kit
        have = agent_kit.prompts()
        return ("Свои промпты (config/prompts): " + ", ".join(have)) if have else \
            "Своих промптов пока нет — работают встроенные. Положите файл config/prompts/<имя>.md (task_agent, router, meaning…)."
    if not p and RESUME.match(t):
        r = resume()
        if r:
            return r
    if wants(t):
        if p and p.get("sess"):
            p["sess"]["sh"].close()
        STATE["pending"] = None
        return plan(t)
    return None

"""Инструменты Альтрона для мозга с tool-calling (Groq / OpenAI-совместимый формат).

Описание в стиле ToolSpec из OpenJarvis (name, description, parameters, category, requires_confirmation,
timeout) — идея из src/openjarvis/tools/_stubs.py (Apache-2.0), код свой.

    import tools
    tools.schemas()                         # → список {"type": "function", "function": {...}} для API
    tools.run_tool("set_volume", {"level": 40})          # → {"ok": True, "result": "Громкость 40."}
    tools.run_tool("wifi", {"on": False})                # → {"ok": True, "needs_confirmation": True,
                                                         #     "question": "Выключить Wi-Fi…? Скажите «да»…"}
Действия с риском не выполняются сразу: run_tool ставит вопрос в A.STATE["pending"], а выполняет
его skills.confirm после «да» хозяина (голосом или в окне). Каждый вызов проходит LoopGuard (core/guard.py).
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import altron as A


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict = field(default_factory=lambda: {"type": "object", "properties": {}})
    category: str = "mac"
    requires_confirmation: bool = False      # True — всегда через «да» (риск medium/high)
    risk: str = "low"                        # low | medium | high (high — «всегда да» не запоминается)
    timeout_seconds: float = 30.0
    run: Callable[..., str] | None = None
    ask: Callable[..., str] | None = None    # как спросить хозяина: «выключить Wi-Fi…»


def P(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


S = {"type": "string"}
N = {"type": "integer"}
B = {"type": "boolean"}


def _mc():
    import mac_control
    return mac_control


def _ui():
    import mac_ui
    return mac_ui


def _apps():
    import apps
    return apps


def _sk():
    import skills
    return skills


def _browser(action: str) -> str:
    phrase = {"new_tab": "новая вкладка", "close_tab": "закрой вкладку", "next_tab": "следующая вкладка",
              "prev_tab": "предыдущая вкладка", "back": "назад", "forward": "вперёд", "reload": "обнови",
              "scroll_down": "прокрути вниз", "scroll_up": "прокрути вверх", "page_info": "какая сейчас страница"}[action]
    return _ui().web(phrase, phrase) or "Не получилось."


def _window(action: str, keep: str = "") -> str:
    ui = _ui()
    if action in ("full", "left", "right"):
        return ui.place(action)
    phrase = {"fullscreen": "сделай на весь экран", "close": "закрой окно", "show_desktop": "покажи рабочий стол",
              "next_desktop": "переключи рабочий стол вправо", "prev_desktop": "переключи рабочий стол влево",
              "hide_except": f"спрячь всё кроме {keep}"}[action]
    return ui.windows(phrase) or "Не получилось."


def _key(key: str, cmd: bool = False, ctrl: bool = False, shift: bool = False, alt: bool = False) -> str:
    ui = _ui()
    if not ui.trusted():
        return ui.NEED_AX
    k = ui.SAY_KEY.get(key.lower(), key.lower())
    if k not in ui.KEY:
        return f"Не знаю клавишу «{key}»."
    ui.press(k, cmd=cmd, ctrl=ctrl, shift=shift, alt=alt)
    return "Нажал."


def _type(text: str) -> str:
    ui = _ui()
    if not ui.trusted():
        return ui.NEED_AX
    ui.type_text(text)
    return "Напечатал."


def _move_last_download(where: str) -> str:
    ui = _ui()
    p = ui.last_download()
    if not p:
        return "Загрузок нет."
    dest = {"desktop": Path.home() / "Desktop", "documents": Path.home() / "Documents"}[where]
    if (dest / p.name).exists():
        return f"Там уже есть {p.name}."
    p.rename(dest / p.name)
    return f"Переместил {p.name}."


def _reminder(text: str) -> str:
    return _sk().add_reminder(text if text.lower().startswith(("напомни", "таймер")) else "напомни " + text)


def _github_search(query: str) -> str:
    from github_plugins import search_repositories
    result = search_repositories(query)
    if not result.get("ok"):
        return str(result.get("error", "GitHub search недоступен."))
    items = result.get("items") or []
    return "\n".join(f"{i + 1}. {x.get('full_name') or x.get('name') or x.get('repo')} — "
                      f"{x.get('description') or ''} {x.get('html_url') or x.get('url') or ''}".strip()
                      for i, x in enumerate(items) if isinstance(x, dict)) or "Подходящих репозиториев не найдено."


def _github_stage(repo: str) -> str:
    from github_plugins import stage_confirmed
    return stage_confirmed(repo)


def _github_activate_skill(repo: str) -> str:
    from github_plugins import activate_skill_confirmed
    return activate_skill_confirmed(repo)


SPECS: list[ToolSpec] = [
    ToolSpec("set_volume", "Громкость звука: level 0–100 или delta (+10 громче, -10 тише).",
             P({"level": N, "delta": N}), run=lambda level=None, delta=None: _mc().volume(delta, level)),
    ToolSpec("mute", "Выключить (on=true) или включить (on=false) звук.", P({"on": B}, ["on"]),
             run=lambda on: _mc().osa(f"set volume {'with' if on else 'without'} output muted") or
             ("Звук выключен." if on else "Звук включён.")),
    ToolSpec("set_brightness", "Яркость экрана: level 0–100 или delta (+15 ярче, -15 темнее).",
             P({"level": N, "delta": N}),
             run=lambda level=None, delta=None: _mc().brightness(delta / 100 if delta else None,
                                                                 level / 100 if level is not None else None)),
    ToolSpec("wifi", "Включить или выключить Wi-Fi.", P({"on": B}, ["on"]), risk="medium",
             requires_confirmation=True, run=lambda on: _mc().wifi(on),
             ask=lambda on: "включить Wi-Fi" if on else "выключить Wi-Fi (я тоже останусь без интернета)"),
    ToolSpec("screenshot", "Сделать снимок экрана в Изображения → Скриншоты.", run=lambda: _mc().screenshot()),
    ToolSpec("lock_screen", "Заблокировать экран.", run=lambda: _mc().lock()),
    ToolSpec("open_app", "Открыть приложение по имени (можно по-русски).", P({"name": S}, ["name"]),
             run=lambda name: _apps().handle(f"открой {name}") or "Не нашёл."),
    ToolSpec("open_url", "Открыть сайт или адрес в браузере.", P({"url": S}, ["url"]),
             run=lambda url: _ui().web(f"открой {url} в новой вкладке", url) or "Не получилось."),
    ToolSpec("quit_app", "Закрыть (выйти из) приложения.", P({"name": S}, ["name"]),
             run=lambda name: _mc().quit_app(name)),
    ToolSpec("hide_app", "Свернуть (спрятать) приложение.", P({"name": S}, ["name"]),
             run=lambda name: _mc().hide_app(name)),
    ToolSpec("switch_app", "Переключиться на приложение (вывести на передний план).", P({"name": S}, ["name"]),
             run=lambda name: _mc().switch_to(name)),
    ToolSpec("quit_all_except", "Закрыть все приложения, кроме перечисленных.", P({"keep": {"type": "array", "items": S}}, ["keep"]),
             risk="medium", requires_confirmation=True,
             run=lambda keep: [a.terminate() for a in _mc().quit_all_except(keep)[1]] and "Закрываю." or "Закрывать нечего.",
             ask=lambda keep: "закрыть " + (_mc().quit_all_except(keep)[0] or "приложения")),
    ToolSpec("browser", "Действие в браузере (Chrome или Safari).",
             P({"action": {"type": "string", "enum": ["new_tab", "close_tab", "next_tab", "prev_tab", "back", "forward",
                                                      "reload", "scroll_down", "scroll_up", "page_info"]}}, ["action"]),
             run=lambda action: _browser(action)),
    ToolSpec("window", "Окна и рабочие столы.",
             P({"action": {"type": "string", "enum": ["full", "left", "right", "fullscreen", "close", "show_desktop",
                                                      "next_desktop", "prev_desktop", "hide_except"]},
                "keep": S}, ["action"]), run=lambda action, keep="": _window(action, keep)),
    ToolSpec("type_text", "Напечатать текст в активном окне.", P({"text": S}, ["text"]), run=lambda text: _type(text)),
    ToolSpec("press_key", "Нажать клавишу (enter, escape, tab, space, up, down, left, right, или буква) с модификаторами.",
             P({"key": S, "cmd": B, "ctrl": B, "shift": B, "alt": B}, ["key"]),
             run=lambda key, cmd=False, ctrl=False, shift=False, alt=False: _key(key, cmd, ctrl, shift, alt)),
    ToolSpec("find_file", "Найти файл по имени и открыть лучший.", P({"query": S}, ["query"]),
             run=lambda query: _mc().open_file(query)),
    ToolSpec("open_downloads", "Открыть папку Загрузки и назвать последние файлы.", run=lambda: _mc().recent_downloads()),
    ToolSpec("open_last_download", "Открыть последний скачанный файл.",
             run=lambda: _ui().files("открой последнюю загрузку", {})),
    ToolSpec("open_last_screenshot", "Открыть последний скриншот.",
             run=lambda: _ui().files("покажи последний скриншот", {})),
    ToolSpec("move_last_download", "Переместить последний скачанный файл на рабочий стол или в документы.",
             P({"where": {"type": "string", "enum": ["desktop", "documents"]}}, ["where"]),
             risk="medium", requires_confirmation=True, run=lambda where: _move_last_download(where),
             ask=lambda where: "переместить последнюю загрузку " + ("на рабочий стол" if where == "desktop" else "в документы")),
    ToolSpec("make_folder", "Создать папку на рабочем столе.", P({"name": S}, ["name"]),
             run=lambda name: _mc().make_folder(name)),
    ToolSpec("music", "Музыка (Music или Spotify).",
             P({"action": {"type": "string", "enum": ["play", "pause", "next", "previous", "now_playing"]}}, ["action"]),
             run=lambda action: _apps().music({"play": "включи музыку", "pause": "пауза", "next": "следующий трек",
                                                "previous": "предыдущий трек", "now_playing": "что играет"}[action])),
    ToolSpec("stopwatch", "Секундомер.", P({"action": {"type": "string", "enum": ["start", "stop", "show"]}}, ["action"]),
             run=lambda action: _mc().stopwatch(action)),
    ToolSpec("list_shortcuts", "Список Быстрых команд Apple хозяина.",
             run=lambda: "; ".join(_mc().shortcuts()[:30]) or "Быстрых команд нет."),
    ToolSpec("run_shortcut", "Запустить Быструю команду Apple по имени.", P({"name": S}, ["name"]),
             risk="medium", run=lambda name: _mc().run_shortcut(name)),
    ToolSpec("add_reminder", "Напоминание: текст со временем, например «через 10 минут позвонить» или «в 18:00 встреча».",
             P({"text": S}, ["text"]), category="skills", run=lambda text: _reminder(text)),
    ToolSpec("list_reminders", "Список напоминаний.", category="skills", run=lambda: _sk().list_reminders()),
    ToolSpec("add_note", "Записать заметку в Apple Notes.", P({"text": S}, ["text"]), category="skills",
             run=lambda text: _apps().note(text)),
    ToolSpec("mac_status", "Коротко: батарея, процессор, память, диски Mac.", category="skills",
             run=lambda: A.mac_brief()),
    ToolSpec("search_github_repositories", "Поиск GitHub-репозиториев по теме. Только чтение: не скачивает и не устанавливает.",
             P({"query": S}, ["query"]), category="plugins", timeout_seconds=35,
             run=lambda query: _github_search(query)),
    ToolSpec("stage_github_plugin", "Скачать owner/repo в plugins/staging и проверить метаданные. Не запускает код, hooks или установщики.",
             P({"repo": S}, ["repo"]), category="plugins", requires_confirmation=True, risk="high",
             timeout_seconds=60, ask=lambda repo: f"скачать исходники GitHub {repo} в изолированный plugins/staging для проверки (без установки и запуска)",
             run=lambda repo: _github_stage(repo)),
    ToolSpec("activate_github_text_skill", "Активировать только SKILL.md из уже staged repo после явного подтверждения. Package/MCP/code остаются неактивными.",
             P({"repo": S}, ["repo"]), category="plugins", requires_confirmation=True, risk="high",
             ask=lambda repo: f"активировать только текстовый SKILL.md из {repo}; код и зависимости останутся отключёнными",
             run=lambda repo: _github_activate_skill(repo)),
]
try:   # 02.12 jarvis-mac: AX-клики, меню, рецепты AppleScript, выделенный текст, камера, Напоминания, Obsidian, карты, iPhone, дом
    import mac_tools
    SPECS.extend(mac_tools.specs(ToolSpec, P))
except Exception as _e:  # noqa: BLE001
    A.log("mac_tools_error", error=str(_e)[:200])
BY_NAME = {s.name: s for s in SPECS}


def schemas() -> list[dict]:
    """Для Groq/OpenAI: tools=[...] в запросе chat/completions."""
    result = [{"type": "function", "function": {"name": s.name, "description": s.description,
                                                   "parameters": s.parameters}} for s in SPECS]
    try:
        import plugin_runtime
        result.extend(plugin_runtime.schemas())
    except Exception as e:  # noqa: BLE001 — bad plugin metadata must not break Altron
        A.log("plugin_schema_error", error=str(e)[:200])
    return result


def schemas_for(text: str, k: int = 6) -> list[dict]:
    """02.12 (isair): мозгу — только 3–k подходящих инструментов + tool_search, а не все 40+ (быстрее и точнее)."""
    import agent_kit
    return agent_kit.select_tools(text, schemas() + mcp_schemas(text), k=k)


def mcp_schemas(text: str | None = None) -> list[dict]:   # 21.12 nb-mcp M1: с текстом — только нужные серверы приложений
    try:
        import mcp_client
        return mcp_client.schemas(text)
    except Exception as e:  # noqa: BLE001
        A.log("mcp_schema_error", error=str(e)[:200])
        return []


def search(query: str, k: int = 6) -> list[dict]:
    import agent_kit
    return agent_kit.tool_search(query, schemas() + mcp_schemas(query), k=k)


def run_tool(name: str, args: dict | str | None = None, state: dict | None = None) -> dict[str, Any]:
    """Выполнить инструмент. Рискованное — только вопрос (выполнит skills.confirm после «да»)."""
    import guard
    state = A.STATE if state is None else state
    spec = BY_NAME.get(name)
    if not spec:
        if name == "tool_search":
            q = (json.loads(args) if isinstance(args, str) and args.strip().startswith("{") else args or {})
            q = q.get("query", "") if isinstance(q, dict) else str(q)
            found = search(q)
            return {"ok": True, "result": "; ".join(f"{x['function']['name']} — {x['function']['description'][:80]}"
                                                    for x in found) or "ничего не нашёл", "tools": found}
        if name.startswith("mcp__"):
            import mcp_client
            return mcp_client.run(name, args, state)
        if name.startswith("plugin__"):
            import guard
            import plugin_runtime
            if isinstance(args, str):
                try:
                    args = json.loads(args or "{}")
                except ValueError:
                    return {"ok": False, "error": "аргументы MCP-инструмента не JSON"}
            args = args if isinstance(args, dict) else {}
            def plugin_call() -> str:
                try:
                    return plugin_runtime.call(name, args or {})
                except Exception as e:  # noqa: BLE001
                    A.log("plugin_tool_error", tool=name, error=str(e)[:200])
                    return f"MCP-инструмент не выполнился: {str(e)[:300]}"
            if plugin_runtime.is_read_only(name):
                return {"ok": True, "result": plugin_call()}
            what = f"вызвать изменяющий данные MCP-инструмент {name.split('__', 2)[-1]}"
            q = guard.ask(state, what, plugin_call, key=f"{name}:{json.dumps(args or {}, sort_keys=True, ensure_ascii=False)}", risk="high")
            pending = "pending" in state
            return {"ok": True, "needs_confirmation": pending, "question" if pending else "result": q}
        return {"ok": False, "error": f"нет инструмента {name}"}
    import agent_kit   # 02.12 (moltis tool_arg_validator): «40%» → 40, «да» → True, enum без регистра, лишнее — прочь
    args, bad = agent_kit.coerce_args(spec.parameters, args)
    if bad:
        return {"ok": False, "error": "; ".join(bad)}
    stop = guard.check("tool:" + name, args)
    if stop:
        return {"ok": False, "error": stop, "loop_guard": True}

    def call() -> str:
        t0, ok = time.time(), True
        try:
            return spec.run(**args) or "Готово."
        except Exception as e:  # noqa: BLE001
            ok = False
            A.log("tool_error", tool=name, error=str(e)[:200])
            return f"Не получилось: {e}"
        finally:   # 03.12 jarvis-security: журнал исходов (ok/время), без содержимого
            try:
                import security_plus
                security_plus.outcome(name, ok, (time.time() - t0) * 1000)
            except Exception:  # noqa: BLE001
                pass
    A.log("tool_call", tool=name, args=json.dumps(args, ensure_ascii=False)[:200])
    _sec = _sec_verdict(name, args)   # 02.12 jarvis-security: стоп, политика, ловушки, метка чужого текста, аудит
    if _sec.startswith("deny"):
        return {"ok": False, "error": "Не делаю: " + _sec.split(":", 1)[-1]}
    if spec.requires_confirmation or _sec == "ask":
        what = spec.ask(**args) if spec.ask else f"{spec.description.rstrip('.').lower()} ({json.dumps(args, ensure_ascii=False)})"
        q = guard.ask(state, what, call, key=f"tool:{name}:{json.dumps(args, sort_keys=True, ensure_ascii=False)}",
                      risk=spec.risk)
        pending = "pending" in state
        return {"ok": True, "needs_confirmation": pending, "question" if pending else "result": q}
    return {"ok": True, "result": call()}


def _sec_verdict(name: str, args) -> str:
    """02–03.12 jarvis-security: security_plus.before_tool_safe → allow / ask / deny:<почему>
    (пути, уровни доступа, слои политики, таймаут хука, стоп, ловушки, метка чужого текста, аудит)."""
    try:
        import security_plus
        return security_plus.before_tool_safe(name, args)
    except Exception as e:  # noqa: BLE001 — сломанный хук: изменяющее действие только с «да»
        A.log("sec_hook_error", tool=name, error=str(e)[:200])
        try:
            import security
            return "ask" if security.ACTION_TOOL.search(name) else "allow"
        except Exception:  # noqa: BLE001
            return "ask"


def _tainted_gate(name: str, args) -> bool:
    """02.12 jarvis-security: прочитан чужой текст (веб/экран/TG/плагин) → действие только после «да»."""
    try:
        import security
        return security.gate(name, args)
    except Exception:  # noqa: BLE001
        return False

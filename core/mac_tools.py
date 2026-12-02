"""Инструменты Mac для мозга (02.12, чат jarvis-mac). Подключаются в tools.py одной строкой:
    SPECS.extend(mac_tools.specs(ToolSpec, P))
Риск (звонок, iMessage, опасные клики и рецепты) спрашивается внутри через guard.ask — «да» хозяина обязательно.
"""
from __future__ import annotations

S = {"type": "string"}
B = {"type": "boolean"}
A_S = {"type": "array", "items": S}


def _state() -> dict:
    import altron
    return altron.STATE


# 02.12 круг 2: модули jarvis-mac с собственными specs(ToolSpec, P) — подключаются здесь, tools.py не трогаем
EXTRA = ("connectors", "mail_plus", "docs_tools", "web_plus", "agent_hub", "mac_plus", "browser_agent", "ui_pages", "mac_hands", "mail_rules", "imessage_agent", "link_router", "home_plus", "devices", "media_plus", "creative_plus", "overlay", "cards")


def extra_specs(ToolSpec, P, have: set[str]) -> list:  # noqa: N803
    import importlib
    out = []
    for name in EXTRA:
        try:
            mod = importlib.import_module(name)
        except ModuleNotFoundError:
            continue
        except Exception as e:  # noqa: BLE001
            __import__("altron").log("mac_tools_error", module=name, error=str(e)[:200])
            continue
        try:
            for s in (mod.specs(ToolSpec, P) if hasattr(mod, "specs") else []):
                if s.name not in have:
                    have.add(s.name)
                    out.append(s)
        except Exception as e:  # noqa: BLE001
            __import__("altron").log("mac_tools_error", module=name, error=str(e)[:200])
    return out


def specs(ToolSpec, P) -> list:  # noqa: N803 — классы из tools.py, чтобы не было кругового импорта
    base = _base(ToolSpec, P)
    try:
        import tools
        have = {s.name for s in tools.SPECS} | {s.name for s in base}
    except Exception:  # noqa: BLE001
        have = {s.name for s in base}
    return base + extra_specs(ToolSpec, P, have)


def _base(ToolSpec, P) -> list:  # noqa: N803
    import mac_ax
    import mac_extra
    import mac_recipes
    return [
        ToolSpec("ui_click", "Нажать кнопку/пункт/ссылку в активном окне по надписи (Accessibility AXPress, запасной путь — OCR).",
                 P({"target": S}, ["target"]), run=lambda target: mac_ax.press(target, _state())),
        ToolSpec("ui_elements", "Что можно нажать в активном окне: список надписей кнопок и пунктов.",
                 run=lambda: mac_ax.elements()),
        ToolSpec("ui_menu", "Выбрать пункт меню активного приложения по пути, например [\"Файл\", \"Экспорт\"].",
                 P({"path": A_S}, ["path"]), run=lambda path: mac_ax.menu(list(path), _state())),
        ToolSpec("mac_recipe_search", "Найти готовый проверенный AppleScript-рецепт по словам (Finder, Safari, Chrome, Музыка, "
                 "Напоминания, Карты, буфер обмена…). Вернёт id и нужные аргументы.",
                 P({"query": S}, ["query"]), run=lambda query: mac_recipes.describe(query)),
        ToolSpec("mac_recipe_run", "Выполнить рецепт по id из mac_recipe_search; args — список строк по порядку.",
                 P({"id": S, "args": A_S}, ["id"]),
                 run=lambda id, args=None: mac_recipes.run(id, list(args or []), _state())),  # noqa: A002
        ToolSpec("selected_text", "Сделать что-то с выделенным текстом: translate | fix | rewrite | summary | explain | read. "
                 "lang — язык перевода или как переписать; replace=true — заменить выделенное результатом.",
                 P({"action": {"type": "string", "enum": ["translate", "fix", "rewrite", "summary", "explain", "read"]},
                    "lang": S, "replace": B}, ["action"]),
                 run=lambda action, lang="", replace=False: mac_extra.selection_action(action, lang, replace)),
        ToolSpec("camera_look", "Посмотреть в камеру Мака (только если хозяин прямо попросил) и ответить на вопрос.",
                 P({"question": S}), run=lambda question="": mac_extra.camera_look(question)),
        ToolSpec("apple_reminders", "Приложение Напоминания Apple: add (добавить дело) | list (невыполненные) | done (вычеркнуть).",
                 P({"action": {"type": "string", "enum": ["add", "list", "done"]}, "text": S}, ["action"]),
                 category="skills", run=lambda action, text="": mac_extra.reminders(action, text, _state())),
        ToolSpec("obsidian", "Obsidian: add (записать заметку) | search (найти в хранилище).",
                 P({"action": {"type": "string", "enum": ["add", "search"]}, "text": S}, ["action", "text"]),
                 category="skills", run=lambda action, text: mac_extra.obsidian(action, text)),
        ToolSpec("maps", "Карты Apple: route (маршрут до места, «пешком» в тексте — пеший) | search (найти место).",
                 P({"action": {"type": "string", "enum": ["route", "search"]}, "place": S}, ["action", "place"]),
                 run=lambda action, place: mac_extra.maps(action, place)),
        ToolSpec("open_iphone", "Открыть iPhone на экране Мака (Повтор экрана iPhone).", run=lambda: mac_extra.open_iphone()),
        ToolSpec("call_contact", "Позвонить контакту через iPhone (Continuity). Спросит «да».", P({"name": S}, ["name"]),
                 run=lambda name: mac_extra.call(name, _state())),
        ToolSpec("send_imessage", "Отправить iMessage/SMS контакту. Спросит «да».", P({"name": S, "text": S}, ["name", "text"]),
                 run=lambda name, text: mac_extra.sms(name, text, _state())),
        ToolSpec("smart_home", "Умный дом: фраза вроде «включи свет в спальне» или «включи сцену Вечер» — запускает "
                 "подходящую Быструю команду с HomeKit.", P({"phrase": S}, ["phrase"]),
                 run=lambda phrase: mac_extra.home(phrase.lower(), _state())),
        ToolSpec("undo_mac", "Вернуть как было последнее изменение громкости, яркости или темы.",
                 run=lambda: __import__("mac_control").undo_last()),
    ]

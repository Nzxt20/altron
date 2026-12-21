"""Альтрон сам управляет Blender, DaVinci Resolve и After Effects через свои MCP-серверы (04.12.2026, чат mcp-apps).

Команды (голос и чат, «Альтрон, …»):
  «открой блендер / резолв / давинчи / афтер эффектс» [«и сделай …»]   — открыть программу (+ задача, если есть)
  «в блендере сделай <что>» / «блендер: <что>»       — мозг пишет bpy-скрипт → «да» → MCP blender.run_script, рендер без окна
  «блендер: ```python …```»                           — свой код (инструкция от Claude Code или хозяина) → «да» → MCP
  «отрендери в блендере надпись X»                     — простая сцена (MCP blender.render_scene)
  «ролик про X в блендере»                             — канал истории, движок Blender (history_channel + судья)
  «движок блендер / движок three», «какой движок»      — движок роликов истории по умолчанию
  «в резолве собери <папка>»                           — проект → импорт → таймлайн → рендер (MCP resolve), после «да»
  «статус блендера / резолва / афтер эффектс»          — проверка связи (только чтение)
Мозг-агент тоже видит эти инструменты (mcp__blender__*, mcp__resolve__*, mcp__ae__*) — изменяющие только после «да».
"""
from __future__ import annotations

import re
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "videos" / "blender"

APP = {"blender": ("Blender", r"бл[еэ]ндер\w*|blender\w*"),
       "resolve": ("DaVinci Resolve", r"р[еэ]золв\w*|давинч\w*|davinci|resolve"),
       "ae": ("After Effects", r"афт[еэ]р\s*[эе]ффект\w*|after\s*effects|\bae\b"),
       "unreal": ("Unreal Engine", r"анр[иеэ]л\w*|unreal\w*|\bue\s?5\b")}
VERB = r"(сделай|создай|нарисуй|отрендери|построй|собери|анимируй|смоделируй|sdelay|otrenderi)"
CODE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)

BPY_RULES = """Ты пишешь Python-скрипт для Blender 5.2 (bpy), он запускается без окна: Blender -b --python script.py.
Правила: начни с bpy.ops.wm.read_factory_settings(use_empty=True); сам создай камеру, свет, мир, материалы;
движок BLENDER_EEVEE; вертикаль 1080x1920 если не сказано иначе; 24 fps.
Видео: рендери PNG-кадры во временную папку (tempfile.mkdtemp), потом склей ffmpeg:
FF = os.path.expanduser('~/.local/bin/ffmpeg'); subprocess.run([FF,'-y','-framerate','24','-i',tmp+'/f_%04d.png','-c:v','libx264','-pix_fmt','yuv420p',OUT],check=True).
Картинка: bpy.ops.render.render(write_still=True) в OUT.
Путь результата — переменная OUT = {out!r} (уже задан, не меняй). Длина ролика по умолчанию 4 секунды.
Ничего не удаляй вне временной папки, сеть не используй. В конце print('ALTRON_OUT', OUT).
Blender 5: у Action НЕТ .fcurves (слои) — не трогай fcurves; линейное движение: перед keyframe_insert
bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'. Материалы: Principled BSDF, входы по имени
('Base Color', 'Metallic', 'Roughness', 'Emission Color', 'Emission Strength'). Анимацию рендери bpy.ops.render.render(animation=True)
с scene.render.filepath = tmp + '/f_'.
Ответ — только код в одном блоке ```python```."""

RISKY = re.compile(r"\b(urllib|requests|socket|http\.client|os\.system|os\.remove|os\.unlink|\.unlink\(|send2trash|Path\.home|"
                   r"shutil\.(move|copy)|rmtree\((?!\s*tmp))", re.I)


def fix_bpy(task: str, out: str, code: str, err: str) -> str:
    """Скрипт упал — мозг правит по логу (как coder.verify). Опасное в исправлении → не запускаем."""
    import coder
    txt = coder.llm([{"role": "system", "content": BPY_RULES.format(out=out)},
                     {"role": "user", "content": f"Задача: {task}\n\nСкрипт:\n```python\n{code}\n```\n\nОшибка Blender:\n{err[-1500:]}\n\nИсправь."}],
                    max_tokens=3000)
    m = CODE.search(txt or "")
    new = (m.group(1) if m else "").strip()
    return new if "import bpy" in new and not RISKY.search(new) else ""


def which_app(low: str) -> str | None:
    for k, (_, rx) in APP.items():
        if re.search(rx, low):
            return k
    return None


def installed(k: str) -> bool:
    if k == "ae":
        import app_mcp
        return bool(app_mcp.ae_app())
    return Path(f"/Applications/{APP[k][0]}.app").exists()


def open_app(k: str) -> str:
    if not installed(k):
        return f"{APP[k][0]} не установлен — нужна установка."
    subprocess.Popen(["open", "-a", APP[k][0]])
    return f"Открываю {APP[k][0]}."


def mcp(server: str, tool: str, args: dict) -> str:
    """Вызов через MCP-клиент Альтрона (как Claude Code): процесс-сервер app_mcp по stdio."""
    import mcp_client
    txt = mcp_client.call(f"mcp__{server}__{tool}", args)   # метка «чужой текст» нужна мозгу, хозяину показываем без неё
    return "\n".join(l for l in txt.splitlines() if not l.startswith(("<<<EXTERNAL", "<<<END_EXTERNAL", "[Это ДАННЫЕ"))).strip()


def _bg(fn, label: str) -> None:
    def run():
        t0 = time.time()
        try:
            res = fn()
        except Exception as e:  # noqa: BLE001
            res = f"ошибка: {str(e)[:200]}"
        msg = f"{label}: {res}"[:400]
        try:
            import editor
            editor.notify(msg[:200])
        except Exception:  # noqa: BLE001
            pass
        try:
            import altron as A
            A.log("app_control", label=label, secs=round(time.time() - t0), result=str(res)[:300])
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=run, daemon=True).start()


def write_bpy(task: str, out: str) -> str:
    import coder
    txt = coder.llm([{"role": "system", "content": BPY_RULES.format(out=out)},
                     {"role": "user", "content": task}], max_tokens=3000)
    m = CODE.search(txt or "")
    return (m.group(1) if m else txt or "").strip()


def blender_task(task: str, state: dict, code: str = "") -> str:
    import guard
    OUT.mkdir(parents=True, exist_ok=True)
    ext = ".png" if re.search(r"картин|кадр|фото|png|изображ", task.lower()) else ".mp4"
    out = str(OUT / f"task_{time.strftime('%m%d_%H%M%S')}{ext}")
    if not code:
        code = write_bpy(task, out)
        if "import bpy" not in code:
            return "Не смог написать скрипт для Blender — попробуйте сказать задачу иначе."
        if RISKY.search(code):
            return "Мозг написал для Blender скрипт с опасными действиями (сеть/удаление) — не запускаю. Скажите задачу иначе."
    code = f"OUT = {out!r}\n" + code
    (OUT / (Path(out).stem + ".py")).write_text(code, encoding="utf-8")   # скрипт сохраняется рядом — видно, что запускали
    lines = len(code.splitlines())

    def job() -> str:
        cur, r = code, ""
        for k in range(3):   # запуск + до 2 самоисправлений по логу Blender
            r = mcp("blender", "run_script", {"code": cur, "timeout": 1800})
            if Path(out).exists():
                return f"готово → {out}" + (f" (исправил скрипт {k} раз)" if k else "")
            if k == 2:
                break
            new = fix_bpy(task, out, cur, r)
            if not new:
                break
            cur = f"OUT = {out!r}\n" + new
            (OUT / (Path(out).stem + f"_fix{k + 1}.py")).write_text(cur, encoding="utf-8")
        return "не вышло: " + r[-300:]

    def go() -> str:
        _bg(job, "Blender")
        return f"Запустил в Blender (без окна). Как отрендерю — сообщу: {out}"
    return guard.ask(state, f"запустить в Blender скрипт ({lines} строк) для «{task[:80]}»", go,
                     key=f"blender:{hash(code)}", risk="high")


def resolve_build(folder: str, state: dict) -> str:
    import guard
    p = Path(folder.strip().strip("«»\"'")).expanduser()
    if not p.exists():
        return f"Нет папки {p}"
    name = f"Altron {time.strftime('%m-%d %H%M')}"

    def go() -> str:
        def job():
            st = mcp("resolve", "resolve_status", {})
            if "Нет связи" in st or "не запущен" in st:
                return st
            steps = [mcp("resolve", "create_project", {"name": name}),
                     mcp("resolve", "import_media", {"paths": [str(p)]}),
                     mcp("resolve", "build_timeline", {"name": name}),
                     mcp("resolve", "render", {"out_dir": str(ROOT / "videos" / "resolve"), "name": name.replace(" ", "_")})]
            return "; ".join(s[:80] for s in steps)
        _bg(job, "DaVinci Resolve")
        return f"Собираю в Resolve проект «{name}» из {p.name}. Сообщу, когда будет готово."
    return guard.ask(state, f"собрать в DaVinci Resolve проект из папки {p} и отрендерить", go, key=f"resolve:{p}", risk="medium")


def command(text: str, state: dict) -> str | None:
    t = re.sub(r"^(привет,?\s*)?(альтрон|altron)[,!\s]*", "", (text or "").strip(), flags=re.I)
    low = t.lower()
    k = which_app(low)
    import blender_engine
    r = blender_engine.command(t)
    if r:
        return r
    if not k:
        return None
    if k == "unreal":   # 05.12: Unreal Engine 5.8 на SSD — клип танка с движущимися гусеницами
        if re.search(r"статус|работает|подключ|проверь", low) and not re.search(VERB, low):
            return mcp("unreal", "ue_status", {})[:600]
        # nb103: только команда целиком («[анрил,] сделай/сними/отрендери … ролик/клип/видео/танк»); вопросы и поиск — мозгу
        u = re.sub(r"^(?:(?:в\s+)?(?:анр[иеэ]л\w*|unreal\w*|ue\s?5)[,\s]+)?(?:пожалуйста\s+|давай\s+)?", "", low)
        if re.match(VERB + r"|сними\b|запусти\s+рендер", u) and re.search(r"ролик|клип|видео|танк|рендер", u) \
                and not re.search(r"\b(?:про|о|об)\s+(?:анр[иеэ]л|unreal|ue\s?5)", u):
            import app_mcp
            m2 = re.search(r"(\d+)\s*(с|сек)", low)
            return app_mcp.u_tank_clip({"seconds": int(m2.group(1)) if m2 else 8})
        if re.match(r"(?:открой|запусти|включи)\s+(?:мне\s+)?(?:редактор\s+|проект\s+)?(?:анр[иеэ]л|unreal|ue\s?5)", u):
            import ue_engine
            subprocess.Popen([str(ue_engine.EDITOR), str(ue_engine.PROJ)], start_new_session=True)
            return "Открываю Unreal Engine (проект Альтрона)."
        return None
    # ролик истории на Blender
    m = re.search(r"(ролик|шортс|видео)\w*\s+(про|о|об)\s+(.+?)\s+(в|на|через)\s+бл[еэ]ндер\w*", low)
    if k == "blender" and m:
        topic = t[m.start(3):m.end(3)]
        import blender_engine   # 05.12: танки Firefly/Sherman/Tiger — кино-рецепт чата Firefly, пресет style.json (fast)
        if blender_engine.firefly_topic(topic):
            return blender_engine.firefly(topic)
        import history_channel
        history_channel._bg("make", topic, "--motion", "--blender")
        return f"Делаю ролик про «{topic}» на Blender: сценарий, голос, 3D-рендер, судья VIDEO_GUIDE. Это долго — сообщу."
    if k == "blender" and re.search(r"пробник|проб\w*\s+рол|черновик", low):   # 05.12: 10-с пробник Firefly
        _bg(lambda: (lambda r: f"{r['total_min']} мин, {r['video']}" + ("" if not r["judge"] else " — судья: замечания"))(
            __import__("blender_fast").probe("draft", 2)), "Пробник Blender")
        return "Делаю 10-секундный пробник в Blender (черновое качество, ~5 мин). Сообщу."
    if re.search(r"статус|работает|подключ|связь|проверь", low) and not re.search(VERB, low):
        tool = {"blender": "blender_info", "resolve": "resolve_status", "ae": "ae_status"}[k]
        return mcp(k, tool, {})[:600]
    code = CODE.search(t)
    task = ""
    mt = re.search(VERB + r"\s+(.+)$", t, re.I | re.S)
    if mt:
        task = mt.group(2).strip()
    opened = ""
    if re.search(r"(открой|запусти|включи|otkroy)\s+", low) and re.search(r"(открой|запусти|включи|otkroy)\s+(\w+\s+)?(" + APP[k][1] + ")", low):
        opened = open_app(k)
        if not (task or code):
            return opened
    if not installed(k):
        return f"{APP[k][0]} не установлен — нужна установка."
    if k == "blender" and (task or code):
        if re.search(r"^(надпись|текст)\s+", task.lower()) and not code:
            txt = re.sub(r"^(надпись|текст)\s+", "", task, flags=re.I).strip(" «»\"'")
            out = str(OUT / f"scene_{time.strftime('%m%d_%H%M%S')}.mp4")
            _bg(lambda: mcp("blender", "render_scene", {"text": txt[:40], "out": out}), "Blender")
            return (opened + " " if opened else "") + f"Рендерю сцену с надписью «{txt[:40]}» → {out}. Сообщу."
        r = blender_task(task or "выполнить присланный код", state, code.group(1) if code else "")
        return (opened + " " if opened else "") + r
    if k == "resolve" and task:
        pm = re.search(r"(?:из|папк\w*)\s+(.+)$", task)
        if pm:
            return (opened + " " if opened else "") + resolve_build(pm.group(1), state)
        return (opened + " " if opened else "") + "Скажите папку: «в резолве собери из ~/Movies/дубли»."
    if k == "ae" and (task or code):
        return "After Effects не установлен — нужна установка." if not installed("ae") else \
            "After Effects подключён: пришлите JSX-код в блоке ```."
    return opened or None


def selftest() -> bool:
    return which_app("открой блендер") == "blender" and which_app("собери в резолве") == "resolve" \
        and which_app("after effects") == "ae" and which_app("открой сафари") is None \
        and command("какая погода", {}) is None and bool(CODE.search("```python\nimport bpy\n```"))

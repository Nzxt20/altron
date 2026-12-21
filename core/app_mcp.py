"""MCP-серверы Альтрона для видеопрограмм: Blender, DaVinci Resolve, After Effects (04.12.2026, чат mcp-apps).

Свой код (без сторонних пакетов, stdio JSON-RPC), запускается клиентом core/mcp_client.py по config/mcp_servers.yaml:
    venv/bin/python core/app_mcp.py blender | resolve | ae

Blender  — без окна: `Blender -b [файл.blend] --python job.py` (версия закреплена путём /Applications/Blender.app, 5.2.4 LTS).
           Инструменты: blender_info, list_recipes, run_recipe, render_scene, run_script.
Resolve  — Python Scripting API (fusionscript.so из Resolve.app). Нужно: Resolve открыт и в Preferences → System →
           General → «External scripting using: Local». Инструменты: resolve_status, create_project, import_media,
           build_timeline, render, run_script.
AE       — ExtendScript через osascript «DoScript». After Effects не установлен → инструменты отвечают «нужна установка».

Всё, что меняет файлы или запускает код, Альтрон вызывает только после «да» (mcp_client.run → guard.ask).
Выход — только в разрешённые папки (OUT_OK).
"""
from __future__ import annotations

import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.0.0"
BLENDER = os.environ.get("ALTRON_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
RECIPES = ROOT / "core" / "blender_recipes"
JOBS = ROOT / "cache" / "app_mcp"
OUT_OK = [ROOT / "videos", ROOT / "cache", Path.home() / "Altron-code", Path(tempfile.gettempdir()).resolve()]
RESOLVE_APP = "/Applications/DaVinci Resolve.app"
RESOLVE_LIB = RESOLVE_APP + "/Contents/Libraries/Fusion/fusionscript.so"
RESOLVE_MOD = "/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting/Modules"


def _S(desc: str) -> dict:
    return {"type": "string", "description": desc}


def ok_out(p: str | Path) -> Path:
    """Писать можно только в videos/, cache/, ~/Altron-code, временную папку."""
    q = Path(os.path.expanduser(str(p))).resolve()
    if not any(q == b.resolve() or b.resolve() in q.parents for b in OUT_OK):
        raise ValueError(f"папка вне разрешённых: {q}")
    return q


# ───────────────────────── Blender ─────────────────────────
def blender_run(code: str, blend: str = "", timeout: int = 1800, args: dict | None = None) -> dict:
    """Запустить bpy-код в Blender без окна. args → JSON в env ALTRON_ARGS. Возвращает {ok, code, log}."""
    if not Path(BLENDER).exists():
        return {"ok": False, "code": -1, "log": "Blender не найден: " + BLENDER}
    JOBS.mkdir(parents=True, exist_ok=True)
    job = JOBS / f"job_{int(time.time() * 1000)}.py"
    job.write_text(code, encoding="utf-8")
    cmd = [BLENDER, "-b"] + ([blend] if blend else []) + ["--factory-startup", "--python-exit-code", "3", "--python", str(job)]
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "USER", "LANG", "TMPDIR")}
    env["ALTRON_ARGS"] = json.dumps(args or {}, ensure_ascii=False)
    try:
        p = __import__('quiet_run').run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        out, rc = (p.stdout or "") + (p.stderr or ""), p.returncode
    except subprocess.TimeoutExpired:
        out, rc = f"таймаут {timeout} с", -9
    finally:
        job.unlink(missing_ok=True)
    tail = "\n".join(l for l in out.splitlines() if not l.startswith(("Fra:", "Blender quit")))[-2500:]
    return {"ok": rc == 0, "code": rc, "log": tail}


def recipes() -> dict[str, str]:
    out = {}
    for p in sorted(RECIPES.glob("*.py")):
        if p.name.startswith("_"):
            continue
        doc = re.search(r'^"""(.*?)(\n|""")', p.read_text(encoding="utf-8"), re.S)
        out[p.stem] = (doc.group(1).strip() if doc else p.stem)[:200]
    return out


def run_recipe(name: str, params: dict | None = None, timeout: int = 3600) -> dict:
    if name not in recipes():
        return {"ok": False, "log": f"нет рецепта {name}; есть: {', '.join(recipes())}"}
    params = dict(params or {})
    if params.get("out"):
        params["out"] = str(ok_out(params["out"]))
    return blender_run((RECIPES / f"{name}.py").read_text(encoding="utf-8"), timeout=timeout, args=params)


def b_info(_a: dict) -> str:
    v = subprocess.run([BLENDER, "--version"], capture_output=True, text=True, timeout=60).stdout.splitlines()[:1] if Path(BLENDER).exists() else ["нет"]
    return json.dumps({"blender": v[0] if v else "?", "path": BLENDER, "recipes": recipes()}, ensure_ascii=False)


def b_recipes(_a: dict) -> str:
    return json.dumps(recipes(), ensure_ascii=False, indent=1)


def b_run_recipe(a: dict) -> str:
    r = run_recipe(a["name"], a.get("params") or {}, int(a.get("timeout") or 3600))
    return ("Готово. " if r["ok"] else "Ошибка. ") + r["log"][-1500:]


def b_render_scene(a: dict) -> str:
    """Простая сцена по словам: текст + форма + камера → mp4/png (рецепт simple_scene)."""
    p = {"text": a.get("text", "ALTRON"), "shape": a.get("shape", "cube"), "color": a.get("color", "#d08a2c"),
         "seconds": float(a.get("seconds") or 3), "fps": int(a.get("fps") or 24),
         "width": int(a.get("width") or 1080), "height": int(a.get("height") or 1920),
         "out": a.get("out") or str(ROOT / "videos" / "blender" / f"scene_{time.strftime('%m%d_%H%M%S')}.mp4")}
    ok_out(p["out"]).parent.mkdir(parents=True, exist_ok=True)
    r = run_recipe("simple_scene", p, timeout=int(a.get("timeout") or 1800))
    return (f"Готово: {p['out']}" if r["ok"] and Path(p["out"]).exists() else "Не получилось. " + r["log"][-1200:])


def b_run_script(a: dict) -> str:
    blend = a.get("blend") or ""
    if blend and not Path(blend).exists():
        return "нет файла " + blend
    r = blender_run(a["code"], blend, int(a.get("timeout") or 1800))
    return ("Готово.\n" if r["ok"] else f"Ошибка (код {r['code']}).\n") + r["log"]


def b_tank_video(a: dict) -> str:
    """05.12: ролик/пробник по кино-рецепту Firefly (blender_fast) в фоне."""
    sys.path.insert(0, str(ROOT / "core"))
    import blender_engine
    mode = a.get("mode") or "make"
    topic = a.get("topic") or ""
    if mode == "make" and not blender_engine.firefly_topic(topic):
        return "Рецепт Firefly знает только Sherman Firefly / Tiger / Panther. Для другой техники — run_recipe cinematic."
    return blender_engine.firefly(topic, a.get("preset") or "", mode)


BLENDER_TOOLS = [
    ("blender_info", "Версия Blender и список готовых рецептов (только чтение).", {}, [], b_info),
    ("list_recipes", "Список рецептов Blender (готовые сцены/ролики).", {}, [], b_recipes),
    ("run_recipe", "Запустить рецепт Blender по имени с параметрами (JSON). Рендер без окна.",
     {"name": _S("имя рецепта"), "params": {"type": "object", "description": "параметры рецепта, out — путь к результату"},
      "timeout": {"type": "integer", "description": "секунд, по умолчанию 3600"}}, ["name"], b_run_recipe),
    ("render_scene", "Отрендерить простую 3D-сцену в Blender: объёмный текст + фигура, камера облетает, mp4 или png.",
     {"text": _S("надпись"), "shape": _S("cube|sphere|cylinder|cone|torus|monkey"), "color": _S("цвет #rrggbb"),
      "seconds": {"type": "number"}, "fps": {"type": "integer"}, "width": {"type": "integer"}, "height": {"type": "integer"},
      "out": _S("путь .mp4 или .png в videos/ или ~/Altron-code")}, [], b_render_scene),
    ("run_script", "Выполнить Python-код (bpy) в Blender без окна; можно открыть .blend. Вывод — лог.",
     {"code": _S("python-код с import bpy"), "blend": _S("путь к .blend (необязательно)"),
      "timeout": {"type": "integer"}}, ["code"], b_run_script),
    ("tank_video", "Ролик истории про танки (Sherman Firefly, Tiger, Panther) по кино-рецепту Firefly: сценарий, голос, "
     "раскадровка, рендер EEVEE, судья. В фоне, результат — уведомлением. mode probe — 10-секундный пробник.",
     {"topic": _S("тема ролика"), "preset": _S("draft|fast|final, по умолчанию из style.json (fast)"),
      "mode": _S("make|probe")}, [], b_tank_video),
]


# ───────────────────────── DaVinci Resolve ─────────────────────────
_RES = [None]


def resolve():
    """Подключение к запущенному Resolve через fusionscript.so. None + причина в исключении."""
    if _RES[0] is not None:
        return _RES[0]
    if not Path(RESOLVE_APP).exists():
        raise RuntimeError("DaVinci Resolve не установлен — нужна установка (бесплатно с blackmagicdesign.com)")
    if subprocess.run(["pgrep", "-x", "Resolve"], capture_output=True).returncode != 0:
        raise RuntimeError("DaVinci Resolve не запущен — открой его (скажи «открой резолв»)")
    os.environ.setdefault("RESOLVE_SCRIPT_LIB", RESOLVE_LIB)
    if RESOLVE_MOD not in sys.path:
        sys.path.append(RESOLVE_MOD)
    try:
        import DaVinciResolveScript as dvr  # type: ignore
        r = dvr.scriptapp("Resolve")
    except Exception:  # noqa: BLE001
        import importlib.machinery
        import importlib.util
        spec = importlib.util.spec_from_file_location("fusionscript", RESOLVE_LIB,
                                                      loader=importlib.machinery.ExtensionFileLoader("fusionscript", RESOLVE_LIB))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        r = mod.scriptapp("Resolve")
    if not r:
        raise RuntimeError("Resolve не отвечает скриптам: Preferences → System → General → External scripting using: Local")
    _RES[0] = r
    return r


def _pm():
    return resolve().GetProjectManager()


def r_status(_a: dict) -> str:
    try:
        r = resolve()
    except Exception as e:  # noqa: BLE001
        return f"Нет связи: {e}"
    p = r.GetProjectManager().GetCurrentProject()
    return json.dumps({"resolve": r.GetVersionString(), "page": r.GetCurrentPage(),
                       "project": p.GetName() if p else None,
                       "timelines": p.GetTimelineCount() if p else 0}, ensure_ascii=False)


def r_create_project(a: dict) -> str:
    pm = _pm()
    p = pm.CreateProject(a["name"]) or pm.LoadProject(a["name"])
    return f"Проект «{a['name']}» открыт" if p else "Не смог создать проект"


def r_import(a: dict) -> str:
    paths = a.get("paths") or []
    if isinstance(paths, str):
        paths = [paths]
    files = []
    for x in paths:
        x = os.path.expanduser(x)
        files += sorted(glob.glob(os.path.join(x, "*"))) if os.path.isdir(x) else [x]
    files = [f for f in files if Path(f).is_file()]
    p = _pm().GetCurrentProject()
    items = p.GetMediaPool().ImportMedia(files) if p and files else []
    return f"Импортировано: {len(items or [])} из {len(files)}"


def r_timeline(a: dict) -> str:
    p = _pm().GetCurrentProject()
    mp = p.GetMediaPool()
    clips = mp.GetRootFolder().GetClipList() or []
    tl = mp.CreateTimelineFromClips(a.get("name") or "Altron", clips)
    return f"Таймлайн «{tl.GetName()}»: {len(clips)} клипов" if tl else "Не смог собрать таймлайн"


def r_render(a: dict) -> str:
    p = _pm().GetCurrentProject()
    out = ok_out(a.get("out_dir") or ROOT / "videos" / "resolve")
    out.mkdir(parents=True, exist_ok=True)
    if a.get("preset"):
        p.LoadRenderPreset(a["preset"])
    p.SetRenderSettings({"TargetDir": str(out), "CustomName": a.get("name") or "altron"})
    jid = p.AddRenderJob()
    if not jid or not p.StartRendering(jid):
        return "Не смог запустить рендер"
    t0 = time.time()
    while p.IsRenderingInProgress() and time.time() - t0 < int(a.get("timeout") or 3600):
        time.sleep(2)
    st = p.GetRenderJobStatus(jid) or {}
    return f"Рендер: {st.get('JobStatus', '?')} → {out}"


def r_script(a: dict) -> str:
    """Код получает переменные resolve, project, media_pool; print → ответ."""
    import contextlib
    import io
    r = resolve()
    p = r.GetProjectManager().GetCurrentProject()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(a["code"], {"resolve": r, "project": p, "media_pool": p.GetMediaPool() if p else None})  # noqa: S102
    return buf.getvalue()[-3000:] or "Готово."


RESOLVE_TOOLS = [
    ("resolve_status", "Связь с DaVinci Resolve: версия, проект, таймлайны (только чтение).", {}, [], r_status),
    ("create_project", "Создать (или открыть) проект в Resolve.", {"name": _S("имя проекта")}, ["name"], r_create_project),
    ("import_media", "Импорт файлов/папок в медиапул текущего проекта.",
     {"paths": {"type": "array", "items": {"type": "string"}, "description": "файлы или папки"}}, ["paths"], r_import),
    ("build_timeline", "Собрать таймлайн из всех клипов медиапула.", {"name": _S("имя таймлайна")}, [], r_timeline),
    ("render", "Отрендерить текущий таймлайн в папку (ждёт окончания).",
     {"out_dir": _S("папка результата"), "preset": _S("имя пресета Resolve, напр. YouTube - 1080p"),
      "name": _S("имя файла"), "timeout": {"type": "integer"}}, [], r_render),
    ("run_script", "Выполнить Python-код в Resolve API (переменные resolve, project, media_pool).",
     {"code": _S("python-код")}, ["code"], r_script),
]


# ───────────────────────── After Effects ─────────────────────────
def ae_app() -> str | None:
    apps = sorted(glob.glob("/Applications/Adobe After Effects*/Adobe After Effects*.app"))
    return apps[-1] if apps else None


def a_status(_a: dict) -> str:
    app = ae_app()
    return f"After Effects: {app}" if app else "After Effects не установлен — нужна установка (Adobe, платная подписка)"


def a_jsx(a: dict) -> str:
    app = ae_app()
    if not app:
        return a_status(a)
    name = Path(app).stem
    JOBS.mkdir(parents=True, exist_ok=True)
    jsx = JOBS / f"ae_{int(time.time() * 1000)}.jsx"
    jsx.write_text(a["code"], encoding="utf-8")
    scr = f'tell application "{name}" to DoScriptFile "{jsx}"'
    p = subprocess.run(["osascript", "-e", scr], capture_output=True, text=True, timeout=int(a.get("timeout") or 600))
    jsx.unlink(missing_ok=True)
    return (p.stdout or p.stderr or "Готово.")[-2000:]


AE_TOOLS = [
    ("ae_status", "Есть ли After Effects (только чтение).", {}, [], a_status),
    ("run_jsx", "Выполнить ExtendScript (JSX) в After Effects.", {"code": _S("JSX-код"), "timeout": {"type": "integer"}},
     ["code"], a_jsx),
]

# ───────────────────────── Unreal Engine 5.8 (05.12) ─────────────────────────
def u_status(_a: dict) -> str:
    sys.path.insert(0, str(ROOT / "core"))
    import ue_engine
    last = sorted(ue_engine.OUT.glob("tank_*/report.json"))
    rep = json.loads(last[-1].read_text()) if last else {}
    return json.dumps({"installed": ue_engine.EDITOR.exists(), "project": ue_engine.PROJ.exists(), "busy": ue_engine.busy(),
                       "last": {k: rep.get(k) for k in ("dir", "video", "total_min")} if rep else None}, ensure_ascii=False)


def u_tank_clip(a: dict) -> str:
    sys.path.insert(0, str(ROOT / "core"))
    import ue_engine
    if not ue_engine.available():
        return "Unreal Engine не найден на SSD."
    sec, fps = float(a.get("seconds") or 8), int(a.get("fps") or 24)
    lg = ROOT / "logs" / "history.log"
    with lg.open("a", encoding="utf-8") as fh:
        subprocess.Popen(["nice", "-n", "10", sys.executable, "-u", str(ROOT / "core" / "ue_engine.py"), "clip", str(sec), str(fps),
                          "--notify"], stdout=fh, stderr=subprocess.STDOUT, cwd=str(ROOT), start_new_session=True)
    return (f"Делаю в Unreal клип танка {sec:.0f} с: гусеницы — настоящие движущиеся траки (кроп-проверка до рендера), "
            "рендер Movie Render Queue. Если идёт другой рендер — жду его. Пришлю уведомление.")


UNREAL_TOOLS = [
    ("ue_status", "Есть ли Unreal Engine, идёт ли рендер, последний клип (только чтение).", {}, [], u_status),
    ("tank_clip", "Клип танка в Unreal Engine 5: движущиеся гусеницы, едет вперёд, камера ведёт; рендер Movie Render Queue в фоне.",
     {"seconds": {"type": "number", "description": "длина, по умолчанию 8"}, "fps": {"type": "integer"}}, [], u_tank_clip),
]

SERVERS = {"blender": BLENDER_TOOLS, "resolve": RESOLVE_TOOLS, "ae": AE_TOOLS, "unreal": UNREAL_TOOLS}


def tool_list(server: str) -> list[dict]:
    return [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": props, "required": req}}
            for n, d, props, req, _ in SERVERS[server]]


def handle(server: str, msg: dict) -> dict | None:
    mid, method = msg.get("id"), msg.get("method", "")
    if mid is None:
        return None
    if method == "initialize":
        res = {"protocolVersion": (msg.get("params") or {}).get("protocolVersion", "2025-06-18"),
               "capabilities": {"tools": {}}, "serverInfo": {"name": f"altron-{server}", "version": VERSION}}
    elif method == "tools/list":
        res = {"tools": tool_list(server)}
    elif method == "tools/call":
        prm = msg.get("params") or {}
        fn = next((f for n, *_, f in SERVERS[server] if n == prm.get("name")), None)
        if not fn:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "нет инструмента"}}
        try:
            text, err = fn(prm.get("arguments") or {}), False
        except Exception as e:  # noqa: BLE001
            text, err = f"Ошибка: {str(e)[:500]}", True
        res = {"content": [{"type": "text", "text": str(text)}], "isError": err}
    elif method == "ping":
        res = {}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "нет метода"}}
    return {"jsonrpc": "2.0", "id": mid, "result": res}


def main(server: str) -> None:
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        out = handle(server, msg)
        if out is not None:
            sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def selftest() -> bool:
    """Без запуска программ: протокол, списки инструментов, запрет путей."""
    init = handle("blender", {"id": 1, "method": "initialize", "params": {}})
    names = {s: [t["name"] for t in tool_list(s)] for s in SERVERS}
    try:
        ok_out("/etc/passwd")
        bad_path = False
    except ValueError:
        bad_path = True
    unknown = handle("ae", {"id": 2, "method": "tools/call", "params": {"name": "nope"}})
    return init["result"]["serverInfo"]["name"] == "altron-blender" and "render_scene" in names["blender"] \
        and "render" in names["resolve"] and "run_jsx" in names["ae"] and bad_path and "error" in unknown \
        and "simple_scene" in recipes()


def selftest_stdio() -> bool:
    """MCP-клиент Альтрона ↔ этот сервер по stdio (сервер ae: программы не запускаются)."""
    import mcp_client
    cfg = {"command": [sys.executable, str(Path(__file__)), "ae"]}
    p = mcp_client._start("_selftest_ae", cfg)
    try:
        tl = mcp_client._rpc(p, "tools/list", {}, timeout=15).get("tools", [])
        res = mcp_client._rpc(p, "tools/call", {"name": "ae_status", "arguments": {}}, timeout=15)
        txt = res.get("content", [{}])[0].get("text", "")
        bad = mcp_client._rpc(p, "tools/call", {"name": "run_jsx", "arguments": {"code": "1"}}, timeout=15) if not ae_app() else {}
        return {t["name"] for t in tl} == {"ae_status", "run_jsx"} and "After Effects" in txt \
            and (ae_app() is not None or "нужна установка" in str(bad))
    finally:
        mcp_client._procs.pop("_selftest_ae", None)
        p.terminate()


if __name__ == "__main__":
    srv = (sys.argv[1:] or [""])[0]
    if srv not in SERVERS:
        print("usage: app_mcp.py blender|resolve|ae", file=sys.stderr)
        sys.exit(2)
    main(srv)

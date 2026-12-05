"""Blender-движок роликов истории (04.12.2026, чат mcp-apps) — рядом с three.js (core/motion.py).

history_channel.make(..., engine="blender") или style.json "engine": "blender" → build() с той же подписью, что motion.build:
план сцен (motion.normalize) → рецепт Blender (core/blender_recipes/<recipe>.py, без окна, через app_mcp.run_recipe)
→ голос + музыка + эффекты + субтитры (editor) → final.mp4, thumb.jpg. Судью video_judge вызывает history_channel.
Рецепт по умолчанию — cinematic; другой: style.json "blender_recipe" (например, рецепт чата «Firefly в Блендере»).
Голос: «движок блендер» / «движок три джи эс» / «какой движок».
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STYLE = ROOT / "memory" / "history" / "style.json"


def log(msg: str) -> None:
    try:
        import history_channel
        history_channel.log(msg)
    except Exception:  # noqa: BLE001
        print(msg, flush=True)


def _style() -> dict:
    try:
        return json.loads(STYLE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def engine() -> str:
    return "blender" if _style().get("engine") == "blender" else "three"


def set_engine(name: str) -> str:
    st = _style()
    st["engine"] = name
    STYLE.parent.mkdir(parents=True, exist_ok=True)
    STYLE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    return name


PRESET_NAMES = {"draft": "черновой", "fast": "быстрый", "final": "чистовой"}


def preset() -> str:
    """Пресет рендера рецепта Firefly: style.json "blender_preset" (по умолчанию fast — EEVEE 720p, 8 сэмплов)."""
    p = _style().get("blender_preset") or "fast"
    return p if p in PRESET_NAMES else "fast"


def firefly_topic(topic: str) -> bool:
    import blender_fast
    return blender_fast.is_firefly_topic(topic)


def firefly(topic: str, preset_name: str = "", mode: str = "make", bg: bool = True) -> dict | str:
    """05.12: ролик по кино-рецепту Firefly (core/blender_recipes/firefly) через core/blender_fast.py.
    mode make — сценарий → голос → раскадровка → рендер → судья; probe — 10-секундный пробник.
    bg=True — отдельный процесс (nice, лог logs/history.log, уведомление); иначе — здесь и сейчас."""
    import blender_fast
    pr = preset_name if preset_name in PRESET_NAMES else (preset() if mode == "make" else "draft")
    if not bg:
        return blender_fast.make(topic, pr) if mode == "make" else blender_fast.probe(pr, 3)
    import subprocess
    lg = ROOT / "logs" / "history.log"
    args = ["make", topic, pr, "--notify"] if mode == "make" else ["probe", pr, "3"]
    with lg.open("a", encoding="utf-8") as fh:
        subprocess.Popen(["nice", "-n", "10", str(ROOT / "venv" / "bin" / "python"), "-u", str(ROOT / "core" / "blender_fast.py"),
                          *args], stdout=fh, stderr=subprocess.STDOUT, cwd=str(ROOT), start_new_session=True)
    if mode == "probe":
        return f"Делаю 10-секундный пробник Firefly в Blender ({PRESET_NAMES[pr]} пресет), ~5–6 мин."
    return (f"Делаю ролик про «{topic}» в Blender по кино-рецепту Firefly ({PRESET_NAMES[pr]} пресет): сценарий, голос, "
            "раскадровка, рендер, судья. Пришлю превью, когда будет готово.")


def render(data: dict, out: Path, recipe: str = "", percent: int = 100, frames: int = 0) -> Path:
    import app_mcp
    recipe = recipe or _style().get("blender_recipe") or "cinematic"
    t0 = time.time()
    log(f"  Blender: рецепт {recipe}, {data.get('T', 0):.0f} с, {percent}%…")
    r = app_mcp.run_recipe(recipe, {"data": data, "out": str(out), "percent": percent, "frames": frames}, timeout=4 * 3600)
    if not r["ok"] or not out.exists():
        raise RuntimeError("Blender не отрендерил: " + r["log"][-400:])
    log(f"  Blender: готово за {(time.time() - t0) / 60:.1f} мин")
    return out


def build(sc: dict, durs: list[float], voice: Path, words: list[dict], out_dir: Path, mood: str = "epic",
          subs: bool = True, title: str = "", renderer=None) -> dict:
    """renderer(data, out, percent=…) — свой рендер видеоряда (ue_video: Unreal); по умолчанию рецепт Blender."""
    import editor
    import motion as mo
    total = editor.duration(voice)
    data = mo.normalize(sc, durs, total, fetch=True)
    tmp = out_dir / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    (out_dir / "blender.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    vid = (renderer or render)(data, tmp / "blender.mp4", percent=int(_style().get("blender_percent", 100)))
    bounds = [s["s"] for s in data["scenes"][1:]]
    hits = sorted(s["s"] + 0.1 for s in data["scenes"] if s["type"] == "number")
    sfx = editor.sfx_track(total, bounds, hits, tmp / "sfx.wav")
    aud = editor.mix_audio(voice, total, tmp / "audio.m4a", editor.pick_music(mood, total), mood, sfx=sfx)
    final = out_dir / "final.mp4"
    vf = []
    if subs and words:
        ass = editor.make_ass(words, tmp / "subs.ass", (1080, 1920), per=2, look="motion")
        vf = ["-vf", f"ass={ass}:fontsdir={editor.SUB_FONTS}"]
    log("  финальный рендер…")
    editor.run([editor.FF, "-v", "error", "-y", "-i", str(vid), "-i", str(aud), "-map", "0:v", "-map", "1:a", *vf,
                *editor.enc(19), "-c:a", "copy", "-t", f"{total:.2f}", "-movflags", "+faststart", str(final)])
    pick = next((s for s in data["scenes"] if s["type"] == "number"), data["scenes"][0])
    thumb = out_dir / "thumb.jpg"
    editor.run([editor.FF, "-v", "error", "-y", "-ss", f"{min(pick['e'] - 0.2, pick['s'] + 1.8):.2f}", "-i", str(vid),
                "-frames:v", "1", "-q:v", "2", str(thumb)])
    frames = []
    for k, s in enumerate(data["scenes"][:4]):
        p = out_dir / f"frame_{k + 1}.jpg"
        editor.run([editor.FF, "-v", "error", "-y", "-ss", f"{min(s['e'] - 0.3, s['s'] + 2.0):.2f}", "-i", str(final),
                    "-frames:v", "1", "-q:v", "3", str(p)])
        frames.append(str(p))
    rep = editor.qc(final, total)
    credit = data["subject"].get("credit", "")
    return {"video": str(final), "thumb": str(thumb), "qc": rep, "frames": frames, "engine": "blender",
            "credits": [f"3D model: {credit}"] if credit else []}


PRE_RE = re.compile(r"(пресет|качество)\s+(блендер\w*|blender)?\s*:?\s*(draft|fast|final|черн\w+|быстр\w+|чист\w+)", re.I)
ENG_RE = re.compile(r"(движок|engine|dvijok)\s*(:|—|-)?\s*(блендер|blender|three|три\s*(джи\s*эс|js)?|тришк\w*)", re.I)


def command(text: str) -> str | None:
    low = text.lower()
    if re.search(r"какой\s+движок|kakoy\s+dvijok", low):
        return f"Движок роликов истории: {'Blender' if engine() == 'blender' else 'three.js'}."
    p = PRE_RE.search(low)
    if p and re.search(r"блендер|blender", low):
        w = p.group(3)
        name = "draft" if w.startswith(("draft", "черн")) else "final" if w.startswith(("final", "чист")) else "fast"
        st = _style()
        st["blender_preset"] = name
        STYLE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
        return f"Пресет Blender для роликов Firefly: {PRESET_NAMES[name]}."
    m = ENG_RE.search(low)
    if not m:
        return None
    name = "blender" if re.search(r"блендер|blender", m.group(3)) else "three"
    set_engine(name)
    return f"Ролики истории теперь собираю на {'Blender' if name == 'blender' else 'three.js'}. Судья VIDEO_GUIDE проверяет как раньше."


def selftest() -> bool:
    return PRE_RE.search("пресет блендера черновой") is not None and preset() in PRESET_NAMES \
        and firefly_topic("ролик про Sherman Firefly") and not firefly_topic("ролик про Ту-144") \
        and ENG_RE.search("движок блендер") is not None and ENG_RE.search("сделай ролик") is None and callable(build)

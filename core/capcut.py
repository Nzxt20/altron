"""Сборка проекта CapCut из сырых дублей или готовых шортсов (pycapcut, всё локально).

  «собери рилс в капкат из ~/Movies/Сырые/рилс-1» — дубли из папки: расшифровка по словам, повторы → последняя
     попытка, паузы > 0,4 с вырезаны, лёгкие наезды 100→108 %, субтитры по 2–3 слова, заголовок первые 3 с;
  «открой шортсы в капкат <папка shorts/…>» — каждый шортс из shorts.json → отдельный проект для ручной доводки.
Экспорт — кнопкой в CapCut (снаружи его не запустить). CapCut должен быть закрыт во время записи.
Мак: CapCut читает draft_info.json → копируем туда draft_content.json; уникальный draft_id в draft_meta_info.json.
Перед первой записью копия всей папки проектов → cache/capcut_backup/<дата>.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parent.parent
CANDIDATES = [Path.home() / "Movies/CapCut/User Data/Projects/com.lveditor.draft",
              Path.home() / "Library/Containers/com.lemon.lvoverseas/Data/Movies/CapCut/User Data/Projects/com.lveditor.draft"]
VIDEO = {".mp4", ".mov", ".m4v", ".mkv"}
PAUSE, PRE, POST = 0.4, 0.06, 0.25


def drafts_dir() -> Path | None:
    for p in CANDIDATES:
        if p.is_dir():
            return p
    return None


def capcut_running() -> bool:
    return subprocess.run(["pgrep", "-x", "CapCut"], capture_output=True).returncode == 0


def backup(root: Path) -> None:
    dst = ROOT / "cache" / "capcut_backup" / time.strftime("%Y-%m-%d")
    if not dst.exists():
        shutil.copytree(root, dst, ignore=shutil.ignore_patterns("*.mp4", "*.mov"), dirs_exist_ok=True)


def mac_fix(root: Path, name: str) -> None:
    """CapCut для Mac: draft_info.json + уникальный draft_id (прежний, если проект пересобирается)."""
    d = root / name
    shutil.copy(d / "draft_content.json", d / "draft_info.json")
    old = None
    rm = root / "root_meta_info.json"
    if rm.exists():
        try:
            for it in json.loads(rm.read_text(encoding="utf-8")).get("all_draft_store", []):
                if it.get("draft_name") == name:
                    old = it.get("draft_id")
        except (OSError, json.JSONDecodeError):
            pass
    mf = d / "draft_meta_info.json"
    meta = json.loads(mf.read_text(encoding="utf-8"))
    meta.update(draft_id=old or str(uuid.uuid4()).upper(), draft_name=name, draft_fold_path=str(d),
                draft_root_path=str(root), tm_draft_modified=int(time.time() * 1e6))
    mf.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    (d / ".locked").unlink(missing_ok=True)


# ---------- нарезка дублей ----------
def words_of(src: Path, lang: str) -> list[dict]:
    import shorts
    tmp = ROOT / "cache" / "capcut" / src.stem
    tmp.mkdir(parents=True, exist_ok=True)
    tr = shorts.transcribe(src, tmp, lang)
    return [w for s in tr["segments"] for w in s["words"] if w["w"]]


def _norm(t: str) -> str:
    return re.sub(r"[^\w ]+", "", t.lower()).strip()


def phrases(src: Path, words: list[dict]) -> list[dict]:
    """Фразы = слова без пауз > PAUSE. Повтор фразы (дубль) → берём последнюю попытку."""
    out, cur = [], []
    for w in words:
        if cur and w["s"] - cur[-1]["e"] > PAUSE:
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    res = [{"src": src, "s": max(0.0, p[0]["s"] - PRE), "e": p[-1]["e"] + POST, "words": p,
            "text": " ".join(x["w"] for x in p)} for p in out]
    keep = []
    for i, p in enumerate(res):
        a = _norm(p["text"])
        head = a[:max(12, len(a) // 2)]
        later = [_norm(q["text"]) for q in res[i + 1:i + 4]]
        if a and any(q.startswith(head) for q in later):
            continue   # эту фразу потом сказали заново — выкидываем неудачный дубль
        keep.append(p)
    return keep


# ---------- проект ----------
def build(pieces: list[dict], name: str, title: str = "") -> str:
    import pycapcut as cc
    from pycapcut import SEC, Timerange
    root = drafts_dir()
    if not root:
        return ("Не нашёл папку проектов CapCut. Откройте CapCut, создайте любой пустой проект и закройте — "
                "папка появится. Если вы меняли место хранения, скажите путь.")
    if capcut_running():
        return "CapCut открыт — закройте его полностью (Cmd+Q) и повторите."
    backup(root)
    sc = cc.DraftFolder(str(root)).create_draft(name, 1080, 1920, 30, allow_replace=True)
    sc.add_track(cc.TrackType.video).add_track(cc.TrackType.text, "subs").add_track(cc.TrackType.text, "title")
    t = 0
    sub_style = cc.TextStyle(size=11.0, bold=True, color=(1.0, 1.0, 1.0), align=1, auto_wrapping=True)
    border = cc.TextBorder(color=(0.0, 0.0, 0.0), width=60.0)
    for k, p in enumerate(pieces):
        dur = int((p["e"] - p["s"]) * SEC)
        if dur <= 0:
            continue
        seg = cc.VideoSegment(str(p["src"]), Timerange(t, dur), source_timerange=Timerange(int(p["s"] * SEC), dur))
        base = p.get("fill", 1.0)
        seg.add_keyframe(cc.KeyframeProperty.uniform_scale, 0, base)
        seg.add_keyframe(cc.KeyframeProperty.uniform_scale, dur, base * 1.08)   # лёгкий наезд 100→108 %
        sc.add_segment(seg)
        ws = p["words"]
        for g in range(0, len(ws), 3):   # субтитры по 2–3 слова, точно по словам
            grp = ws[g:g + 3]
            s0 = max(0, int((grp[0]["s"] - p["s"]) * SEC))
            e0 = int(((ws[g + 3]["s"] if g + 3 < len(ws) else grp[-1]["e"] + 0.2) - p["s"]) * SEC)
            e0 = min(max(e0, s0 + int(0.2 * SEC)), dur)
            if e0 > s0:
                sc.add_segment(cc.TextSegment(" ".join(x["w"] for x in grp).upper(), Timerange(t + s0, e0 - s0),
                                              style=sub_style, border=border,
                                              clip_settings=cc.ClipSettings(transform_y=-0.55)), "subs")
        t += dur
    if title:
        sc.add_segment(cc.TextSegment(title.upper(), Timerange(0, min(3 * SEC, t)),
                                      style=cc.TextStyle(size=13.0, bold=True, color=(1.0, 0.9, 0.0), align=1,
                                                         auto_wrapping=True),
                                      border=border, clip_settings=cc.ClipSettings(transform_y=0.62)), "title")
    sc.save()
    mac_fix(root, name)
    return f"Проект «{name}» в CapCut готов: {t / SEC:.0f} с. Откройте CapCut → «Проекты», проверьте и нажмите «Экспорт»."


def fill_scale(src: Path) -> float:
    """Во сколько раз увеличить горизонтальное видео, чтобы оно заполнило вертикальный кадр."""
    import shorts
    i = shorts.probe(src)
    return round(max(1.0, (i["w"] / i["h"]) / (9 / 16)), 3) if i["w"] > i["h"] else 1.0


def from_folder(folder: Path, name: str, title: str = "", lang: str = "auto") -> str:
    clips = sorted(p for p in folder.iterdir() if p.suffix.lower() in VIDEO)
    if not clips:
        return f"В папке «{folder}» нет видео."
    pieces = []
    for c in clips:
        f = fill_scale(c)
        for p in phrases(c, words_of(c, lang)):
            p["fill"] = f
            pieces.append(p)
    if not pieces:
        return "В дублях не нашлось речи."
    if not title:
        try:
            import open_brain
            text = " ".join(p["text"] for p in pieces)[:1500]
            title, _ = open_brain.chat("notes", [{"role": "user", "content":
                                       "Придумай цепляющий заголовок для рилса до 5 слов на языке текста. Верни только заголовок.\n\n" + text}],
                                       max_tokens=40)
            title = title.strip().strip("«»\"'")[:50]
        except Exception:  # noqa: BLE001
            title = ""
    took = sum(p["e"] - p["s"] for p in pieces)
    r = build(pieces, name, title)
    return f"{r} Взял {len(pieces)} фраз ({took:.0f} с), неудачные дубли и паузы вырезал."


def from_shorts(folder: Path) -> str:
    j = json.loads((folder / "shorts.json").read_text(encoding="utf-8"))
    tr = json.loads((folder / "transcript.json").read_text(encoding="utf-8"))
    src = Path(j["source"])
    if not src.exists():
        return f"Исходник «{src.name}» удалён — собрать проект не из чего."
    words = [w for s in tr["segments"] for w in s["words"] if w["w"]]
    f = fill_scale(src)
    res = []
    for k, s in enumerate(j["shorts"], 1):
        ws = [w for w in words if w["s"] >= s["start"] and w["e"] <= s["end"]]
        piece = {"src": src, "s": s["start"], "e": s["end"], "words": ws, "fill": f}
        res.append(build([piece], f"{folder.name[:40]} {k}", s.get("title", "")))
    return res[-1] if len(res) == 1 else f"Собрал {__import__('ru_plural').pl(len(res), 'проект', 'проекта', 'проектов')} в CapCut. " + res[-1].split(":", 1)[-1]


# ---------- команда Альтрона ----------
def command(text: str) -> str | None:
    low = text.lower()
    if not re.search(r"кап\s?кат|capcut", low):
        return None
    m = re.search(r"(?:^|\s)(?:из|с)\s+(?:папки\s+)?(.+)$", text, re.I)
    if not m:
        return "Скажите, откуда собирать: «собери рилс в капкат из ~/Movies/Сырые/рилс-1»."
    path = Path(m.group(1).strip().strip("«»\"'").rstrip(".")).expanduser()
    if not path.is_absolute():
        path = (ROOT / path) if (ROOT / path).exists() else Path.home() / path
    if not path.exists():
        return f"Не нашёл «{path}»."
    if capcut_running():
        return "CapCut открыт — закройте его (Cmd+Q), и я соберу проект."
    log = ROOT / "logs" / "capcut.log"
    args = ["--shorts", str(path)] if (path / "shorts.json").exists() else ["--folder", str(path)]
    with log.open("a", encoding="utf-8") as fh:
        subprocess.Popen(["nice", "-n", "10", sys.executable, "-u", __file__, *args], stdout=fh,
                         stderr=subprocess.STDOUT, cwd=str(ROOT), start_new_session=True)
    return f"Собираю проект CapCut из «{path.name}». Пришлю уведомление, когда будет готово."


def _notify(t: str) -> None:
    subprocess.run(["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Альтрон"',
                    "-e", "end run", t], check=False, timeout=10)


if __name__ == "__main__":
    try:
        if "--folder" in sys.argv:
            p = Path(sys.argv[sys.argv.index("--folder") + 1])
            r = from_folder(p, f"Рилс {p.name}"[:50])
        elif "--shorts" in sys.argv:
            r = from_shorts(Path(sys.argv[sys.argv.index("--shorts") + 1]))
        else:
            sys.exit(__doc__)
    except Exception as e:  # noqa: BLE001
        r = f"CapCut: не получилось — {str(e)[:150]}"
    print(r, flush=True)
    _notify(r[:200])

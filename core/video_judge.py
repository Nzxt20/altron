"""Судья роликов про технику (04.12, хозяин: «много раз исправляю, но всё равно те же ошибки»).

Перед выходом ролика проверяет КАЖДЫЙ пункт чек-листа из docs/VIDEO_GUIDE.md:
  • зрением по раскадровке (12 кадров) — пункты [ID] чек-листа;
  • кодом — надписи (опечатки, кириллица), голос из пула, доля «тёмной студии».
Хоть один провал → ролик не выходит. Новые замечания хозяина дописывать в docs/VIDEO_GUIDE.md —
судья подхватит их сам (строки вида «- [ID] текст» в чек-листе).
CLI: python core/video_judge.py <папка_ролика>
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "docs" / "VIDEO_GUIDE.md"
sys.path.insert(0, str(ROOT / "core"))

RULE = re.compile(r"^- \[([A-Z]+)\] (.+)$", re.M)
CYR = re.compile(r"[А-Яа-яЁё]")
TYPO = re.compile(r"(^|\s)_[A-Za-z]|\s{2,}\S|\.\.\.\.|\?\?|!!")
TEXT_KEYS = ("label", "value", "title", "thumb", "header", "header2", "caption", "kicker", "big", "sub", "line", "question", "name")


def rules() -> list[tuple[str, str]]:
    try:
        return RULE.findall(GUIDE.read_text(encoding="utf-8"))
    except OSError:
        return []


def _ff() -> str:
    import editor
    return editor.FF


def sheet(video: Path, out: Path, n: int = 12) -> Path:
    import editor
    dur = max(1.0, editor.duration(video))
    subprocess.run([_ff(), "-v", "error", "-y", "-i", str(video), "-vf",
                    f"fps={n / dur:.4f},scale=300:-2,tile=6x{(n + 5) // 6}", "-frames:v", "1", str(out)],
                   capture_output=True, timeout=180)
    return out


def _texts(obj, acc: list[str]) -> list[str]:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str) and k in TEXT_KEYS:
                acc.append(v)
            else:
                _texts(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _texts(v, acc)
    return acc


def text_problems(d: Path) -> list[str]:
    acc: list[str] = []
    for f in ("motion.json", "script.json"):
        p = d / f
        if p.exists():
            try:
                _texts(json.loads(p.read_text(encoding="utf-8")), acc)
            except Exception:  # noqa: BLE001
                pass
    bad = sorted({t for t in acc if CYR.search(t) or TYPO.search(t)})
    return [f"[TEXT] надпись с ошибкой: «{t[:40]}»" for t in bad[:5]]


def studio_share(video: Path, n: int = 16) -> float:
    """Доля кадров, где фон — тёмная серая студия (верх кадра без цвета и тёмный)."""
    import numpy as np
    import editor
    dur = max(1.0, editor.duration(video))
    raw = subprocess.run([_ff(), "-v", "error", "-i", str(video), "-vf", f"fps={n / dur:.4f},scale=54:96,format=rgb24",
                          "-f", "rawvideo", "-"], capture_output=True, timeout=180).stdout
    fr = np.frombuffer(raw, np.uint8)
    if not len(fr):
        return 0.0
    fr = fr[: len(fr) // (54 * 96 * 3) * 54 * 96 * 3].reshape(-1, 96, 54, 3).astype(float)
    top = fr[:, 8:35]   # полоса неба/фона над техникой
    mx, mn = top.max(axis=3), top.min(axis=3)
    sat = (mx - mn) / np.maximum(mx, 1)
    # калибровка 04.12: студия Firefly — яркость ~70, насыщенность ~0.18, ровная (малый разброс); небо/поле — ярче и пёстрее
    studio = (mx.mean(axis=(1, 2)) < 95) & (sat.mean(axis=(1, 2)) < 0.22) & (mx.std(axis=(1, 2)) < 20)
    return float(studio.mean())


def vision(sheet_img: Path, topic: str) -> dict:
    import creative_plus
    rs = rules()
    lst = "\n".join(f"[{i}] {t}" for i, t in rs)
    prompt = ("You are a strict judge of a YouTube Shorts video about military vehicles. The image is a contact sheet of "
              f"12 frames in time order (left→right, top→bottom). Topic: {topic}.\n"
              "Reference standard: cinematic 3D scene of the REAL location of the event (grass, hedges, ruins, beach, sky "
              "with clouds, sea), vehicle MOVING inside the story, big in frame, people taking part, one line of subtitles.\n"
              f"Check EVERY rule:\n{lst}\n"
              "A rule fails if it is broken in any noticeable way in these frames. Be strict: a vehicle standing on a dark "
              "grey studio background fails PLACE and STORY; the same pose in many frames fails MOVE.\n"
              'Answer ONLY JSON: {"fails":[{"id":"MOVE","why":"short reason"}],"score":0-10}')
    out = creative_plus._vision(sheet_img, prompt, max_tokens=700)
    m = re.search(r"\{.*\}", out, re.S)
    data = json.loads(m.group(0)) if m else {}
    ids = {i for i, _ in rs}
    data["fails"] = [f for f in data.get("fails", []) if isinstance(f, dict) and f.get("id") in ids]
    return data


def check(video: Path, d: Path, topic: str = "", voice: str = "", use_vision: bool = True) -> list[str]:
    """Список нарушений (пусто — ролик прошёл). Пишет отчёт в <папка>/judge.json."""
    if (d / "approved_by_user.txt").exists():   # хозяин сам посмотрел и одобрил именно эту версию — не блокируем
        return []
    probs: list[str] = []
    probs += text_problems(d)
    if voice:
        try:
            import history_channel as hc
            if voice not in {v for v, _, _ in hc.EN_VOICES}:
                probs.append(f"[VOICE] голос {voice} не из пула EN_VOICES (хозяин: «унылый»)")
        except Exception:  # noqa: BLE001
            pass
    share = studio_share(video)
    if share > 0.1:
        probs.append(f"[PLACE] тёмная студия в {share:.0%} кадров — нужно место события (эталон CQilh1-x6iY)")
    rep: dict = {"studio_share": round(share, 2)}
    if use_vision:
        sh = sheet(video, d / "judge_sheet.jpg")
        try:
            v = vision(sh, topic)
            rep["vision"] = v
            probs += [f"[{f['id']}] {str(f.get('why', ''))[:90]}" for f in v.get("fails", [])]
            if int(v.get("score", 0) or 0) < 9:
                probs.append(f"[SCORE] оценка судьи {v.get('score')}/10 — нужно 10/10 (минимум 9)")
        except Exception as e:  # noqa: BLE001
            probs.append(f"[JUDGE] судья не смог проверить кадры: {str(e)[:80]}")
    rep["problems"] = probs
    (d / "judge.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    return probs


if __name__ == "__main__":
    d = Path(sys.argv[1])
    sc = json.loads((d / "script.json").read_text(encoding="utf-8")) if (d / "script.json").exists() else {}
    ps = check(d / "final.mp4", d, sc.get("title", d.name), use_vision="--no-vision" not in sys.argv)
    print("\n".join(ps) or "OK — все пункты VIDEO_GUIDE пройдены")

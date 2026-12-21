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


def facts(d: Path) -> str:
    """21.12: измеренные факты 3D-сцены (ue_video пишет <ролик>/ue/facts.json). По 12 мелким кадрам судья не видит,
    что техника проехала 300 м, и путал 80 % ширины кадра с «35–50 %» — даём ему числа из самой сцены."""
    try:
        fp = next(x for x in (d / "ue" / "facts.json", d / "tmp" / "ue" / "facts.json") if x.exists())
        f = json.loads(fp.read_text(encoding="utf-8"))
        lo, med, hi = f["fill"]
        modes = list(dict.fromkeys(f.get("modes") or []))
        return (f"Measured from the 3D scene data of this exact video (exact numbers; use them for MOVE, SIZE and SHOTS instead of "
                f"guessing from small stills): the vehicle travels {f['travel_m']} m through the terrain at about {f['kmh']} km/h; "
                f"its body spans {lo:.0%}-{hi:.0%} of the frame width (median {med:.0%}); {len(f.get('modes') or [])} shots use "
                f"{len(modes)} different camera setups ({', '.join(modes)}). Everything else (PLACE, STORY, DETAIL, LIGHT, COLOR, LEVEL "
                f"and the rest) you still judge strictly from the frames.")
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        return ""


def vision(sheet_img: Path, topic: str, fmt: str = "", story: str = "", measured: str = "") -> dict:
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
              'Answer ONLY JSON: {"fails":[{"id":"MOVE","why":"short reason"}],"score":0-10}. '
              "Inside reasons never use double quotes (quote subtitles with single quotes).")
    if measured:
        prompt += "\n" + measured
    if story:   # факты сюжета — чтобы [STORY]/[PLACE] сверялись с настоящей историей, а не с догадкой
        prompt += f"\nTrue story of this video (check STORY and PLACE against it): {story}"
    if fmt == "mystery":   # формат «загадка-механизм» (05.12, эталон 4 Chatarra Heroica): схема механизма — обязательная часть
        prompt += ("\nFORMAT: mystery-mechanism short. One 3-5 s 2D mechanism diagram (trajectories, short labels, red arrow) "
                   "drawn over a sky background is a REQUIRED element of this format. Judge that diagram frame only for clarity "
                   "and TEXT; do not fail PLACE, STORY, SIZE, MOVE or LIGHT because of it. All other frames are judged by every rule. "
                   "Subtitles in this format show 1-2 words at a time by design (do not fail TEXT for short fragments); "
                   "steep dives and banks are part of the flight story, not a LEVEL error.")
    data: dict = {}
    for _try in range(2):   # модель иногда ломает JSON кавычками из субтитров — одна повторная попытка
        _use: dict = {}
        out = creative_plus._vision(sheet_img, prompt, max_tokens=2500, usage=_use)   # 05.12: при 900 ответ обрезался → score=None
        try:   # 21.12 аудит #350: судья — в общий расход канала по настоящим токенам из ответа API (цены — history_channel.PRICE);
            import history_channel as _hc   # нет usage в ответе — прежняя оценка (картинка ≈1600 ток. + текст/4) с пометкой «оценка»
            if out:
                _mdl = _use.get("model") or "claude-sonnet"
                _est = not (_use.get("prompt_tokens") or _use.get("completion_tokens"))
                _i = (1600 + len(prompt) // 4) if _est else int(_use.get("prompt_tokens") or 0)
                _o = len(out) // 4 if _est else int(_use.get("completion_tokens") or 0)
                _hc.cost_add("judge", _hc.usage_usd(_mdl, _i, _o), model=_mdl, in_tok=_i, out_tok=_o, **({"est": True} if _est else {}))
        except Exception:  # noqa: BLE001
            pass
        m = re.search(r"\{.*\}", out, re.S)
        try:
            data = json.loads(m.group(0)) if m else {}
            break
        except json.JSONDecodeError:
            if _try: raise
    ids = {i for i, _ in rs}
    data["fails"] = [f for f in data.get("fails", []) if isinstance(f, dict) and f.get("id") in ids]
    return data


def check(video: Path, d: Path, topic: str = "", voice: str = "", use_vision: bool = True, fmt: str = "", story: str = "") -> list[str]:
    """Список нарушений (пусто — ролик прошёл). Пишет отчёт в <папка>/judge.json."""
    if (d / "approved_by_user.txt").exists():   # хозяин сам посмотрел и одобрил именно эту версию — не блокируем
        return []
    if not fmt or not story:   # формат и факты сюжета — из script.json ролика
        try:
            sc_ = json.loads((d / "script.json").read_text(encoding="utf-8"))
            fmt, story = fmt or sc_.get("format", ""), story or sc_.get("story", "")
        except (OSError, ValueError):
            pass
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
            v = vision(sh, topic, fmt, story, facts(d))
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
    ps = check(d / "final.mp4", d, sc.get("title", d.name), use_vision="--no-vision" not in sys.argv,
               fmt=sc.get("format", ""), story=sc.get("story", ""))
    print("\n".join(ps) or "OK — все пункты VIDEO_GUIDE пройдены")

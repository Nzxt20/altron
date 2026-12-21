"""YouTube-конкуренты My Shop: новые видео, прирост просмотров за сутки, что «залетело», идеи.

Без входа: yt-dlp читает открытые вкладки каналов (/videos, /shorts). Раз в день.
Снимки: memory/competitors/<дата>.json. Отчёт: reports/competitors-<дата>.md. Лог: logs/competitors.log.

Запуск:
  venv/bin/python core/competitors.py --once
  venv/bin/python core/competitors.py --daemon
"""
from __future__ import annotations

import datetime as dt
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import llm_pool as P  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BRAND = (yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}).get("brand", "канал хозяина")
CFG = yaml.safe_load((ROOT / "config" / "competitors.yaml").read_text(encoding="utf-8"))
SNAP = ROOT / "memory" / "competitors"
REPORTS = ROOT / "reports"
PID = ROOT / "cache" / "competitors.pid"
YTDLP = next((str(p) for p in (Path.home() / ".local/bin/yt-dlp", Path("/usr/local/bin/yt-dlp")) if p.exists()), "yt-dlp")
SNAP.mkdir(parents=True, exist_ok=True)
CHAIN = [("free", "nemotron-3-ultra-550b"), ("free", "mistral-small-3.2-24b"), ("free", "qwen3.6-27b"),
         ("free", "nemotron-3.5-super-vl"), ("free", "auto")]  # + P.tail(): Gemini → OpenRouter → Ollama ночью


def out(msg: str) -> None:
    print(f"{dt.datetime.now():%F %T} {msg}", flush=True)


def _flat(url: str, n: int, lang: str) -> dict:
    try:
        r = subprocess.run([YTDLP, url, "--flat-playlist", "--playlist-end", str(n), "-J",
                            "--extractor-args", f"youtube:lang={lang}"], capture_output=True, text=True, timeout=180)
        if r.returncode and not r.stdout.strip():   # 21.12 аудит #383: сбой yt-dlp раньше не писался никуда
            out(f"yt-dlp {url}: код {r.returncode} {r.stderr.strip()[-160:]}")
        return json.loads(r.stdout or "{}") or {}
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as e:
        out(f"yt-dlp {url}: {type(e).__name__}")
        return {}


def tab(cid: str, kind: str, n: int, lang: str = "ru") -> tuple[dict, list[dict]]:
    """Просмотры — из английской страницы (числа там читаются верно), названия — на языке канала."""
    url = f"https://www.youtube.com/channel/{cid}/{kind}"
    d = _flat(url, n, "en")
    titles = {e["id"]: e.get("title") for e in (_flat(url, n, lang).get("entries") or []) if isinstance(e, dict) and e.get("id")} \
        if lang != "en" else {}
    vids = [{"id": e["id"], "title": titles.get(e["id"]) or e.get("title", ""), "views": e.get("view_count") or 0,
             "duration": e.get("duration"), "kind": "short" if kind == "shorts" else "video"}
            for e in d.get("entries") or [] if isinstance(e, dict) and e.get("id")]
    return {"subs": d.get("channel_follower_count")}, vids


def collect() -> dict:
    data = {}
    for ch in CFG["channels"]:
        meta, vids = tab(ch["id"], "videos", CFG["videos_per_channel"], ch["lang"])
        _, shorts = tab(ch["id"], "shorts", CFG["shorts_per_channel"], ch["lang"])
        data[ch["id"]] = {"name": ch["name"], "lang": ch["lang"], "subs": meta.get("subs"), "videos": vids + shorts}
        out(f"{ch['name']}: {len(vids)} видео, {len(shorts)} shorts")
        time.sleep(3)
    return data


def analyse(cur: dict, prev: dict | None) -> list[dict]:
    rows = []
    for cid, ch in cur.items():
        old = {v["id"]: v for v in (prev or {}).get(cid, {}).get("videos", [])}
        for kind in ("video", "short"):
            vs = [v for v in ch["videos"] if v["kind"] == kind]
            med = statistics.median([v["views"] for v in vs]) if vs else 0
            for v in vs:
                o = old.get(v["id"])
                rows.append({**v, "channel": ch["name"], "lang": ch["lang"], "median": med,
                             "ratio": round(v["views"] / med, 1) if med else 0,
                             "new": prev is not None and o is None,
                             "day_gain": v["views"] - o["views"] if o else None})
    return rows


def fmt(n: int | None) -> str:
    if n is None:
        return "—"
    return f"{n / 1e6:.1f} млн" if n >= 1e6 else f"{n / 1e3:.0f} тыс" if n >= 1e3 else str(n)


def ideas(rows: list[dict]) -> str:
    top = sorted(rows, key=lambda r: r["ratio"], reverse=True)[:25]
    lines = "\n".join(f"- [{r['channel']}, {r['lang']}, {r['kind']}] «{r['title']}» — {fmt(r['views'])}, "
                      f"x{r['ratio']} к медиане канала" for r in top)
    prompt = (f"Ты продюсер техно-канала {BRAND} (Узбекистан, обзоры смартфонов, узбекский/русский язык). "
              "Вот видео конкурентов, которые сильнее всего обогнали обычные просмотры своего канала:\n" + lines +
              "\n\nКоротко по-русски: 1) какие ТЕМЫ сейчас заходят (3–5 пунктов); 2) какие ФОРМАТЫ и приёмы в "
              f"заголовках работают (3–5 пунктов); 3) 5 конкретных идей видео для {BRAND} с рабочим "
              "заголовком на узбекском и пояснением по-русски. Без воды, только по этим данным: модели и годы бери "
              "из списка, не выдумывай старые (сейчас " + f"{dt.date.today():%Y}" + " год).")
    try:
        text, _ = P.ask_any(CHAIN + P.tail(), [{"role": "user", "content": prompt}], max_tokens=3000)
        return text
    except (P.RateLimited, RuntimeError) as e:
        return f"_Модели сейчас недоступны ({e}) — идеи будут в следующем отчёте._"


def report(rows: list[dict], first: bool) -> Path:
    now = dt.datetime.now()
    thr = CFG["viral_ratio"]
    viral = sorted([r for r in rows if r["ratio"] >= thr], key=lambda r: r["ratio"], reverse=True)
    new = [r for r in rows if r["new"]]
    gain = sorted([r for r in rows if r["day_gain"]], key=lambda r: r["day_gain"], reverse=True)

    def line(r: dict, extra: str = "") -> str:
        return (f"- **{r['channel']}** ({r['kind']}): [{r['title']}](https://youtu.be/{r['id']}) — "
                f"{fmt(r['views'])} просмотров{extra}")

    md = [f"# Конкуренты на YouTube — {now:%d.%m.%Y}", "",
          f"Каналов: {len(CFG['channels'])}. Видео в выборке: {len(rows)}."]
    if first:
        md += ["", "_Первый замер: «новые видео» и «прирост за сутки» появятся завтра._"]
    md += ["", f"## 🔥 Залетело (в {thr}+ раза больше медианы канала)",
           *([line(r, f", x{r['ratio']}") for r in viral[:15]] or ["- нет"]),
           "", "## 🆕 Новые видео за сутки", *([line(r) for r in new[:20]] or ["- нет"]),
           "", "## 📈 Больше всего просмотров за сутки",
           *([line(r, f", +{fmt(r['day_gain'])} за сутки") for r in gain[:10]] or ["- нет данных"]),
           "", f"## Темы, форматы и идеи для {BRAND}", "", ideas(rows), ""]
    path = REPORTS / f"competitors-{now:%Y-%m-%d}.md"
    path.write_text("\n".join(md), encoding="utf-8")
    return path


def run_once() -> str:
    snaps = sorted(p for p in SNAP.glob("*.json") if not p.name.startswith("._"))
    prev = json.loads(snaps[-1].read_text(encoding="utf-8")) if snaps else None
    cur = collect()
    # 21.12 аудит #383: канал без ответа (0 видео) — берём прошлые данные; не ответил никто — снимок не пишем
    empty = [cid for cid, ch in cur.items() if not ch.get("videos")]
    if cur and len(empty) == len(cur):
        out("ни один канал не ответил — снимок не сохраняю")
        return "Конкуренты: YouTube не ответил, снимок не сохранён."
    for cid in empty:
        if prev and prev.get(cid, {}).get("videos"):
            cur[cid] = {**prev[cid], "stale": True}
    (SNAP / f"{dt.datetime.now():%Y-%m-%d_%H%M}.json").write_text(json.dumps(cur, ensure_ascii=False),
                                                                    encoding="utf-8")
    path = report(analyse(cur, prev), prev is None)
    out(f"отчёт → {path.relative_to(ROOT)}")
    return str(path)


def daemon() -> None:
    import bg_health   # 21.12 аудит #377: PID чужого процесса после перезагрузки не мешает старту
    if bg_health.pid_alive(PID, "competitors.py"):
        sys.exit("competitors уже работает")
    PID.write_text(str(os.getpid()))
    out("competitors: старт")
    import supervisor   # 21.12 audit #305: метка «я жив» для сторожа
    while True:
        supervisor.beat("competitors")
        snaps = sorted(SNAP.glob("*.json"))
        if not snaps or time.time() - snaps[-1].stat().st_mtime >= CFG["every_hours"] * 3600:
            try:
                run_once()
            except Exception as e:  # noqa: BLE001
                out(f"ошибка: {e}")
        supervisor.nap("competitors", 1800)   # сон с меткой: 30 мин без метки = «завис»


if __name__ == "__main__":
    P.low_priority()
    daemon() if "--daemon" in sys.argv else run_once()

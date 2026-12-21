"""Графики, схемы, доски вдохновения (круг 3, 03.12.2026): 846, 927, 963. Всё через PIL и стандартную библиотеку.

Фразы: «построй круговую диаграмму: iPhone 40, Samsung 30, Xiaomi 20» · «построй график из файла продажи.csv»
       (тип по слову: линия/столбцы/пирог/точки/область; без слова — по данным)
       «сделай схему: заказ -> оплата -> доставка» · «сделай схему процесса <описание>»  → .excalidraw + Mermaid, открою файл
       «собери доску вдохновения из папки ~/Pictures/ref» · «... из ссылок url1 url2»
Файлы: ~/Pictures/Altron.
"""
from __future__ import annotations

import json
import math
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
HOME = Path.home()
PICS = HOME / "Pictures" / "Altron"
LLM = None
_DRY = lambda: bool(os.environ.get("ALTRON_SELFTEST"))  # noqa: E731
FONT = "/System/Library/Fonts/Helvetica.ttc"
PALETTE = ["#2563eb", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899", "#84cc16", "#f97316", "#64748b"]
KINDS = [("pie", r"кругов|пирог|пирожн|доли|pie"), ("line", r"линейн|линия|линию|динамик|line"),
         ("scatter", r"точечн|рассеян|точки|scatter"), ("area", r"област|area"), ("bar", r"столб|гистограмм|bar")]


def _log(kind: str, **kw) -> None:
    try:
        import altron as A
        A.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


def _stamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def _llm(system: str, user: str, n: int = 1200) -> str:
    if LLM:
        return LLM(system, user)
    import open_brain
    return open_brain.chat("data", [{"role": "system", "content": system}, {"role": "user", "content": user}], max_tokens=n)[0] or ""


def _font(size: int):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(FONT, size)
    except Exception:  # noqa: BLE001
        return ImageFont.load_default()


# ---------- 846: графики ----------
def pick_kind(phrase: str, labels: list[str], series: list[list[float]]) -> str:
    low = phrase.lower()
    for k, rx in KINDS:
        if re.search(rx, low):
            return k
    if len(series) >= 2 and all(re.fullmatch(r"-?\d+([.,]\d+)?", str(x)) for x in labels[:5]):
        return "scatter"
    if any(re.match(r"^(\d{4}-\d{2}|\d{1,2}[./]\d{1,2}|янв|фев|мар|апр|мая|июн|июл|авг|сен|окт|ноя|дек)", str(x).lower()) for x in labels[:3]):
        return "line"
    if re.search(r"доля|процент|структур", low) or (len(series) == 1 and 2 <= len(labels) <= 6 and all(v >= 0 for v in series[0])
                                                    and 95 <= sum(series[0]) <= 105):
        return "pie"
    return "bar"


def _num(s) -> float | None:
    try:
        return float(re.sub(r"[\s\u00a0\u202f$€₽£]", "", str(s)).replace(",", ".").rstrip("%"))   # «$30» было None
    except ValueError:
        return None


def parse_inline(s: str) -> tuple[list[str], list[list[float]]]:
    """«iPhone 40, Samsung 30» или «iPhone=40; Samsung=30»."""
    labels, vals = [], []
    # 21.12 bug-hunt: «A: 1,5; B: 2,5» резалось по десятичной запятой → [1, 2]; «пн 100 вт 200», «Q1=10 Q2=20» — одна метка
    for part in re.split(r";\s*|\n|,(?!\d)\s*", s):
        # 21.12 hunt-f HF22: «iPhone 15 40» было iPhone=1540, «Samsung S24 1 200» — 241 200, «падение -5%» — +5:
        # значение — последнее число (пробелы только как разряды по 3 цифры), «-» перед числом — минус, а не разделитель
        m = re.match(r"^\s*(.+?)\s*(?:[=:]|[-—](?=\s))?\s*(-?\d{1,3}(?:[ \u00a0]\d{3})+(?:[.,]\d+)?%?|-?\d+(?:[.,]\d+)?%?)\s*$", part)
        if m and _num(m.group(2)) is not None:
            pairs = re.findall(r"([^\d=:;]*?[A-Za-zА-Яа-яЁё][\w ]*?)\s*[=:]?\s*(-?\d+(?:[.,]\d+)?%?)(?=\s|$)", part)
            if re.search(r"\d", m.group(1)) and len(pairs) >= 2 and not re.search(r"\s[-—]\s", part):
                for lb, v in pairs:
                    labels.append(lb.strip(" :=").split(":")[-1].strip() or lb.strip())
                    vals.append(_num(v))
                continue
            yv = re.match(r"^\s*(\d{1,4})\s+(-?\d+(?:[.,]\d+)?%?)\s*$", part)
            if yv and not re.match(r"^\s*\d{1,3}(?:\s\d{3})+\s*$", part):   # «2020 100» — год и значение, не «2 020 100»
                labels.append(yv.group(1))
                vals.append(_num(yv.group(2)))
                continue
            if not re.search(r"[^\d\s.,%-]", m.group(1)) and _num(part.strip()) is not None:   # «1000, 2000» было [«1», «2»] и нули
                labels.append(str(len(labels) + 1))
                vals.append(_num(part.strip()))
                continue
            labels.append(m.group(1).strip())
            vals.append(_num(m.group(2)))
    return labels, [vals] if vals else []


def parse_table(rows: list[list[str]]) -> tuple[list[str], list[list[float]], list[str]]:
    if len(rows) < 2:
        return [], [], []
    head, body = rows[0], rows[1:]
    ncol = len(head)
    numeric = [c for c in range(ncol) if sum(_num(r[c]) is not None for r in body if c < len(r)) >= max(1, len(body) * 0.6)]
    lab_col = next((c for c in range(ncol) if c not in numeric), None)
    if not numeric:
        return [], [], []
    if lab_col is None:
        lab_col, numeric = numeric[0], numeric[1:]
        if not numeric:
            return [], [], []
    labels = [r[lab_col] if lab_col < len(r) else "" for r in body][:60]
    series = [[(_num(r[c]) if c < len(r) and _num(r[c]) is not None else 0.0) for r in body][:60] for c in numeric[:4]]
    return labels, series, [head[c] for c in numeric[:4]]


def draw_chart(kind: str, labels: list[str], series: list[list[float]], title: str, dest: Path, names: list[str] | None = None) -> Path:
    from PIL import Image, ImageDraw
    W, H = 1100, 680
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    f, ft = _font(16), _font(24)
    d.text((40, 18), title[:70], fill="#111827", font=ft)
    if kind == "pie":
        vals = [max(v, 0) for v in series[0]]
        tot = sum(vals) or 1
        box = (60, 90, 560, 590)
        a = -90.0
        for i, v in enumerate(vals):
            ext = v / tot * 360
            d.pieslice(box, a, a + ext, fill=PALETTE[i % len(PALETTE)], outline="white")
            a += ext
        for i, (lb, v) in enumerate(zip(labels, vals)):
            y = 110 + i * 32
            if y > H - 40:
                break
            d.rectangle((620, y, 640, y + 20), fill=PALETTE[i % len(PALETTE)])
            d.text((652, y), f"{lb[:28]} — {v:g} ({v / tot * 100:.0f}%)", fill="#111827", font=f)
    else:
        L, R, T, B = 90, W - 40, 80, H - 110
        allv = [v for s in series for v in s]
        vmax, vmin = max(allv + [0]), min(allv + [0])
        span = (vmax - vmin) or 1
        yy = lambda v: B - (v - vmin) / span * (B - T)  # noqa: E731
        for g in range(6):
            v = vmin + span * g / 5
            d.line((L, yy(v), R, yy(v)), fill="#e5e7eb")
            d.text((8, yy(v) - 8), f"{v:.4g}", fill="#6b7280", font=f)
        n = max(len(labels), 1)
        xs = [L + (i + 0.5) * (R - L) / n for i in range(n)]
        if kind == "scatter" and len(series) >= 2:
            xv = series[0]
            xmin, xmax = min(xv), max(xv)
            xs = [L + (x - xmin) / ((xmax - xmin) or 1) * (R - L - 20) + 10 for x in xv]
            series = series[1:]
        for si, s in enumerate(series):
            col = PALETTE[si % len(PALETTE)]
            pts = [(xs[i], yy(v)) for i, v in enumerate(s[:len(xs)])]
            if kind == "bar":
                bw = (R - L) / n / (len(series) + 1)
                for i, v in enumerate(s[:n]):
                    x0 = L + i * (R - L) / n + bw * (si + 0.5)
                    d.rectangle((x0, min(yy(v), yy(0)), x0 + bw, max(yy(v), yy(0))), fill=col)
            elif kind == "scatter":
                for x, y in pts:
                    d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=col)
            else:
                if kind == "area" and len(pts) > 1:
                    d.polygon(pts + [(pts[-1][0], yy(0)), (pts[0][0], yy(0))], fill=_light(col))
                if len(pts) > 1:
                    d.line(pts, fill=col, width=3)
                for x, y in pts:
                    d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=col)
        step = max(1, n // 14)
        for i in range(0, n, step):
            if kind != "scatter":
                d.text((xs[i] - 20, B + 12), str(labels[i])[:10], fill="#374151", font=f)
        d.line((L, B, R, B), fill="#374151", width=2)
        if names and len(names) > 1:
            for i, nm in enumerate(names[:len(series)]):
                d.rectangle((L + i * 170, H - 50, L + i * 170 + 16, H - 34), fill=PALETTE[i % len(PALETTE)])
                d.text((L + i * 170 + 22, H - 52), nm[:18], fill="#111827", font=f)
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest)
    return dest


def _light(hexcol: str) -> str:
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(int(c + (255 - c) * 0.7) for c in (r, g, b))


def cmd_chart(phrase: str, rest: str) -> str:
    src = re.match(r"^из\s+(?:файла\s+|таблицы\s+)?(.+)$", rest.strip(), re.I)
    names: list[str] = []
    if src:
        import docs_tools
        p = docs_tools.find(src.group(1).strip(), {".csv", ".tsv", ".xlsx"})
        if not p:
            return f"Не нашёл файл {src.group(1).strip()}."
        labels, series, names = parse_table(docs_tools.table_rows(p))
        title = p.stem
    else:
        labels, series = parse_inline(rest.split(":", 1)[-1] if ":" in rest else rest)
        title = (rest.split(":", 1)[0] if ":" in rest else "График")[:60]
    if not series or not labels:
        return "Не вижу чисел. Скажите: «построй круговую диаграмму: iPhone 40, Samsung 30» или «построй график из файла X.csv»."
    kind = pick_kind(phrase + " " + rest, labels, series)
    if kind == "pie" and len(series) > 1:
        series = series[:1]
    if _DRY():
        return f"[тест] {kind}, {len(labels)} точек"
    dest = draw_chart(kind, labels, series, title, PICS / f"chart_{kind}_{_stamp()}.png", names)
    _log("chart", kind=kind, file=str(dest))
    _open(dest)
    ru = {"pie": "круговая", "line": "линейный", "bar": "столбчатый", "scatter": "точечный", "area": "с областью"}[kind]
    return f"Готов {ru} график: {dest}"


def _open(p: Path) -> None:
    if _DRY():
        return
    try:
        subprocess.Popen(["open", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


# ---------- 927: схемы (Excalidraw + Mermaid) ----------
def parse_chain(s: str) -> tuple[list[str], list[tuple[str, str, str]]]:
    nodes: list[str] = []
    edges: list[tuple[str, str, str]] = []
    for line in re.split(r"[;\n]", s):
        parts = [x.strip() for x in re.split(r"\s*(?:->|→|=>|-->)\s*", line) if x.strip()]
        for x in parts:
            if x not in nodes:
                nodes.append(x)
        edges += [(a, b, "") for a, b in zip(parts, parts[1:])]
    return nodes, edges


def llm_graph(desc: str) -> tuple[list[str], list[tuple[str, str, str]]]:
    txt = _llm("Преврати описание процесса в схему. Ответь только JSON: {\"nodes\":[\"шаг\",...],\"edges\":[[\"из\",\"в\",\"подпись или пусто\"],...]}. "
               "Не больше 12 узлов, короткие названия по-русски.", desc, 900)
    try:
        import llm_pool
        d = llm_pool.parse_json(txt)
    except Exception:  # noqa: BLE001
        d = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
    nodes = [str(n)[:40] for n in d.get("nodes", [])][:14]
    edges = [(str(e[0]), str(e[1]), str(e[2]) if len(e) > 2 else "") for e in d.get("edges", []) if len(e) >= 2]
    for a, b, _ in edges:
        for x in (a, b):
            if x not in nodes:
                nodes.append(x)
    return nodes, edges


def mermaid(nodes: list[str], edges: list[tuple[str, str, str]]) -> str:
    ids = {n: f"n{i}" for i, n in enumerate(nodes)}
    q = lambda s: s.replace('"', "'")  # noqa: E731
    out = ["flowchart LR"] + [f'    {ids[n]}["{q(n)}"]' for n in nodes]
    for a, b, lb in edges:
        out.append(f"    {ids[a]} -->|{q(lb)}| {ids[b]}" if lb else f"    {ids[a]} --> {ids[b]}")
    return "\n".join(out) + "\n"


def excalidraw(nodes: list[str], edges: list[tuple[str, str, str]]) -> dict:
    depth = {n: 0 for n in nodes}
    for _ in range(len(nodes)):
        for a, b, _l in edges:
            if depth[b] < depth[a] + 1 and depth[a] + 1 < len(nodes):
                depth[b] = depth[a] + 1
    cols: dict[int, list[str]] = {}
    for n in nodes:
        cols.setdefault(depth[n], []).append(n)
    w, h, gx, gy = 180, 70, 90, 50
    pos = {n: (d * (w + gx), i * (h + gy)) for d, ns in cols.items() for i, n in enumerate(ns)}
    els, base = [], {"angle": 0, "strokeColor": "#1e1e1e", "backgroundColor": "transparent", "fillStyle": "solid", "strokeWidth": 2,
                     "strokeStyle": "solid", "roughness": 1, "opacity": 100, "groupIds": [], "frameId": None, "roundness": None,
                     "isDeleted": False, "updated": 1, "link": None, "locked": False}
    rid: dict[str, str] = {}
    for i, n in enumerate(nodes):
        x, y = pos[n]
        rid[n] = f"box{i}"
        rnd = random.Random(i)
        els.append({**base, "id": rid[n], "type": "rectangle", "x": x, "y": y, "width": w, "height": h, "seed": rnd.randint(1, 10**6),
                    "version": 1, "versionNonce": rnd.randint(1, 10**6), "backgroundColor": "#a5d8ff", "roundness": {"type": 3},
                    "boundElements": [{"type": "text", "id": f"t{i}"}] + [], "index": f"a{i}"})
        els.append({**base, "id": f"t{i}", "type": "text", "x": x + 10, "y": y + 22, "width": w - 20, "height": 25, "text": n, "fontSize": 18,
                    "fontFamily": 1, "textAlign": "center", "verticalAlign": "middle", "containerId": rid[n], "originalText": n,
                    "lineHeight": 1.25, "baseline": 18, "seed": rnd.randint(1, 10**6), "version": 1, "versionNonce": 1, "index": f"b{i}"})
    for j, (a, b, lb) in enumerate(edges):
        (x1, y1), (x2, y2) = pos[a], pos[b]
        sx, sy = x1 + w, y1 + h / 2
        ex, ey = x2, y2 + h / 2
        if x2 <= x1:   # назад/вниз в той же колонке: рисуем снизу вверх сбоку
            sx, sy, ex, ey = x1 + w / 2, y1 + (h if y2 > y1 else 0), x2 + w / 2, y2 + (0 if y2 > y1 else h)
        els.append({**base, "id": f"ar{j}", "type": "arrow", "x": sx, "y": sy, "width": abs(ex - sx), "height": abs(ey - sy),
                    "points": [[0, 0], [ex - sx, ey - sy]], "startBinding": {"elementId": rid[a], "focus": 0, "gap": 4},
                    "endBinding": {"elementId": rid[b], "focus": 0, "gap": 4}, "startArrowhead": None, "endArrowhead": "arrow",
                    "seed": j + 7, "version": 1, "versionNonce": j + 9, "index": f"c{j}"})
    return {"type": "excalidraw", "version": 2, "source": "altron", "elements": els,
            "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None}, "files": {}}


def make_diagram(spec: str, name: str = "") -> tuple[Path, Path, int]:
    nodes, edges = parse_chain(spec) if re.search(r"->|→|=>", spec) else llm_graph(spec)
    if len(nodes) < 2:
        raise ValueError("мало шагов")
    PICS.mkdir(parents=True, exist_ok=True)
    stem = PICS / f"schema_{_stamp()}"
    ex = stem.with_suffix(".excalidraw")
    ex.write_text(json.dumps(excalidraw(nodes, edges), ensure_ascii=False), encoding="utf-8")
    mm = stem.with_suffix(".mmd")
    mm.write_text(mermaid(nodes, edges), encoding="utf-8")
    return ex, mm, len(nodes)


def cmd_schema(spec: str) -> str:
    spec = spec.strip()
    if not spec:
        return "Скажите: «сделай схему: заказ -> оплата -> доставка»."
    if _DRY():
        return "[тест] схема"
    try:
        ex, mm, n = make_diagram(spec)
    except Exception as e:  # noqa: BLE001
        return f"Схему не собрал: {str(e)[:80]}."
    _log("diagram", file=str(ex))
    _open(ex)
    return f"Схема из {__import__('ru_plural').pl(n, 'блока', 'блоков', 'блоков')}: {ex} (откроется в Excalidraw, если он есть) и Mermaid-текст {mm}."


# ---------- 963: доска вдохновения ----------
IMG = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif", ".bmp"}


def moodboard(images: list, dest: Path, cols: int = 0, cell: int = 360) -> Path:
    from PIL import Image, ImageOps
    n = len(images)
    cols = cols or max(1, math.ceil(math.sqrt(n)))
    rows = math.ceil(n / cols)
    pad = 12
    sheet = Image.new("RGB", (cols * (cell + pad) + pad, rows * (cell + pad) + pad), "#f3f4f6")
    for i, im in enumerate(images):
        im = ImageOps.exif_transpose(im.convert("RGB"))
        im = ImageOps.fit(im, (cell, cell))
        sheet.paste(im, (pad + (i % cols) * (cell + pad), pad + (i // cols) * (cell + pad)))
    dest.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dest, quality=88)
    return dest


def cmd_mood(src: str) -> str:
    from PIL import Image
    import io
    src = src.strip()
    imgs: list = []
    m = re.match(r"^(?:из\s+)?(?:папк\w+\s+)?(?P<p>[~/].+)$", src)
    links = re.findall(r"https?://\S+", src)
    if links:
        if _DRY():
            return f"[тест] {len(links)} ссылок"
        import security
        for u in links[:16]:
            try:
                r = security.safe_get(u, timeout=15)
                if r.status_code == 200 and len(r.content) < 15_000_000:
                    imgs.append(Image.open(io.BytesIO(r.content)).copy())
            except Exception:  # noqa: BLE001
                continue
    elif m:
        folder = Path(m.group("p").strip().strip("«»\"'")).expanduser()
        if not folder.is_dir():
            return f"Не нашёл папку {folder}."
        files = sorted(p for p in folder.iterdir() if p.suffix.lower() in IMG and not p.name.startswith("."))[:25]
        if _DRY():
            return f"[тест] {len(files)} картинок"
        for p in files:
            try:
                imgs.append(Image.open(p).copy())
            except Exception:  # noqa: BLE001
                continue
    else:
        return "Скажите: «собери доску вдохновения из папки ~/Pictures/ref» или из ссылок."
    if not imgs:
        return "Картинок не нашёл."
    dest = moodboard(imgs, PICS / f"moodboard_{_stamp()}.jpg")
    _log("moodboard", file=str(dest), n=len(imgs))
    _open(dest)
    return f"Доска из {__import__('ru_plural').pl(len(imgs), 'картинки', 'картинок', 'картинок')}: {dest}. Могу использовать её как основу: скажите «сделай сайт по доске»."


# ---------- команды ----------
RX_CHART = re.compile(r"^(?:построй|сделай|составь)\s+(?P<k>(?:кругов\w+|линейн\w+|столбчат\w+|точечн\w+|пирожков\w+|\w+)\s+)?(?:график|диаграмм\w+)\s*(?P<r>.*)$", re.I)
RX_SCHEMA = re.compile(r"^(?:сделай|построй|нарисуй)\s+(?:блок-)?(?:схему|схема)\s*(?:процесса\s+|потока\s+)?[:\-—]?\s*(?P<s>.+)$", re.I)
RX_MOOD = re.compile(r"^(?:собери|сделай|составь)\s+(?:мне\s+)?(?:доск\w+\s+вдохновени\w+|мудборд|moodboard)\s*(?P<s>.*)$", re.I)


def command(text: str, state: dict) -> str | None:
    t = re.sub(r"^(альтрон|altron)[,.\s]+", "", (text or "").strip(), flags=re.I).strip()
    if m := RX_MOOD.match(t):
        return cmd_mood(m.group("s"))
    if m := RX_SCHEMA.match(t):
        return cmd_schema(m.group("s"))
    if m := RX_CHART.match(t):
        r = cmd_chart((m.group("k") or ""), m.group("r").strip(" :"))
        # 21.12 hunt-f HF8: «составь график работы на неделю», «сделай график тренировок» — это расписание, а не диаграмма:
        # раньше отвечали «Не вижу чисел…». Нет чисел, есть свои слова и не «диаграмма» — пусть отвечает мозг.
        if r.startswith("Не вижу чисел") and m.group("r").strip(" :") and not re.search(r"диаграмм|кругов|столбчат|линейн|точечн", t, re.I):
            return None
        return r
    return None


def selftest() -> bool:
    import tempfile
    os.environ["ALTRON_SELFTEST"] = "1"
    global PICS, LLM
    old = (PICS, LLM)
    tmp = Path(tempfile.mkdtemp())
    PICS = tmp
    ok = True
    try:
        lb, sr = parse_inline("iPhone 40, Samsung 30, Xiaomi 20")
        ok &= lb == ["iPhone", "Samsung", "Xiaomi"] and sr == [[40.0, 30.0, 20.0]]
        ok &= pick_kind("круговую", lb, sr) == "pie" and pick_kind("", lb, sr) == "bar"
        ok &= pick_kind("", ["2025-01", "2025-02"], [[1, 2]]) == "line"
        for k in ("pie", "line", "bar", "scatter", "area"):
            p = draw_chart(k, lb, sr if k != "scatter" else [[1, 2, 3], [4, 5, 6]], "т", tmp / f"{k}.png")
            ok &= p.exists() and p.stat().st_size > 1000
        ok &= parse_table([["m", "s"], ["янв", "5"], ["фев", "7"]])[1] == [[5.0, 7.0]]
        n, e = parse_chain("заказ -> оплата -> доставка; оплата -> возврат")
        ok &= len(n) == 4 and len(e) == 3
        x = excalidraw(n, e)
        ok &= x["type"] == "excalidraw" and sum(1 for i in x["elements"] if i["type"] == "arrow") == 3
        json.dumps(x)
        ok &= "flowchart LR" in mermaid(n, e)
        LLM = lambda s, u: '{"nodes":["а","б"],"edges":[["а","б",""]]}'  # noqa: E731
        ok &= len(llm_graph("процесс")[0]) == 2
        ex, mm, c = make_diagram("а -> б -> в")
        ok &= ex.exists() and mm.exists() and c == 3
        from PIL import Image
        mb = moodboard([Image.new("RGB", (50, 80), "red"), Image.new("RGB", (90, 40), "blue"), Image.new("RGB", (30, 30), "green")], tmp / "m.jpg")
        ok &= mb.exists()
        ok &= command("привет", {}) is None
        ok &= command("построй круговую диаграмму: а 1, б 2", {}).startswith("[тест] pie")
        ok &= command("сделай схему: а -> б", {}) == "[тест] схема"
        ok &= command("собери доску вдохновения из папки /нет/такой", {}).startswith("Не нашёл")
    finally:
        PICS, LLM = old
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    return bool(ok)

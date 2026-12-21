"""Ответы по своим документам с цитатами (RAG, как в Khoj / OpenJarvis / AnythingLLM).

«проиндексируй папку ~/Documents/Договоры» → .md .txt .pdf .docx режутся на куски в долгую память (kind «doc»,
источник = путь, у PDF — номер страницы). «найди в документах срок аренды» → ответ только по выдержкам,
после утверждений [1], [2], в конце — список файлов. Обычный разговор тоже видит выдержки с подписью источника.
"""
from __future__ import annotations

import re
from pathlib import Path

INDEX = re.compile(r"^(?:проиндексируй|подключи|изучи|добавь)\s+(?:мои\s+)?(?:документы|файлы|папку)\s*(?:в|из|из папки|в папке)?\s*[:\-—]?\s*(?P<p>[~/].+)$", re.I)
ASK = re.compile(r"^(?:найди|поищи|ответь|что)\s+(?:в|по)\s+(?:моих\s+|своих\s+)?(?:документ\w*|файл\w*)\s*[:,\-—]?\s*(?:про|о|об)?\s*(?P<q>.{3,})$", re.I)
EXT = {".md", ".txt", ".pdf", ".docx", ".rtf", ".csv", ".png", ".jpg", ".jpeg"}
FOLDERS = Path(__file__).resolve().parent.parent / "memory" / "doc_folders.json"
DRAW = re.compile(r"^(?:разбери|прочитай)\s+(?:чертёж|чертеж|спецификацию|схему)\s+(?P<p>[~/].+)$", re.I)
SGREP = re.compile(r"^(?:найди по смыслу|поищи по смыслу|семантический поиск)\s+(?P<q>.+?)(?:\s+в\s+(?P<p>[~/]\S+))?$", re.I)
MAX_FILES, MAX_BYTES = 300, 15_000_000


def _ocr_pdf_page(p: Path, page: int) -> str:
    """Скан/чертёж без текстового слоя: страница → картинка (sips/qlmanage) → OCR Apple Vision."""
    import subprocess
    import tempfile
    try:
        d = Path(tempfile.mkdtemp())
        subprocess.run(["qlmanage", "-t", "-s", "2000", "-o", str(d), str(p)], capture_output=True, timeout=60)
        imgs = list(d.glob("*.png"))
        if not imgs or page > 1:   # быстрый путь — первая страница; остальные через Vision PDF ниже
            import Quartz  # noqa: F401
            from Foundation import NSURL
            import Vision
            doc = Quartz.PDFDocument.alloc().initWithURL_(NSURL.fileURLWithPath_(str(p)))
            pg = doc.pageAtIndex_(page - 1)
            img = pg.thumbnailOfSize_forBox_((2000, 2600), 0)
            tiff = img.TIFFRepresentation()
            out = d / f"p{page}.tiff"
            tiff.writeToFile_atomically_(str(out), True)
            imgs = [out]
        import screen
        return "\n".join(t for t, _ in screen.ocr(imgs[0]))
    except Exception:  # noqa: BLE001
        return ""


SPEC = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:мм|см|м|mm|cm|кг|kg|Вт|W|В|V|А|A|°C|бар|bar|МПа|MPa)\b|\bГОСТ\s*[\d.-]+|\bМ\d{1,2}\b|Ø\s*\d+|\bR\d+")


def drawing(path: str) -> str:
    """Разбор чертежа/спецификации: OCR всех страниц, размеры/материалы/ГОСТы списком, описание зрением (если есть)."""
    p = Path(path.strip().strip("«»\"'")).expanduser()
    if not p.exists():
        return f"Нет файла {p}"
    texts = []
    if p.suffix.lower() == ".pdf":
        import pypdf
        n = len(pypdf.PdfReader(str(p)).pages)
        for i in range(1, min(n, 20) + 1):
            texts.append(_ocr_pdf_page(p, i))
    else:
        import screen
        texts.append("\n".join(t for t, _ in screen.ocr(p)))
    txt = "\n".join(texts)
    specs = sorted(set(SPEC.findall(txt)))
    import brain
    brain.add("doc", str(p), f"{p.name} (чертёж/спецификация)", txt[:60000])
    out = f"Чертёж {p.name}: распознано {len(txt)} символов. Размеры/материалы/стандарты: {', '.join(specs[:40]) or 'не нашёл'}."
    try:
        import screen
        if p.suffix.lower() != ".pdf" and hasattr(screen, "_local"):
            out += "\nОписание: " + screen._local(p, "Это технический чертёж или спецификация. Кратко опиши, что изображено, "
                                                    "основные размеры и обозначения, по-русски.")[:600]
    except Exception:  # noqa: BLE001
        pass
    return out


def _text(p: Path) -> list[tuple[str, str]]:
    """[(подпись, текст)] — для PDF по страницам; страница-скан без текста — через OCR."""
    suf = p.suffix.lower()
    try:
        if suf == ".pdf":
            import pypdf
            r = pypdf.PdfReader(str(p))
            out = []
            for i, pg in enumerate(r.pages[:400], 1):
                t = pg.extract_text() or ""
                if len(t.strip()) < 40 and i <= 30:
                    t = _ocr_pdf_page(p, i) or t
                out.append((f"{p.name}, стр. {i}", t))
            return out
        if suf in (".png", ".jpg", ".jpeg", ".heic", ".tiff"):
            import screen
            return [(p.name, "\n".join(t for t, _ in screen.ocr(p)))]
        if suf == ".docx":
            import zipfile
            xml = zipfile.ZipFile(p).read("word/document.xml").decode("utf-8", "ignore")
            return [(p.name, re.sub(r"<[^>]+>", " ", xml.replace("</w:p>", "\n")))]
        return [(p.name, p.read_text(encoding="utf-8", errors="ignore"))]
    except Exception:  # noqa: BLE001 — битый файл просто пропускаем
        return []


def _folders() -> dict:
    import json
    try:
        return json.loads(FOLDERS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def refresh(limit: int = 200) -> int:
    """Свежесть: изменённые/новые файлы в проиндексированных папках переиндексируются (старые куски убираются)."""
    import json
    import brain
    st = _folders()
    n = 0
    for folder, seen in st.items():
        d = Path(folder)
        if not d.exists():
            continue
        files = [d] if d.is_file() else [p for p in d.rglob("*") if p.suffix.lower() in EXT and p.is_file()
                                          and not any(x.startswith(".") for x in p.relative_to(d).parts)]
        for p in files[:MAX_FILES]:
            mt = int(p.stat().st_mtime)
            if seen.get(str(p)) == mt or p.stat().st_size > MAX_BYTES:
                continue
            brain.drop_source("doc", str(p))
            for label, txt in _text(p):
                if txt.strip():
                    n += brain.add("doc", str(p), label, txt, origin="docs_rag")
            seen[str(p)] = mt
            if n > limit * 20:
                break
    FOLDERS.parent.mkdir(parents=True, exist_ok=True)
    FOLDERS.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    return n


def index(folder: str) -> str:
    import json
    import brain
    d = Path(folder.strip().strip("«»\"'")).expanduser()
    if not d.exists():
        return f"Нет такой папки: {d}"
    st = _folders()
    st.setdefault(str(d), {})
    FOLDERS.parent.mkdir(parents=True, exist_ok=True)
    FOLDERS.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    files = [d] if d.is_file() else [p for p in sorted(d.rglob("*")) if p.suffix.lower() in EXT and p.is_file()
                                     and not any(x.startswith(".") for x in p.relative_to(d).parts)]
    files = [p for p in files if p.stat().st_size <= MAX_BYTES][:MAX_FILES]
    n = 0
    for p in files:
        for label, txt in _text(p):
            if txt.strip():
                n += brain.add("doc", str(p), label, txt, origin="docs_rag")
        st[str(d)][str(p)] = int(p.stat().st_mtime)
    FOLDERS.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    return f"Проиндексировал {__import__('ru_plural').pl(len(files), 'файл', 'файла', 'файлов')}, {__import__('ru_plural').pl(n, 'новый кусок', 'новых куска', 'новых кусков')}. Спросите: «найди в документах …»."


def hits(q: str, k: int = 6) -> list[dict]:
    import brain
    return brain.search(q, k=k, kinds=("doc", "vault"))


_CE: dict = {}


def cross_encoder(q: str, hs: list[dict], k: int) -> list[dict] | None:
    """Настоящий cross-encoder, если установлен: pip install sentence-transformers (модель BAAI/bge-reranker-v2-m3 скачается сама).
    Нет пакета — None (тогда LLM-реранк)."""
    try:
        from sentence_transformers import CrossEncoder
    except Exception:  # noqa: BLE001
        return None
    if "m" not in _CE:
        _CE["m"] = CrossEncoder("BAAI/bge-reranker-v2-m3", max_length=512)
    sc = _CE["m"].predict([(q, h["text"][:1500]) for h in hs])
    return [h for _, h in sorted(zip(sc, hs), key=lambda x: -x[0])][:k]


def sgrep(q: str, llm, prefix: str | None = None, batch: int = 12, max_chunks: int = 120) -> str:
    """Семантический grep: там, где слова (BM25) не находят, мозг сам читает куски документов пачками."""
    import brain
    with brain._lock, brain._db() as con:
        sql = "SELECT source, title, text FROM docs WHERE kind IN ('doc','vault','note')" + (" AND source LIKE ?" if prefix else "") + \
              " ORDER BY id DESC LIMIT ?"
        rows = con.execute(sql, ((str(Path(prefix).expanduser()) + "%",) if prefix else ()) + (max_chunks,)).fetchall()
    hits = []
    for i in range(0, len(rows), batch):
        part = rows[i:i + batch]
        lst = "\n\n".join(f"[{j}] {t}\n{x[:700]}" for j, (_, t, x) in enumerate(part))
        out = llm([{"role": "user", "content": f"Вопрос: {q}\n\nКуски:\n{lst}\n\nКакие куски отвечают на вопрос по смыслу? "
                                               "Ответь JSON-списком номеров или []."}], 60, 0.0)
        m = re.search(r"\[[\d,\s]*\]", out or "")
        hits += [part[int(x)] for x in re.findall(r"\d+", m.group(0)) if int(x) < len(part)] if m else []
        if len(hits) >= 5:
            break
    if not hits:
        return "По смыслу тоже ничего не нашёл."
    return "Нашёл по смыслу:\n" + "\n".join(f"• {t} ({s}): {re.sub(chr(10), ' ', x)[:200]}" for s, t, x in hits[:6])


def rerank(q: str, hs: list[dict], llm, k: int = 6) -> list[dict]:
    """Реранк: cross-encoder (если установлен), иначе LLM упорядочивает кандидатов по пользе для вопроса."""
    if len(hs) <= k:
        return hs
    ce = cross_encoder(q, hs, k)
    if ce:
        return ce
    try:
        lst = "\n".join(f"{i}. {h['text'][:300]}" for i, h in enumerate(hs))
        raw = llm([{"role": "user", "content": f"Вопрос: {q}\nКандидаты:\n{lst}\n\nВерни JSON-список номеров {k} самых полезных, лучшие первыми."}], 80, 0.0)
        m = re.search(r"\[[\d,\s]+\]", raw or "")
        order = [int(x) for x in re.findall(r"\d+", m.group(0))] if m else []
        picked = [hs[i] for i in dict.fromkeys(order) if 0 <= i < len(hs)]
        return (picked or hs)[:k]
    except Exception:  # noqa: BLE001
        return hs[:k]


def answer(q: str, llm) -> str:
    hs = rerank(q, hits(q, k=10), llm)
    if not hs:
        return "В проиндексированных документах ничего про это нет. Скажите «проиндексируй папку ~/…»."
    ctx = "\n\n".join(f"[{i}] ({h['title']})\n{h['text'][:1500]}" for i, h in enumerate(hs, 1))
    out = llm([{"role": "system", "content": "Ответь на вопрос ТОЛЬКО по выдержкам. После каждого утверждения ставь номер выдержки "
                                             "в квадратных скобках, например [2]. Если ответа в выдержках нет — так и скажи. Коротко, по-русски."},
               {"role": "user", "content": f"Выдержки:\n{ctx}\n\nВопрос: {q}"}], 500, 0.1)
    used = sorted({int(x) for x in re.findall(r"\[(\d)\]", out or "") if 0 < int(x) <= len(hs)}) or list(range(1, len(hs) + 1))[:3]
    return (out or "").strip() + "\n\nИсточники:\n" + "\n".join(f"[{i}] {hs[i - 1]['source']} — {hs[i - 1]['title']}" for i in used)


def command(text: str, llm) -> str | None:
    t = text.strip().rstrip("?.!")
    m = DRAW.match(t)
    if m:
        return drawing(m.group("p"))
    m = SGREP.match(t)
    if m:
        return sgrep(m.group("q"), llm, m.group("p"))
    m = INDEX.match(t)
    if m:
        return index(m.group("p"))
    m = ASK.match(t)
    if m:
        return answer(m.group("q"), llm)
    return None

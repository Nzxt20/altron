"""Офис и данные (круг 3, 03.12.2026): xlsx без openpyxl, правка docx, код из песочницы в PDF/xlsx,
вопрос по таблице обычным языком (код пишет мозг, запускается в песочнице), ИИ-автозаполнение и обогащение таблиц.

Фразы: «создай эксель отчёт: имя,цена;iPhone,1000» · «создай эксель из файла X.csv»
       «в документе X.docx замени «А» на «Б»» · «добавь в документ X.docx абзац: текст»  (копия файла до правки)
       «запусти X.py и выдай pdf|xlsx» (после «да», песочница coder без сети)
       «спроси таблицу X.csv: у какого товара больше всего продаж?»
       «заполни колонку город в таблице X.csv: по телефону определи город» (сначала пример, запись после «да»)
       «обогати список X.csv колонкой страна: страна производителя»
Нет pandas/openpyxl/docx в venv: всё на стандартной библиотеке.
"""
from __future__ import annotations

import ast
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home()
OUT = HOME / "Documents" / "Altron"
BAK = ROOT / "cache" / "bak-docx"
LLM = None   # подмена мозга в тестах: LLM(system, user) -> str
_DRY = lambda: bool(os.environ.get("ALTRON_SELFTEST"))  # noqa: E731
MAX_FILL = 40


def _log(kind: str, **kw) -> None:
    try:
        import altron as A
        A.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


def _llm(system: str, user: str, n: int = 1500) -> str:
    if LLM:
        return LLM(system, user)
    import open_brain
    text, _ = open_brain.chat("data", [{"role": "system", "content": system}, {"role": "user", "content": user}], max_tokens=n)
    return text or ""


def _file(s: str) -> Path:
    return Path(s.strip().strip("<>\"'«»")).expanduser()


def _find(name: str, exts: set[str]) -> Path | None:
    p = _file(name)
    if p.is_file():
        return p
    try:
        import docs_tools
        return docs_tools.find(name, exts)
    except Exception:  # noqa: BLE001
        return None


def _stamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def _atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


# ---------- 420: xlsx ----------
def _col(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _is_num(v) -> bool:
    if isinstance(v, (int, float)):
        return True
    return isinstance(v, str) and bool(re.fullmatch(r"-?\d+(\.\d+)?", v.strip()))


def xlsx_bytes(rows: list[list], sheet: str = "Лист1") -> bytes:
    """Минимальный xlsx: первая строка жирная, числа числами, строки inlineStr."""
    body = []
    for ri, row in enumerate(rows, 1):
        cells = []
        for ci, v in enumerate(row):
            ref = f"{_col(ci)}{ri}"
            if v is None or v == "":
                continue
            if _is_num(v) and not (isinstance(v, str) and v.strip().lstrip("-").startswith("0") and len(v.strip()) > 1 and "." not in v):
                cells.append(f'<c r="{ref}"><v>{str(v).strip()}</v></c>')
            else:
                st = ' s="1"' if ri == 1 else ""
                cells.append(f'<c r="{ref}" t="inlineStr"{st}><is><t xml:space="preserve">{escape(str(v))}</t></is></c>')
        body.append(f'<row r="{ri}">{"".join(cells)}</row>')
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>',
        "_rels/.rels": f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<?xml version="1.0" encoding="UTF-8"?><workbook {ns} xmlns:r="{rel}"><sheets>'
            f'<sheet name="{escape(sheet[:30])}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/>'
            f'<Relationship Id="rId2" Type="{rel}/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": f'<?xml version="1.0" encoding="UTF-8"?><styleSheet {ns}><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
            '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders>'
            '<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf fontId="0"/><xf fontId="1" applyFont="1"/></cellXfs></styleSheet>',
        "xl/worksheets/sheet1.xml": f'<?xml version="1.0" encoding="UTF-8"?><worksheet {ns}><sheetData>{"".join(body)}</sheetData></worksheet>',
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in files.items():
            z.writestr(n, d)
    return buf.getvalue()


def make_xlsx(rows: list[list], name: str = "таблица", dest: Path | None = None) -> Path:
    if dest is None:
        OUT.mkdir(parents=True, exist_ok=True)
        stem = re.sub(r"[^\w\- ]", "", name, flags=re.U).strip()[:50] or "таблица"
        dest = OUT / f"{stem}.xlsx"
        if dest.exists():
            dest = OUT / f"{stem}-{_stamp()}.xlsx"
    _atomic(dest, xlsx_bytes(rows))
    return dest


def _read_rows(p: Path) -> list[list[str]]:
    import docs_tools
    return docs_tools.table_rows(p)


def _write_table(rows: list[list], dest: Path) -> Path:
    if dest.suffix.lower() == ".xlsx":
        _atomic(dest, xlsx_bytes(rows))
    else:
        buf = io.StringIO()
        csv.writer(buf).writerows(rows)
        _atomic(dest, buf.getvalue().encode("utf-8-sig"))
    return dest


def cmd_xlsx(rest: str) -> str:
    rest = rest.strip()
    m = re.match(r"^из\s+(?:файла\s+)?(.+)$", rest, re.I)
    if m:
        src = _find(m.group(1), {".csv", ".tsv", ".xlsx"})
        if not src:
            return f"Не нашёл файл {m.group(1).strip()}."
        rows = _read_rows(src)
        name = src.stem
    else:
        m = re.match(r"^(?:[«\"]?(?P<n>[^:«»\"]*?)[»\"]?\s*:\s*)?(?P<d>.+)$", rest)
        if not m or not m.group("d").strip():
            return "Скажите так: «создай эксель отчёт: имя,цена;iPhone,1000» или «создай эксель из файла X.csv»."
        name = (m.group("n") or "таблица").strip() or "таблица"
        rows = [[c.strip() for c in r.split(",")] for r in re.split(r"\s*;\s*|\n", m.group("d").strip()) if r.strip()]
    if not rows:
        return "В таблице нет строк."
    if _DRY():
        return f"[тест] создал бы xlsx из {len(rows)} строк"
    dest = make_xlsx(rows, name)
    _log("office_xlsx", file=str(dest), rows=len(rows))
    return f"Готово, Excel-файл на {__import__('ru_plural').pl(len(rows), 'строку', 'строки', 'строк')}: {dest}"


# ---------- 518: правка docx ----------
def _backup(p: Path) -> Path:
    BAK.mkdir(parents=True, exist_ok=True)
    b = BAK / f"{p.stem}-{_stamp()}{p.suffix}"
    shutil.copy2(p, b)
    return b


def _docx_rewrite(p: Path, fn) -> int:
    """fn(xml)->(xml, n). Пересобирает zip с новым word/document.xml (остальное как было)."""
    with zipfile.ZipFile(p) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    n = 0
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zo:
        for info, data in items:
            if info.filename == "word/document.xml":
                xml, n = fn(data.decode("utf-8"))
                data = xml.encode("utf-8")
            zo.writestr(info, data)
    if n:
        _atomic(p, buf.getvalue())
    return n


def docx_replace(p: Path, old: str, new: str) -> tuple[int, Path | None]:
    pat = re.compile(r"<w:p[ >].*?</w:p>", re.S)
    tpat = re.compile(r"(<w:t(?: [^>]*)?>)(.*?)(</w:t>)", re.S)
    eo, en = escape(old), escape(new)

    def fn(xml: str):
        count = 0

        def para(m):
            nonlocal count
            ptxt = m.group(0)
            ts = tpat.findall(ptxt)
            full = "".join(t[1] for t in ts)
            if eo not in full:
                return ptxt
            count += full.count(eo)
            newfull = full.replace(eo, en)
            first = [True]

            def sub(mt):
                if first[0]:
                    first[0] = False
                    return f'<w:t xml:space="preserve">{newfull}</w:t>'
                return mt.group(1) + "" + mt.group(3)
            return tpat.sub(sub, ptxt)
        return pat.sub(para, xml), count
    with zipfile.ZipFile(p) as z:
        probe = z.read("word/document.xml").decode("utf-8")
    if not any(eo in "".join(t[1] for t in tpat.findall(pm.group(0))) for pm in pat.finditer(probe)):
        return 0, None
    b = _backup(p)
    n = _docx_rewrite(p, fn)
    return n, b


def docx_append(p: Path, text: str) -> tuple[int, Path]:
    b = _backup(p)
    paras = "".join(f'<w:p><w:r><w:t xml:space="preserve">{escape(x)}</w:t></w:r></w:p>' for x in text.split("\n") if x.strip())

    def fn(xml: str):
        i = xml.rfind("<w:sectPr")
        j = xml.rfind("</w:body>")
        k = i if 0 <= i < j else j
        return xml[:k] + paras + xml[k:], 1
    return _docx_rewrite(p, fn), b


def cmd_docx(kind: str, f: str, a: str, b: str, state: dict) -> str:
    p = _find(f, {".docx"})
    if not p or p.suffix.lower() != ".docx":
        return f"Не нашёл Word-файл {f.strip()}."
    if kind == "replace":
        what = f"заменить в {p.name} «{a[:40]}» на «{b[:40]}» (копия до правки сохранится)"
        fn = lambda: _do_replace(p, a, b)  # noqa: E731
    else:
        what = f"добавить абзац в конец {p.name} (копия до правки сохранится)"
        fn = lambda: _do_append(p, a)  # noqa: E731
    if _DRY():
        return what
    import guard
    return guard.ask(state, what, fn, key=f"docx:{p}:{a[:30]}", risk="medium")


def _do_replace(p: Path, a: str, b: str) -> str:
    n, bak = docx_replace(p, a, b)
    if not n:
        return f"В {p.name} не нашёл «{a}». Файл не менял."
    _log("office_docx_replace", file=str(p), n=n)
    return f"Заменил {__import__('ru_plural').pl(n, 'раз', 'раза', 'раз')} в {p.name}. Копия до правки: {bak}"


def _do_append(p: Path, text: str) -> str:
    n, bak = docx_append(p, text)
    _log("office_docx_append", file=str(p))
    return f"Добавил в конец {p.name}. Копия до правки: {bak}"


# ---------- 751: песочница → PDF/xlsx ----------
def sandbox_run(fname: str) -> tuple[str, int, str]:
    """Запуск ~/Altron-code/<fname> в sandbox-exec как coder.run. → (вывод, код, ошибка)."""
    import coder
    path = coder.CODE_DIR / fname
    py = coder._python()
    if not path.exists():
        return "", 1, f"нет файла ~/Altron-code/{fname}"
    if not py:
        return "", 1, "нет Python 3.12+ для песочницы"
    (coder.CODE_DIR / ".tmp").mkdir(parents=True, exist_ok=True)
    prof = coder.CODE_DIR / ".tmp" / "sandbox.sb"
    prof.write_text(coder._profile(py), encoding="utf-8")
    env = {"HOME": str(coder.CODE_DIR), "PATH": "/usr/bin:/bin", "TMPDIR": str(coder.CODE_DIR / ".tmp"),
           "LANG": "ru_RU.UTF-8", "PYTHONIOENCODING": "utf-8"}
    try:
        r = subprocess.run(["/usr/bin/sandbox-exec", "-f", str(prof), py, "-I", path.name], cwd=coder.CODE_DIR, env=env,
                           capture_output=True, text=True, timeout=coder.TIMEOUT)
        return r.stdout, r.returncode, r.stderr[-300:]
    except subprocess.TimeoutExpired:
        return "", 1, f"дольше {coder.TIMEOUT} с"


def export_output(text: str, fmt: str, name: str) -> Path | None:
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"{re.sub(r'[^\w-]', '_', name)[:40]}-{_stamp()}.{fmt}"
    if fmt == "xlsx":
        rows = []
        for ln in text.splitlines():
            if ln.strip():
                rows.append([c.strip() for c in (ln.split("\t") if "\t" in ln else re.split(r"[;,]", ln))])
        _atomic(dest, xlsx_bytes(rows or [[text.strip()]]))
        return dest
    import docs_tools
    return dest if docs_tools._pdf_from_text(f"# {name}\n\n" + text, dest) else None


def _do_run_export(fname: str, fmt: str) -> str:
    import coder
    before = {p.name: p.stat().st_mtime for p in coder.CODE_DIR.glob(f"*.{fmt}")}
    out, code, err = sandbox_run(fname)
    if code:
        return f"Код упал: {err or out[-200:] or 'без вывода'}. Файл не делал."
    for p in coder.CODE_DIR.glob(f"*.{fmt}"):   # сам скрипт мог положить готовый файл
        if p.stat().st_mtime > before.get(p.name, 0):
            OUT.mkdir(parents=True, exist_ok=True)
            d = OUT / p.name
            shutil.copy2(p, d)
            return f"Скрипт сам сделал файл, копия: {d}"
    if not out.strip():
        return "Скрипт ничего не напечатал, выдавать нечего."
    dest = export_output(out, fmt, Path(fname).stem)
    return f"Готово: {dest}" if dest else "Не получилось собрать файл."


def cmd_run_export(f: str, fmt: str, state: dict) -> str:
    fmt = {"пдф": "pdf", "эксель": "xlsx", "excel": "xlsx", "таблица": "xlsx"}.get(fmt.lower(), fmt.lower())
    try:
        import coder
        if not (coder.CODE_DIR / f).exists():
            return f"Нет файла ~/Altron-code/{f}."
    except Exception:  # noqa: BLE001
        pass
    if _DRY():
        return f"[тест] запустил бы {f} и выдал {fmt}"
    import guard
    return guard.ask(state, f"запустить {f} в песочнице (без сети) и сохранить вывод в {fmt}", lambda: _do_run_export(f, fmt),
                     key=f"runexp:{f}:{fmt}", risk="medium")


# ---------- 582: вопрос по таблице ----------
ALLOWED_IMPORTS = {"csv", "statistics", "collections", "datetime", "json", "math", "re", "itertools", "functools", "decimal", "fractions", "operator"}
BAD_CALLS = {"exec", "eval", "compile", "__import__", "open", "input", "globals", "locals", "getattr", "setattr", "delattr", "breakpoint"}


def code_ok(code: str) -> str | None:
    """None — код безопасен; иначе причина. open разрешён только как open('data_in/...') без записи."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return f"синтаксис: {e.msg}"
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    return f"импорт {a.name} запрещён"
        elif isinstance(n, ast.ImportFrom):
            if (n.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                return f"импорт {n.module} запрещён"
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in BAD_CALLS:
            if n.func.id == "open":
                a0 = n.args[0] if n.args else None
                mode = n.args[1] if len(n.args) > 1 else next((k.value for k in n.keywords if k.arg == "mode"), None)
                if not (isinstance(a0, ast.Constant) and isinstance(a0.value, str) and a0.value.startswith("data_in/")):
                    return "open только для data_in/…"
                if mode is not None and not (isinstance(mode, ast.Constant) and str(mode.value).startswith("r")):
                    return "запись запрещена"
            else:
                return f"вызов {n.func.id} запрещён"
        elif isinstance(n, ast.Attribute) and n.attr.startswith("__"):
            return "dunder запрещён"
    return None


def _extract_code(text: str) -> str:
    m = re.search(r"```(?:python)?\s*\n(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip()


ASK_SYS = ("Ты аналитик данных. Напиши Python 3 код, который отвечает на вопрос по таблице. pandas НЕТ. Только стандартная библиотека "
           "(csv, statistics, collections, datetime, json, math, re). Читай файл ТОЛЬКО так: open('data_in/{fn}', encoding='utf-8-sig') + csv.DictReader. "
           "Числа в ячейках могут быть с пробелами и запятой — приведи сам; пустые пропускай. Ничего не записывай, сеть не используй. "
           "В конце напечатай готовый короткий ответ по-русски с числами (одна-три строки). Верни только блок ```python.")


def analyse(f: str, question: str) -> str:
    p = _find(f, {".csv", ".tsv", ".xlsx"})
    if not p:
        return f"Не нашёл таблицу {f.strip()}."
    rows = _read_rows(p)
    if len(rows) < 2:
        return "В таблице меньше двух строк."
    if _DRY():
        return f"[тест] {len(rows) - 1} строк, колонки: {', '.join(rows[0][:8])}"
    import coder
    din = coder.CODE_DIR / "data_in"
    din.mkdir(parents=True, exist_ok=True)
    fn = re.sub(r"[^\w.-]", "_", p.stem)[:40] + ".csv"
    _write_table(rows, din / fn)
    sample = "\n".join(" | ".join(r[:12]) for r in rows[:6])
    user = f"Колонки и первые строки:\n{sample}\nВсего строк данных: {len(rows) - 1}\nВопрос: {question}"
    err = ""
    for attempt in range(2):
        txt = _llm(ASK_SYS.format(fn=fn), user + (f"\nПрошлая попытка упала: {err}. Исправь." if err else ""), 1500)
        code = _extract_code(txt)
        bad = code_ok(code)
        if bad:
            err = bad
            continue
        script = f"q_{_stamp()}.py"
        (coder.CODE_DIR / script).write_text(code, encoding="utf-8")
        out, rc, e2 = sandbox_run(script)
        (coder.CODE_DIR / script).unlink(missing_ok=True) if rc == 0 else None
        if rc == 0 and out.strip():
            _log("office_ask_data", file=str(p), q=question[:80])
            return out.strip()[:900]
        err = e2 or "пустой вывод"
    return f"Не получилось посчитать: {err[:120]}. Переформулируйте вопрос."


# ---------- 525/721: автозаполнение и обогащение ----------
FILL_SYS = ("Ты помогаешь заполнить таблицу. Дана инструкция и строки (id → значения колонок). Для каждой строки дай значение новой ячейки. "
            "Если не уверен или данных мало — пустая строка, НЕ выдумывай. Ответь только JSON-объектом {\"id\": \"значение\"}.")


def fill_preview(p: Path, col: str, instr: str, enrich: bool) -> dict:
    rows = _read_rows(p)
    if len(rows) < 2:
        return {"error": "в таблице нет данных"}
    head = rows[0]
    idx = next((i for i, h in enumerate(head) if h.strip().lower() == col.strip().lower()), None)
    new_col = idx is None
    if new_col:
        head = head + [col.strip()]
        idx = len(head) - 1
    todo = []
    for ri, r in enumerate(rows[1:], 1):
        cur = r[idx] if idx < len(r) else ""
        if enrich or not cur.strip():
            todo.append(ri)
    todo = todo[:MAX_FILL]
    if not todo:
        return {"error": "пустых ячеек в этой колонке нет"}
    answers: dict[str, str] = {}
    for i in range(0, len(todo), 15):
        part = todo[i:i + 15]
        payload = {str(ri): dict(zip(rows[0], rows[ri])) for ri in part}
        txt = _llm(FILL_SYS, f"Колонка: {col}\nИнструкция: {instr or 'заполни по смыслу строки'}\nСтроки:\n{json.dumps(payload, ensure_ascii=False)}", 1500)
        try:
            import llm_pool
            data = llm_pool.parse_json(txt)
        except Exception:  # noqa: BLE001
            try:
                data = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
            except Exception:  # noqa: BLE001
                data = {}
        if isinstance(data, dict):
            # 21.12 hunt-a HA14: только строки из этой порции — лишние id мозга раньше попадали в «Записал N» и в пример
            answers.update({str(k): str(v).strip() for k, v in data.items() if str(v).strip() and str(k) in {str(x) for x in part}})
    out = [head] + [list(r) + [""] * (len(head) - len(r)) for r in rows[1:]]
    for k, v in answers.items():
        if k.isdigit() and int(k) in todo:
            out[int(k)][idx] = v
    return {"rows": out, "answers": answers, "todo": todo, "head": rows[0], "col": col, "n": len(answers)}


def _commit_fill(p: Path, rows: list[list], n: int) -> str:
    dest = p.with_name(f"{p.stem}_заполнено{p.suffix}")
    _write_table(rows, dest)
    _log("office_fill", src=str(p), dest=str(dest), n=n)
    return f"Записал {n} значений в новый файл {dest}. Исходный не менял."


def cmd_fill(f: str, col: str, instr: str, enrich: bool, state: dict) -> str:
    p = _find(f, {".csv", ".tsv", ".xlsx"})
    if not p:
        return f"Не нашёл таблицу {f.strip()}."
    if _DRY():
        return f"[тест] заполнил бы колонку {col} в {p.name}"
    try:
        pv = fill_preview(p, col, instr, enrich)
    except Exception as e:  # noqa: BLE001
        return f"Мозг сейчас недоступен: {str(e)[:80]}"
    if pv.get("error"):
        return pv["error"].capitalize() + "."
    if not pv["n"]:
        return "Мозг не нашёл, чем заполнить (не стал выдумывать)."
    ex = "; ".join(f"строка {k}: {v[:30]}" for k, v in list(pv["answers"].items())[:5])
    import guard
    q = guard.ask(state, f"записать {pv['n']} значений в колонку «{col}» в новый файл рядом с {p.name}", lambda: _commit_fill(p, pv["rows"], pv["n"]),
                  key=f"fill:{p}:{col}", risk="medium")
    return f"Пример заполнения: {ex}. " + q


# ---------- команды ----------
RX_XLSX = re.compile(r"^(?:создай|сделай|собери)\s+(?:excel|эксель|эксел|xlsx)(?:[- ](?:таблицу|файл))?\s+(?P<rest>.+)$", re.I)
RX_REPL = re.compile(r"^в\s+(?:документе|ворде|файле|word)\s+(?P<f>.+?\.docx)\s+замени\s+[«\"](?P<a>.+?)[»\"]\s+на\s+[«\"](?P<b>.*?)[»\"]\s*$", re.I)
RX_APP = re.compile(r"^добавь\s+в\s+(?:документ|ворд|файл|word)\s+(?P<f>.+?\.docx)\s*(?:абзац|текст|строку)?\s*[:,]\s*(?P<t>.+)$", re.I | re.S)
RX_RUN = re.compile(r"^запусти\s+(?P<f>[\w\-.]+\.py)\s+и\s+(?:выдай|сохрани|дай)\s+(?:результат\s+|вывод\s+)?(?:в\s+|как\s+)?(?P<fmt>pdf|пдф|xlsx|эксель|excel)\s*$", re.I)
RX_ASK = re.compile(r"^(?:спроси таблицу|по таблице|проанализируй таблицу)\s+(?P<f>.+?\.(?:csv|xlsx|tsv))\s*[:,\-—]?\s*(?P<q>.+)$", re.I)
RX_FILL = re.compile(r"^заполни\s+(?:пустые ячейки\s+)?(?:колонк\w+|столбец)\s+(?P<c>.+?)\s+в\s+таблице\s+(?P<f>.+?\.(?:csv|xlsx|tsv))(?:\s*[:,]\s*(?P<i>.+))?$", re.I)
RX_ENR = re.compile(r"^обогати\s+(?:список|таблицу)\s+(?P<f>.+?\.(?:csv|xlsx|tsv))\s+(?:колонк\w+|столбц\w+)\s+(?P<c>.+?)(?:\s*[:,]\s*(?P<i>.+))?$", re.I)


def command(text: str, state: dict) -> str | None:
    t = re.sub(r"^(альтрон|altron)[,.\s]+", "", (text or "").strip(), flags=re.I).strip()
    if m := RX_XLSX.match(t):
        rest = m.group("rest")
        # 21.12 hunt-a HA13: «создай эксель отчёт по продажам» без данных — не наша фраза (раньше файл из одной ячейки
        # с этой фразой и «Готово»); данные — через двоеточие/запятые/«;» или «из файла»
        if not re.match(r"^\s*из\s", rest, re.I) and not re.search(r"[:,;\n]", rest):
            return None
        return cmd_xlsx(rest)
    if m := RX_REPL.match(t):
        return cmd_docx("replace", m.group("f"), m.group("a"), m.group("b"), state)
    if m := RX_APP.match(t):
        return cmd_docx("append", m.group("f"), m.group("t").strip(), "", state)
    if m := RX_RUN.match(t):
        return cmd_run_export(m.group("f"), m.group("fmt"), state)
    if m := RX_ASK.match(t):
        return analyse(m.group("f"), m.group("q").strip())
    if m := RX_FILL.match(t):
        return cmd_fill(m.group("f"), m.group("c"), m.group("i") or "", False, state)
    if m := RX_ENR.match(t):
        return cmd_fill(m.group("f"), m.group("c"), m.group("i") or "", True, state)
    return None


def selftest() -> bool:
    import tempfile
    os.environ["ALTRON_SELFTEST"] = "1"
    global OUT, BAK, LLM
    old = (OUT, BAK, LLM)
    tmp = Path(tempfile.mkdtemp())
    OUT, BAK = tmp / "out", tmp / "bak"
    ok = True
    try:
        # xlsx туда-обратно
        p = make_xlsx([["Товар", "Цена"], ["iPhone", "1000"], ["Чехол", "5.5"]], "т", tmp / "a.xlsx")
        import docs_tools
        ok &= docs_tools._xlsx_rows(p) == [["Товар", "Цена"], ["iPhone", "1000"], ["Чехол", "5.5"]]
        # docx: правка с разрезанным по runs текстом
        doc = ('<?xml version="1.0"?><w:document xmlns:w="x"><w:body><w:p><w:r><w:t>Привет, </w:t></w:r><w:r><w:t>мир</w:t></w:r></w:p>'
               '<w:sectPr/></w:body></w:document>')
        dx = tmp / "d.docx"
        with zipfile.ZipFile(dx, "w") as z:
            z.writestr("word/document.xml", doc)
            z.writestr("[Content_Types].xml", "<x/>")
        n, b = docx_replace(dx, "Привет, мир", "Салам & пока")
        ok &= n == 1 and b and b.exists()
        n2, _ = docx_replace(dx, "нет такого", "x")
        ok &= n2 == 0
        docx_append(dx, "Новый абзац")
        xml = zipfile.ZipFile(dx).read("word/document.xml").decode()
        ok &= "Салам &amp; пока" in xml and "Новый абзац" in xml and xml.index("Новый") < xml.index("<w:sectPr")
        # безопасность кода
        ok &= code_ok("import csv\nprint(1)") is None
        ok &= code_ok("import os") is not None and code_ok("exec('1')") is not None
        ok &= code_ok("open('data_in/a.csv')") is None and code_ok("open('/etc/passwd')") is not None
        ok &= code_ok("open('data_in/a.csv','w')") is not None
        # автозаполнение
        csvp = tmp / "p.csv"
        csvp.write_text("name,city\nA,\nB,Ташкент\nC,\n", encoding="utf-8")
        LLM = lambda s, u: '{"1": "Самарканд", "3": "Бухара"}'  # noqa: E731
        pv = fill_preview(csvp, "city", "угадай", False)
        ok &= pv["n"] == 2 and pv["rows"][1][1] == "Самарканд" and pv["rows"][2][1] == "Ташкент"
        st: dict = {}
        _commit_fill(csvp, pv["rows"], 2)
        ok &= (tmp / "p_заполнено.csv").exists()
        # команды
        ok &= command("привет", {}) is None
        ok &= command("создай эксель отчёт: имя,цена;iPhone,1000", st).startswith("[тест]")
        ok &= command("в документе " + str(dx) + " замени «Салам» на «Пока»", st) is not None
        ok &= command("запусти nofile.py и выдай pdf", st).startswith(("Нет файла", "[тест]"))
        ok &= RX_ASK.match("спроси таблицу x.csv: сколько всего?") is not None
    finally:
        OUT, BAK, LLM = old
        shutil.rmtree(tmp, ignore_errors=True)
    return bool(ok)

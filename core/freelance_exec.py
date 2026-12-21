#!/usr/bin/env python3
"""Исполнители Альтрона-фрилансера по категориям (2026-12-06).

site       — сайт (сборка и проверка в freelance.py)
text       — тексты/бизнес: статья, КП, бизнес-план → .docx; презентация → .pptx; таблица → .xlsx
translate  — перевод uz/ru/en (и книги частями): глоссарий → перевод кусками → сверка смысла и терминов → правка
design     — баннер/логотип/обложка: 2 варианта картинкой → просмотр глазами модели (текст, артефакты, ТЗ) → лучший
transcribe — транскрипция/субтитры: файл клиента в source/ → .srt + .txt → покрытие по времени + вычитка

У каждого своя проверка; итог в <папка>/out/ + check.json. Дальше — как раньше: Claude смотрит,
хозяин жмёт «Да», пакет уходит хозяину (на биржу кладёт он сам).
"""
from __future__ import annotations

import base64
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))

R = lambda p: re.compile(p, re.I)  # noqa: E731
CATS = {
    "site": {"name": "Сайт",
             "want": R(r"website|web design|landing page|web ?page|сайт|лендинг|landing|одностранич|интернет[- ]?магазин|tilda|тильд|вёрст|верст|html|frontend|web ?site|website"),
             "good": R(r"from scratch|responsive|portfolio site|one[- ]page|лендинг|landing|одностранич|визитк|под ключ|с нуля|создать сайт|сделать сайт|разработ\w* сайт|новый сайт|адаптив|html|верст|вёрст|tilda|тильд|промо|портфолио"),
             "bad": R(r"translat|перевод|wordpress|shopify|woocommerce|magento|wix|squarespace|fix|bug|migrat|plugin|php|laravel|seo|"
                      r"внести изменени|вордпрес|перенес|передел|переверст|перенос|битрикс|bitrix|1с\b|1c\b|парс|бот\b|мобильн\w* прилож|android|ios\b|seo|продвижени|"
                      r"реклам|наполн|исправ|почин|доработ|ошибк|баг|взлом|вирус|хостинг|домен|сервер|wordpress|вордпресс|joomla|opencart|аудит")},
    "text": {"name": "Тексты и бизнес",
             "want": R(r"article|blog post|copywrit|content writ|ghostwrit|business plan|pitch deck|presentation|powerpoint|excel|spreadsheet|product description|"
                       r"текст|стать[яиюей]|копирайт|рерайт|бизнес[- ]план|презентац|коммерческ\w* предлож|\bкп\b|таблиц|excel|эксель|"
                       r"описани\w* (товар|услуг|компан)|пост\w* для|контент[- ]план|сценари|резюме|лайфстайл|блог"),
             "good": R(r"business plan|presentation|pitch deck|article|blog|product description|бизнес[- ]план|презентац|коммерческ|стать|пост|описани|контент[- ]план|таблиц|лайфстайл|блог"),
             "bad": R(r"вордпрес|wordpress|cms|health|medical|medicine|supplement|crypto|casino|betting|gambl|thesis|dissertation|essay|assignment|homework|exam|academic|research paper|review\w* on|"
                      r"диплом|курсов\w* работ|реферат|контрольн|экзамен|отзыв\w* на|накрут|обзвон|seo[- ]продвиж|наполнение сайта|"
                      r"публикац\w* на|размещ|юридическ|медицинск|финансов\w* отчётност|бухгалт|1с")},
    "translate": {"name": "Перевод",
                  "want": R(r"перев[оеё]д|переве|translat|локализац|locali[sz]"),
                  "good": R(r"узбек|uzbek|англ|english|русск|книг|стать|сайт|документ"),
                  "bad": R(r"chinese|japanese|german|french|arabic|korean|spanish|italian|portuguese|turkish|hindi|certified|sworn|notar|interpret|"
                           r"китайск|японск|немецк|французск|арабск|корейск|испанск|итальянск|турецк|нотариал|апостил|устн|синхрон|"
                           r"перевод\w* денег|перевод\w* средств|присяжн")},
    "design": {"name": "Дизайн",
               "want": R(r"thumbnail|flyer|poster|social media (post|graphic)|cover design|book cover|banner|icon|"
                         r"логотип|logo|баннер|banner|обложк|превью|иконк|постер|афиш|флаер|карточк\w* товар|инфографик|аватар|шапк\w* (канала|профил)"),
               "good": R(r"баннер|обложк|превью|постер|карточк|аватар|шапк|логотип"),
               "bad": R(r"ролик|ugc|съёмк|видеомонтаж|\b3d\b|animation|video edit|ui/ux|\bux\b|prototype|brand book|packaging|vector trac|website|wordpress|shopify|"
                        r"магазин|cms|битрикс|bitrix|внести изменени|\b3d\b|анимац|видео|моушн|ux|ui[- ]кит|прототип|брендбук|фирменн\w* стил|упаковк|наружн|вектор\w* отрисов|"
                        r"сайт|лендинг|фигм|figma|верстк|печат\w* тираж|вышивк")},
    "transcribe": {"name": "Транскрипция и субтитры",
                   "want": R(r"transcri|subtitl|caption|\bsrt\b|транскриб|транскрипц|расшифров|субтитр|subtitle|\bsrt\b|стенограм|аудио в текст|видео в текст"),
                   "good": R(r"интервью|подкаст|лекци|вебинар|youtube|ютуб|видео|аудио|узбек|русск|англ"),
                   "bad": R(r"handwrit|medical|legal|court|рукопис|скан|ocr|медицинск|судеб|синхрон")},
}
CATS["video_ad"] = {"name": "Видео-реклама",
    "want": R(r"\breels?\b|\bshorts\b|tiktok|тикток|рилс|promo(tional)? video|video ad|ad video|commercial|explainer|product video|"
              r"рекламн\w* (ролик|видео)|промо[- ]?ролик|ролик для|видео для (инстаграм|рекламы|соцсет)|видеореклам"),
    "good": R(r"promo|product|ai video|ai-generated|reels|shorts|tiktok|реклам|промо|товар|instagram|инстаграм"),
    "bad": R(r"\bugc\b|actor|актёр|актер|on[- ]camera|presenter|ведущ|film(ing)?\b|shoot|съёмк|съемк|wedding|свадьб|"
             r"my footage|raw footage|моих видео|из моих|youtube channel manag|монтаж\w* (влог|подкаст)|3d|анимац\w* персонаж|after effects шаблон")}
CATS["photo"] = {"name": "Фото и картинки",
    "want": R(r"product photo|product image|product shot|lifestyle (photo|image)|ai (photo|image)|image generation|stock (photo|image)|"
              r"ad (image|creative)|amazon (image|listing image)|предметн\w* (фото|съёмк)|фото (товар|для маркетплейс|для реклам)|"
              r"картинк\w* для (реклам|сайт|маркетплейс)|инфографик\w* для маркетплейс|ии[- ]фото|нейрофото|креатив\w* для реклам"),
    "good": R(r"ai|product|ecommerce|e-commerce|amazon|marketplace|маркетплейс|wildberries|ozon|uzum|реклам|lifestyle|фон"),
    "bad": R(r"photographer|фотограф\b|photoshoot|фотосесси|on location|event|wedding|свадьб|headshot|портрет|real estate shoot|"
             r"drone|дрон|model release|celebrit|знаменит|logo design|логотип")}
CATS["html_fix"] = {"name": "Правка HTML/CSS",
    "want": R(r"(fix|change|update|adjust|tweak|edit)\w* [\w ]{0,30}(html|css|landing page|web ?page|button|header|footer|responsive|mobile view)|"
              r"html/css|правк\w* (html|верстк|вёрстк)|поправить (верстк|вёрстк)"),
    "good": R(r"html|css|small|quick|simple|мелк|быстр"),
    "bad": R(r"wordpress|shopify|wix|php|laravel|react|vue|angular|backend|database|api|server|битрикс|вордпрес")}
ONGOING = R(r"virtual assistant|personal assistant|remote [\w ]{0,30}assistant|executive assistant|full[- ]time|part[- ]time|"
            r"ongoing (basis|role|position|work)|long[- ]term (role|position|assistant|partnership)|hours? per (week|day)|"
            r"\b\d+\s*(hrs|hours)\s*/\s*(week|wk)|salary|employee|постоянн\w* (работ|сотрудни)|в штат|полный день|ассистент")
MAX_TRANSLATE_CHARS = 80_000          # больше (книга) — частями, по «Да» на каждую часть
IMG_SIZE = {"logo": "1024x1024", "avatar": "1024x1024", "banner": "1536x1024", "cover": "1024x1536"}


def classify(o: dict) -> tuple[str | None, int]:
    t = f"{o.get('title', '')} {o.get('desc', '')}"
    words = re.findall(r"\w+", o.get("title", "").lower())
    if words and max(words.count(w) for w in words) >= 3:
        return None, 0                              # спам-заголовок «best best best …»
    if ONGOING.search(t):
        return None, 0                              # постоянная работа/ассистент без конкретного задания — не берём
    best, bf = None, 0
    for cat, c in CATS.items():
        if not c["want"].search(t):
            continue
        f = 5 + 2 * min(len(c["good"].findall(t)), 2) - 3 * min(len(c["bad"].findall(t)), 2)
        if c["want"].search(o.get("title", "")):
            f += 2                                  # слово категории в заголовке весит больше, чем в описании
        if cat == "site" and re.search(r"магазин|shop|корзин", t, re.I):
            f -= 1
        if o.get("offers") and o["offers"] > 40:
            f -= 1
        if f > bf:
            best, bf = cat, f
    return best, max(0, min(10, bf))


# ---------- общие ----------
def fl():
    import freelance
    return freelance


def ask(prompt: str | list, chain: str = "story", max_tokens: int = 4000) -> str:
    msgs = prompt if isinstance(prompt, list) else [{"role": "user", "content": prompt}]
    return fl().brain(msgs, chain, max_tokens)


def ask_json(prompt: str, chain: str = "story_check", max_tokens: int = 4000, asker=None) -> dict | list:
    """JSON от модели. Ответ бывает обрезан (модель тратит лимит на размышления) → чиним: score и строки issues регэкспом."""
    if isinstance(prompt, list):     # сообщения с картинкой
        txt = (asker or ask)(prompt, chain, max_tokens)
    else:
        txt = (asker or ask)(prompt + "\nОтветь ТОЛЬКО JSON без пояснений.", chain, max_tokens)
    m = re.search(r"[\[{].*[\]}]", txt, re.S)
    try:
        if m:
            return json.loads(m.group(0))
    except ValueError:
        pass
    sc = re.search(r'"score"\s*:\s*(\d+)', txt)
    if not sc:
        return {}
    iss = re.findall(r'"((?:[^"\\]|\\.){8,}?)"\s*[,\]]', txt.split('"issues"', 1)[1]) if '"issues"' in txt else []
    return {"score": int(sc.group(1)), "issues": iss + ["(ответ проверяющего обрезан)"], "matches": '"matches": false' not in txt}


def _score(v) -> int:
    """Оценка модели в 0–10: 8, 8.5, «8.5», «8/10» → int; мусор → 0 (было: int('8.5') ронял проверку)."""
    m = re.search(r"\d+(?:[.,]\d+)?", str(v if v is not None else ""))
    return max(0, min(10, int(float(m.group(0).replace(",", "."))))) if m else 0


def _as_list(v) -> list:
    """Массив от модели; {"slides": [...]} / {"sheets": [...]} → сам массив (было: KeyError slice и пустой файл)."""
    if isinstance(v, dict):
        v = next((x for x in v.values() if isinstance(x, list)), [])
    return v if isinstance(v, list) else []


def review(brief: str, work: str, kind: str, asker=None) -> dict:
    """Второй взгляд другой моделью (Haiku): оценка 0–10 и список конкретных недочётов."""
    wc = len(re.findall(r"\b\w[\w'’-]*\b", work))
    r = ask_json(f"Ты строгий редактор-приёмщик. Замечания короткие (до 20 слов), не больше 6. Тип работы: {kind}.\nТЗ клиента:\n{brief[:2500]}\n\n"
                 f"Работа (точный объём, посчитан кодом: {wc} слов, сам не пересчитывай):\n{work[:12000]}\n\n"
                 "Оцени 0–10, насколько работу можно отдать клиенту без правок: соответствие ТЗ, факты, грамотность, "
                 "структура, нет воды и выдумок. JSON: {\"score\": число, \"issues\": [\"конкретный недочёт\", ...]}",
                 asker=asker)
    if not isinstance(r, dict) or "score" not in r:
        return {"score": 0, "issues": ["проверка не отработала — смотреть вручную"]}
    return {"score": _score(r.get("score")), "issues": [str(x) for x in (r.get("issues") or [])][:8]}


def save_check(d: Path, rep: dict) -> dict:
    rep["checked"] = datetime.now().isoformat(timespec="seconds")
    d.mkdir(parents=True, exist_ok=True)
    (d / "check.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    return rep


# ---------- текст / бизнес ----------
def md_to_docx(md: str, path: Path) -> None:
    from docx import Document
    doc = Document()
    for line in md.splitlines():
        s = line.rstrip()
        if not s.strip():
            continue
        m = re.match(r"^(#{1,3})\s+(.*)", s)
        if m:
            doc.add_heading(m.group(2).strip(), level=len(m.group(1)))
        elif re.match(r"^\s*[-*•]\s+", s):
            doc.add_paragraph(re.sub(r"^\s*[-*•]\s+", "", s), style="List Bullet")
        elif re.match(r"^\s*\d+[.)]\s+", s):
            doc.add_paragraph(re.sub(r"^\s*\d+[.)]\s+", "", s), style="List Number")
        else:
            p = doc.add_paragraph()
            for k, part in enumerate(re.split(r"\*\*", s)):    # **жирный**
                p.add_run(part).bold = bool(k % 2)
    doc.save(path)


def slides_to_pptx(slides: list[dict], path: Path) -> None:
    from pptx import Presentation
    from pptx.util import Pt
    prs = Presentation()
    for k, s in enumerate(slides):
        lay = prs.slide_layouts[0 if k == 0 else 1]
        sl = prs.slides.add_slide(lay)
        sl.shapes.title.text = str(s.get("title", ""))[:120]
        body = sl.placeholders[1]
        tf = body.text_frame
        tf.text = ""
        pts = s.get("bullets") or ([s["subtitle"]] if s.get("subtitle") else [])
        for j, b in enumerate(pts[:7]):
            para = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
            para.text = str(b)[:200]
            para.font.size = Pt(20 if k else 24)
        if s.get("notes"):
            sl.notes_slide.notes_text_frame.text = str(s["notes"])[:1500]
    prs.save(path)


def sheets_to_xlsx(sheets: list[dict], path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    wb.remove(wb.active)
    for sh in sheets[:6]:
        ws = wb.create_sheet(str(sh.get("name", "Лист"))[:31])
        for r, row in enumerate(sh.get("rows") or [], 1):
            for c, v in enumerate(row, 1):
                ws.cell(r, c, v)
                if r == 1:
                    ws.cell(r, c).font = Font(bold=True)
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(50, max(10, *(len(str(x.value or "")) + 2 for x in col)))
    wb.save(path)


def order_lang(brief: str) -> str:
    if re.search(r"o'zbek|uzbek tilida|на узбекском", brief, re.I):
        return "uz"
    return "ru" if len(re.findall(r"[а-яё]", brief, re.I)) > len(re.findall(r"[a-z]", brief, re.I)) else "en"


LANG_WORD = {"en": "English", "ru": "русский", "uz": "o'zbek (lotin)"}


def text_kinds(brief: str) -> list[str]:
    k = []
    if re.search(r"презентац|слайд|pptx|powerpoint|presentation|slide|deck|canva", brief, re.I):
        k.append("pptx")
    if re.search(r"таблиц|excel|эксель|xlsx|sheets|spreadsheet", brief, re.I):
        k.append("xlsx")
    if not k or re.search(r"document|docx|word|report|article|blog|документ|отчёт|стать|текст", brief, re.I):
        k.append("docx")
    return k


def do_text(o: dict, d: Path, asker=None) -> dict:
    """Сама работа-образец на языке заказа (не ТЗ и не план). Нет темы/данных — тема своя, и это честно пишется в note."""
    a = asker or ask
    brief = f"{o['title']}\n{o['desc']}"
    lang = order_lang(brief)
    kinds = text_kinds(brief)
    meta = ask_json(f"Заказ: {brief}\nДана ли в заказе конкретная тема/содержание для работы? Если нет — предложи одну подходящую "
                    f"тему-образец (на языке: {LANG_WORD[lang]}). JSON: {{\"topic_given\": true|false, \"topic\": \"тема\"}}", asker=a)
    meta = meta if isinstance(meta, dict) else {}
    topic = meta.get("topic") or o["title"]
    note = "" if meta.get("topic_given", True) else f"Sample on a topic I chose ({topic}) to show style and quality — we'll switch to your topic." \
        if lang == "en" else f"Образец на выбранную мной тему («{topic}»), чтобы показать стиль и качество — тему согласуем."
    base = (f"Write in {LANG_WORD[lang]} ONLY. Produce the finished deliverable itself (a real sample of the work), NOT a spec, "
            f"plan, brief or questions. Topic: {topic}. Concrete, no filler, no invented facts about the client or invented "
            "statistics or numbers; where client data is needed use [placeholder] sparingly. Keep it compact so it is never cut off.")
    out = d / "out"
    out.mkdir(parents=True, exist_ok=True)
    files, previews, scores, issues = [], [], [], []
    for kind in kinds:
        if kind == "pptx":
            get = lambda extra="": ask_json(f"Order: {brief}\n{base}\nMake a concise presentation of 6 slides, max 4 short bullets per slide. {extra}\n"  # noqa: E731
                                            'JSON: [{"title": "…", "bullets": ["…"], "notes": "speaker notes"}]', "story", 6000, asker=a)
            slides = _as_list(get())
            rv = review(brief, json.dumps(slides, ensure_ascii=False), "презентация-образец", asker=a)
            if rv["score"] < 8 and rv["issues"]:
                slides = _as_list(get("Fix: " + "; ".join(rv["issues"]))) or slides
                rv = review(brief, json.dumps(slides, ensure_ascii=False), "презентация-образец", asker=a)
            f = out / "sample_presentation.pptx"
            slides_to_pptx(slides if isinstance(slides, list) else [], f)
            previews.append("Slides: " + " | ".join(s.get("title", "") for s in (slides or [])[:6] if isinstance(s, dict)))
        elif kind == "xlsx":
            get = lambda extra="": ask_json(f"Order: {brief}\n{base}\nMake the spreadsheet(s). {extra}\n"  # noqa: E731
                                            'JSON: [{"name": "Sheet", "rows": [["header", …], [values…]]}]', "story", 6000, asker=a)
            sheets = _as_list(get())
            rv = review(brief, json.dumps(sheets, ensure_ascii=False)[:8000], "таблица", asker=a)
            if rv["score"] < 8 and rv["issues"]:
                sheets = _as_list(get("Fix: " + "; ".join(rv["issues"]))) or sheets
                rv = review(brief, json.dumps(sheets, ensure_ascii=False)[:8000], "таблица", asker=a)
            f = out / "sample_table.xlsx"
            sheets_to_xlsx(sheets if isinstance(sheets, list) else [], f)
            previews.append("Sheets: " + ", ".join(str(s.get("name")) for s in (sheets or []) if isinstance(s, dict)))
        else:
            what = "a short formatted business document (1 page: e.g. one-pager/report)" if "pptx" in kinds else "the finished text (700–1000 words)"
            md = a(f"Order: {brief}\n{base}\nWrite {what} in Markdown (# headings, lists), ending with a conclusion. No front matter.",
                   "story", 12000)
            rv = review(brief, md, "текст-образец", asker=a)
            if rv["score"] < 8 and rv["issues"]:
                md = a(f"Order: {brief}\n{base}\nText:\n{md}\n\nFix the editor's notes: " + "; ".join(rv["issues"])
                       + "\nReturn only the corrected full Markdown.", "story", 12000)
                rv = review(brief, md, "текст-образец", asker=a)
            (out / "sample_text.md").write_text(md, encoding="utf-8")
            f = out / "sample_text.docx"
            md_to_docx(md, f)
            files.append(out / "sample_text.md")
            previews.append(md[:500])
        files.insert(0, f)
        scores.append(rv["score"])
        issues += [f"{kind}: {x}" for x in rv["issues"]]
    wrong_lang = lang != "ru" and any(len(re.findall(r"[а-яё]", p, re.I)) > 40 for p in previews)
    if wrong_lang:
        issues.insert(0, "язык результата не совпадает с языком заказа")
    return save_check(d, {"cat": "text", "score": 0 if wrong_lang else min(scores or [0]), "issues": issues, "lang": lang,
                          "kinds": kinds, "note": note, "files": [str(f) for f in files], "preview": "\n\n".join(previews)[:900]})


# ---------- перевод ----------
LANG_RE = [("en", R(r"на англ|into english|to english|английск\w* (язык|верс)")),
           ("uz", R(r"на узбек|into uzbek|to uzbek|узбекск\w* (язык|верс)|o'zbek")),
           ("ru", R(r"на русск|into russian|to russian|русск\w* (язык|верс)"))]
LANG_NAME = {"en": "английский", "uz": "узбекский (латиница, современная орфография)", "ru": "русский"}


def detect_lang(text: str) -> str:
    if re.search(r"[ʻʼ'`]|o'|g'|sh|ch", text[:3000]) and re.search(r"\b(va|bilan|uchun|bu|emas|edi)\b", text[:3000], re.I):
        return "uz"
    cyr = len(re.findall(r"[а-яё]", text[:3000], re.I))
    lat = len(re.findall(r"[a-z]", text[:3000], re.I))
    if cyr > lat:
        return "uz" if re.search(r"[ўқғҳ]", text[:3000], re.I) else "ru"
    return "en"


def target_lang(brief: str, src: str) -> str:
    for code, rx in LANG_RE:
        if rx.search(brief) and code != src:
            return code
    return "en" if src != "en" else "ru"


def chunks(text: str, size: int = 3000) -> list[str]:
    out, cur = [], ""
    for p in re.split(r"(\n\s*\n)", text):
        if len(cur) + len(p) > size and cur.strip():
            out.append(cur)
            cur = ""
        cur += p
    if cur.strip():
        out.append(cur)
    return out


def read_source(d: Path) -> tuple[Path | None, str]:
    src = d / "source"
    for f in sorted(src.glob("*")) if src.exists() else []:
        if f.suffix.lower() in (".txt", ".md"):
            return f, f.read_text(encoding="utf-8", errors="replace")
        if f.suffix.lower() == ".docx":
            from docx import Document
            return f, "\n\n".join(p.text for p in Document(f).paragraphs)
    return None, ""


def glossary_misses(src: str, dst: str, gloss: dict) -> list[str]:
    miss = []
    for term, tr in gloss.items():
        if term and tr and term.lower() in src.lower() and tr.lower() not in dst.lower():
            miss.append(f"термин «{term}» → ожидали «{tr}»")
    return miss


def do_translate(o: dict, d: Path, asker=None) -> dict:
    a = asker or ask
    f, text = read_source(d)
    if not text.strip():
        return save_check(d, {"cat": "translate", "status": "waiting_file", "score": 0,
                              "issues": [f"нет исходника: положите текст (.txt/.docx/.md) в {d / 'source'}"], "files": []})
    if len(text) > MAX_TRANSLATE_CHARS:
        text = text[:MAX_TRANSLATE_CHARS]
        part_note = f"переведены первые {MAX_TRANSLATE_CHARS} знаков (книга идёт частями)"
    else:
        part_note = ""
    brief = f"{o['title']}\n{o['desc']}"
    sl = detect_lang(text)
    tl = target_lang(brief, sl)
    gl = ask_json(f"Текст для перевода ({sl}→{tl}). Выпиши до 30 ключевых терминов, имён и названий, которые должны переводиться "
                  f"одинаково по всему тексту, с их переводом на {LANG_NAME[tl]}.\nJSON: {{\"термин\": \"перевод\"}}\n\n{text[:6000]}",
                  "story", 1500, asker=a)
    gloss = gl if isinstance(gl, dict) else {}
    rules = (f"Переведи на {LANG_NAME[tl]}. Смысл точно, без пропусков и добавлений, живым естественным языком, "
             f"сохраняя абзацы и форматирование. Глоссарий (строго): {json.dumps(gloss, ensure_ascii=False)}. "
             "Верни только перевод.")
    parts, issues = [], []
    for k, ch in enumerate(chunks(text)):
        tr = a(f"{rules}\n\nТекст:\n{ch}", "story", 6000).strip()
        chk = ask_json(f"Сверь перевод с оригиналом ({sl}→{tl}). Найди: искажения смысла, пропуски, добавления, ошибки в "
                       f"терминах/именах, неестественные фразы. Глоссарий: {json.dumps(gloss, ensure_ascii=False)}\n"
                       f"ОРИГИНАЛ:\n{ch}\n\nПЕРЕВОД:\n{tr}\n"
                       "JSON: {\"ok\": true|false, \"issues\": [\"…\"]}", asker=a)
        found = (chk.get("issues") if isinstance(chk, dict) else []) or []
        found = [str(x) for x in found] + glossary_misses(ch, tr, gloss)
        if found:                                   # правка по замечаниям сверщика + повторная сверка терминов
            tr = a(f"{rules}\n\nОригинал:\n{ch}\n\nЧерновик перевода:\n{tr}\n\nИсправь: " + "; ".join(found[:10])
                   + "\nВерни только исправленный перевод.", "story", 6000).strip()
            left = glossary_misses(ch, tr, gloss)
            issues += [f"часть {k + 1}: {x}" for x in left]
        parts.append(tr)
    out = d / "out"
    out.mkdir(parents=True, exist_ok=True)
    full = "\n\n".join(parts)
    (out / f"translation_{tl}.txt").write_text(full, encoding="utf-8")
    md_to_docx(full, out / f"translation_{tl}.docx")
    (out / "glossary.json").write_text(json.dumps(gloss, ensure_ascii=False, indent=1), encoding="utf-8")
    ratio = len(full) / max(1, len(text))
    if not 0.6 < ratio < 1.7:
        issues.append(f"длина перевода {ratio:.0%} от оригинала — возможны пропуски")
    if part_note:
        issues.append(part_note)
    return save_check(d, {"cat": "translate", "score": max(0, 10 - 2 * len(issues)), "issues": issues, "lang": f"{sl}→{tl}",
                          "parts": len(parts), "files": [str(out / f"translation_{tl}.docx"), str(out / f"translation_{tl}.txt")],
                          "preview": full[:600]})


# ---------- дизайн ----------
def design_kind(brief: str) -> str:
    if re.search(r"логотип|logo", brief, re.I):
        return "logo"
    if re.search(r"аватар|иконк", brief, re.I):
        return "avatar"
    if re.search(r"обложк\w* (книг|альбом|трек)|постер|афиш|сторис|stories|вертикал", brief, re.I):
        return "cover"
    return "banner"


def gen_image(prompt: str, size: str, path: Path) -> bool:
    c = fl().conf()
    k = (ROOT / "config" / "openai.key").read_text().strip()
    r = httpx.post("https://api.openai.com/v1/images/generations", headers={"Authorization": f"Bearer {k}"}, timeout=240,
                   json={"model": c.get("img_model", "gpt-image-2.5-flare"), "prompt": prompt[:3500], "n": 1,
                         "quality": c.get("img_quality", "medium"), "size": size})
    if r.status_code != 200:
        fl().log(f"design image {r.status_code}: {r.text[:120]}")
        return False
    path.write_bytes(base64.b64decode(r.json()["data"][0]["b64_json"]))
    return True


def look(img: Path, brief: str, need_text: str, asker=None) -> dict:
    """Просмотр картинки моделью со зрением: ТЗ, орфография надписей, артефакты, читаемость в маленьком размере."""
    from PIL import Image
    import io
    im = Image.open(img).convert("RGB")
    im.thumbnail((1024, 1024))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    msgs = [{"role": "user", "content": [
        {"type": "text", "text": f"Ты арт-директор и принимаешь работу. ТЗ: {brief[:1500]}\nНадпись должна быть ровно: «{need_text or '—'}».\n"
                                 "Проверь: соответствие ТЗ, орфографию и целостность надписей (буква в букву), артефакты "
                                 "(лишние пальцы, кривые буквы, мусор), композицию, читаемость в маленьком размере. "
                                 "JSON: {\"score\": 0-10, \"issues\": [\"недочёт до 15 слов\", …не больше 5]}. Только JSON."},
        {"type": "image_url", "image_url": {"url": url}}]}]
    r = ask_json(msgs, asker=asker or (lambda m, c, t: fl().brain(m, c, t)))
    if not r or not isinstance(r, dict):
        return {"score": 0, "issues": ["просмотр картинки не разобрался — смотреть вручную"]}
    return {"score": _score(r.get("score")), "issues": [str(x) for x in (r.get("issues") or [])][:6]}


def do_design(o: dict, d: Path, asker=None, gen=None, looker=None) -> dict:
    a = asker or ask
    gen = gen or gen_image
    looker = looker or look
    brief = f"{o['title']}\n{o['desc']}"
    kind = design_kind(brief)
    spec = ask_json(f"ТЗ на дизайн ({kind}): {brief}\nСоставь промпт для генератора изображений (на английском, подробно: стиль, "
                    "композиция, палитра, свободное место под текст) и точную надпись, если она нужна по ТЗ (на языке ТЗ, коротко). "
                    f"Правило: {REAL} JSON: {{\"prompt\": \"…\", \"text\": \"…\"}}",
                    "story", 1200, asker=a)
    spec = spec if isinstance(spec, dict) else {}
    prompt = spec.get("prompt") or f"Modern clean {kind} design for: {o['title']}"
    need_text = spec.get("text") or ""
    if need_text:
        prompt += f'\nRender this exact text, spelled exactly: "{need_text}". Clean, legible typography.'
    out = d / "out"
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for k in range(2):
        p = out / f"{kind}_v{k + 1}.png"
        if gen(prompt if not k else prompt + "\nAlternative composition and color accent.", IMG_SIZE[kind], p):
            results.append((p, looker(p, brief, need_text)))
    if results:
        best = max(results, key=lambda x: x[1]["score"])
        if best[1]["score"] < 8 and best[1]["issues"]:                      # одна переделка по замечаниям
            p = out / f"{kind}_v{len(results) + 1}.png"
            if gen(prompt + "\nFix these problems: " + "; ".join(best[1]["issues"]), IMG_SIZE[kind], p):
                results.append((p, looker(p, brief, need_text)))
                best = max(results, key=lambda x: x[1]["score"])
    else:
        best = (None, {"score": 0, "issues": ["генератор картинок не ответил"]})
    return save_check(d, {"cat": "design", "kind": kind, "score": best[1]["score"], "issues": best[1]["issues"],
                          "best": str(best[0]) if best[0] else "", "files": [str(p) for p, _ in results],
                          "all": {p.name: r for p, r in results}, "text": need_text})


# ---------- транскрипция ----------
MEDIA = {".mp3", ".m4a", ".wav", ".ogg", ".mp4", ".mov", ".mkv", ".webm", ".aac", ".flac"}


def srt_time(t: float) -> str:
    h, r = divmod(max(0, int(round(t * 1000))), 3_600_000)   # было: −1 с → «-1:59:59»
    m, r = divmod(r, 60_000)
    s, ms = divmod(r, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def to_srt(segs: list[dict]) -> str:
    return "\n".join(f"{k}\n{srt_time(s['start'])} --> {srt_time(s['end'])}\n{s['text'].strip()}\n" for k, s in enumerate(segs, 1))


def do_transcribe(o: dict, d: Path, asker=None, asr=None) -> dict:
    src = next((f for f in sorted((d / "source").glob("*")) if f.suffix.lower() in MEDIA), None) if (d / "source").exists() else None
    if not src:
        return save_check(d, {"cat": "transcribe", "status": "waiting_file", "score": 0,
                              "issues": [f"нет файла: положите аудио/видео клиента в {d / 'source'}"], "files": []})
    brief = f"{o['title']} {o['desc']}"
    lang = "uz" if re.search(r"узбек|uzbek", brief, re.I) else "en" if re.search(r"англ|english", brief, re.I) else \
        "ru" if re.search(r"русск", brief, re.I) else "auto"
    import tempfile
    if asr is None:
        import shorts
        res = shorts.transcribe(src, Path(tempfile.mkdtemp()), lang)
        dur = shorts.probe(src)["dur"]
    else:
        res, dur = asr(src, lang)
    segs = res.get("segs") or res.get("segments") or []
    out = d / "out"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{src.stem}.srt").write_text(to_srt(segs), encoding="utf-8")
    raw = " ".join(s["text"].strip() for s in segs)
    clean = (asker or ask)(f"Это расшифровка речи. Расставь абзацы и пунктуацию, исправь явные ошибки распознавания, "
                           f"НЕ меняй смысл и слова говорящего, ничего не добавляй. Верни только текст.\n\n{raw[:30000]}", "story", 8000)
    (out / f"{src.stem}.txt").write_text(clean, encoding="utf-8")
    issues = []
    covered = sum(max(0.0, s["end"] - s["start"]) for s in segs)
    if dur and covered / dur < 0.5:
        issues.append(f"речь покрыта на {covered / dur:.0%} длительности — проверьте тихие места/музыку")
    gaps = [(a["end"], b["start"]) for a, b in zip(segs, segs[1:]) if b["start"] - a["end"] > 15]
    if gaps:
        issues.append(f"паузы >15 с: {len(gaps)} (первая на {srt_time(gaps[0][0])})")
    long_lines = sum(1 for s in segs if len(s["text"]) > 84)
    if long_lines:
        issues.append(f"длинных строк субтитров (>84 знаков): {long_lines}")
    if not segs:
        issues.append("распознавание вернуло пусто")
    return save_check(d, {"cat": "transcribe", "score": max(0, 10 - 2 * len(issues)), "issues": issues, "lang": lang,
                          "segments": len(segs), "files": [str(out / f"{src.stem}.srt"), str(out / f"{src.stem}.txt")],
                          "preview": clean[:600]})


# ---------- общие правила картинок (хозяин: только реализм; чужие лица/бренды нельзя) ----------
REAL = ("Photorealistic, real-world photography look (DSLR, natural light, true materials and textures). "
        "NOT cartoon, NOT illustration, NOT 3D render look, NOT anime. No real or famous people's faces, no recognizable "
        "persons, no third-party brands, logos or trademarks, no watermarks.")


def gen_or_edit(prompt: str, size: str, path: Path, src: Path | None = None) -> bool:
    """Есть фото товара клиента → images/edits (товар остаётся настоящим); нет → генерация."""
    if not src:
        return gen_image(prompt, size, path)
    c = fl().conf()
    k = (ROOT / "config" / "openai.key").read_text().strip()
    with open(src, "rb") as f:
        r = httpx.post("https://api.openai.com/v1/images/edits", headers={"Authorization": f"Bearer {k}"}, timeout=240,
                       data={"model": c.get("img_model", "gpt-image-2.5-flare"), "prompt": prompt[:3500], "size": size,
                             "quality": c.get("img_quality", "medium")},
                       files={"image": (src.name, f.read(), "image/png" if src.suffix.lower() == ".png" else "image/jpeg")})
    if r.status_code != 200:
        fl().log(f"photo edit {r.status_code}: {r.text[:120]}")
        return False
    path.write_bytes(base64.b64decode(r.json()["data"][0]["b64_json"]))
    return True


REAL_CHECK = ("Also check REALISM: it must look like a real photograph (fail if cartoonish, illustrated, plastic CGI, "
              "uncanny faces, warped hands/text, impossible physics) and must not show celebrities, real identifiable people, "
              "or third-party brand logos. ")


def source_images(d: Path) -> list[Path]:
    return [f for f in sorted((d / "source").glob("*")) if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")] \
        if (d / "source").exists() else []


# ---------- фото / картинки ----------
def do_photo(o: dict, d: Path, asker=None, gen=None, looker=None) -> dict:
    a = asker or ask
    gen = gen or gen_or_edit
    looker = looker or look
    brief = f"{o['title']}\n{o['desc']}"
    srcs = source_images(d)
    n = int(ask_json(f"ТЗ: {brief}\nСколько разных изображений нужно сдать (1–6)? JSON: {{\"n\": число}}", asker=a).get("n") or 3) \
        if not srcs else min(len(srcs) * 2, 6)
    n = max(1, min(6, n))
    spec = ask_json(f"ТЗ на фото/картинки: {brief}\nСоставь {n} промптов для генератора (англ., подробно: предмет, сцена, свет, "
                    f"ракурс, фон, формат). {'Товар клиента есть на фото — сохраняй его точный вид, меняй только сцену/фон/свет. ' if srcs else ''}"
                    f"Правило: {REAL} JSON: {{\"size\": \"1024x1024|1536x1024|1024x1536\", \"prompts\": [\"…\"]}}",
                    "story", 2500, asker=a)
    spec = spec if isinstance(spec, dict) else {}
    size = spec.get("size") if spec.get("size") in ("1024x1024", "1536x1024", "1024x1536") else "1024x1024"
    prompts = [p + "\n" + REAL for p in (spec.get("prompts") or [f"Product photo for: {o['title']}"])][:n]
    out = d / "out"
    out.mkdir(parents=True, exist_ok=True)
    res, issues = [], []
    for k, pr in enumerate(prompts):
        p = out / f"photo_{k + 1}.png"
        src = srcs[k % len(srcs)] if srcs else None
        if not gen(pr, size, p, src):
            continue
        r = looker(p, REAL_CHECK + brief, "")
        if r["score"] < 8 and r["issues"]:                         # одна переделка
            if gen(pr + "\nFix: " + "; ".join(r["issues"]), size, p, src):
                r = looker(p, REAL_CHECK + brief, "")
        res.append((p, r))
        issues += [f"{p.name}: {x}" for x in r["issues"][:2]] if r["score"] < 8 else []
    score = min((r["score"] for _, r in res), default=0)
    if res and len(res) < len(prompts):                         # сдать нужно n, вышло меньше — не «готово»
        issues.insert(0, f"сгенерировано {len(res)} из {len(prompts)} картинок")
        score = min(score, 5)
    return save_check(d, {"cat": "photo", "score": score, "issues": issues or ([] if res else ["картинки не сгенерировались"]),
                          "best": str(res[0][0]) if res else "", "files": [str(p) for p, _ in res],
                          "all": {p.name: r for p, r in res}, "from_client_photos": bool(srcs)})


# ---------- видео-реклама: готовые части Альтрона (history_channel.tts, editor.render/qc, video_judge.sheet) ----------
VOICES = {"en": "en-US-AndrewNeural", "ru": "ru-RU-DmitryNeural", "uz": "uz-UZ-SardorNeural"}
VIDEO_CHECK = ("This is a contact sheet of frames (time order) from a vertical promo ad video. " + REAL_CHECK +
               "Subtitles are kinetic captions showing 1–2 words at a time BY DESIGN — do not judge phrase completeness or word order "
               "from single frames; judge only their contrast/legibility against the background. "
               "Check: no black/empty frames, captions readable (contrast) and not cut off, product/theme matches the brief, "
               "visual variety (not the same frame repeated), looks like a professional ad. ")


def video_lang(brief: str) -> str:
    if re.search(r"узбек|uzbek|o'zbek", brief, re.I):
        return "uz"
    return "ru" if len(re.findall(r"[а-яё]", brief, re.I)) > len(re.findall(r"[a-z]", brief, re.I)) else "en"


def do_video_ad(o: dict, d: Path, asker=None, gen=None, looker=None, tts=None, render=None, qc=None, sheet=None) -> dict:
    a = asker or ask
    gen = gen or gen_or_edit
    looker = looker or look
    if tts is None or render is None or qc is None or sheet is None:
        import editor
        import history_channel as hc
        import video_judge as vj
        tts = tts or (lambda text, lang, path: hc.tts(text, VOICES[lang], "+5%", path))
        render = render or (lambda shots, voice, words, out, title: editor.render(shots, voice, words, out, fmt="9:16",
                                                                                   mood="upbeat", title=title, transition="mixed"))
        qc = qc or editor.qc
        sheet = sheet or vj.sheet
    brief = f"{o['title']}\n{o['desc']}"
    lang = video_lang(brief)
    srcs = source_images(d)
    plan = ask_json(f"ТЗ на рекламный ролик (Reels/Shorts/TikTok, 9:16): {brief}\nЯзык озвучки: {lang}.\n"
                    "Сделай план ролика 20–30 секунд: цепляющая первая фраза (крючок), польза, призыв к действию. "
                    "Без выдуманных цен, скидок, отзывов и фактов о клиенте — где нужно, общие слова. "
                    f"5 сцен; для каждой — промпт картинки (англ.). {'Товар клиента есть на фото — сцены строятся вокруг него. ' if srcs else ''}"
                    f"Правило картинок: {REAL}\n"
                    'JSON: {"title": "заголовок на экране (до 5 слов)", "voice": "текст диктора 50–75 слов", "scenes": ["prompt", …]}',
                    "story", 3000, asker=a)
    plan = plan if isinstance(plan, dict) else {}
    if not plan.get("voice") or not plan.get("scenes"):
        return save_check(d, {"cat": "video_ad", "score": 0, "issues": ["мозг не составил план ролика"], "files": []})
    out = d / "out"
    (out / "frames").mkdir(parents=True, exist_ok=True)
    voice = out / "voice.mp3"
    words = tts(plan["voice"], lang, voice) or []
    imgs = []
    for k, pr in enumerate(plan["scenes"][:6]):
        p = out / "frames" / f"scene_{k + 1}.png"
        if gen(pr + "\n" + REAL + "\nVertical 9:16 composition, subject centered, space for subtitles at bottom third.",
               "1024x1536", p, srcs[k % len(srcs)] if srcs else None):
            imgs.append(p)
    if not imgs or not voice.exists():
        return save_check(d, {"cat": "video_ad", "score": 0, "issues": ["нет картинок или озвучки"], "files": []})
    total = max(1.0, words[-1]["e"] + 0.6) if words else 25.0
    shots = [{"img": str(p), "d": round(total / len(imgs), 2)} for p in imgs]
    r = render(shots, voice, words, out, plan.get("title", ""))
    video = Path(r["video"])
    q = qc(video, total)
    issues = list(q.get("problems") or [])
    sh = sheet(video, out / "sheet.jpg")
    v = looker(sh, VIDEO_CHECK + brief, "")
    issues += v["issues"]
    score = max(0, min(10, v["score"] - 2 * len(q.get("problems") or [])))
    return save_check(d, {"cat": "video_ad", "score": score, "issues": issues, "best": str(sh), "video": str(video),
                          "files": [str(video), str(r.get("thumb", ""))], "qc": q, "lang": lang,
                          "preview": f"{plan.get('title', '')}\n{plan['voice']}"})


# ---------- мелкая правка HTML/CSS (горячие заказы) ----------
def do_html_fix(o: dict, d: Path, asker=None) -> dict:
    """Нужны файлы клиента в source/ (.html/.css). Правка по заданию → out/, проверка: разметка, телефон, JS, смысл правки."""
    a = asker or ask
    src = [f for f in sorted((d / "source").glob("*")) if f.suffix.lower() in (".html", ".htm", ".css")] if (d / "source").exists() else []
    if not any(f.suffix.lower() in (".html", ".htm") for f in src):
        return save_check(d, {"cat": "html_fix", "status": "waiting_file", "score": 0,
                              "issues": [f"нужен код клиента: положите .html (и .css) в {d / 'source'}"], "files": []})
    out = d / "out"
    out.mkdir(parents=True, exist_ok=True)
    brief = f"{o['title']}\n{o['desc']}"
    files = []
    for f in src:
        code = f.read_text(encoding="utf-8", errors="replace")
        new = a(f"Task from client: {brief}\nFile {f.name}:\n```\n{code[:30000]}\n```\nApply ONLY the requested change, keep "
                "everything else byte-identical. Return the full file in one code block.", "site", 16000)
        m = re.search(r"```[a-z]*\n(.*?)```", new, re.S)
        (out / f.name).write_text(m.group(1) if m else code, encoding="utf-8")
        files.append(out / f.name)
    import difflib
    diff = "".join("".join(difflib.unified_diff(f.read_text(encoding="utf-8", errors="replace").splitlines(True),   # hunt-c HC17: все файлы,
                                                (out / f.name).read_text(encoding="utf-8").splitlines(True),     # не только первый
                                                f"before/{f.name}", f"after/{f.name}")) for f in src)
    (out / "changes.diff").write_text(diff, encoding="utf-8")
    issues = [] if diff else ["правка не внесена (файл не изменился)"]
    html = next(f for f in files if f.suffix.lower() in (".html", ".htm"))
    if html.name != "index.html":
        (out / "index.html").write_text(html.read_text(encoding="utf-8"), encoding="utf-8")
    try:
        bm = fl().browser_check(out)
        if bm.get("overflow_mobile"):
            issues.append(f"на телефоне шире экрана на {bm['overflow_mobile']} px")
        if bm.get("js_errors"):
            issues.append("ошибки JS: " + bm["js_errors"][0][:80])
    except Exception as e:  # noqa: BLE001
        issues.append(f"браузерная проверка не отработала: {str(e)[:60]}")
    rv = review(brief, diff[:8000], "правка HTML (diff): сделано ли ровно то, что просили, и ничего лишнего", asker=a)
    issues += rv["issues"]
    return save_check(d, {"cat": "html_fix", "score": rv["score"] if diff else 0, "issues": issues,
                          "files": [str(x) for x in files] + [str(out / "changes.diff")], "preview": diff[:800]})


# ---------- монтаж Reels из клипов клиента: склейки под бит, переходы, субтитры по речи, музыка, 9:16 ----------
CATS["reel_edit"] = {"name": "Монтаж Reels из клипов клиента",
    "want": R(r"edit\w* [\w ]{0,25}(reels?|shorts|tiktok|clips?|videos?)|video edit\w*|монтаж\w* (рилс|reels|ролик|видео|клип)|смонтир"),
    "good": R(r"reels|shorts|tiktok|fast[- ]paced|beat|captions?|subtitles?|transitions?|9:16|vertical|рилс|под бит|субтитр"),
    "bad": R(r"after effects template|3d|wedding|свадьб|long[- ]form|documentary|feature film|color grad\w* only|podcast \d+ hours")}


def do_reel_edit(o: dict, d: Path, asker=None, music: Path | None = None, max_len: float = 30.0) -> dict:
    """Клипы клиента из source/ → вертикальный ролик ≤30 с. Склейки на долях такта (librosa), оригинальный звук + музыка
    тише, субтитры по речи (Whisper) жёлтым словом (editor.make_ass), громкость −14 LUFS. Проверка: editor.qc + раскадровка + взгляд."""
    import subprocess
    import editor as E
    clips = [f for f in sorted((d / "source").glob("*")) if f.suffix.lower() in MEDIA - {".mp3", ".m4a", ".wav", ".ogg", ".aac", ".flac"}] \
        if (d / "source").exists() else []
    if not clips:
        return save_check(d, {"cat": "reel_edit", "status": "waiting_file", "score": 0,
                              "issues": [f"нужны клипы клиента: положите видео в {d / 'source'}"], "files": []})
    out = d / "out"
    tmp = out / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    music = music or E.pick_music("epic", max_len) or E.pick_music("", max_len)
    import librosa
    y, sr = librosa.load(str(music), sr=22050, mono=True, offset=E._music_start(music), duration=max_len + 5)
    tempo, beats = librosa.beat.beat_track(y=y, sr=sr, units="time")
    beats = [float(b) for b in beats if b <= max_len]
    step = 2 if float(tempo if not hasattr(tempo, "__len__") else tempo[0]) > 110 else 1        # быстрый трек — склейка раз в 2 доли
    cuts = [0.0] + beats[step::step]
    cuts = [c for c in cuts if c <= max_len]
    durs = [round(b - a, 3) for a, b in zip(cuts, cuts[1:]) if b - a >= 0.35][:40]
    W, H = E.SIZES["9:16"]
    pos = {c: 0.8 for c in clips}
    segs = []
    for k, dd in enumerate(durs):                      # по кругу по клипам, внутри клипа — дальше по времени
        c = clips[k % len(clips)]
        cd = E.duration(c)
        if pos[c] + dd > cd - 0.2:
            pos[c] = 0.8
        sp = tmp / f"seg_{k:03d}.mp4"
        subprocess.run([E.FF, "-nostdin", "-v", "error", "-y", "-ss", f"{pos[c]:.3f}", "-i", str(c), "-t", f"{dd:.3f}",
                        "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={E.FPS},format=yuv420p",
                        "-af", "aresample=48000,aformat=channel_layouts=stereo", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        "-c:a", "aac", "-b:a", "160k", "-shortest", str(sp)], capture_output=True, timeout=300)
        if not sp.exists():                            # у клипа нет звука — добавим тишину
            subprocess.run([E.FF, "-nostdin", "-v", "error", "-y", "-ss", f"{pos[c]:.3f}", "-i", str(c), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                            "-t", f"{dd:.3f}", "-map", "0:v", "-map", "1:a", "-vf",
                            f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={E.FPS},format=yuv420p",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", str(sp)], capture_output=True, timeout=300)
        pos[c] += dd + 1.5
        segs.append(sp)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in segs), encoding="utf-8")
    cut = tmp / "cut.mp4"
    subprocess.run([E.FF, "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(cut)], capture_output=True, timeout=300)
    total = E.duration(cut)
    # субтитры по речи клипов
    words = []
    try:
        import shorts
        res = shorts.transcribe(cut, tmp, "auto")
        for sg in res.get("segs") or res.get("segments") or []:
            words += [{"w": w["w"], "s": w["s"], "e": w["e"]} for w in sg.get("words") or []]
    except Exception as e:  # noqa: BLE001
        fl().log(f"reel_edit asr: {str(e)[:100]}")
    ass = E.make_ass(words, tmp / "subs.ass", (W, H)) if words else None
    final = out / "reel.mp4"
    vf = f"ass={ass}" if ass else "null"
    m0 = E._music_start(music)
    mix = tmp / "mix.m4a"                              # 1-й проход: звук (клипы + музыка тише + −14 LUFS)
    subprocess.run([E.FF, "-nostdin", "-v", "error", "-y", "-i", str(cut), "-i", str(music), "-filter_complex",
                    f"[1:a]atrim=start={m0:.2f}:duration={total:.2f},asetpts=PTS-STARTPTS,volume={0.35 if words else 0.9},"
                    f"afade=t=out:st={max(0, total - 1.2):.2f}:d=1.2[m];[0:a][m]amix=inputs=2:duration=first:normalize=0,"
                    f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]", "-map", "[a]", "-c:a", "aac", "-b:a", "192k", str(mix)],
                   capture_output=True, timeout=600)
    subprocess.run([E.FF, "-nostdin", "-v", "error", "-y", "-i", str(cut), "-i", str(mix), "-vf", vf if ass else "null",
                    "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-c:a", "copy",
                    "-shortest", "-movflags", "+faststart", str(final)], capture_output=True, timeout=900)
    if not final.exists():
        return save_check(d, {"cat": "reel_edit", "score": 0, "issues": ["ffmpeg не собрал ролик"], "files": []})
    q = E.qc(final, total)
    import video_judge as vj
    sh = vj.sheet(final, out / "sheet.jpg")
    v = look(sh, "This is a contact sheet of a fast-paced vertical Reel cut from the client's own clips. Captions show 1–2 words "
                 "at a time by design. Check: no black/frozen frames, clean vertical framing (subject not cut off badly), "
                 "captions readable and not covering faces, visual rhythm/variety. Brief: " + f"{o['title']} {o['desc']}"[:1200], "")
    issues = list(q.get("problems") or []) + v["issues"]
    if not words:
        issues.append("в клипах нет речи — субтитры не добавлены")
    return save_check(d, {"cat": "reel_edit", "score": max(0, min(10, v["score"] - 2 * len(q.get("problems") or []))), "issues": issues,
                          "video": str(final), "best": str(sh), "files": [str(final)], "qc": q,
                          "cuts": len(segs), "tempo": round(float(tempo if not hasattr(tempo, "__len__") else tempo[0])),
                          "music": music.name, "credit": E.MUSIC_CREDIT, "preview": f"{len(segs)} склеек под бит, {total:.1f} с"})


EXEC = {"text": do_text, "translate": do_translate, "design": do_design, "transcribe": do_transcribe,
        "photo": do_photo, "video_ad": do_video_ad, "html_fix": do_html_fix, "reel_edit": do_reel_edit}


# ---------- тест без сети ----------
def selftest() -> bool:
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    try:
        assert classify({"title": "Перевести статью на английский", "desc": "с русского"})[0] == "translate"
        assert classify({"title": "Логотип для кофейни", "desc": ""})[0] == "design"
        assert classify({"title": "Субтитры к видео на YouTube", "desc": ""})[0] == "transcribe"
        assert classify({"title": "Бизнес-план кафе", "desc": ""})[0] == "text"
        assert classify({"title": "Лендинг для школы", "desc": "с нуля"})[0] == "site"
        assert classify({"title": "Написать дипломную работу", "desc": "текст"})[1] < 4

        def fake(prompt, chain="story", max_tokens=0):
            p = prompt if isinstance(prompt, str) else json.dumps(prompt, ensure_ascii=False)
            if "JSON: {\"score\"" in p:
                return '{"score": 9, "issues": []}'
            if "Выпиши до 30" in p:
                return '{"Самарканд": "Samarkand"}'
            if "Сверь перевод" in p:
                return '{"ok": true, "issues": []}'
            if "Переведи" in p:
                return "Samarkand is an ancient city.\n\nIt is beautiful."
            if "презентац" in p and "JSON" in p:
                return '[{"title": "Идея", "bullets": ["a", "b"]}, {"title": "Рынок", "bullets": ["c"]}]'
            if "prompt" in p and "JSON" in p:
                return '{"prompt": "clean banner", "text": "Кофе"}'
            return "# Заголовок\n\nТекст **важный**.\n\n- пункт"
        d = tmp / "t"
        r = do_text({"title": "Статья про кофе", "desc": "1000 знаков"}, d, asker=fake)
        assert r["score"] == 9 and Path(r["files"][0]).exists(), r
        r = do_text({"title": "Презентация для инвестора", "desc": "10 слайдов"}, tmp / "p", asker=fake)
        assert Path(r["files"][0]).suffix == ".pptx" and Path(r["files"][0]).exists()
        d = tmp / "tr"
        assert do_translate({"title": "Перевод на английский", "desc": ""}, d, asker=fake)["status"] == "waiting_file"
        (d / "source").mkdir(parents=True)
        (d / "source" / "a.txt").write_text("Самарканд — древний город.\n\nОн красив.", encoding="utf-8")
        r = do_translate({"title": "Перевод на английский", "desc": ""}, d, asker=fake)
        assert r["lang"] == "ru→en" and r["score"] == 10 and Path(r["files"][0]).exists(), r
        assert glossary_misses("Самарканд", "Bukhara", {"Самарканд": "Samarkand"})

        def gen(prompt, size, path):
            from PIL import Image
            Image.new("RGB", (64, 64), "white").save(path)
            return True
        r = do_design({"title": "Баннер для кофейни", "desc": ""}, tmp / "ds", asker=fake, gen=gen,
                      looker=lambda p, b, t: {"score": 9, "issues": []})
        assert r["score"] == 9 and r["best"].endswith(".png") and r["kind"] == "banner", r
        d = tmp / "ts"
        (d / "source").mkdir(parents=True)
        (d / "source" / "a.mp3").write_bytes(b"x")
        r = do_transcribe({"title": "Транскрибация интервью на русском", "desc": ""}, d, asker=fake,
                          asr=lambda s, l: ({"segs": [{"start": 0, "end": 4, "text": "привет"}, {"start": 5, "end": 9, "text": "мир"}]}, 10))
        assert r["score"] == 10 and "00:00:04,000" in Path(r["files"][0]).read_text(encoding="utf-8"), r
        assert classify({"title": "Promo video for Instagram Reels", "desc": "AI generated product ad"})[0] == "video_ad"
        assert classify({"title": "AI product photos for Amazon listing", "desc": ""})[0] == "photo"
        assert classify({"title": "UGC actor for TikTok", "desc": "on-camera"})[1] < 4
        assert classify({"title": "Remote Presentation and Document Assistant", "desc": "ongoing basis"})[0] is None
        assert ask_json("x", asker=lambda p, c, t: '{"score": 6, "issues": ["Нет ссылки на источник", "Обре')["score"] == 6
        assert review("b", "w", "t", asker=lambda p, c, t: "nothing")["issues"]
        r = do_photo({"title": "Product photos", "desc": "3 images"}, tmp / "ph", asker=lambda p, c="", t=0: '{"n": 2, "size": "1024x1024", "prompts": ["a", "b"]}',
                     gen=lambda pr, size, path, src=None: gen(pr, size, path), looker=lambda p, b, t: {"score": 9, "issues": []})
        assert r["score"] == 9 and len(r["files"]) == 2 and "NOT cartoon" in REAL, r

        def fake_v(prompt, chain="story", max_tokens=0):
            return '{"title": "Fresh coffee", "voice": "Wake up to fresh coffee.", "scenes": ["cup", "beans"]}'
        vd = tmp / "va"

        def fake_render(shots, voice, words, out, title):
            (out / "final.mp4").write_bytes(b"v")
            return {"video": str(out / "final.mp4"), "thumb": ""}
        r = do_video_ad({"title": "Promo reel for coffee shop", "desc": ""}, vd, asker=fake_v,
                        gen=lambda pr, size, path, src=None: gen(pr, size, path), looker=lambda p, b, t: {"score": 9, "issues": []},
                        tts=lambda text, lang, path: (path.write_bytes(b"a" * 3000), [{"w": "x", "s": 0, "e": 2}])[1],
                        render=fake_render, qc=lambda v, t: {"problems": ["нет звука"]}, sheet=lambda v, o: o)
        assert r["score"] == 7 and "нет звука" in r["issues"] and r["lang"] == "en", r
        return True
    except AssertionError as e:
        print("freelance_exec selftest:", e)
        return False


if __name__ == "__main__":
    print("OK" if selftest() else "FAIL")

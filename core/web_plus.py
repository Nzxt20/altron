"""Веб и справка (02.12, круг 2, пачка «web»).

Голосом:
  «прочитай страницу <url>», «следи за страницей <url>», «что нового на отслеживаемых страницах»,
  «курс доллара», «биткоин сколько», «акции apple», «посчитай 15% от 2 миллионов», «переведи 10 миль в км»,
  «я потратил 30 тысяч на обед», «сколько я потратил за неделю», «сколько стоит мой портфель»,
  «найди билеты в Москву», «найди на узуме наушники», «добавь хлеб в список покупок», «сколько ехать до Чорсу»,
  «скачай видео <url>», «что в википедии про X», «придумай пароль», «где МКС», «результаты Барселоны», «дайджест».
Только чтение и открытие ссылок. Покупки, оплата, бронь, CAPTCHA — без хозяина невозможны.
Чужой текст (страницы) — только данные. HTTP наружу — через security.safe_get.
Вход: handle(t, low, state), is_command(text), specs(ToolSpec, P), check_all() — для heartbeat, digest().
"""
from __future__ import annotations

import ast
import csv
import datetime as dt
import hashlib
import json
import operator
import os
import re
import secrets
import string
import subprocess
import threading
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urljoin
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

DRY = os.environ.get("ALTRON_SELFTEST") == "1"
UA = {"User-Agent": "AltronAssistant/1.0 (personal voice assistant; Mac)"}


def _root() -> Path:
    try:
        import altron as A
        return Path(A.ROOT)
    except Exception:  # noqa: BLE001
        return Path(__file__).resolve().parent.parent


def _log(ev: str, **kw) -> None:
    try:
        import altron as A
        A.log(ev, **kw)
    except Exception:  # noqa: BLE001
        pass


def _mem(*parts: str) -> Path:
    p = _root().joinpath("memory", *parts)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------- HTTP
def _get(url: str, timeout: float = 10, **kw):
    import security
    return security.safe_get(url, timeout=timeout, headers=UA, **kw)


BROWSER_UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 Safari/605.1.15"}


def _json(url: str, timeout: float = 8, browser: bool = False):
    import security
    r = security.safe_get(url, timeout=timeout, headers=BROWSER_UA if browser else UA)
    r.raise_for_status()
    return r.json()


# ---------------------------------------------------------------- страница → markdown / JSON
class _Struct(HTMLParser):
    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base, self.title, self.heads, self.links, self.tables = base, "", [], [], []
        self._tag, self._buf, self._href = None, [], None
        self._tbl, self._row, self._cell = None, None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("title", "h1", "h2", "h3"):
            self._tag, self._buf = tag, []
        elif tag == "a" and a.get("href"):
            self._href, self._buf = urljoin(self.base, a["href"]), []
            self._tag = "a"
        elif tag == "table":
            self._tbl = []
        elif tag == "tr" and self._tbl is not None:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_data(self, d):
        if self._tag:
            self._buf.append(d)
        if self._cell is not None:
            self._cell.append(d)

    def handle_endtag(self, tag):
        if tag == self._tag:
            s = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if tag == "title":
                self.title = s
            elif tag == "a":
                if s and self._href and self._href.startswith("http"):
                    self.links.append({"text": s[:120], "url": self._href})
            elif s:
                self.heads.append({"level": int(tag[1]), "text": s[:200]})
            self._tag = None
        elif tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(re.sub(r"\s+", " ", "".join(self._cell)).strip())
            self._cell = None
        elif tag == "tr" and self._row is not None and self._tbl is not None:
            if self._row:
                self._tbl.append(self._row)
            self._row = None
        elif tag == "table" and self._tbl is not None:
            if self._tbl:
                self.tables.append(self._tbl[:50])
            self._tbl = None


def page_structure(html: str, url: str = "") -> dict:
    p = _Struct(url)
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001
        pass
    seen, links = set(), []
    for l in p.links:
        if l["url"] not in seen:
            seen.add(l["url"])
            links.append(l)
    return {"url": url, "title": p.title, "headings": p.heads[:60], "links": links[:100], "tables": p.tables[:10]}


def page_text(html: str, markdown: bool = True) -> str:
    import trafilatura
    try:
        return trafilatura.extract(html, output_format="markdown" if markdown else "txt",
                                   include_tables=True, include_links=markdown) or ""
    except Exception:  # noqa: BLE001
        return ""


def fetch_html(url: str) -> str:
    r = _get(url, timeout=12)
    if r.status_code != 200:
        raise ValueError(f"сайт ответил {r.status_code}")
    return r.text


def read_page(url: str, as_json: bool = False, brief: bool = True) -> str:
    if DRY:
        return "DRY"
    try:
        html = fetch_html(url)
    except Exception as e:  # noqa: BLE001
        return f"Не смог открыть страницу: {str(e)[:120]}"
    if as_json:
        return json.dumps(page_structure(html, url), ensure_ascii=False)[:6000]
    md = page_text(html)
    if not md:
        return "На странице не нашёл читаемого текста."
    title = page_structure(html, url)["title"]
    f = _mem("web", "pages", hashlib.md5(url.encode()).hexdigest()[:10] + ".md")
    f.write_text(f"# {title}\n{url}\n\n{md}\n", encoding="utf-8")
    body = re.sub(r"[#*_`>\[\]]|\(https?://[^)]*\)", "", md)
    body = re.sub(r"\s+", " ", body).strip()
    return (f"{title}. " if title else "") + (body[:700] if brief else body[:6000]) + f" (полный текст: {f})"


# ---------------------------------------------------------------- слежение за страницами
def _wfile() -> Path:
    return _mem("watch", "watch.json")


def _wload() -> dict:
    try:
        return json.loads(_wfile().read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _wsave(d: dict) -> None:
    _wfile().write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _wnorm(text: str) -> str:
    return "\n".join(l.strip() for l in text.splitlines() if l.strip())


def make_diff(old: str, new: str, limit: int = 8) -> str:
    """Короткий понятный diff: что добавилось и что пропало."""
    a, b = old.splitlines(), new.splitlines()
    sa, sb = set(a), set(b)
    add = [l for l in b if l not in sa]
    rem = [l for l in a if l not in sb]
    out = []
    if add:
        out.append("Появилось: " + " | ".join(x[:140] for x in add[:limit]) + (f" (+ещё {len(add) - limit})" if len(add) > limit else ""))
    if rem:
        out.append("Пропало: " + " | ".join(x[:140] for x in rem[:limit]) + (f" (+ещё {len(rem) - limit})" if len(rem) > limit else ""))
    return "\n".join(out)


def watch_add(url: str) -> str:
    if not re.match(r"https?://", url):
        return "Нужна ссылка вида https://…"
    if DRY:
        return "DRY"
    try:
        txt = _wnorm(page_text(fetch_html(url), markdown=False))
    except Exception as e:  # noqa: BLE001
        return f"Не смог открыть страницу: {str(e)[:100]}"
    if not txt:
        return "На странице нет читаемого текста, следить нечем."
    d = _wload()
    h = hashlib.md5(url.encode()).hexdigest()[:10]
    _mem("watch", h + ".txt").write_text(txt, encoding="utf-8")
    now = dt.datetime.now().isoformat(timespec="minutes")
    d[url] = {"hash": hashlib.md5(txt.encode()).hexdigest(), "file": h + ".txt", "added": now, "checked": now}
    _wsave(d)
    return "Слежу за страницей. Скажу, если она изменится."


def watch_remove(url: str) -> str:
    d = _wload()
    hit = [u for u in d if url in u or u in url]
    for u in hit:
        d.pop(u)
    _wsave(d)
    return "Больше не слежу." if hit else "Такой страницы нет в списке."


def watch_list() -> str:
    d = _wload()
    return ("Слежу за: " + "; ".join(d)) if d else "Ни за какими страницами не слежу."


def _notify(text: str) -> None:
    if DRY:
        return
    try:
        import mac_control
        mac_control.osa_args('on run argv\ndisplay notification (item 1 of argv) with title "Альтрон"\nend run', text[:200])
    except Exception:  # noqa: BLE001
        pass


def check_all(notify: bool = True) -> str:
    """Проверить все отслеживаемые страницы. Для периодического вызова (heartbeat): web_plus.check_all()."""
    d = _wload()
    if not d:
        return "Нет отслеживаемых страниц."
    if DRY:
        return "DRY"
    res = []
    failed = 0      # 21.12 nb110: неоткрывшиеся страницы — не «без изменений»
    for url, w in list(d.items()):
        try:
            new = _wnorm(page_text(fetch_html(url), markdown=False))
        except Exception:  # noqa: BLE001
            failed += 1
            continue
        if not new:
            failed += 1
            continue
        w["checked"] = dt.datetime.now().isoformat(timespec="minutes")
        h = hashlib.md5(new.encode()).hexdigest()
        if h != w["hash"]:
            f = _mem("watch", w["file"])
            old = f.read_text(encoding="utf-8") if f.exists() else ""
            diff = make_diff(old, new) or "Текст изменился."
            f.write_text(new, encoding="utf-8")
            w["hash"] = h
            msg = f"Страница изменилась: {url[:80]}\n{diff}"
            res.append(msg)
            if notify:
                _notify(msg)
    _wsave(d)
    if failed and failed >= len(d):
        return "Отслеживаемые страницы сейчас не открываются — проверить не смог."
    tail = f"\n\nНе открылось страниц: {failed} из {len(d)}." if failed else ""
    return ("\n\n".join(res) if res else "Отслеживаемые страницы без изменений.") + tail


# ---------------------------------------------------------------- Википедия
def wiki(topic: str, lang: str = "ru") -> str:
    topic = topic.strip(" ?!.,")
    if not topic:
        return "Скажите, что искать."
    if DRY:
        return "DRY"
    for lg in ([lang] if lang != "ru" else ["ru", "en"]):
        try:
            sr = _json(f"https://{lg}.wikipedia.org/w/api.php?action=opensearch&limit=1&format=json&search={quote(topic)}")
            if not sr[1]:
                continue
            title = sr[1][0]
            s = _json(f"https://{lg}.wikipedia.org/api/rest_v1/page/summary/{quote(title.replace(' ', '_'))}")
            ex = s.get("extract") or ""
            if ex:
                return f"Википедия ({lg}), «{title}»: {ex[:700]}"
        except Exception:  # noqa: BLE001
            continue
    return "В Википедии ничего не нашёл."


# ---------------------------------------------------------------- курсы, котировки
CCY = {"доллар": "USD", "бакс": "USD", "евро": "EUR", "рубл": "RUB", "юан": "CNY", "тенге": "KZT",
       "фунт": "GBP", "лир": "TRY", "иен": "JPY", "йен": "JPY", "дирхам": "AED", "сом": "KGS"}
CCY_NAME = {"USD": "доллар", "EUR": "евро", "RUB": "рубль", "CNY": "юань", "KZT": "тенге", "GBP": "фунт", "TRY": "лира",
            "JPY": "иена", "AED": "дирхам", "KGS": "сом"}


def cbu_rates() -> dict[str, float]:
    """сум за 1 единицу валюты (ЦБ Узбекистана)."""
    j = _json("https://cbu.uz/ru/arkhiv-kursov-valyut/json/")
    out = {}
    for r in j:
        try:
            out[r["Ccy"]] = float(r["Rate"]) / float(r.get("Nominal") or 1)
        except (KeyError, ValueError):
            pass
    return out


def _ccy_of(word: str) -> str | None:
    w = word.lower()
    if w.startswith("сум") or w == "uzs":
        return "UZS"
    for k, v in CCY.items():
        if w.startswith(k):
            return v
    return w.upper() if w.upper() in CCY_NAME else None


def rate_text(codes: list[str]) -> str:
    if DRY:
        return "DRY"
    try:
        r = cbu_rates()
    except Exception as e:  # noqa: BLE001
        return f"Курсы ЦБ Узбекистана недоступны: {str(e)[:80]}"
    parts = [f"1 {CCY_NAME.get(c, c)} = {r[c]:,.0f} сум".replace(",", " ") for c in codes if c in r]
    return ("По курсу ЦБ Узбекистана: " + "; ".join(parts)) if parts else "Не нашёл такую валюту."


def convert_money(amount: float, a: str, b: str) -> str:
    r = cbu_rates()
    r["UZS"] = 1.0
    if a not in r or b not in r:
        return "Не знаю такую валюту."
    res = amount * r[a] / r[b]
    return f"{amount:g} {CCY_NAME.get(a, a)} = {res:,.2f} {CCY_NAME.get(b, 'сум' if b == 'UZS' else b)} (ЦБ Узбекистана)".replace(",", " ")


CRYPTO = {"биткоин": "bitcoin", "биткойн": "bitcoin", "bitcoin": "bitcoin", "btc": "bitcoin", "эфир": "ethereum",
          "эфириум": "ethereum", "ethereum": "ethereum", "eth": "ethereum", "тон": "the-open-network", "toncoin": "the-open-network",
          "солана": "solana", "solana": "solana", "догикоин": "dogecoin", "doge": "dogecoin", "бнб": "binancecoin", "xrp": "ripple",
          "рипл": "ripple", "лайткоин": "litecoin"}


def crypto_price(name: str) -> str:
    cid = CRYPTO.get(name.lower().strip())
    if not cid:
        return "Эту монету не знаю."
    if DRY:
        return "DRY"
    try:
        j = _json(f"https://api.coingecko.com/api/v3/simple/price?ids={cid}&vs_currencies=usd&include_24hr_change=true")[cid]
        return f"{cid}: {j['usd']:,.2f} долларов, за сутки {j.get('usd_24h_change', 0):+.1f}%.".replace(",", " ")
    except Exception as e:  # noqa: BLE001
        return f"Цена недоступна: {str(e)[:80]}"


def _quote(t: str) -> tuple[float, float, str] | None:
    """(цена, закрытие вчера, валюта) — Yahoo chart JSON без ключа; запасной путь Stooq csv."""
    sym = t.strip().upper()
    try:
        m = _json(f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(sym)}?range=1d&interval=1d")["chart"]["result"][0]["meta"]
        return float(m["regularMarketPrice"]), float(m.get("chartPreviousClose") or m["regularMarketPrice"]), m.get("currency", "")
    except Exception:  # noqa: BLE001
        pass
    try:
        s2 = sym.lower() if "." in sym else sym.lower() + ".us"
        row = list(csv.DictReader(_get(f"https://stooq.com/q/l/?s={s2}&f=sd2t2ohlcv&h&e=csv").text.splitlines()))[0]
        return float(row["Close"]), float(row["Open"]), "USD"
    except Exception:  # noqa: BLE001
        return None


def stock_price(ticker: str) -> str:
    """Котировка без ключа (Yahoo, запасной Stooq)."""
    if DRY:
        return "DRY"
    q = _quote(ticker)
    if not q:
        return f"Котировку {ticker.upper()} получить не смог."
    c, prev, cur = q
    return f"{ticker.upper()}: {c:g} {cur}, к прошлому закрытию {(c - prev) / prev * 100:+.1f}%."


def portfolio_value() -> str:
    """memory/finance/portfolio.json: {"AAPL": 3, "bitcoin": 0.1}. Только подсчёт, сделок нет."""
    f = _mem("finance", "portfolio.json")
    if not f.exists():
        return "Портфель пуст: скажите «в портфеле 3 акции apple» или заполните memory/finance/portfolio.json."
    if DRY:
        return "DRY"
    pf = json.loads(f.read_text(encoding="utf-8"))
    total, lines = 0.0, []
    for k, q in pf.items():
        v = None
        if k.lower() in CRYPTO or k.lower() in CRYPTO.values():
            cid = CRYPTO.get(k.lower(), k.lower())
            try:
                v = _json(f"https://api.coingecko.com/api/v3/simple/price?ids={cid}&vs_currencies=usd")[cid]["usd"]
            except Exception:  # noqa: BLE001
                pass
        else:
            qq = _quote(k)
            v = qq[0] if qq else None
        if v is None:
            lines.append(f"{k}: цена недоступна")
            continue
        total += v * q
        lines.append(f"{k} {q:g} шт = {v * q:,.0f} $")
    return ("Портфель: " + "; ".join(lines) + f". Итого {total:,.0f} долларов.").replace(",", " ")


STOCK_NAME = {"apple": "AAPL", "эппл": "AAPL", "эпл": "AAPL", "tesla": "TSLA", "тесла": "TSLA", "теслы": "TSLA", "google": "GOOGL",
              "гугл": "GOOGL", "гугла": "GOOGL", "alphabet": "GOOGL", "microsoft": "MSFT", "майкрософт": "MSFT", "nvidia": "NVDA",
              "нвидиа": "NVDA", "нвидия": "NVDA", "amazon": "AMZN", "амазон": "AMZN", "амазона": "AMZN", "meta": "META",
              "netflix": "NFLX", "нетфликс": "NFLX", "intel": "INTC", "amd": "AMD", "samsung": "005930.KS"}


def portfolio_set(k: str, qty: float) -> str:
    f = _mem("finance", "portfolio.json")
    pf = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    pf[k] = qty
    f.write_text(json.dumps(pf, ensure_ascii=False, indent=1), encoding="utf-8")
    return f"Записал в портфель: {k} — {qty:g}."


# ---------------------------------------------------------------- калькулятор, единицы, пароль
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos}


def safe_eval(expr: str) -> float:
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and (abs(b) > 100 or abs(a) > 1e9):
                raise ValueError("слишком большая степень")
            return _OPS[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("недопустимое выражение")
    return ev(ast.parse(expr.strip(), mode="eval"))


SCALE = {"миллиард": 10 ** 9, "млрд": 10 ** 9, "миллион": 10 ** 6, "млн": 10 ** 6, "тысяч": 1000, "тыс": 1000, "к": 1000}
WORDS = {"ноль": 0, "один": 1, "одну": 1, "одна": 1, "два": 2, "две": 2, "три": 3, "четыре": 4, "пять": 5, "шесть": 6, "семь": 7,
         "восемь": 8, "девять": 9, "десять": 10, "одиннадцать": 11, "двенадцать": 12, "тринадцать": 13, "четырнадцать": 14,
         "пятнадцать": 15, "шестнадцать": 16, "семнадцать": 17, "восемнадцать": 18, "девятнадцать": 19,
         "двадцать": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50, "шестьдесят": 60,
         "семьдесят": 70, "восемьдесят": 80, "девяносто": 90, "сто": 100, "двести": 200, "триста": 300, "четыреста": 400,
         "пятьсот": 500, "шестьсот": 600, "семьсот": 700, "восемьсот": 800, "девятьсот": 900}


def _words_to_digits(s: str) -> str:
    """«сто двадцать пять» → 125 (20.12: раньше «сто двадцать» давало «100 20» → 10020), «восемь,» → «8,»."""
    toks, out, i = s.split(), [], 0

    def val(tok: str):
        w = tok.rstrip(".,!?;:")
        return (WORDS[w], tok[len(w):]) if w in WORDS else None

    while i < len(toks):
        v = val(toks[i])
        if not v:
            out.append(toks[i])
            i += 1
            continue
        num, tail = v
        i += 1
        while not tail and i < len(toks):      # сотни → десятки → единицы, пока разряд убывает
            nx = val(toks[i])
            last = num % 100 if num % 100 else num
            if not nx or nx[0] == 0 or not ((last >= 100 and nx[0] < 100) or (20 <= last < 100 and last % 10 == 0 and nx[0] < 10)):
                break
            num += nx[0]
            tail = nx[1]
            i += 1
        out.append(str(num) + tail)
    # 21.12 r3: «полтора миллиона» → 1 000 000, «три с половиной миллиона» → 3
    res = re.sub(r"\bполтор[аы]\b", "1.5", " ".join(out))
    return re.sub(r"(\d+)\s+с\s+половин\w*", r"\1.5", res)


def parse_amount(s: str) -> float | None:
    """«50 тысяч», «2 миллиона», «30к», «1,5 млн», «двадцать пять тысяч»."""
    s = _words_to_digits(s.lower().replace(" ", " "))
    m = re.search(r"(\d[\d ]*(?:[.,]\d+)?)\s*(миллиард\w*|млрд|миллион\w*|млн|тысяч\w*|тыс\b\.?|к\b)?", s)
    if not m:
        m2 = re.search(r"\b(тысяч\w*|миллион\w*)", s)
        return (1000 if m2 and m2.group(1).startswith("тыс") else 1_000_000) if m2 else None
    num = float(m.group(1).replace(" ", "").replace(",", "."))
    sc = m.group(2) or ""
    for k, v in SCALE.items():
        if sc.startswith(k):
            num *= v
            break
    return num


def _fmt(x: float) -> str:
    if abs(x - round(x)) < 1e-9:
        return f"{round(x):,}".replace(",", " ")
    return f"{x:,.4f}".rstrip("0").rstrip(".").replace(",", " ")


CALC_FAIL = ("Не смог посчитать.", "Не понял выражение.")
_CCY = re.compile(r"(доллар|бакс|евро|рубл|\$|€|₽|\b(usd|eur|rub)\b).{0,40}\b(в|на)\s+сум|\bсум\w*\s+(в|на)\s+(доллар|евро|рубл)"
                  r"|(доллар|бакс|евро|рубл|dollar|\$)\w*.{0,25}\b(сколько|necha|qancha)\s+(в\s+)?(сум|so'?m)", re.I)   # 21.12 аудит #78


def calc_text(text: str) -> str:
    """20.12: «семь умножить на восемь, ответь одним коротким предложением» → хвост ломал счёт («Не смог посчитать»).
    Сначала вся фраза; не вышло — по частям до запятой / «и скажи…», первая посчитанная часть — ответ."""
    if _CCY.search(text):            # 21.12: «сто долларов в сумах» — это курс валют, а не пример (отвечал «100»)
        try:
            import life
            low = re.sub(r"(?<![\d\s])\s*\b(миллион\w*|тысяч\w*)", r" 1 \1", " " + _words_to_digits(re.sub(r"бакс\w*", "долларов", text.lower())))
            low = re.sub(r"(?<=\d)\s+1\s+(?=миллион|тысяч)", " ", low)
            c = life._convert(low)
            if c:                      # вслух: «долларов», а не «USD»
                for code, w in (("USD", "долларов"), ("EUR", "евро"), ("RUB", "рублей")):
                    c = c.replace(f" {code}", f" {w}")
                c = c.replace(": 1 долларов", ": 1 доллар").replace(": 1 рублей", ": 1 рубль")
                return c
        except Exception:  # noqa: BLE001
            pass
    r = _calc_one(text)
    if r not in CALC_FAIL:
        return r
    for part in re.split(r"[,;!?]\s+|\.\s+(?=\D)|\s+(?:и\s+)?(?:ответь|скажи|только|коротко|одним|кратко)\b", text.strip()):
        if part and part != text and re.search(r"\d|[а-яё]{3}", part, re.I):
            r2 = _calc_one(part)
            if r2 not in CALC_FAIL:
                return r2
    return r


_CALC_OK = set("сколько будет будут посчитай посчитать подсчитай вычисли реши реши-ка решить равно равен равна чему это а ну и альтрон пожалуйста скажи получится выйдет ответь одним одно коротко кратко только число числом итого мне быстро ка e".split())

def _calc_one(text: str) -> str:
    s = _words_to_digits(text.lower().replace(",", "."))
    s = re.sub(r"(\d+)\s*/\s*(\d+)\s+от\s+", r"\1/\2*", s)   # 21.12 opt №84: «3/4 от 100» → 3/4*100
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|процент\w*)\s*от\s*(.+)", s)
    if m:
        base = parse_amount(m.group(2).replace(".", ","))
        if base is None:
            return "Не понял, от чего считать."
        return _fmt(float(m.group(1)) / 100 * base)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*(миллиард\w*|млрд|миллион\w*|млн|тысяч\w*)",
               lambda x: f"({x.group(1)}*{next(v for k, v in SCALE.items() if x.group(2).startswith(k))})", s)
    # 21.12 r3-bugs: «2 в десятой» → «2» (слово выкидывалось). Порядковые и «в 10 степени» → **N
    # 21.12 opt: «в шестнадцатой» ловилось как «шест…» → 2**6 («2 в 16-й минус 36» = «28» вместо 65 500), «пятнадцатой» → 5,
    # «семнадцатой» выпадало вовсе. Теперь длинные основы первыми; «степень», которую не поняли, — не считаем (ответит мозг).
    _ord = {"одиннадцат": 11, "двенадцат": 12, "тринадцат": 13, "четырнадцат": 14, "пятнадцат": 15, "шестнадцат": 16,
            "семнадцат": 17, "восемнадцат": 18, "девятнадцат": 19, "двадцат": 20, "тридцат": 30, "сорок": 40, "пятидесят": 50,
            "сот": 100, "втор": 2, "трет": 3, "четв": 4, "пят": 5, "шест": 6, "седьм": 7, "восьм": 8, "девят": 9, "десят": 10}
    _ord_rx = "|".join(sorted(_ord, key=len, reverse=True))
    s = re.sub(rf"(?<=\d)\s+во?\s+({_ord_rx})\w*(\s+степен\w*)?", lambda x: "**" + str(_ord[x.group(1)]), s)
    s = re.sub(r"(?<=\d)\s+во?\s+(\d+)(?:-?[йоу]\w*)?\s+степен\w*", r"**\1", s)
    if re.search(r"\bво?\s+(?!степен)[а-яё]+\s+степен", s):   # «в <непонятом порядковом> степени»
        return "Не понял выражение."
    # 21.12 r3: «корень из 144» → 144 (слово выкидывалось)
    s = re.sub(r"(?:кубическ\w*\s+корень|корень\s+кубическ\w*)\s+(?:из\s+)?(\d+(?:\.\d+)?)", r"(\1)**(1/3)", s)
    s = re.sub(r"(?:квадратн\w*\s+)?корень\s+(?:квадратн\w*\s+)?(?:из\s+)?(\d+(?:\.\d+)?)", r"(\1)**0.5", s)
    for a, b in (("умножить на", "*"), ("умножь на", "*"), ("разделить на", "/"), ("поделить на", "/"), ("делить на", "/"),
                 ("плюс", "+"), ("минус", "-"), ("в степени", "**"), ("в квадрате", "**2"), ("в кубе", "**3"),
                 (" на ", "*"), (" х ", "*"), (" x ", "*"), ("×", "*"), ("÷", "/"), ("^", "**")):
        s = s.replace(a, b)
    # 21.12 opt №84: буквы раньше просто вырезались и цифры склеивались («у пети 5 яблок он отдал 2» → «52»,
    # «3 кг мяса» → «3», «2 часа 30 минут плюс 45» → «275»). Осталось слово, кроме служебных, — это не пример: ответит мозг.
    left = [w for w in re.findall(r"[а-яёa-z]+", s) if w not in _CALC_OK]
    if left or re.search(r"\d\s*:\s*\d", text):   # «12:30» — время, а не 1230
        return "Не понял выражение."
    s = re.sub(r"[^\d+\-*/().\s]", " ", s)
    s = re.sub(r"\s+", "", s)
    if not re.search(r"\d", s):
        return "Не понял выражение."
    try:
        return _fmt(safe_eval(s))
    except ZeroDivisionError:
        return "На ноль делить нельзя."
    except Exception:  # noqa: BLE001
        return "Не смог посчитать."


UNITS = {
    "длина": {"мм": 0.001, "см": 0.01, "м": 1, "км": 1000, "дюйм": 0.0254, "фут": 0.3048, "ярд": 0.9144, "миля": 1609.344},
    "масса": {"г": 0.001, "кг": 1, "т": 1000, "унция": 0.0283495, "фунт": 0.453592, "пуд": 16.38},
    "объём": {"мл": 0.001, "л": 1, "галлон": 3.78541, "пинта": 0.473176, "стакан": 0.25, "ложка": 0.015},
    "площадь": {"м2": 1, "га": 10000, "км2": 1e6, "сотка": 100, "акр": 4046.86},
    "время": {"сек": 1, "мин": 60, "час": 3600, "сутки": 86400, "день": 86400, "неделя": 604800},
}
UNIT_ALIAS = [("миль", "миля"), ("мил", "миля"), ("километр", "км"), ("км", "км"), ("сантиметр", "см"), ("миллиметр", "мм"),
              ("метр", "м"), ("дюйм", "дюйм"), ("фут", "фут"), ("ярд", "ярд"), ("килограмм", "кг"), ("кг", "кг"), ("грамм", "г"), ("тонн", "т"),
              ("унци", "унция"), ("фунт", "фунт"), ("пуд", "пуд"), ("миллилитр", "мл"), ("литр", "л"), ("галлон", "галлон"), ("пинт", "пинта"),
              ("стакан", "стакан"), ("ложк", "ложка"), ("гектар", "га"), ("соток", "сотка"), ("сотк", "сотка"), ("акр", "акр"),
              ("секунд", "сек"), ("минут", "мин"), ("час", "час"), ("сут", "сутки"), ("дн", "день"), ("недел", "неделя"),
              ("мм", "мм"), ("см", "см"), ("м", "м"), ("г", "г"), ("т", "т"), ("л", "л"), ("мл", "мл"), ("га", "га")]


def _unit(w: str) -> str | None:
    w = w.lower().strip(".")
    for k, v in sorted(UNIT_ALIAS + [("дня", "день"), ("дней", "день"), ("день", "день"), ("дни", "день")], key=lambda kv: -len(kv[0])):   # 21.12 nb104: «миллиметр» раньше «мил»
        if w == k or (len(k) > 2 and w.startswith(k)):
            return v
    return None


UNIT_FORMS = {"мм": ("миллиметр", "миллиметра", "миллиметров"), "см": ("сантиметр", "сантиметра", "сантиметров"), "м": ("метр", "метра", "метров"),
              "км": ("километр", "километра", "километров"), "дюйм": ("дюйм", "дюйма", "дюймов"), "фут": ("фут", "фута", "футов"),
              "ярд": ("ярд", "ярда", "ярдов"), "миля": ("миля", "мили", "миль"), "г": ("грамм", "грамма", "граммов"),
              "кг": ("килограмм", "килограмма", "килограммов"), "т": ("тонна", "тонны", "тонн"), "унция": ("унция", "унции", "унций"),
              "фунт": ("фунт", "фунта", "фунтов"), "пуд": ("пуд", "пуда", "пудов"), "мл": ("миллилитр", "миллилитра", "миллилитров"),
              "л": ("литр", "литра", "литров"), "галлон": ("галлон", "галлона", "галлонов"), "пинта": ("пинта", "пинты", "пинт"),
              "стакан": ("стакан", "стакана", "стаканов"), "ложка": ("ложка", "ложки", "ложек"), "га": ("гектар", "гектара", "гектаров"),
              "сотка": ("сотка", "сотки", "соток"), "акр": ("акр", "акра", "акров"), "сек": ("секунда", "секунды", "секунд"),
              "мин": ("минута", "минуты", "минут"), "час": ("час", "часа", "часов"), "сутки": ("сутки", "суток", "суток"),
              "день": ("день", "дня", "дней"), "неделя": ("неделя", "недели", "недель")}


def _unum(x: float) -> str:
    """21.12 nb104: число для ответа — запятая, 2 знака (мелкие — 3 значащие), пробел в тысячах."""
    if abs(x - round(x)) < 1e-9:
        return f"{round(x):,}".replace(",", " ")
    s = f"{x:,.2f}" if abs(x) >= 0.995 else f"{x:.3g}" if abs(x) >= 1e-4 else f"{x:.10f}"
    if "e" not in s and "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(",", " ").replace(".", ",")


def _uword(x: float, unit: str, said: str) -> str:
    f = UNIT_FORMS.get(unit)
    if not f:
        return said
    import ru_plural
    return f[1] if abs(x - round(x)) >= 1e-9 else ru_plural.word(round(x), *f)   # дробь — «6,21 мили»


def convert_units(amount: float, a: str, b: str) -> str:
    def tk(w: str):
        w = w.lower()
        return "C" if w.startswith(("цельс", "градус")) else "F" if w.startswith("фаренг") else "K" if w.startswith("кельв") else None
    ta, tb = tk(a), tk(b)
    if ta and tb:
        c = amount if ta == "C" else (amount - 32) * 5 / 9 if ta == "F" else amount - 273.15
        r = c if tb == "C" else c * 9 / 5 + 32 if tb == "F" else c + 273.15
        return f"{_unum(amount)} {ta} = {_unum(round(r, 2))} {tb}"
    ua, ub = _unit(a), _unit(b)
    if not ua or not ub:
        return ""
    for d in UNITS.values():
        if ua in d and ub in d:
            r = amount * d[ua] / d[ub]
            return f"{_unum(amount)} {a} = {_unum(r)} {_uword(float(_unum(r).replace(' ', '').replace(',', '.')), ub, b)}"
    return "Эти единицы нельзя перевести друг в друга."


def password(n: int = 16) -> str:
    n = max(8, min(n, 64))
    sym = "!@#$%&*-_"
    al = string.ascii_letters + string.digits + sym
    while True:
        p = "".join(secrets.choice(al) for _ in range(n))
        if any(c.islower() for c in p) and any(c.isupper() for c in p) and any(c.isdigit() for c in p) and any(c in sym for c in p):
            return p


def _clip(text: str) -> None:
    if not DRY:
        try:
            subprocess.run(["pbcopy"], input=text.encode(), check=False, timeout=3)
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------- расходы
CATS = [("такси", r"такси|яндекс go|убер|uber|поездк|бензин|заправк|метро|автобус"),
        ("еда", r"обед|ужин|завтрак|еда|еду|кафе|ресторан|продукт|магазин|кофе|пицц|лагман|плов|базар|доставк"),
        ("связь", r"связь|интернет|телефон|симк|подписк"),
        ("дом", r"аренд|квартир|коммунал|свет|газ|вода|ремонт"),
        ("здоровье", r"аптек|врач|лекарств|спортзал|зал\b|стоматолог"),
        ("одежда", r"одежд|кроссовк|обувь|куртк"),
        ("развлечения", r"кино|игр|концерт|подарок|отдых|билет"),
        ("техника", r"наушник|ноутбук|техник|зарядк")]


def categorize(note: str) -> str:
    n = note.lower()
    for c, rx in CATS:
        if re.search(rx, n):
            return c
    return "прочее"


def _efile() -> Path:
    f = _mem("finance", "expenses.csv")
    if not f.exists():
        f.write_text("date,amount,category,note\n", encoding="utf-8")
    return f


def expense_add(amount: float, note: str, category: str = "", date: dt.date | None = None) -> str:
    cat = category or categorize(note)
    if DRY:
        return f"Записал: {_fmt(amount)} сум, {cat} (тест)."
    # 21.12 nb #86: один источник трат — memory/finance.json (life._finance: валюта, бюджеты, «расходы за неделю»);
    # expenses.csv больше не пишем, только читаем старые записи в expense_report
    import life
    f = life._load("finance.json", {"spend": [], "budgets": {}, "saving": None})
    ts = dt.datetime.combine(date, dt.time(12)).timestamp() if date else dt.datetime.now().timestamp()
    f.setdefault("spend", []).append({"ts": ts, "amount": amount, "cat": cat, "text": note.strip()[:80]})
    life._save("finance.json", f)
    return f"Записал: {_fmt(amount)} сум, {cat}."


def expense_report(period: str = "неделя") -> str:
    today = dt.date.today()
    p = period.lower()
    one_day = False
    if p.startswith("сегодня"):
        since, name = today, "сегодня"
    elif p.startswith("вчера"):
        since, name, one_day = today - dt.timedelta(days=1), "вчера", True
    elif p.startswith("месяц"):
        since, name = today.replace(day=1), "в этом месяце"
    elif p.startswith("год"):
        since, name = today.replace(month=1, day=1), "в этом году"
    else:
        since, name = today - dt.timedelta(days=6), "за неделю"
    tot, by = 0.0, {}
    for r in csv.DictReader(_efile().open(encoding="utf-8")):
        try:
            d = dt.date.fromisoformat(r["date"])
            if d >= since and (not one_day or d == since):
                v = float(r["amount"])
                tot += v
                by[r["category"]] = by.get(r["category"], 0) + v
        except (ValueError, KeyError):
            pass
    try:   # 21.12 nb #86: основное хранилище — finance.json (туда пишет life._finance и expense_add)
        import life
        for x in life._load("finance.json", {}).get("spend", []):
            d = dt.date.fromtimestamp(float(x["ts"]))
            if d >= since and (not one_day or d == since):
                v = float(x["amount"])
                tot += v
                by[x["cat"]] = by.get(x["cat"], 0) + v
    except Exception:  # noqa: BLE001
        pass
    if not tot:
        return f"Трат {name} не записано."
    top = ", ".join(f"{c} {_fmt(v)}" for c, v in sorted(by.items(), key=lambda x: -x[1])[:5])
    return f"Потрачено {name}: {_fmt(tot)} сум. По категориям: {top}."


# ---------------------------------------------------------------- покупки, билеты, маршруты (только открыть ссылку)
SHOPS = {"узум": "https://uzum.uz/ru/search?query={q}", "uzum": "https://uzum.uz/ru/search?query={q}",
         "озон": "https://www.ozon.ru/search/?text={q}", "амазон": "https://www.amazon.com/s?k={q}",
         "букинг": "https://www.booking.com/searchresults.html?ss={q}", "booking": "https://www.booking.com/searchresults.html?ss={q}",
         "яндекс еде": "https://www.google.com/search?q=Яндекс+Еда+{q}", "доставк": "https://www.google.com/search?q=доставка+еды+{q}+" + quote(OWN.city())}


def _open(url: str) -> bool:
    if DRY:
        return True
    try:
        subprocess.run(["open", url], check=False, timeout=5)
        return True
    except Exception:  # noqa: BLE001
        return False


def shop_open(site: str, query: str) -> str:
    key = next((k for k in SHOPS if k in site.lower()), None)
    url = SHOPS[key].format(q=quote(query)) if key else f"https://www.google.com/search?q={quote(query + ' купить ' + OWN.city())}"
    _open(url)
    return f"Открыл поиск «{query}». Оформить и оплатить сможете только вы: без вас не заказываю."


def tickets_open(dest: str, kind: str = "avia") -> str:
    d = dest.strip(" .!?")
    if kind == "hotel":
        _open(f"https://www.booking.com/searchresults.html?ss={quote(d)}")
        what = "отели"
    else:
        _open(f"https://www.google.com/travel/flights?q={quote('Flights to ' + d)}")
        _open(f"https://www.aviasales.ru/search?origin_iata=TAS&destination_name={quote(d)}")
        what = "билеты"
    return f"Открыл {what} до «{d}»: сравните цены. Покупку и бронь делаете сами."


def travel_eta(dest: str, mode: str = "d") -> str:
    """Время в пути через OSRM (media_plus.eta, без пробок); если не вышло — открываю Карты с маршрутом."""
    try:
        import media_plus
        r = media_plus.eta(dest)
        if r:
            _open(f"https://maps.apple.com/?saddr=Current%20Location&daddr={quote(dest.strip(' .!?'))}&dirflg={mode}")
            return r + " Открыл Карты с маршрутом."
    except Exception:  # noqa: BLE001
        pass
    _open(f"https://maps.apple.com/?saddr=Current%20Location&daddr={quote(dest.strip(' .!?'))}&dirflg={mode}")
    return f"Открыл Карты с маршрутом до «{dest}»: время в пути там на экране."


def shop_list(action: str = "show", item: str = "") -> str:
    """21.12 r3-memory: один список покупок — lists.py («покупки» в memory/lists.json). Раньше здесь был второй
    (finance/shopping.json): «добавь хлеб в список покупок» писал в один, «что мне купить» читал другой — «пуст»."""
    try:
        import lists
        item = item.strip(" .!?")
        if action == "add" and item:
            return lists.command(f"добавь {item} в список покупок") or f"Добавил в список покупок: {item}."
        if action == "remove" and item:
            return lists.command(f"вычеркни {item} из списка покупок") or "Такого в списке нет."
        if action == "clear":
            return lists.command("очисти список покупок") or "Список покупок очищен."
        old = _mem("finance", "shopping.json")   # старые пункты второго списка — показываем, не теряем
        legacy = json.loads(old.read_text(encoding="utf-8")) if old.exists() else []
        cur = [i["text"] for i in lists.load().get("покупки", []) if not i.get("done")]
        L = cur + [x for x in legacy if x.lower() not in {c.lower() for c in cur}]
        return ("В списке покупок: " + ", ".join(L) + ".") if L else "Список покупок пуст."
    except Exception:  # noqa: BLE001 — старый путь
        pass
    f = _mem("finance", "shopping.json")
    L = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    item = item.strip(" .!?")
    if action == "add" and item:
        L.append(item)
        f.write_text(json.dumps(L, ensure_ascii=False), encoding="utf-8")
        return f"Добавил в список покупок: {item}."
    if action == "remove" and item:
        L2 = [x for x in L if item.lower() not in x.lower()]
        f.write_text(json.dumps(L2, ensure_ascii=False), encoding="utf-8")
        return "Вычеркнул." if len(L2) < len(L) else "Такого в списке нет."
    if action == "clear":
        f.write_text("[]", encoding="utf-8")
        return "Список покупок очищен."
    return ("В списке покупок: " + ", ".join(L) + ".") if L else "Список покупок пуст."


# ---------------------------------------------------------------- видео
def video_download(url: str, state: dict | None = None) -> str:
    if not re.match(r"https?://", url):
        return "Нужна ссылка."
    if DRY:
        return "DRY"
    yt = str(Path.home() / ".local/bin/yt-dlp")
    out = Path.home() / "Movies" / "Altron"
    out.mkdir(parents=True, exist_ok=True)
    n = 1
    if "list=" in url or "playlist" in url or "/course" in url:
        try:
            r = subprocess.run([yt, "--flat-playlist", "--print", "id", url], capture_output=True, text=True, timeout=40)
            n = len([x for x in r.stdout.split() if x])
        except Exception:  # noqa: BLE001
            n = 1

    def go() -> str:
        def run():
            p = subprocess.run([yt, "--ffmpeg-location", str(Path.home() / ".local/bin"), "-o", str(out / "%(title).80s.%(ext)s"),
                                "--no-progress", url], capture_output=True, text=True)
            _notify("Скачивание закончено." if p.returncode == 0 else "Скачивание не удалось.")
            _log("web_plus_download", url=url[:120], rc=p.returncode)
        threading.Thread(target=run, daemon=True).start()
        return f"Скачиваю {n} видео в папку Movies/Altron. Скажу, когда закончу."

    if n > 10:
        import guard
        return guard.ask(state if state is not None else {}, f"скачать плейлист из {n} видео", go, risk="high")
    return go()


# ---------------------------------------------------------------- спорт, МКС
def sports_team(team: str) -> str:
    if DRY:
        return "DRY"
    try:
        tm = (_json(f"https://www.thesportsdb.com/api/v1/json/3/searchteams.php?t={quote(team)}", browser=True).get("teams") or [None])[0]
        if not tm:
            return "Команду не нашёл."
        ev = (_json(f"https://www.thesportsdb.com/api/v1/json/3/eventslast.php?id={tm['idTeam']}", browser=True).get("results") or [])[:3]
        if not ev:
            return f"{tm['strTeam']}: нет свежих матчей."
        return f"{tm['strTeam']}, последние матчи: " + "; ".join(
            f"{e['strEvent']} {e.get('intHomeScore')}:{e.get('intAwayScore')} ({e['dateEvent']})" for e in ev)
    except Exception as e:  # noqa: BLE001
        return f"Спортивные данные недоступны: {str(e)[:80]}"


def iss_now() -> str:
    if DRY:
        return "DRY"
    try:
        p = _json("http://api.open-notify.org/iss-now.json")["iss_position"]
        return f"МКС сейчас над точкой: широта {float(p['latitude']):.1f}, долгота {float(p['longitude']):.1f}."
    except Exception as e:  # noqa: BLE001
        return f"МКС не отвечает: {str(e)[:60]}"


# ---------------------------------------------------------------- дайджест
def digest() -> str:
    """Почта + календарь + погода + новости + изменения на страницах одной сводкой (дополнение к morning.brief)."""
    if DRY:
        return "DRY"
    parts = []
    for name, fn in (("Почта", lambda: __import__("apple_pim").mail_new()),
                     ("Сегодня в календаре", lambda: __import__("apple_pim").agenda(dt.date.today())),
                     ("Погода", lambda: __import__("morning").weather()),
                     ("Новости", lambda: " ".join(f"{i + 1}) {x['title']}." for i, x in enumerate(__import__("morning").news(3))))):
        try:
            s = (fn() or "").strip()
            if s:
                parts.append(f"{name}: {s[:500]}")
        except Exception:  # noqa: BLE001
            pass
    try:
        w = check_all(notify=False)
        if w.startswith("Страница"):
            parts.append(w[:300])
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(parts) or "Сводка пуста."


# ---------------------------------------------------------------- голос
URL = r"(https?://\S+)"
_SPORT_HINT = re.compile(r"барселон|реал\b|манчестер|ливерпул|челси|арсенал|бавари|ювентус|милан|псж|пахтакор|бунёдкор|зенит|спартак|barcelona|real madrid")
CITY_TZ = {"токио": "Asia/Tokyo", "москв": "Europe/Moscow", "ташкент": "Asia/Tashkent", "самарканд": "Asia/Samarkand",
           "лондон": "Europe/London", "нью-йорк": "America/New_York", "нью йорк": "America/New_York", "дуба": "Asia/Dubai",
           "пекин": "Asia/Shanghai", "шанха": "Asia/Shanghai", "кита": "Asia/Shanghai", "сеул": "Asia/Seoul",
           "стамбул": "Europe/Istanbul", "париж": "Europe/Paris", "берлин": "Europe/Berlin", "лос-анджелес": "America/Los_Angeles",
           "алмат": "Asia/Almaty", "дели": "Asia/Kolkata", "сингапур": "Asia/Singapore", "сидне": "Australia/Sydney",
           "мадрид": "Europe/Madrid", "рим": "Europe/Rome", "бишкек": "Asia/Bishkek", "душанбе": "Asia/Dushanbe",
           "баку": "Asia/Baku", "киев": "Europe/Kyiv", "япони": "Asia/Tokyo", "коре": "Asia/Seoul", "герман": "Europe/Berlin"}
_RX = [
    # 20.12: время и дата — сразу с часов Мака, без мозга и сети (живой замер: «который час» → 8,5 с при плохой сети)
    ("clock", re.compile(r"^(?:а\s+|скажи\s+)?(который (?:сейчас )?час|сколько (?:сейчас )?(?:времени|время)|время сколько|"
                         r"какое (?:сегодня |сейчас )?число|какая (?:сегодня )?дата|какой (?:сегодня |сейчас )?день(?: недели)?)$")),
    ("clock_city", re.compile(r"^(?:а\s+|скажи\s+)?(?:который (?:сейчас )?час|сколько (?:сейчас )?(?:времени|время)|какое (?:сейчас )?время)"
                              r"\s+(?:сейчас\s+)?(?:в|во)\s+([а-яё -]{3,30})$")),
    ("read", re.compile(r"^(?:прочитай|прочти|разбери|перескажи)\s+(?:мне\s+)?(?:эту\s+)?(?:страниц\w*|ссылк\w*|сайт)\s+" + URL)),
    ("watch", re.compile(r"^(?:следи|наблюдай|отслеживай)\s+за\s+(?:страниц\w*|сайтом|ссылкой)\s+" + URL)),
    ("unwatch", re.compile(r"^(?:перестань|прекрати)\s+(?:следить|отслеживать)\s+за\s+(?:страниц\w*\s+|сайтом\s+)?" + URL)),
    ("check", re.compile(r"^(?:что нового на (?:(?:отслеживаем\w+|мо\w+)\s+)?(?:страницах|сайтах)|проверь отслеживаем\w+(?:\s+(?:страницы|сайты))?|что изменилось на (?:(?:отслеживаем\w+|мо\w+)\s+)?страницах)$")),   # 21.12 nb110: только команда целиком
    ("wlist", re.compile(r"за чем (?:ты )?следишь|какие страницы отслеживаешь|список отслеживаем")),
    ("wiki", re.compile(r"^(?:что|кто)\s+(?:в|на)\s+википеди\w+\s+(?:про|о|об)\s+(.+)|^(?:найди|поищи)\s+в\s+википеди\w+\s+(.+)|^википеди\w+[:,]?\s+(.+)")),
    ("rate", re.compile(r"^(?:какой\s+)?курс\s+(?:валют|доллар\w*|евро|рубл\w*|юан\w*|тенге|фунт\w*|лир\w*)|^сколько (?:сейчас )?стоит (?:один )?(?:доллар|евро)")),
    ("crypto", re.compile(r"(?:сколько стоит|цена|курс)\s+(биткоин\w*|биткойн\w*|эфир\w*|эфириум|солана|догикоин|тон)\b|^(биткоин\w*|биткойн\w*|эфириум|эфир) (?:сколько|цена|курс|стоит)")),
    ("stock", re.compile(r"^(?:акци[ияй]\w*|котировк\w*|цена акции)\s+([a-zA-Z.]{1,8})\b")),
    ("conv_money", re.compile(r"(?:переведи|конвертируй)\s+(.+?)\s+(доллар\w*|евро|рубл\w*|юан\w*|тенге|сум\w*|фунт\w*)\s+(?:в|на)\s+(доллар\w*|евро|рубл\w*|юан\w*|тенге|сум\w*|фунт\w*)\s*$")),
    ("conv", re.compile(r"(?:переведи|конвертируй)\s+(\d+(?:[.,]\d+)?)\s*(\S+)\s+(?:в|на)\s+(\S+)\s*$")),
    ("calc", re.compile(r"^(?:посчитай|вычисли|реши|сколько будет)\s+(.+)")),
    # 21.12 nb #87: только просьба ПРИДУМАТЬ пароль; «дай пароль от вайфая» — вопрос о существующем (буфер не трогаем)
    ("pass", re.compile(r"^(?:(?:придумай|сгенерируй|создай)\s+(?:мне\s+)?(?:(?:надёжный|надежный|новый|сложный|случайный)\s+)?пароль"
                        r"|дай\s+(?:мне\s+)?(?:надёжный|надежный|новый|сложный|случайный)\s+пароль|генератор пароля)"
                        r"(?:\s+(?:из|на|длиной|в|для)\s+[^,]{1,40})?$")),
    ("exp_add", re.compile(r"^(?:я\s+)?(?:потратил|потратила|заплатил|заплатила|отдал|отдала|израсходовал)\s+(.+?)\s+(?:на|за)\s+(.+)")),   # nb #85: якорь
    ("exp_rep", re.compile(r"сколько\s+(?:я\s+)?(?:потратил|трачу|истратил)\s*(?:за\s+|в\s+|на\s+)?(сегодня|вчера|недел\w+|месяц\w*|год\w*)?")),
    ("portfolio", re.compile(r"(?:сколько стоит|что в|покажи|стоимость)\s+(?:мо[ёе]м?\s+)?портфел\w+")),
    ("pf_set", re.compile(r"в портфеле\s+(\d+(?:[.,]\d+)?)\s+(?:акци\w+\s+|штук\s+)?([a-zA-Z.]+|биткоин\w*|эфир\w*|эппл|эпл|теслы|тесла|гугла|гугл|майкрософт|нвидиа|нвидия|амазона|амазон|нетфликс)")),
    ("tickets", re.compile(r"(?:найди|поищи|посмотри)\s+(?:мне\s+)?(?:авиа)?(?:билет\w*|рейс\w*)\s+(?:в|до|на)\s+(?!(?:кино|театр|концерт|матч|цирк|футбол|спектакл|балет|опер|шоу|выставк|музей|фестивал|стендап)\w*\b)(.+)")),   # nb #89
    ("hotel", re.compile(r"(?:найди|поищи|посмотри)\s+(?:мне\s+)?(?:отел\w+|гостиниц\w+)\s+(?:в|до|на)\s+(.+)")),
    ("shop", re.compile(r"(?:найди|поищи|открой)\s+(?:на|в)\s+(узум\w*|uzum|озон\w*|амазон\w*|букинг\w*|яндекс еде)\s+(.+)")),
    ("food", re.compile(r"(?:найди|поищи|хочу)\s+(?:мне\s+)?доставк\w+(?:\s+еды)?\s*(.*)")),
    ("slist_add", re.compile(r"(?:добавь|запиши)\s+(.+?)\s+в\s+список\s+покупок")),
    ("slist_rm", re.compile(r"(?:вычеркни|убери)\s+(.+?)\s+из\s+(?:списка\s+покупок|покупок)")),
    ("slist", re.compile(r"^(?:а\s+)?(?:что (?:мне )?(?:нужно |надо )?купить(?: в магазине)?|(?:покажи |какой )?(?:мой )?список покупок|что в списке покупок)$")),   # nb #88
    ("eta", re.compile(r"(?:сколько\s+(?:ехать|идти|добираться)|время в пути|как долго ехать)\s+(?:до|в|на)\s+(.+)")),
    ("dl", re.compile(r"^(?:скачай|загрузи)\s+(?:мне\s+)?(?:видео|плейлист|курс|ролик)?\s*" + URL)),
    ("iss", re.compile(r"где\s+(?:сейчас\s+)?мкс|где космическая станция")),
    ("sport", re.compile(r"(?:результат\w*|последн\w+ матч\w*|как сыграл\w*)\s+(?:команд\w+\s+)?(.+)")),
    ("digest", re.compile(r"^(?:дайджест|сводка дня|собери сводку)\b")),
]


def _m(low: str):
    for k, rx in _RX:
        m = rx.search(low)
        if m:
            if k == "sport" and not _SPORT_HINT.search(low):
                continue
            return k, m
    return None, None


def is_command(text: str) -> bool:
    return _m(text.lower().strip().rstrip(".!?"))[0] is not None


def handle(t: str, low: str, state: dict) -> str | None:
    low = low.strip().rstrip(".!?")
    k, m = _m(low)
    if not k:
        return None
    tt = t.strip()
    try:
        if k == "clock":
            import datetime as _dt
            now = _dt.datetime.now()
            if re.search(r"час|врем", m.group(1)):
                return f"Сейчас {now.hour}:{now.minute:02d}."
            days = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")
            months = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря")
            return f"Сегодня {days[now.weekday()]}, {now.day} {months[now.month - 1]}."
        if k == "clock_city":
            import datetime as _dt
            from zoneinfo import ZoneInfo
            city = m.group(1).strip()
            tz = next((z for stem, z in CITY_TZ.items() if city.startswith(stem)), None)
            if not tz:
                return None                 # город не из списка — как раньше (мозг/поиск)
            now = _dt.datetime.now(ZoneInfo(tz))
            return f"В {city.title()} сейчас {now.hour}:{now.minute:02d}."
        if k == "read":
            return read_page(re.search(URL, tt).group(1))
        if k == "watch":
            return watch_add(re.search(URL, tt).group(1))
        if k == "unwatch":
            return watch_remove(re.search(URL, tt).group(1))
        if k == "check":
            return check_all()
        if k == "wlist":
            return watch_list()
        if k == "wiki":
            q = next(g for g in m.groups() if g)
            return wiki(re.sub(r"\s*на английск\w+", "", q), "en" if "на английск" in q else "ru")
        if k == "rate":
            codes = [v for kk, v in CCY.items() if kk in low][:3] or ["USD", "EUR", "RUB"]
            return rate_text(codes)
        if k == "crypto":
            w = next(g for g in m.groups() if g)
            key = next((kk for kk in CRYPTO if w.startswith(kk[:5])), w)
            return crypto_price(key)
        if k == "stock":
            return stock_price(m.group(1))
        if k == "conv_money":
            amt, a, b = parse_amount(m.group(1)), _ccy_of(m.group(2)), _ccy_of(m.group(3))
            if DRY:
                return "DRY"
            return convert_money(amt, a, b) if a and b and amt else "Не понял сумму или валюту."
        if k == "conv":
            if DRY:
                return "DRY"
            x = float(m.group(1).replace(",", "."))
            r = convert_units(x, m.group(2), m.group(3))
            if r:
                return r
            a, b = _ccy_of(m.group(2)), _ccy_of(m.group(3))
            return convert_money(x, a, b) if a and b else None
        if k == "calc":
            r = calc_text(m.group(1))
            return None if r in CALC_FAIL else r   # 20.12: не посчитал сам — пусть ответит мозг, а не заглушка
        if k == "pass":
            n = re.search(r"(\d+)", low)
            p = password(int(n.group(1)) if n else 16)
            if DRY:
                return "Пароль (тест)."
            _clip(p)
            return f"Придумал пароль из {len(p)} знаков и положил в буфер обмена — вставьте ⌘V. Вслух не читаю."
        if k == "exp_add":
            g1 = m.group(1)
            # 21.12 nb #85: «отдал 2 часа на тренировку», «потратил три дня на проект», «отдал долг …» — не запись денег
            if re.search(r"час|минут|секунд|\bдн|день|сутк|недел|месяц|\bгод|\bлет\b|\bраз\b|жизн|\bсил|нерв|врем|долг|душ", g1):
                return None
            if DRY:
                return "Записал (тест)." if parse_amount(g1) else None
            import life   # одна запись трат: валюта (доллары → сумы по курсу), бюджеты, finance.json
            return life._finance(f"потратил {g1} на {m.group(2)}".replace("ё", "е"), tt)
        if k == "exp_rep":
            if re.search(r"времен|час|минут|\bсил|нерв", low):   # nb #85: «сколько я потратил времени на …» — не деньги
                return None
            return expense_report(m.group(1) or "неделя")
        if k == "portfolio":
            return portfolio_value()
        if k == "pf_set":
            name = m.group(2)
            tick = STOCK_NAME.get(name.lower(), name.upper())     # 21.12 nb107: «apple» → AAPL
            return portfolio_set(CRYPTO.get(name.lower(), name.upper()) if name.lower() in CRYPTO else tick, float(m.group(1).replace(",", ".")))
        if k == "tickets":
            return tickets_open(m.group(1))
        if k == "hotel":
            return tickets_open(m.group(1), "hotel")
        if k == "shop":
            return shop_open(m.group(1), m.group(2))
        if k == "food":
            return shop_open("доставк", m.group(1) or "еда")
        if k == "slist_add":
            return shop_list("add", m.group(1))
        if k == "slist_rm":
            return shop_list("remove", m.group(1))
        if k == "slist":
            return shop_list()
        if k == "eta":
            return travel_eta(m.group(1))
        if k == "dl":
            return video_download(re.search(URL, tt).group(1), state)
        if k == "iss":
            return iss_now()
        if k == "sport":
            return sports_team(m.group(1))
        if k == "digest":
            return digest()
    except Exception as e:  # noqa: BLE001
        _log("web_plus_error", kind=k, err=str(e)[:150])
        return "Не получилось, попробуйте ещё раз."
    return None


# ---------------------------------------------------------------- инструменты мозга
def _state() -> dict:
    try:
        import altron
        return altron.STATE
    except Exception:  # noqa: BLE001
        return {}


def _ext(text: str, source: str = "web") -> str:
    """21.12 nb119: чужой текст для мозга — в границы security.wrap_external + метка хода (как web_tools/browser_agent)."""
    try:
        import security
        return security.wrap_external(text, source)
    except Exception:  # noqa: BLE001
        return text


def specs(ToolSpec, P) -> list:  # noqa: N803
    S, N = {"type": "string"}, {"type": "number"}

    def T(name, desc, props, req, fn, **kw):
        return ToolSpec(name, desc, P(props, req), category="web", run=fn, **kw)

    return [
        T("web_read", "Прочитать веб-страницу: чистый текст (полный markdown сохраняется в memory/web/pages).", {"url": S}, ["url"],
          lambda url: _ext(read_page(url))),
        T("web_struct", "Структура страницы в JSON: заголовки, ссылки, таблицы.", {"url": S}, ["url"], lambda url: _ext(read_page(url, as_json=True))),
        T("web_watch_add", "Следить за изменениями страницы (проверка через web_watch_check, уведомление с diff).", {"url": S}, ["url"],
          lambda url: watch_add(url)),
        T("web_watch_check", "Проверить все отслеживаемые страницы и показать, что изменилось.", {}, [], lambda: _ext(check_all())),
        T("web_watch_remove", "Перестать следить за страницей.", {"url": S}, ["url"], lambda url: watch_remove(url)),
        T("wiki_lookup", "Википедия (ru, затем en): краткая справка по теме.", {"topic": S, "lang": S}, ["topic"],
          lambda topic, lang="ru": _ext(wiki(topic, lang), "wiki")),
        T("currency_rate", "Курс валют ЦБ Узбекистана в сумах (USD, EUR, RUB, CNY, KZT, GBP...).", {"codes": {"type": "array", "items": S}}, [],
          lambda codes=None: rate_text([c.upper() for c in (codes or ["USD", "EUR", "RUB"])])),
        T("money_convert", "Перевести сумму между валютами (в т.ч. UZS) по курсу ЦБ Узбекистана.", {"amount": N, "from_ccy": S, "to_ccy": S},
          ["amount", "from_ccy", "to_ccy"], lambda amount, from_ccy, to_ccy: convert_money(float(amount), from_ccy.upper(), to_ccy.upper())),
        T("quote_crypto", "Цена криптовалюты в долларах (CoinGecko): биткоин, эфир, тон…", {"name": S}, ["name"], lambda name: crypto_price(name)),
        T("quote_stock", "Котировка акции по тикеру (Stooq, без ключа). Только информация, сделок нет.", {"ticker": S}, ["ticker"],
          lambda ticker: stock_price(ticker)),
        T("portfolio_value", "Стоимость портфеля из memory/finance/portfolio.json. Сделок не совершает.", {}, [], lambda: portfolio_value()),
        T("calc", "Безопасный калькулятор: выражение или «15% от 2 миллионов».", {"expr": S}, ["expr"], lambda expr: calc_text(expr)),
        T("unit_convert", "Перевод единиц: длина, масса, объём, температура.", {"amount": N, "from_unit": S, "to_unit": S},
          ["amount", "from_unit", "to_unit"], lambda amount, from_unit, to_unit: convert_units(float(amount), from_unit, to_unit) or "Не знаю такие единицы."),
        T("password_gen", "Сгенерировать надёжный пароль (копируется в буфер).", {"length": N}, [],
          lambda length=16: (lambda p: (_clip(p), f"Пароль: {p}")[1])(password(int(length)))),
        T("expense_add", "Записать трату в журнал memory/finance.json.", {"amount": N, "note": S, "category": S}, ["amount", "note"],
          lambda amount, note, category="": expense_add(float(amount), note, category)),
        T("expense_report", "Итог расходов по категориям: сегодня|вчера|неделя|месяц|год.", {"period": S}, [],
          lambda period="неделя": expense_report(period)),
        T("shop_open", f"Открыть поиск в Uzum/Ozon/Amazon/Booking/доставке еды. Заказ и оплата — только {OWN.name()}.", {"site": S, "query": S}, ["site", "query"],
          lambda site, query: shop_open(site, query)),
        T("tickets_open", f"Открыть поиск авиабилетов (Google Flights, Aviasales) или отелей (kind=hotel). Покупку делает {OWN.name()}.", {"dest": S, "kind": S}, ["dest"],
          lambda dest, kind="avia": tickets_open(dest, kind)),
        T("travel_eta", "Открыть Карты с маршрутом до места (время в пути видно в Картах).", {"dest": S}, ["dest"], lambda dest: travel_eta(dest)),
        T("shopping_list", "Список покупок: show|add|remove|clear.", {"action": S, "item": S}, [], lambda action="show", item="": shop_list(action, item)),
        T("video_download", "Скачать видео/плейлист по ссылке в ~/Movies/Altron (yt-dlp). Плейлист больше 10 — через «да».", {"url": S}, ["url"],
          lambda url: video_download(url, _state()), timeout_seconds=120.0),
        T("sports_team", "Последние матчи команды (TheSportsDB).", {"team": S}, ["team"], lambda team: sports_team(team)),
        T("iss_now", "Где сейчас МКС.", {}, [], lambda: iss_now()),
        T("digest_now", "Дайджест: почта, календарь, погода, новости, изменения на отслеживаемых страницах.", {}, [], lambda: digest(), timeout_seconds=90.0),
    ]


# ---------------------------------------------------------------- проверка
def selftest() -> bool:
    ok = True

    def chk(c, msg=""):
        nonlocal ok
        if not c:
            ok = False
            print("FAIL", msg)

    chk(safe_eval("2+3*4") == 14, "eval")
    try:
        safe_eval("__import__('os')")
        chk(False, "eval unsafe")
    except Exception:  # noqa: BLE001
        pass
    chk(calc_text("15% от 2 миллионов") == "300 000", calc_text("15% от 2 миллионов"))
    chk(calc_text("12 умножить на 5") == "60", calc_text("12 умножить на 5"))
    chk(calc_text("10 плюс 5") == "15", "plus")
    chk(parse_amount("пятьдесят тысяч") == 50000, str(parse_amount("пятьдесят тысяч")))
    chk(parse_amount("30 тысяч") == 30000 and parse_amount("1,5 млн") == 1_500_000 and parse_amount("30к") == 30000, "amt")
    chk(categorize("такси") == "такси" and categorize("обед") == "еда", "cat")
    chk(convert_units(10, "миль", "км").endswith("16.0934 км") or "16" in convert_units(10, "миль", "км"), convert_units(10, "миль", "км"))
    chk("212" in convert_units(100, "цельсия", "фаренгейт"), convert_units(100, "цельсия", "фаренгейт"))
    chk(len(password(20)) == 20, "pw")
    for ph in ("прочитай страницу https://a.b/c", "следи за страницей https://a.b", "курс доллара", "я потратил 30 тысяч на обед",
               "сколько я потратил за неделю", "придумай пароль", "посчитай 15% от 2 миллионов", "скачай видео https://youtu.be/x",
               "переведи 10 миль в км", "что в википедии про Навои", "найди билеты в Москву", "биткоин сколько",
               "что нового на отслеживаемых страницах"):
        chk(is_command(ph), ph)
    for ph in ("включи музыку", "привет как дела", "открой ютуб", "напомни мне позвонить", "найди в интернете погоду"):
        chk(not is_command(ph), ph)
    d = make_diff("a\nb\nc", "a\nb\nd")
    chk("Появилось: d" in d and "Пропало: c" in d, d)
    s = page_structure("<title>T</title><h1>Hi</h1><a href='/x'>link</a><table><tr><td>1</td><td>2</td></tr></table>", "https://e.com/")
    chk(s["title"] == "T" and s["links"][0]["url"] == "https://e.com/x" and s["tables"] == [[["1", "2"]]] and s["headings"][0]["text"] == "Hi", str(s))
    try:
        from tools import ToolSpec, P
        sp = specs(ToolSpec, P)
        chk(len({x.name for x in sp}) == len(sp), "dup names")
    except ImportError:
        pass
    return ok

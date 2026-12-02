"""Инструменты веб-страницы и отладка сайтов (03.12.2026, круг 3: fid 430, 738).

    page(url)                 → текст страницы (чужой текст — через security.wrap_external)
    links(url) / forms(url)   → ссылки и формы страницы (поля, метод, адрес)
    find(url, words)          → строки страницы со словом
    debug(url)                → отладка сайта: код ответа, время, заголовок, размер, битые ссылки (до 20),
                                ошибки консоли и снимок экрана через headless Chrome (свой профиль, без ваших логинов)
Чужие сайты — через security.safe_get (защита от SSRF); localhost/127.0.0.1 разрешён только для отладки своих сайтов.
Команды: «прочитай страницу <url>», «ссылки на странице <url>», «формы на странице <url>»,
«найди на странице <url> <слово>», «проверь сайт <url>» / «отладь сайт localhost:8100».
"""
from __future__ import annotations

import html
import os
import re
import subprocess
import tempfile
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SHOTS = Path.home() / "Pictures" / "Altron" / "site-debug"
LOCAL = re.compile(r"^https?://(localhost|127\.0\.0\.1)(:\d+)?(/|$)", re.I)
FETCH = None   # подмена в тестах: fn(url) -> (status, text, seconds)


class _P(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.forms, self.title, self.text = [], [], "", []
        self._skip, self._in_title, self._form = 0, False, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag == "form":
            self._form = {"action": a.get("action", ""), "method": (a.get("method") or "get").upper(), "fields": []}
            self.forms.append(self._form)
        elif tag in ("input", "textarea", "select") and self._form is not None:
            if a.get("type") not in ("hidden", "submit", "button"):
                self._form["fields"].append(a.get("name") or a.get("id") or a.get("placeholder") or tag)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False
        elif tag == "form":
            self._form = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip and data.strip():
            self.text.append(data.strip())


def _fetch(url: str) -> tuple[int, str, float]:
    if FETCH:
        return FETCH(url)
    t0 = time.time()
    if LOCAL.match(url):   # свой сайт на Маке — напрямую
        import httpx
        r = httpx.get(url, timeout=15, follow_redirects=True)
    else:
        import security
        r = security.safe_get(url, timeout=15)
    return r.status_code, r.text, time.time() - t0


def _url(s: str) -> str:
    s = s.strip().strip("«»\"'<>")
    if re.match(r"^(localhost|127\.0\.0\.1)(:\d+)?", s):
        s = "http://" + s
    elif not re.match(r"^https?://", s):
        s = "https://" + s
    return s


def _parse(url: str) -> tuple[_P, int, float]:
    code, body, secs = _fetch(url)
    p = _P()
    p.feed(body or "")
    return p, code, secs


def _ext(text: str, url: str) -> str:
    if LOCAL.match(url):
        return text
    try:
        import security
        return security.wrap_external(text, "web")
    except Exception:  # noqa: BLE001
        return text


def page(url: str, limit: int = 3000) -> str:
    p, code, _ = _parse(url)
    txt = html.unescape(" ".join(p.text))
    return _ext(f"{p.title.strip()}\n{txt[:limit]}", url) if code < 400 else f"Страница ответила кодом {code}."


def links(url: str, n: int = 25) -> list[str]:
    p, _, _ = _parse(url)
    out = []
    for h in p.links:
        if h.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        u = urljoin(url, h)
        if u not in out:
            out.append(u)
    return out[:n]


def forms(url: str) -> list[dict]:
    p, _, _ = _parse(url)
    return [{"action": urljoin(url, f["action"] or url), "method": f["method"], "fields": f["fields"]} for f in p.forms]


def find(url: str, words: str) -> list[str]:
    p, _, _ = _parse(url)
    w = words.lower()
    return [html.unescape(t)[:200] for t in p.text if w in t.lower()][:10]


def _chrome(url: str) -> tuple[list[str], str | None]:
    """Ошибки консоли и снимок экрана через headless Chrome со своим временным профилем."""
    if os.environ.get("ALTRON_SELFTEST") or not Path(CHROME).exists():
        return [], None
    SHOTS.mkdir(parents=True, exist_ok=True)
    shot = SHOTS / f"{urlparse(url).netloc.replace(':', '_')}-{int(time.time())}.png"
    prof = tempfile.mkdtemp(prefix="altron-chrome-")
    cmd = [CHROME, "--headless=new", f"--user-data-dir={prof}", "--disable-gpu", "--no-first-run",
           "--enable-logging=stderr", "--v=0", "--window-size=1280,900", f"--screenshot={shot}", url]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=40)
        log = r.stderr or ""
    except subprocess.TimeoutExpired:
        return ["Chrome не успел открыть страницу за 40 с"], None
    errs = []
    for line in log.splitlines():
        m = re.search(r'CONSOLE\(\d+\)\] "(.+?)", source: (\S+)', line) or re.search(r"Uncaught .+", line)
        if m and ("error" in line.lower() or "uncaught" in line.lower()):
            errs.append((m.group(1) if m.lastindex else m.group(0))[:160])
    return errs[:8], str(shot) if shot.exists() else None


def debug(url: str) -> str:
    try:
        p, code, secs = _parse(url)
    except Exception as e:  # noqa: BLE001
        return f"Сайт {url} не открылся: {str(e)[:120]}"
    rows = [f"{url}: код {code}, ответ {secs:.1f} с, заголовок «{p.title.strip()[:60] or 'нет'}», "
            f"ссылок {len(p.links)}, форм {len(p.forms)}."]
    bad = []
    host = urlparse(url).netloc
    for h in [urljoin(url, x) for x in p.links if not x.startswith(("#", "javascript:", "mailto:", "tel:"))][:20]:
        if urlparse(h).netloc != host:
            continue   # проверяем только свои ссылки сайта
        try:
            c, _, _ = _fetch(h)
            if c >= 400:
                bad.append(f"{h} → {c}")
        except Exception as e:  # noqa: BLE001
            bad.append(f"{h} → {str(e)[:40]}")
    rows.append("Битые ссылки: " + "; ".join(bad[:6]) if bad else "Битых ссылок нет (проверил до 20 своих).")
    errs, shot = _chrome(url)
    if errs:
        rows.append("Ошибки в консоли браузера: " + " | ".join(errs))
    elif shot:
        rows.append("Ошибок в консоли нет.")
    if shot:
        rows.append(f"Снимок: {shot}")
    return "\n".join(rows)


URLRX = r"((?:https?://)?(?:localhost|127\.0\.0\.1|[\w-]+(?:\.[\w-]+)+)(?::\d+)?(?:/\S*)?)"


def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip().rstrip(" .!?")
    m = re.match(rf"^(прочитай|открой текст) страниц\w* {URLRX}$", t, re.I)
    if m:
        return page(_url(m.group(2)))
    m = re.match(rf"^ссылки (на|со) страниц\w* {URLRX}$", t, re.I)
    if m:
        ls = links(_url(m.group(2)))
        return f"Ссылок {len(ls)}:\n" + "\n".join(ls) if ls else "Ссылок нет."
    m = re.match(rf"^формы (на|со) страниц\w* {URLRX}$", t, re.I)
    if m:
        fs = forms(_url(m.group(2)))
        return "\n".join(f"{f['method']} {f['action']}: поля {', '.join(f['fields']) or 'нет'}" for f in fs) or "Форм нет."
    m = re.match(rf"^найди на странице {URLRX} (.+)$", t, re.I)
    if m:
        hits = find(_url(m.group(1)), m.group(2))
        return "\n".join(hits) if hits else f"«{m.group(2)}» на странице нет."
    m = re.match(rf"^(проверь|отладь|продиагностируй) сайт {URLRX}$", t, re.I)
    if m:
        return debug(_url(m.group(2)))
    return None


def selftest() -> bool:
    global FETCH
    old = FETCH
    page_html = ('<html><head><title>Тест</title><script>x()</script></head><body><h1>Привет мир</h1>'
                 '<a href="/ok">ok</a><a href="/bad">bad</a><a href="https://other.com/x">ext</a>'
                 '<form action="/send" method="post"><input name="email"><input type="hidden" name="t"></form></body></html>')
    FETCH = lambda u: (404, "", 0.01) if u.endswith("/bad") else (200, page_html, 0.05)
    try:
        ok = forms("http://localhost:8100/")[0]["fields"] == ["email"]
        ok = ok and len(links("http://localhost:8100/")) == 3 and find("http://localhost:8100/", "мир")
        d = debug("http://localhost:8100/")
        ok = ok and "код 200" in d and "/bad → 404" in d and "Привет мир" in page("http://localhost:8100/")
        ok = ok and command("проверь сайт localhost:8100") is not None and command("как дела") is None
    finally:
        FETCH = old
    return bool(ok)

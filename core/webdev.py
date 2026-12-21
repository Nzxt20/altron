"""Навык «веб-разработчик»: делает сайт, запускает его на localhost по-настоящему и открывает в Chrome.

Фразы: «напиши сайт-портфолио обо мне и запусти на localhost», «сделай сайт про … и открой»,
       «napiwi sayt obomne i zapusti na localnom hoste», «запусти мне это», «открой локальный хост»,
       «останови сайт», «какие сайты запущены».
Проект: ~/Altron-code/<имя>/index.html. Сервер: python -m http.server --bind 127.0.0.1, в фоне, вне песочницы,
свободный порт 8100–8199 (порты Альтрона не трогаем). «Открыл» говорим только после ответа 200.
Подключение в altron.handle (до роутера):  import webdev;  r = webdev.command(t);  if r: return r
"""
from __future__ import annotations

import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
CODE_DIR = Path.home() / "Altron-code"
STATE_FILE = ROOT / "cache" / "webdev.json"
OWNER = ROOT / "memory" / "owner"
PORTS = range(8100, 8200)
RESERVED = {7777, 5063, 5072, 5000, 7000, 8000, 8080, 3001, 5223, 11434, 9222, 5037, 19825, 3283}

SITE = r"(сайт|са[йи]т|страниц|лендинг|портфол\w*|визитк|веб|sa+[yi]?t\w*|site|website|sahifa|portf?ol\w*|landing|vizitk)"
MAKE = r"(напиши|сделай|создай|сверстай|набросай|napi[sw]h?i|napishi|sdelay|sdelai|sozday|yarat|qil|make|create|build)"
LOCAL = r"(localhost|лок[ао]льн\w*\s*хост|local\s*host|loc?aln\w*\s*host\w*|лок[ао]лхост|127\.0\.0\.1|запусти|zapusti|открой|otkroy|otkroi)"
CREATE = re.compile(rf"{MAKE}.{{0,60}}{SITE}|{SITE}.{{0,60}}{LOCAL}", re.I | re.S)
# 04.12 night: «сделай мне сайт для барбершопа» без слова localhost уходило агенту (35 с, выдуманные контакты).
# Теперь «сделай/напиши/создай (мне) (до 3 слов) сайт|лендинг|визитку|портфолио|интернет-магазин» — сразу сюда.
SITE_OBJ = (r"(сайт\w*|лендинг\w*|визитк\w*|портфолио|интернет[- ]?магазин\w*|веб[- ]?страниц\w*|страничк\w*"
            r"|sa+y?t\w*|site|website|landing|vizitk\w*|portfolio)")
CREATE_DIRECT = re.compile(rf"^(?:\w+[,\s]+){{0,2}}?{MAKE}\s+(?:мне\s+|mne\s+|нам\s+)?(?:[\w-]+\s+){{0,3}}?{SITE_OBJ}", re.I)
NOT_SITE = re.compile(r"скрин|скриншот|код\s+для|скрипт|парс|функци|\bбот|аудит|анализ|обзор|отзыв|ссылк|закладк|"
                      r"бэкап|резерв|копи[юя]|пост|видео|ролик|шортс|skript|pars|screenshot|youtube|ютуб", re.I)
OPEN_LOCAL = re.compile(r"^(?:(?:ну\s+|тогда\s+|а\s+|давай\s+|пожалуйста\s+|альтрон,?\s+)*(?:открой|запусти|покажи|otkroy|otkroi|zapusti|pokaji)\s+(?:мне\s+|mne\s+)?)"
                        r"(?:(?:мой\s+|моё\s+|мою\s+|наш\s+|moy\s+|последн\w+\s+)?(?:лок[ао]льн\w*\s*хост|local\s*host|loc?aln\w*\s*host\w*|localhost)|"
                        r"это|eto|его|ego|(?:мой\s+|наш\s+|moy\s+|последн\w+\s+|этот\s+)?(?:сайт|sayt|страниц\w*))"
                        r"(?:\s+(?:ещё\s+раз|снова|пожалуйста))?\s*[.!]*$", re.I)
URL = re.compile(r"(?:localhost|127\.0\.0\.1):(\d{2,5})", re.I)
STOP = re.compile(r"(останови|выключи|заверши|убей|ostanovi|vyklyuchi|stop)\w*\s+(?:все\s+|vse\s+)?"
                  r"(сайт|сервер|localhost|лок[ао]льн|sayt|server|local)", re.I)
LIST = re.compile(r"(как\w*|kak\w*|qaysi)\s+(сайт|сервер|sayt|server)\w*\s+(запущен|работа|zapushen|rabota|ishla)"
                  r"|(запущенн|zapushenn)\w*\s+(сайт|sayt)", re.I)
HOSTWORD = re.compile(r"localhost|лок[ао]льн\w*\s*хост|local\s*host|loc?aln\w*\s*host", re.I)
IMPROVE = re.compile(r"(ещ[её]|eщ[её]|y?w[eo]|esh?[cs]?h?e|e[sw]?che|eshe)\s+(лучше|красивее|l[uy]t?c?h?s?h?e|lu[ct]she|lute|krasivee)"
                     r"|улучши|переделай|доработай|измени|поменяй|добавь|убери|сделай\s+(лучше|красивее)"
                     r"|uluchshi|peredelay|peredelai|dorabotay|izmeni|pomenyay|dobav|uberi|sdela[iy]\s+(luchshe|lute|krasivee)", re.I)
# hunt-c HC9: «добавь напоминание», «убери звук», «поменяй обои» в течение часа после сайта уходили в переделку сайта
NOT_SITE_EDIT = re.compile(r"напомин|таймер|будильник|громк|звук|яркост|обо[ийе]\b|обоя|заметк|задач|календар|встреч|песн|музык|"
                           r"плейлист|контакт|покупк|расход|ролик|видео|шортс|фото|файл|папк|wi-?fi|вайфай|блютуз|bluetooth|тем[уа]\s+мак|"
                           r"напоминан|eslat|budilnik|ovoz|gromk", re.I)
ABOUT_ME = re.compile(r"обо\s*мне|про\s+меня|портфолио|ob\s*o?mne|obomne|pro\s+menya|portfolio|o\s+sebe|haqimda", re.I)


# ---------- состояние ----------
def _load() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _save(st: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def running() -> dict:
    st = _load()
    live = {k: v for k, v in st.items() if k == "_last" or (_alive(v.get("pid", 0)) and probe(v["port"]))}
    if live != st:
        _save(live)
    return live


def _say_first(text: str) -> None:
    try:
        import altron
        altron.progress(text)
    except Exception:  # noqa: BLE001
        pass


def _emit(line: str) -> None:
    try:
        import installer
        installer.emit(line)
    except Exception:  # noqa: BLE001
        pass


# ---------- сеть ----------
_NOPROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 04.12 night: localhost — мимо системного прокси


def probe(port: int, timeout: float = 1.5) -> bool:
    try:
        with _NOPROXY.open(f"http://127.0.0.1:{port}/", timeout=timeout) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def port_free(port: int) -> bool:
    if port in RESERVED:
        return False
    for host in ("127.0.0.1", "0.0.0.0"):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, port))
            except OSError:
                return False
    return True


def free_port() -> int | None:
    used = {v["port"] for v in _load().values()}
    return next((p for p in PORTS if p not in used and port_free(p)), None)


# ---------- сайт ----------
BASE_FACTS = [str(x) for x in (OWN.cfg().get("owner_facts") or [])] or [  # факты о хозяине для сайта-портфолио — config: owner_facts
              
              
              
              "Сделал своего голосового ИИ-помощника «Альтрон» на MacBook"]
GOOD = re.compile(r"канал|youtube|шортс|обзор|instagram|telegram|подписчик|видео|ролик|истори", re.I)
NOISE = re.compile(r"localhost|не знает|готов запомнить|уведомлен|дашборд|dashboard|reminders|аудит|пароль|ключ|token|"
                   r"не подключ|\d{9,}|хочет установить", re.I)


def owner_facts(n: int = 25) -> str:
    lines = list(BASE_FACTS)
    try:
        lines += [l.strip("- ").strip() for l in (OWNER / "owner.md").read_text(encoding="utf-8").splitlines() if l.strip()]
    except OSError:
        pass
    try:
        for l in reversed((OWNER / "facts.jsonl").read_text(encoding="utf-8").splitlines()[-400:]):
            t = json.loads(l).get("text", "")
            if t and GOOD.search(t) and not NOISE.search(t):
                lines.append(t)
    except Exception:  # noqa: BLE001
        pass
    seen, out = set(), []
    for l in lines:
        k = l.lower()[:40]
        if k not in seen:
            seen.add(k)
            out.append(l)
    return "\n".join(f"- {l}" for l in out[:n])


_TR = dict(zip("абвгдеёзийклмнопрстуфхцыэ", "abvgdeeziyklmnoprstufhcye")) | {
    "ж": "zh", "ч": "ch", "ш": "sh", "щ": "sch", "ю": "yu", "я": "ya", "ъ": "", "ь": ""}
_STOPW = {"сделай", "напиши", "создай", "сверстай", "набросай", "мне", "нам", "сайт", "сайта", "сайт-визитку", "визитку",
          "для", "про", "и", "на", "запусти", "открой", "localhost", "моей", "моего", "мой", "мою", "красивый", "простой",
          "небольшой", "одностраничный", "лендинг", "страницу", "пожалуйста", "о", "об", "по", "в", "с"}


def slugify(text: str, about_me: bool) -> str:
    if about_me:
        return str(OWN.cfg().get("portfolio_slug") or "my-portfolio")
    # 04.12 night: кириллица → латиница («сайт для кофейни» → site-kofeyni, а не site-1203-0354)
    low = " ".join(w for w in re.findall(r"[\w-]+", text.lower()) if w not in _STOPW and not w.startswith("сайт"))
    low = "".join(_TR.get(ch, ch) for ch in low)
    words = re.findall(r"[a-zA-Z0-9]+", low)
    words = [w for w in words if w not in {"napiwi", "napishi", "sdelay", "sayt", "sayta", "site", "i", "na", "zapusti",
                                            "localhost", "local", "host", "lokalnom", "localnom", "hoste", "dlya", "kod", "pro"}]
    return ("site-" + "-".join(words[:3])) if words else f"site-{time.strftime('%m%d-%H%M')}"


def generate(text: str, about_me: bool) -> tuple[str, str]:
    """Возвращает (html, модель). Мозг — цепочка coder; если не вышло — свой шаблон."""
    import open_brain
    facts = owner_facts() if about_me else ""
    tok = ""
    try:
        import webdev_ext
        tok = webdev_ext._tokens_css()
    except Exception:  # noqa: BLE001
        pass
    prompt = ("Сделай ОДИН файл index.html: красивый современный одностраничный сайт. Весь CSS и JS внутри файла, "
              "без внешних библиотек и картинок (можно эмодзи, градиенты, CSS-анимации). Тёмная тема, адаптивно для телефона, "
              "язык страницы — русский. Не выдумывай телефоны, e-mail и адреса. Верни только код в блоке ```html.\n"
              f"Просьба хозяина: {text}\n")
    if tok:
        prompt += "Используй эти дизайн-токены (вставь их в <style> и бери цвета/отступы/радиусы из переменных):\n" + tok + "\n"
    if about_me:
        prompt += (f"Это сайт-портфолио о хозяине по имени {OWN.name()}. Используй только эти факты (выбери главное, "
                   f"сгруппируй: кто он, проекты/каналы, чем занимается, контакты-заглушки «скоро»):\n{facts}\n")
    why = ""
    page = _fast_html(prompt, 8000)   # 04.12 night: Claude Haiku стримом — ~20 с, 15–20 КБ; Groq-цепочка — запасная
    if page:
        return page
    for attempt in range(2):
        try:
            out, model = open_brain.chat("coder", [{"role": "user", "content": prompt}], max_tokens=8000,
                                         temperature=0.4, timeout=150)
        except Exception as e:  # noqa: BLE001
            why = str(e)[:200]
            continue
        out = re.sub(r"<think>.*?</think>", "", out, flags=re.S)
        m = re.search(r"```html?\s*\n(.*?)(?:```|\Z)", out, re.S | re.I) or re.search(r"(<!DOCTYPE html.*</html>)", out, re.S | re.I)
        if m and "<body" in m.group(1).lower():
            return m.group(1).strip(), model
        why = f"{model} вернул не HTML"
    if why:
        _emit(f"_Мозг не справился ({why[:120]}) — делаю по своему шаблону._")
    return template(facts if about_me else text), "шаблон"


STAGES = [("<style", "_Пишу оформление…_"), ("</style>", "_Стили готовы — пишу шапку…_"), ("<section", "_Шапка готова — пишу разделы…_"),
          ("<footer", "_Разделы готовы — пишу подвал…_")]


def _fast_html(prompt: str, max_tokens: int) -> tuple[str, str] | None:
    """Claude Haiku через claude_fast, стримом; по ходу — строки прогресса в чат. None — не вышло (тогда Groq)."""
    try:
        import claude_fast
        buf, said, t0 = "", set(), time.time()
        for d in claude_fast.stream([{"role": "user", "content": prompt}], model="claude-haiku-5-5",
                                    max_tokens=max_tokens, timeout=60):
            buf += d
            low = buf[-400:].lower()
            for tag, line in STAGES:
                if tag not in said and tag in low:
                    said.add(tag)
                    _emit(line)
            if time.time() - t0 > 75:
                break
    except Exception as e:  # noqa: BLE001
        _emit(f"_Claude не ответил ({type(e).__name__}) — пишу через запасной мозг…_")
        return None
    m = re.search(r"```html?\s*\n(.*?)(?:```|\Z)", buf, re.S | re.I) or re.search(r"(<!DOCTYPE html.*)", buf, re.S | re.I)
    if not m or "<body" not in m.group(1).lower():
        return None
    page = m.group(1).strip()
    if "</html>" not in page.lower():       # оборвался по лимиту — браузер простит, но закроем теги
        page += "\n<!--обрыв-->\n</body></html>"   # метка: improve() такую страницу не берёт (hunt-c HC10)
    return page, "claude-haiku-5-5"


def template(body: str) -> str:
    import html
    items = "".join(f"<li>{html.escape(l.lstrip('- '))}</li>" for l in body.splitlines() if l.strip())
    return f"""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>хозяин</title><style>body{{margin:0;font-family:-apple-system,Segoe UI,sans-serif;background:#0b0b0f;color:#eee}}
header{{padding:80px 24px;text-align:center;background:radial-gradient(circle at top,#7a0a12,#0b0b0f 70%)}}
h1{{font-size:48px;margin:0}}main{{max-width:760px;margin:auto;padding:24px}}li{{margin:10px 0;line-height:1.5}}</style></head>
<body><header><h1>хозяин</h1><p>Видео, техника и история</p></header><main><ul>{items}</ul></main></body></html>"""


# ---------- запуск ----------
def serve(name: str, folder: Path) -> tuple[int | None, str]:
    """Запускает сервер в фоне и ждёт 200. Возвращает (порт, ошибка)."""
    st = _load()
    old = st.get(name)
    if old and _alive(old["pid"]) and probe(old["port"]):
        return old["port"], ""
    port = free_port()
    if not port:
        return None, "нет свободного порта в 8100–8199"
    log = open(folder / ".server.log", "ab")
    cmd = ([sys.executable, "app_server.py", str(port)] if (folder / "app_server.py").exists()      # формы/чат/база (webdev_ext)
           else [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", str(folder)])
    p = subprocess.Popen(cmd, stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                         start_new_session=True, cwd=str(folder))
    for _ in range(40):
        if probe(port, 0.5):
            st[name] = {"pid": p.pid, "port": port, "dir": str(folder), "at": time.strftime("%Y-%m-%d %H:%M")}
            st["_last"] = st[name] | {"name": name, "t": time.time()}
            _save({k: v for k, v in st.items()})
            return port, ""
        if p.poll() is not None:
            break
        time.sleep(0.25)
    if p.poll() is None and probe(port, 3):   # 04.12 night: медленный первый ответ — ещё одна проверка, а не «не смог»
        st[name] = {"pid": p.pid, "port": port, "dir": str(folder), "at": time.strftime("%Y-%m-%d %H:%M")}
        st["_last"] = st[name] | {"name": name, "t": time.time()}
        _save(st)
        return port, ""
    try:
        p.terminate()
    except OSError:
        pass
    # 04.12 night: раньше сюда шёл хвост лога http.server («GET / HTTP/1.1 200 …») — он попадал в ответ и голос
    return None, f"сервер на порту {port} не ответил за 10 секунд (лог: ~/Altron-code/{folder.name}/.server.log)"


def open_url(url: str) -> bool:
    import apps
    return apps.chrome(url)


def create(text: str) -> str:
    about = bool(ABOUT_ME.search(text))
    name = slugify(text, about)
    folder = CODE_DIR / name
    folder.mkdir(parents=True, exist_ok=True)
    _say_first("Пишу сайт, секунд через двадцать открою.")
    _emit(f"_Пишу сайт в ~/Altron-code/{name}…_")
    html_code, model = generate(text, about)
    if (folder / "index.html").exists():
        _backup(folder)
    (folder / "index.html").write_text(html_code, encoding="utf-8")
    _emit(f"_Страница готова ({len(html_code) // 1024} КБ, {model}) — запускаю и проверяю…_")
    return launch(name, folder, "Сайт готов:")


def launch(name: str, folder: Path, head: str = "") -> str:
    """04.12 night: итог одной строкой — адрес; «останови сайт» знают и так."""
    port, err = serve(name, folder)
    if not port:
        return f"{head} Запустить не смог: {err}. Ничего не открыл.".strip()
    url = f"http://localhost:{port}/"
    tail = f"открыл {url} — страница отвечает." if open_url(url) else \
        f"работает на {url}, но Chrome не открылся — откройте ссылку сами."
    return f"{head or 'Сайт ' + name + ':'} {tail}".strip()


def _backup(folder: Path, keep: int = 3) -> None:
    """Старую версию — в .old/ рядом, хранить последние 3 (раньше index.bak-*.html копились без счёта)."""
    old = folder / ".old"
    old.mkdir(exist_ok=True)
    (old / f"index-{time.strftime('%m%d-%H%M%S')}.html").write_bytes((folder / "index.html").read_bytes())
    for f in sorted(old.glob("index-*.html"))[:-keep]:
        f.unlink(missing_ok=True)


def stop(text: str) -> str:
    st = running()
    sites = {k: v for k, v in st.items() if k != "_last"}
    if not sites:
        return "Сейчас ни один мой сайт не запущен."
    m = URL.search(text)
    targets = {k: v for k, v in sites.items() if (not m or v["port"] == int(m.group(1)))}
    if not targets:
        return f"Порт {m.group(1)} запускал не я — его не трогаю."
    done = []
    for k, v in targets.items():
        try:
            os.killpg(v["pid"], signal.SIGTERM)
        except OSError:
            try:
                os.kill(v["pid"], signal.SIGTERM)
            except OSError:
                pass
        done.append(f"{k} (порт {v['port']})")
    time.sleep(0.5)
    running()
    return "Остановил: " + ", ".join(done) + "."


def listing() -> str:
    sites = {k: v for k, v in running().items() if k != "_last"}
    if not sites:
        return "Сейчас ни один мой сайт не запущен."
    return "Запущены:\n" + "\n".join(f"- {k}: http://localhost:{v['port']}/ ({v['dir']})" for k, v in sites.items())


def improve(text: str) -> str:
    """«ещё лучше сделай», «переделай портфолио», «добавь раздел …» — правит последний сайт и открывает заново."""
    _say_first("Переделываю сайт, примерно полминуты.")
    import open_brain
    last = _load().get("_last") or {}
    folder = Path(last.get("dir", ""))
    page = folder / "index.html"
    if not page.exists():
        return "Не нашёл последний сайт. Скажите: «напиши сайт-портфолио обо мне и запусти на localhost»."
    cur = page.read_text(encoding="utf-8", errors="ignore")
    _emit(f"_Улучшаю сайт ~/Altron-code/{folder.name}…_")
    facts = owner_facts() if "portfolio" in folder.name else ""
    prompt = ("Вот текущий index.html сайта. Улучши его по просьбе хозяина и верни ПОЛНЫЙ новый файл в блоке ```html. "
              "Всё внутри одного файла, без внешних библиотек и картинок, русский язык, не выдумывай телефоны/e-mail/адреса. "
              "Если просьба общая («сделай лучше») — заметно улучши дизайн: типографика, отступы, анимации появления, "
              "карточки, адаптив под телефон.\n"
              f"Просьба: {text}\n" + (f"Факты о хозяине:\n{facts}\n" if facts else "") + f"```html\n{cur[:30000]}\n```")
    new, model = "", ""
    got = _fast_html(prompt, 10000)   # 04.12 night: Haiku стримом с прогрессом (было: Groq 64 с молча)
    if got and "</html>" in got[0].lower() and "<!--обрыв-->" not in got[0]:
        new, model = got
    for _ in range(0 if new else 2):
        try:
            out, model = open_brain.chat("coder", [{"role": "user", "content": prompt}], max_tokens=12000,
                                         temperature=0.4, timeout=180)
        except Exception as e:  # noqa: BLE001
            model = str(e)[:150]
            continue
        out = re.sub(r"<think>.*?</think>", "", out, flags=re.S)
        m = re.search(r"```html?\s*\n(.*?)(?:```|\Z)", out, re.S | re.I)
        if m and "<body" in m.group(1).lower() and "</html>" in m.group(1).lower():
            new = m.group(1).strip()
            break
    if not new:
        return f"Улучшить не смог ({model or 'мозг вернул не HTML'}). Старый сайт не тронул: http://localhost:{last.get('port')}/"
    _backup(folder)
    page.write_text(new, encoding="utf-8")
    return launch(last["name"], folder, "Переделал сайт (старая версия — в папке .old):")


def open_last(text: str) -> str:
    m = URL.search(text)
    if m:
        port = int(m.group(1))
        if probe(port):
            return f"Открыл http://localhost:{port}/ — страница отвечает." if open_url(f"http://localhost:{port}/") \
                else f"http://localhost:{port}/ работает, но Chrome не открылся."
        return f"На localhost:{port} сейчас ничего не отвечает, поэтому не открываю. Скажите «напиши сайт … и запусти»."
    st = _load()
    last = st.get("_last")
    # 04.12 night: сначала — уже работающий сайт (последний, потом любой мой), открыть за доли секунды
    live = [(k, v) for k, v in st.items() if k != "_last" and _alive(v.get("pid", 0))]
    live.sort(key=lambda kv: kv[0] != (last or {}).get("name"))
    for k, v in live:
        if probe(v["port"], 0.7):
            url = f"http://localhost:{v['port']}/"
            return f"Открыл {url} ({k})." if open_url(url) else f"Сайт {k} работает на {url}, но Chrome не открылся."
    if not last:
        port = next((p for p in DEV_PORTS if probe(p, 0.2)), None)   # чужой дев-сервер (npm run dev и т.п.)
        if port:
            url = f"http://localhost:{port}/"
            return f"Открыл {url}." if open_url(url) else f"На {url} что-то работает, но Chrome не открылся."
        return "Я ещё не запускал ни одного сайта. Скажите, например: «сделай сайт-визитку и запусти»."
    folder = Path(last["dir"])
    if not (folder / "index.html").exists():
        return f"Папки {folder} больше нет — нечего запускать."
    return launch(last["name"], folder)


DEV_PORTS = (3000, 5173, 4200, 8000, 8080)


# ---------- вход из Альтрона ----------
def command(text: str) -> str | None:
    t = (text or "").strip()
    if not t or len(t) > 500 or t.startswith("$"):
        return None
    try:
        import webdev_ext
        r = webdev_ext.handle(t)
        if r:
            return r
    except Exception as e:  # noqa: BLE001
        return f"Не получилось: {type(e).__name__}: {str(e)[:150]}"
    if STOP.search(t):
        return stop(t)
    if LIST.search(t):
        return listing()
    last = _load().get("_last") or {}
    recent = time.time() - last.get("t", 0) < 3600
    if OPEN_LOCAL.match(t) and (re.search(r"host|хост|мой|наш|moy|последн", t, re.I) or recent
                                or (last and re.search(r"сайт|sayt|страниц", t, re.I))):
        return open_last(t)
    if URL.search(t) and re.match(r"^(открой|otkroy|otkroi|zapusti|запусти)", t, re.I):
        return open_last(t)
    if IMPROVE.search(t) and last and (re.search(SITE, t, re.I) or (recent and not NOT_SITE_EDIT.search(t))) \
            and not re.search(r"код|скрипт|kod|skript", t, re.I):
        return improve(t)
    if (CREATE.search(t) and re.search(LOCAL, t, re.I)) or (CREATE_DIRECT.search(t) and not NOT_SITE.search(t)):
        return create(t)
    if HOSTWORD.search(t) and re.search(r"запусти|zapusti|открой|otkroy|otkroi|покажи|pokaji|сделай|sdelay|sdelai", t, re.I):
        # 04.12 night: «открой локальный хост» больше не строит новый сайт (было 19–30 с) — открывает готовый.
        # Строим только по «сделай … на localhost» без описания — по прошлой просьбе из разговора.
        if re.search(r"сделай|sdelay|sdelai", t, re.I) and not recent:
            prev = earlier_request()
            if prev:
                return create(prev)
        return open_last(t)
    return None


def earlier_request() -> str:
    """Последняя просьба хозяина про сайт из разговора («сам сделай и запусти» после «напиши сайт…»)."""
    try:
        import altron
        for m in reversed(altron.recent_dialog(12)):
            c = m.get("content", "")
            if m.get("role") == "user" and re.search(SITE, c, re.I):
                return c
    except Exception:  # noqa: BLE001
        pass
    return ""


def selftest() -> bool:
    """Распознавание фраз + настоящий запуск/проверка/остановка сервера на временной папке (без Chrome и мозга)."""
    import tempfile
    global STATE_FILE, open_url
    phr = {"напиши сайт-портфолио обо мне и запусти на localhost": True,
           "napiwi kod dlya sayta obomne i zapusti na localnom hoste": True,
           "открой youtube": False, "напиши скрипт для переименования файлов": False, "открой сайт kun.uz": False}
    if any(bool(CREATE.search(t) and re.search(LOCAL, t, re.I)) != v for t, v in phr.items()):
        return False
    direct = {"сделай мне сайт для барбершопа": True, "напиши сайт про мою компанию": True, "сделай интернет-магазин": True,
              "сделай сайт-визитку кофейни": True, "сделай скриншот сайта": False, "напиши скрипт для парсинга сайта": False,
              "открой сайт kun.uz": False, "как сделать сайт": False}
    if any(bool(CREATE_DIRECT.search(t) and not NOT_SITE.search(t)) != v for t, v in direct.items()):
        return False
    if not all(OPEN_LOCAL.match(t) for t in ("открой мой сайт", "тогда открой локальный хост", "открой localhost")):
        return False
    if not (STOP.search("останови сайт") and LIST.search("какие сайты запущены")):
        return False
    real_state, real_open = STATE_FILE, open_url
    tmp = Path(tempfile.mkdtemp())
    STATE_FILE, opened = tmp / "webdev.json", []
    open_url = lambda u: opened.append(u) or True  # noqa: E731
    try:
        (tmp / "index.html").write_text("<html><body>ok</body></html>", encoding="utf-8")
        r = launch("selftest", tmp)
        port = _load().get("selftest", {}).get("port")
        good = bool(port) and port not in RESERVED and probe(port) and opened and "localhost" in r
        good = good and "selftest" in listing() and "Остановил" in stop("останови сайт")
        time.sleep(0.5)
        import webdev_ext
        return bool(good and not probe(port)) and webdev_ext.selftest()
    finally:
        for v in _load().values():
            try:
                os.kill(v["pid"], signal.SIGTERM)
            except OSError:
                pass
        STATE_FILE, open_url = real_state, real_open

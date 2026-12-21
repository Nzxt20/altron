"""Хозяин, его дело и пути — только из настроек (config/config.yaml), без личного в коде.

У каждого пользователя свои значения: owner, city, language, address (ты/вы), shop, channels, api_dir.
Пустые значения — общие слова («хозяин», «мой магазин»), ничего не ломается.

Пути:
  данные (memory, cache, logs)  — ALTRON_DATA или data_dir, по умолчанию папка рядом с кодом;
  ключи сервисов (<Сервис>/*.txt) — ALTRON_API_DIR или api_dir, по умолчанию <папка кода>/keys;
  модели Ollama                   — ALTRON_OLLAMA или ollama_dir, по умолчанию ~/.ollama.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG_FILE = Path(os.environ.get("ALTRON_CONFIG") or ROOT / "config" / "config.yaml")   # ALTRON_CONFIG — для тестов
_CACHE: dict = {"mt": None, "cfg": {}}


def cfg() -> dict:
    """Настройки (перечитываются, если файл изменился — «зови меня …» действует сразу)."""
    try:
        mt = CFG_FILE.stat().st_mtime
    except OSError:
        return _CACHE["cfg"]
    if mt != _CACHE["mt"]:
        try:
            import yaml
            _CACHE["cfg"] = yaml.safe_load(CFG_FILE.read_text(encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            pass
        _CACHE["mt"] = mt
    return _CACHE["cfg"]


def _s(key: str, default: str = "") -> str:
    v = cfg().get(key)
    return str(v).strip() if v not in (None, "") else default


# ---------- имя и обращение ----------
_GENERIC = {"nom": "хозяин", "gen": "хозяина", "dat": "хозяину", "ins": "хозяином", "pre": "хозяине"}
_PLACEHOLDER = re.compile(r"^(имя хозяина|хозяин|owner|your name|ваше имя)$", re.I)


def known() -> bool:
    """Имя хозяина задано (иначе Альтрон начнёт знакомство)."""
    n = _s("owner")
    return bool(n) and not _PLACEHOLDER.match(n)


def _decline(n: str, case: str) -> str:
    if case == "nom" or not re.fullmatch(r"[А-ЯЁа-яё\-]+", n):
        return n          # латиница и составные имена не склоняем
    low = n.lower()
    if low[-1] in "аеёиоуыэюя" and low[-1] not in "ая":
        return n          # Тимо, Ли — не склоняются
    if low.endswith("ия"):
        return n[:-1] + {"gen": "и", "dat": "и", "ins": "ей", "pre": "и"}[case]
    if low[-1] == "я":
        return n[:-1] + {"gen": "и", "dat": "е", "ins": "ей", "pre": "е"}[case]
    if low[-1] == "а":
        soft = len(low) > 1 and low[-2] in "гкхжшчщ"
        return n[:-1] + {"gen": "и" if soft else "ы", "dat": "е", "ins": "ой", "pre": "е"}[case]
    if low[-1] in "йь":
        return n[:-1] + {"gen": "я", "dat": "ю", "ins": "ем", "pre": "е"}[case]
    ins = "ем" if low[-1] in "жшчщц" else "ом"
    return n + {"gen": "а", "dat": "у", "ins": ins, "pre": "е"}[case]


def name(case: str = "nom") -> str:
    """Имя хозяина в падеже: nom (хозяин), gen (хозяина), dat (хозяину), ins (хозяином), pre (хозяине).
    Нет имени — «хозяин» в том же падеже. Свои формы можно задать: owner_forms: {gen: …, dat: …}."""
    if not known():
        return _GENERIC.get(case, "хозяин")
    forms = cfg().get("owner_forms") or {}
    if isinstance(forms, dict) and forms.get(case):
        return str(forms[case])
    return _decline(_s("owner"), case)


def call() -> str:
    """Как обратиться в начале фразы: «хозяин» или, если имени нет, пусто."""
    return _s("owner") if known() else ""


def formal() -> bool:
    """Обращение на «вы» (address: вы) или на «ты» (address: ты, по умолчанию)."""
    return _s("address", "ты").lower() in ("вы", "vy", "formal", "siz")


def language() -> str:
    return _s("language", "ru")


def write_ui_lang() -> str:
    """Чёлка (ui/notch.html) подписывает «Думаю…/Готово» на языке Альтрона, не системы: ui/notch-lang.js."""
    lang = (language() or "ru")[:2]
    p = Path(__file__).resolve().parent.parent / "ui" / "notch-lang.js"
    txt = f'window.ALTRON_LANG = "{lang if lang.isalpha() else "ru"}";\n'
    try:
        if not p.exists() or p.read_text(encoding="utf-8") != txt:
            p.write_text(txt, encoding="utf-8")
    except OSError:
        pass
    return lang


LANG_NAMES = {"ru": "русский", "uz": "узбекский", "en": "английский", "kk": "казахский", "tr": "турецкий", "ky": "киргизский",
              "tg": "таджикский", "az": "азербайджанский", "uk": "украинский", "de": "немецкий"}


def audience_langs() -> str:
    """Языки аудитории для промптов контента: language + узбекский, если uzbek: true. «узбекский и русский»."""
    langs = [LANG_NAMES.get(language(), language())]
    if str(cfg().get("uzbek", "")).lower() in ("true", "1", "yes") and "узбекский" not in langs:
        langs.insert(0, "узбекский")
    return " и ".join(langs)


def city(lang: str = "ru") -> str:
    """Город хозяина: city_ru (по-русски) или city (латиницей, для погоды). Пусто — не задан."""
    if lang == "en":
        return _s("city")
    return _s("city_ru") or _s("city")


def tz() -> str:
    return _s("timezone") or (os.environ.get("TZ") or "")


# ---------- дело хозяина: магазин и каналы ----------
def brand() -> str:
    """Канал/магазин хозяина (brand); пусто — «мой магазин» в текстах."""
    return _s("brand")


def shop(key: str, default: str = "") -> str:
    """shop: {name, city, address, phone, telegram, site, youtube, instagram} из настроек."""
    sh = cfg().get("shop") or {}
    v = sh.get(key) if isinstance(sh, dict) else None
    if not v and key == "name":
        v = brand()
    if not v and key == "city":
        v = city()
    return str(v).strip() if v else default


def shop_line() -> str:
    """«Магазин, город, адрес, телефон» — для промптов и подписей; только заданные части."""
    return ", ".join(x for x in (shop("name"), shop("city"), shop("address"), shop("phone")) if x)


def channel(key: str, default: str = "") -> str:
    """channels: {main: «…», history: «…»} — названия YouTube-каналов хозяина."""
    ch = cfg().get("channels") or {}
    v = ch.get(key) if isinstance(ch, dict) else None
    if not v and key == "main":
        v = brand()
    return str(v).strip() if v else default


# ---------- пути ----------
def data_dir() -> Path:
    v = os.environ.get("ALTRON_DATA") or _s("data_dir")
    return Path(v).expanduser() if v else ROOT


def api_dir() -> Path:
    """Папка ключей сервисов: <api_dir>/<Сервис>/<файл>.txt."""
    v = os.environ.get("ALTRON_API_DIR") or _s("api_dir")
    return Path(v).expanduser() if v else ROOT / "keys"


def api_file(svc: str, fname: str) -> Path:
    return api_dir() / svc / fname


def ollama_dir() -> Path:
    v = os.environ.get("ALTRON_OLLAMA") or _s("ollama_dir")
    return Path(v).expanduser() if v else Path.home() / ".ollama"


def protected() -> list[str]:
    """Папки, куда агенты не пишут без спроса: код Альтрона и ключи."""
    return [str(ROOT.parent if ROOT.parent.name == "agents" else ROOT), str(api_dir())]


def need_key(svc: str, files: str, extra: str = "") -> str:
    """Единый ответ «нужен ключ»: функция не ломается, а говорит, куда положить ключ."""
    return f"Готово, нужен ключ: {svc} — {files} в {api_dir() / svc}/." + (f" {extra}" if extra else "")


# ---------- запись (знакомство, «зови меня …») ----------
def save(**kv) -> None:
    """Записать значения верхнего уровня в config.yaml, сохранив комментарии и остальные строки."""
    CFG_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        text = CFG_FILE.read_text(encoding="utf-8")
    except OSError:
        ex = ROOT / "config.example" / "config.yaml"
        text = ex.read_text(encoding="utf-8") if ex.exists() else ""
    for k, v in kv.items():
        val = str(v).replace("\n", " ").strip()
        line = f"{k}: {val}"
        pat = re.compile(rf"^{re.escape(k)}:[^\n]*$", re.M)
        if pat.search(text):
            # комментарий в конце строки сохраняем
            text = pat.sub(lambda m: line + (("   " + m.group(0)[m.group(0).index(" #"):].strip())
                                             if " #" in m.group(0) else ""), text, count=1)
        else:
            text = text.rstrip("\n") + f"\n{line}\n"
    CFG_FILE.write_text(text, encoding="utf-8")
    _CACHE["mt"] = None
    try:   # живой процесс тоже видит новое значение
        import sys
        A = sys.modules.get("altron") or sys.modules.get("__main__")
        if A is not None and isinstance(getattr(A, "CFG", None), dict):
            A.CFG.update(kv)
    except Exception:  # noqa: BLE001
        pass


def shop_desc() -> str:
    """«Название (город)» для промптов; пусто — «мой магазин»."""
    n, c = shop("name"), shop("city")
    return f"{n} ({c})" if n and c else (n or (f"магазин ({c})" if c else "мой магазин"))


def contact(lang: str = "ru") -> str:
    """«@ник или +телефон» из shop; пусто — «контакты магазина»."""
    parts = [x for x in (shop("telegram"), shop("phone")) if x]
    sep = " yoki " if lang == "uz" else " или "
    return sep.join(parts) or ("do'kon kontaktlari" if lang == "uz" else "контакты магазина")


def ext_disk() -> str | None:
    """Внешний диск, на котором стоит Альтрон (/Volumes/<имя>), или ext_disk из настроек; иначе None."""
    v = _s("ext_disk")
    if v:
        return v
    p = ROOT.resolve().parts
    return "/" + "/".join(p[1:3]) if len(p) > 2 and p[1] == "Volumes" else None


def site_host() -> str:
    """Сайт магазина без https:// и слеша в конце (example.com)."""
    return re.sub(r"^https?://", "", shop("site")).rstrip("/")

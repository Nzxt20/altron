"""«выложи последний шортс» / «выложи шортс 2 [из v2] [по ссылке|публично]» — загрузка готового шортса на YouTube.

Шортсы делает core/shorts.py: shorts/<имя>/short-N.mp4 + shorts.json (заголовки).
Загружает youtube-mcp-cli (<папка проектов>/youtube-mcp-cli), вход Google — один раз, сам хозяин:
  keys/YouTube/client.json  — OAuth client (Desktop app) из Google Cloud, chmod 600;
  YOUTUBE_MCP_HOME=keys/YouTube — там же зашифрованный channels.json после login.
Логин: venv/bin/python core/yt_upload.py login  (откроется браузер, хозяин входит сам).
Публикация — только после «да» (state["pending"], риск high). Уже выложенные: memory/youtube/uploaded.json.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
SHORTS = ROOT / "shorts"
HOME = Path(str(OWN.api_dir() / 'YouTube'))
CLIENT = HOME / "client.json"
CLI = Path(str(OWN.cfg().get("youtube_cli") or "~/youtube-mcp-cli/dist/index.js")).expanduser()
NODE = os.path.expanduser("~/.local/bin/node")
DONE = ROOT / "memory" / "youtube" / "uploaded.json"
LOGIN_AT = HOME / "login_at.txt"          # время последнего входа (с 30.11 приложение «In production» — вход не истекает)
REMINDED = ROOT / "memory" / "youtube" / "relogin_reminded.txt"
TTL_DAYS = 36500   # приложение Google «In production» с 2026-11-30 — вход не истекает (было 7 дней в Testing)
NOT_READY = ("YouTube ещё не подключён для загрузки. Нужен вход в Google (один раз): "
             f"файл client.json в {OWN.api_dir()}/YouTube и `venv/bin/python core/yt_upload.py login`.")
PRIV_RU = {"private": "приватно (видите только вы)", "unlisted": "по ссылке", "public": "публично"}


def env() -> dict:
    e = dict(os.environ, YOUTUBE_MCP_HOME=str(HOME))
    try:   # 21.12: ключ входа привязан к имени Мака, а оно меняется от сети — 12–19.12 загрузки стояли («not_configured»).
        pin = (HOME / "machine.txt").read_text(encoding="utf-8").strip()   # имя, под которым зашифрован channels.json
        if pin:
            e["YOUTUBE_MCP_MACHINE"] = pin
    except OSError:
        pass
    e["PATH"] = os.path.dirname(NODE) + ":/opt/homebrew/bin:" + e.get("PATH", "/usr/bin:/bin")
    try:
        j = json.loads(CLIENT.read_text(encoding="utf-8"))
        j = j.get("installed") or j.get("web") or j
        e["YOUTUBE_CLIENT_ID"], e["YOUTUBE_CLIENT_SECRET"] = j["client_id"], j["client_secret"]
    except (OSError, ValueError, KeyError):
        pass
    return e


def ready() -> bool:
    return (HOME / "channels.json").exists() and CLIENT.exists()


def done() -> dict:
    try:
        return json.loads(DONE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


SHARED_MAX_24H = 6   # 21.12 аудит #344: квота проекта Google 10 000 ед./сутки, загрузка = 1600 → не больше 6 на ОБА канала


def shared_uploads_24h(root: Path | None = None) -> int:
    """Загрузки за сутки через общий client.json: канал истории (videos/history/*/uploaded.txt) + остальные (uploaded.json)."""
    root = root or ROOT
    t = time.time() - 86400
    n = 0
    for f in (root / "videos" / "history").glob("*/uploaded.txt"):
        try:
            n += f.stat().st_mtime > t
        except OSError:
            pass
    try:
        up = json.loads((root / "memory" / "youtube" / "uploaded.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        up = {}
    for k, v in up.items():
        if "videos/history" in str(k) or not isinstance(v, dict):
            continue   # канал истории уже посчитан по uploaded.txt
        try:
            n += time.mktime(time.strptime(str(v.get("at", ""))[:19], "%Y-%m-%d %H:%M:%S")) > t
        except ValueError:
            pass
    return n


def folders() -> list[Path]:
    """Папки с шортсами, новые первыми (по полю made, иначе по времени файла)."""
    out = []
    for f in SHORTS.glob("*/shorts.json"):
        try:
            made = json.loads(f.read_text(encoding="utf-8")).get("made") or ""
        except (OSError, ValueError):
            continue
        out.append((made or time.strftime("%FT%T", time.localtime(f.stat().st_mtime)), f.parent))
    return [p for _, p in sorted(out, reverse=True)]


def items(folder: Path) -> list[dict]:
    d = json.loads((folder / "shorts.json").read_text(encoding="utf-8"))
    res = []
    for k, s in enumerate(d.get("shorts", []), 1):
        f = folder / (s.get("file") or f"short-{k}.mp4")
        if f.exists():
            res.append({"file": str(f), "n": k, "folder": folder.name, "title": (s.get("title") or folder.name).strip(),
                        "why": s.get("why", ""), "thumb": str(f.with_suffix(".jpg"))})
    return res


def pick(num: int | None, name: str | None) -> dict | None:
    """Шортс номер num (или первый ещё не выложенный) из папки name (или самой свежей)."""
    up = done()
    fs = folders()
    if name:
        fs = [f for f in fs if f.name.lower() == name.lower()]
    for f in fs:
        its = items(f)
        if num:
            return next((x for x in its if x["n"] == num), None)
        for x in its:
            if x["file"] not in up:
                return x
        if name:
            return None
    return None


def _ready_meta(file: str) -> dict:
    """Готовые название/описание/теги из автопилота yt_channel (ready/published) для этого файла; иначе — только базовые теги."""
    try:
        import yt_channel as YC
        st = YC.load()
        for it in st.get("ready", []) + st.get("published", []):
            if it.get("file") == file:
                return it
        return {"tags": list(YC.TAGS_BASE)}
    except Exception:  # noqa: BLE001
        return {}


def meta(x: dict) -> dict:
    rm = _ready_meta(x["file"])   # 21.12 аудит #380: было описание = название и один тег «shorts»
    title = (rm.get("title") or x["title"])[:100]
    if "#shorts" not in title.lower() and len(title) + 8 <= 100:
        title += " #shorts"
    title = re.sub(r"[<>]", "", title)
    desc = rm.get("description") or ""
    if "#shorts" not in desc.lower():
        desc = (desc or x["title"]) + "\n\n#shorts"
    desc = re.sub(r"[<>]", "", desc)[:4900]
    tags = list(dict.fromkeys(["shorts", *[str(t)[:30] for t in rm.get("tags") or []]]))[:15]
    return {"title": title, "description": desc, "tags": tags}


MAIN_ACCOUNT = OWN.channel("main")   # с двумя каналами youtube-mcp требует --account, иначе отказ


def run_upload(x: dict, privacy: str, say=None) -> str:
    m = meta(x)
    cmd = [NODE, str(CLI), "upload-video", "--video-path", x["file"], "--title", m["title"],
           "--description", m["description"], "--made-for-kids=false", "--privacy-status", privacy,
           "--category-id", "28", "--account", x.get("account") or MAIN_ACCOUNT, "--wait", "--json"]
    for t in m["tags"]:
        cmd += ["--tags", t]
    if Path(x["thumb"]).exists() and os.path.getsize(x["thumb"]) < 2_000_000:
        cmd += ["--thumbnail-path", x["thumb"]]
    if privacy != "private":
        cmd.append("--confirm")      # хозяин уже сказал «да» Альтрону
    if say:
        say(f"Загружаю на YouTube: {Path(x['file']).name} ({os.path.getsize(x['file']) // 1_000_000} МБ)…")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, env=env(), timeout=1800)
    except subprocess.TimeoutExpired:
        return "Загрузка не успела за 30 минут, проверьте YouTube Studio."
    raw = r.stdout.strip()
    vid = None
    try:
        j = json.loads(raw[raw.find("{"):]) if "{" in raw else {}
        vid = (j.get("videoId") or j.get("video_id") or j.get("id")
               or (j.get("result") or {}).get("videoId") or (j.get("result") or {}).get("video_id"))
    except ValueError:
        pass
    if not vid:
        mm = re.search(r'"(?:videoId|video_id)"\s*:\s*"([\w-]{11})"', raw) or re.search(r"youtu\.be/([\w-]{11})", raw)
        vid = mm.group(1) if mm else None
    if r.returncode != 0 or not vid:
        err = re.sub(r"(ya29\.|1//)[\w.-]+", "***", (r.stderr or raw)[-300:])
        hint = " Похоже, истёк вход — скажите «перелогинь ютуб»." if r.returncode == 4 or "invalid_grant" in err else ""
        return f"Не получилось загрузить (код {r.returncode}): {err.strip()}{hint}"
    up = done()
    up[x["file"]] = {"id": vid, "url": f"https://youtu.be/{vid}", "privacy": privacy, "title": m["title"],
                     "at": time.strftime("%F %T")}
    DONE.parent.mkdir(parents=True, exist_ok=True)
    DONE.write_text(json.dumps(up, ensure_ascii=False, indent=1), encoding="utf-8")
    return f"Готово: «{m['title']}» на канале ({PRIV_RU[privacy]}) — https://youtu.be/{vid}"


LAT = {r"v[iy]lo[zj]h?[iy]|vıloji": "выложи", r"zagruzi": "загрузи", r"opublikuy": "опубликуй", r"zale[yj]": "залей",
       r"poslednu?[iy]?[iy]?": "последний", r"sledu[yj]u[sc]h?[iy]?[iy]?": "следующий", r"svej?zh?[iy][iy]?": "свежий",
       r"shorts[iy]": "шортсы", r"shorts|short": "шортс", r"nomer": "номер", r"iz": "из", r"po ss[iy]lke": "по ссылке",
       r"publichno": "публично", r"privatno": "приватно", r"na": "на", r"y[uo]tub[e]?|youtube": "ютуб",
       r"chto": "что", r"perelogin\w*": "перелогинь", r"voydi|vo[iy]di": "войди", r"v": "в", r"v[iy]lojen[a-z]*|vyloženo": "выложено", r"uje|uzhe": "уже"}


def lat(low: str) -> str:
    """«viloji posledniy shorts» → «выложи последний шортс» (хозяин часто пишет латиницей)."""
    if not re.search(r"[a-z]", low):
        return low
    for k, v in LAT.items():
        low = re.sub(rf"\b(?:{k})\b", v, low)
    return low


def login_age_days() -> float | None:
    try:
        t = time.mktime(time.strptime(LOGIN_AT.read_text().strip(), "%Y-%m-%d %H:%M:%S"))
    except (OSError, ValueError):
        return None
    return (time.time() - t) / 86400


def notify(text: str) -> None:
    subprocess.run(["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Альтрон"',
                    "-e", "end run", text], check=False, timeout=10)


def remind() -> None:
    """Раз в день, начиная с 6-го дня после входа: «перелогиньте YouTube». Зовёт демон yt_channel каждые 5 минут."""
    age = login_age_days()
    if age is None or age < TTL_DAYS - 1:
        return
    today = time.strftime("%F")
    try:
        if REMINDED.read_text().strip() == today:
            return
    except OSError:
        pass
    REMINDED.parent.mkdir(parents=True, exist_ok=True)
    REMINDED.write_text(today)
    left = TTL_DAYS - age
    when = f"через {max(1, round(left * 24))} ч" if left > 0 else "уже истёк"
    notify(f"Вход в YouTube {when}. Скажите мне «перелогинь ютуб».")


def relogin_bg() -> str:
    import threading

    def bg() -> None:
        r = subprocess.run([NODE, str(CLI), "login"], env=env(), capture_output=True, text=True, timeout=900)
        if r.returncode == 0:
            LOGIN_AT.write_text(time.strftime("%F %T"))
            for f in HOME.glob("*"):
                if f.is_file():
                    os.chmod(f, 0o600)
            REMINDED.unlink(missing_ok=True)
            notify("YouTube подключён заново.")   # 21.12 аудит #381: вход больше не истекает через 7 дней (TTL_DAYS)
        else:
            notify("Вход в YouTube не завершился. Скажите «перелогинь ютуб» ещё раз.")
    threading.Thread(target=bg, daemon=True).start()
    return "Открываю вход Google в браузере: выберите канал и нажмите «Разрешить»."


def command(text: str, state: dict) -> str | None:
    low = text.lower().strip(" .!?")
    low = re.sub(r"^(альтрон|altron)[,.!\s]*", "", lat(low))
    if re.search(r"(перелогин\w*|переподключи|войди|залогинь\w*|подключи)\s+(в\s+)?(ютуб|youtube)", low):
        if not CLIENT.exists():
            return NOT_READY
        state["pending"] = ("заново войти в YouTube (откроется браузер Google)", relogin_bg, time.time(),
                            "login:youtube", "high")
        age = login_age_days()
        left = f" Текущий вход истекает через {max(0, TTL_DAYS - age):.1f} дн." if age is not None else ""
        return f"Открыть вход Google для YouTube?{left} Скажите «да» или «нет»."
    if re.fullmatch(r"(что|какие шортсы) (я )?(уже )?выложен\w*( шортс\w*)?|выложенные шортс\w*", low):
        up = done()
        if not up:
            return "Пока ни одного шортса не выложено."
        return "Выложено:\n" + "\n".join(f"• {v['title']} — {v['url']} ({v['privacy']})" for v in up.values())
    m = re.match(r"^(выложи|загрузи|опубликуй|залей)\s+(последний\s+|следующий\s+|свежий\s+)?(шортс|шорт|short|shorts)"
                 r"(?!\w*\s+из\s+последн\w*\s+(видео|ролик))(\s*(номер\s*)?(\d+))?(\s+из\s+([\w.-]+))?(.*)$", low)
    if not m:
        return None
    num = int(m.group(7)) if m.group(7) else None
    name = m.group(9)
    rest = m.group(10) or ""
    privacy = "private"
    if re.search(r"по ссылке|unlisted|скрыт", low):
        privacy = "unlisted"
    elif re.search(r"публичн|public|для всех|открыт", low):
        privacy = "public"
    if rest.strip() and not re.search(r"ютуб|youtube|канал|по ссылке|unlisted|публичн|public|для всех|приват|private|скрыт|открыт", rest):
        return None
    if not ready():
        return NOT_READY
    x = pick(num, name)
    if not x:
        return "Не нашёл такой шортс." if (num or name) else "Все готовые шортсы уже выложены. Сделайте новые."
    again = done().get(x["file"])
    meta_ = meta(x)
    plan = (f"Выложу на YouTube:\n• файл: {x['folder']}/{Path(x['file']).name}\n• название: {meta_['title']}\n"
            f"• описание: {meta_['description'].replace(chr(10), ' ')}\n• доступ: {PRIV_RU[privacy]}\n• не для детей")
    if again:
        plan += f"\n⚠️ Этот шортс уже выложен: {again['url']}"
    spoken = bool(state.get("spoken"))

    def go() -> str:
        if spoken:      # голосом — грузим в фоне, чтобы не держать микрофон
            import threading

            def bg() -> None:
                res = run_upload(x, privacy)
                subprocess.run(["osascript", "-e", "on run argv", "-e",
                                'display notification (item 1 of argv) with title "Альтрон"', "-e", "end run", res[:200]],
                               check=False, timeout=10)
            threading.Thread(target=bg, daemon=True).start()
            return "Начал загрузку, пришлю уведомление."
        import installer
        return run_upload(x, privacy, say=installer.emit)

    state["pending"] = (f"выложить шортс «{meta_['title']}» на YouTube", go, time.time(), "publish:yt-short", "high")
    return plan + "\n\nВыкладываю? Скажите «да» или «нет»."


def login() -> None:
    if not CLIENT.exists():
        sys.exit(f"Нет {CLIENT}. Сначала сохраните туда OAuth client (Desktop app) из Google Cloud.")
    os.chmod(CLIENT, 0o600)
    r = subprocess.run([NODE, str(CLI), "login"], env=env(), check=False)
    if r.returncode == 0:
        LOGIN_AT.write_text(time.strftime("%F %T"))
    for f in HOME.glob("*"):
        if f.is_file():
            os.chmod(f, 0o600)


if __name__ == "__main__":
    if sys.argv[1:] == ["login"]:
        login()
    elif sys.argv[1:] == ["accounts"]:
        subprocess.run([NODE, str(CLI), "list-accounts"], env=env(), check=False)
    else:
        print(__doc__)

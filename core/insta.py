"""Анализ Instagram через agent-reach (вход делает хозяин: agent-reach add instagram; agent-reach login instagram).
Только чтение: профиль и последние посты → разбор мозгом Альтрона."""
from __future__ import annotations

import json
import re
import subprocess


class _LazyA:   # altron тяжёлый — грузим только для анализа (фон tick его не тянет)
    def __getattr__(self, k):
        import altron
        return getattr(altron, k)


A = _LazyA()

HOW = ("Instagram ещё не подключён. Хозяину один раз: в Терминале «agent-reach add instagram», "
       "затем «agent-reach login instagram» и войти в открывшемся окне.")


def reach(*args: str) -> dict | list | None:
    try:
        r = subprocess.run(["agent-reach", "instagram", *args], capture_output=True, text=True, timeout=120)
        return json.loads(r.stdout) if r.stdout.strip().startswith(("{", "[")) else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def analyze(username: str) -> str:
    username = username.strip(" @.")
    prof, posts = reach("profile", username), reach("posts", username, "--limit", "12")
    if not prof or (isinstance(prof, dict) and prof.get("error")):
        return HOW
    data = json.dumps({"profile": prof, "posts": posts}, ensure_ascii=False)[:12000]
    A.log("insta", user=username)
    return A.llm([{"role": "system", "content": A.system_prompt()},
                  {"role": "user", "content": f"Проанализируй Instagram @{username} по данным:\n{data}\n\n"
                   "Что заходит лучше всего (по лайкам/комментам), что хуже, 3 конкретных совета на неделю. Коротко."}],
                 max_tokens=900)


def handle(text: str) -> str:
    m = re.search(r"@?([A-Za-z0-9_.]{3,30})\s*$", text.strip())
    name = m.group(1) if m else A.CFG.get("instagram_username", "")
    return analyze(name) if name else "Скажите, чей профиль: «проанализируй инстаграм @username»."


# =====================================================================
# Публикация и директ через ОФИЦИАЛЬНЫЕ API (без входа в аккаунт, без парсинга)
# =====================================================================
# Ключи (chmod 600, кладёт хозяин — см. reports/insta-setup.md):
#   keys/Instagram/token.txt    — токен Instagram API with Instagram Login (бизнес/автор-аккаунт)
#   keys/Instagram/user_id.txt  — IG user id
#   keys/Postiz/api_key.txt (+ url.txt, по умолч. https://api.postiz.com/public/v1) — Postiz:
#       сам заливает файлы и постит в Instagram / TikTok / YouTube Shorts (кросс-постинг).
# Всё публикуемое: черновик → «да» хозяина (в чате или Telegram). Без ключа — «готово, нужен ключ».
import time  # noqa: E402
from pathlib import Path  # noqa: E402
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
KEYS = Path(str(OWN.api_dir()))
MEM = ROOT / "memory" / "insta"
DRAFTS = MEM / "drafts.json"
SEEN = MEM / "comments_seen.json"
CMODE = MEM / "comment_mode.txt"          # off | draft (по умолч.) | auto
GRAPH = "https://graph.instagram.com/v23.0"
PRICE_WORDS = re.compile(r"\b(narx\w*|нарх\w*|цен\w*|сколько|скока|qancha|канча|қанча|price|почём|stoimost\w*|стоим\w*)\b|\+\s*$|^\s*\+", re.I)
NEED_KEY = ("Готово, нужен ключ Instagram: токен «Instagram API with Instagram Login» в "
            f"{OWN.api_dir()}/Instagram/token.txt и user_id.txt (шаги — reports/insta-setup.md). "
            f"Или ключ Postiz в {OWN.api_dir()}/Postiz/api_key.txt.")


def _k(*p: str) -> str:
    f = KEYS.joinpath(*p)
    try:
        return f.read_text().strip() if f.exists() else ""
    except OSError:
        return ""


def graph_ready() -> bool:
    return bool(_k("Instagram", "token.txt") and _k("Instagram", "user_id.txt"))


def postiz_ready() -> bool:
    return bool(_k("Postiz", "api_key.txt"))


def g_call(method: str, path: str, **params) -> dict:
    import httpx
    params["access_token"] = _k("Instagram", "token.txt")
    r = httpx.request(method, f"{GRAPH}/{path}", params=params if method == "GET" else None,
                      data=params if method != "GET" else None, timeout=60)
    j = r.json()
    if r.status_code >= 400 or j.get("error"):
        raise RuntimeError(((j.get("error") or {}).get("message") or r.text)[:200])
    return j


# ---------- Postiz (кросс-постинг: Instagram, TikTok, YouTube Shorts) ----------
def pz(method: str, path: str, **kw) -> dict | list:
    import httpx
    base = _k("Postiz", "url.txt") or "https://api.postiz.com/public/v1"
    r = httpx.request(method, f"{base.rstrip('/')}/{path}", headers={"Authorization": _k("Postiz", "api_key.txt")},
                      timeout=300, **kw)
    r.raise_for_status()
    return r.json()


def pz_publish(files: list[Path], caption: str, nets: tuple[str, ...] = ("instagram", "tiktok", "youtube"), when: float | None = None) -> str:
    integ = [i for i in pz("GET", "integrations") if any(n in (i.get("identifier") or i.get("providerIdentifier") or "")
                                                          for n in nets)]
    if not integ:
        return "В Postiz не подключены каналы (Instagram/TikTok/YouTube) — подключите в веб-панели Postiz."
    media = []
    for f in files:
        with f.open("rb") as fh:
            media.append(pz("POST", "upload", files={"file": (f.name, fh)}))
    body = {"type": "schedule" if when else "now", "shortLink": False, "tags": [],
            "date": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(when or time.time())),
            "posts": [{"integration": {"id": i["id"]}, "settings": {"__type": i.get("identifier") or i.get("providerIdentifier")},
                       "value": [{"content": caption, "image": [{"id": m.get("id"), "path": m.get("path")} for m in media]}]}
                      for i in integ]}
    pz("POST", "posts", json=body)
    if when:
        return f"Запланировал на {time.strftime('%d.%m %H:%M', time.localtime(when))} через Postiz: " + ", ".join(i.get("name") or i.get("identifier", "?") for i in integ)
    return "Отправил в Postiz: " + ", ".join(i.get("name") or i.get("identifier", "?") for i in integ)


# ---------- Graph API: Reels / карусель (нужны публичные ссылки на файлы) ----------
def _wait_container(cid: str) -> None:
    for _ in range(60):
        st = g_call("GET", cid, fields="status_code").get("status_code")
        if st == "FINISHED":
            return
        if st == "ERROR":
            raise RuntimeError("Instagram не принял файл")
        time.sleep(5)
    raise RuntimeError("Instagram долго обрабатывает видео")


def graph_publish(kind: str, urls: list[str], caption: str) -> str:
    uid = _k("Instagram", "user_id.txt")
    if kind == "reel":
        c = g_call("POST", f"{uid}/media", media_type="REELS", video_url=urls[0], caption=caption, share_to_feed="true")["id"]
    else:
        kids = []
        for u in urls[:10]:
            is_v = u.lower().split("?")[0].endswith((".mp4", ".mov"))
            kids.append(g_call("POST", f"{uid}/media", is_carousel_item="true",
                               **({"media_type": "VIDEO", "video_url": u} if is_v else {"image_url": u}))["id"])
        for k in kids:
            _wait_container(k)
        c = g_call("POST", f"{uid}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption)["id"]
    _wait_container(c)
    pid = g_call("POST", f"{uid}/media_publish", creation_id=c)["id"]
    return f"Опубликовано в Instagram (id {pid})."


# ---------- черновики ----------
def _jload(p: Path, d):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def _jsave(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def make_draft(files: list[str], caption: str, kind: str = "", nets: list[str] | None = None, notify: bool = True) -> str:
    """Черновик поста (Reels/карусель/кросс-пост). Публикация — только «опубликуй черновик N» + «да»."""
    files = [str(Path(f).expanduser()) for f in files]
    kind = kind or ("reel" if len(files) == 1 and files[0].lower().endswith((".mp4", ".mov", ".m4v")) else "carousel")
    d = _jload(DRAFTS, [])
    did = (max([x["id"] for x in d] or [0]) + 1)
    d.append({"id": did, "kind": kind, "files": files, "caption": caption, "nets": nets or ["instagram"],
              "t": time.strftime("%F %T"), "status": "draft"})
    _jsave(DRAFTS, d)
    msg = (f"📝 Черновик Instagram №{did} ({'Reels' if kind == 'reel' else 'карусель'}"
           f"{' + ' + ', '.join(n for n in (nets or []) if n != 'instagram') if nets and len(nets) > 1 else ''}):\n"
           f"{caption[:600]}\nФайлы: {', '.join(Path(f).name for f in files)}\n"
           f"Опубликовать: напишите «опубликуй черновик {did}» и подтвердите «да».")
    if notify:
        try:
            import tg_bot
            tg_bot.push(msg)
        except Exception:  # noqa: BLE001
            pass
    return msg


def draft_problems(x: dict) -> list[str]:
    """Схема площадок (publish.validate) + магические байты/размер файлов и проверка публичных ссылок."""
    import publish
    bad = []
    for n in x.get("nets") or ["instagram"]:
        pl = {"youtube": "youtube", "tiktok": "tiktok", "instagram": "instagram", "telegram": "telegram"}.get(n)
        if pl:
            bad += [f"{pl}: {b}" for b in publish.validate(pl, {"caption": x["caption"], "description": x["caption"],
                                                                 "title": x["caption"].splitlines()[0][:100] if x["caption"] else "x"})
                    if pl != "youtube" or "заголовок" not in b]
    for f in x["files"]:
        bad += publish.check_url(f) if f.startswith("https://") else publish.check_file(f, "instagram")
    return bad


def publish_draft(did: int, when: float | None = None) -> str:
    d = _jload(DRAFTS, [])
    x = next((v for v in d if v["id"] == did), None)
    if not x:
        return f"Черновика {did} нет."
    probs = draft_problems(x)
    if probs:
        return "Не публикую, сначала поправьте:\n- " + "\n- ".join(probs)
    try:
        import security as S
        ok, why = S.limits.allow("post")
        if not ok:
            return f"Лимит публикаций: {why}"
    except Exception:  # noqa: BLE001
        pass
    files = [Path(f) for f in x["files"]]
    urls = [f for f in x["files"] if f.startswith("https://")]
    try:
        if postiz_ready() and not urls and all(f.exists() for f in files):   # 21.12 hunt-b: ссылки Postiz не берёт — был пост без видео
            res = pz_publish([f for f in files if f.exists()], x["caption"], tuple(x.get("nets") or ["instagram"]), when=when)
        elif graph_ready() and urls and len(urls) == len(files):
            res = graph_publish(x["kind"], urls, x["caption"])
        elif postiz_ready() and urls and not graph_ready():
            return ("Не публикую: в черновике ссылки, а Postiz заливает только файлы с Мака. "
                    "Скачайте файлы и сделайте черновик с путями (~/…), или подключите Instagram API для ссылок.")
        elif graph_ready():
            res = ("Instagram API берёт файлы только по публичной ссылке (https://…). Подключите Postiz (он сам заливает "
                   "файлы) или дайте ссылки на файлы в черновике.")
            return res
        else:
            return NEED_KEY
        x["status"] = "scheduled" if when else "posted"
        x["posted_t"] = when or time.time()
        _jsave(DRAFTS, d)
        if not when:
            try:
                import yt_pack
                yt_pack.track("instagram", str(did), x["caption"][:80])
            except Exception:  # noqa: BLE001
                pass
        return res
    except Exception as e:  # noqa: BLE001
        return f"Не опубликовалось: {str(e)[:200]}"


# ---------- комментарий «цена / narx» → прайс в директ ----------
def comment_mode() -> str:
    try:
        return CMODE.read_text().strip() or "draft"
    except OSError:
        return "draft"


def price_answer(caption: str, comment: str) -> str:
    """Текст для директа: строки прайса по модели из подписи поста/комментария. Нет в прайсе — «уточним»."""
    import sales
    f = sales.facts_for(comment) or sales.facts_for(caption or "")
    uz = bool(re.search(r"narx|qancha|нарх|қанча|канча", comment, re.I))
    if not f:
        return ("Assalomu alaykum! Narxini hozir aniqlab, yozamiz 🙏" if uz else "Здравствуйте! Сейчас уточним цену и напишем 🙏")
    head = "Assalomu alaykum! Narxlar:" if uz else "Здравствуйте! Цены:"
    tail = "Batafsil: " + OWN.contact("uz") if uz else "Подробнее: " + OWN.contact()
    return f"{head}\n{f}\n{tail}"


def poll_comments(send=None) -> list[dict]:
    """Раз в 10 мин (sales.tick): новые комменты с «цена/narx» → директ (private reply, оф. API).
    Режим draft (по умолчанию) — хозяину в Telegram черновики, auto — отправка сразу. Без ключа — ничего."""
    if not graph_ready() or comment_mode() == "off":
        return []
    uid = _k("Instagram", "user_id.txt")
    seen = set(_jload(SEEN, []))
    out = []
    for med in g_call("GET", f"{uid}/media", fields="id,caption,timestamp", limit=8).get("data", []):
        for c in g_call("GET", f"{med['id']}/comments", fields="id,text,username,timestamp", limit=50).get("data", []):
            if c["id"] in seen:
                continue
            seen.add(c["id"])
            if not PRICE_WORDS.search(c.get("text") or ""):
                continue
            try:
                import security as S
                S.taint_mark("instagram", c.get("username", ""))
            except Exception:  # noqa: BLE001
                pass
            txt = price_answer(med.get("caption") or "", c.get("text") or "")
            rec = {"comment": c["id"], "user": c.get("username"), "text": c.get("text"), "answer": txt}
            out.append(rec)
            try:
                import sales
                sales.touch("ig", c.get("username"), c.get("username"), c.get("text") or "")
            except Exception:  # noqa: BLE001
                pass
    _jsave(SEEN, sorted(seen)[-3000:])
    if not out:
        return out
    if comment_mode() == "auto":
        bad = []
        for r in out:
            try:   # 21.12 hunt-b: один сбой не теряет остальных (seen уже сохранён) — несработавшие в очередь «да»
                (send or dm_comment)(r["comment"], r["answer"])
            except Exception:  # noqa: BLE001
                bad.append(r)
        if bad:
            _jsave(MEM / "dm_queue.json", (_jload(MEM / "dm_queue.json", []) + bad)[-200:])
            _push("⚠️ Instagram: прайс в директ не ушёл " + ", ".join(f"@{r['user']}" for r in bad[:10]) +
                  ". Повторить: «отправь цены в директ» + «да».")
    else:
        q = _jload(MEM / "dm_queue.json", [])
        q += out
        _jsave(MEM / "dm_queue.json", q[-200:])
        try:
            import tg_bot
            tg_bot.push("💬 Instagram: спросили цену — " + ", ".join(f"@{r['user']}" for r in out[:10]) +
                        "\nОтправить им прайс в директ: «отправь цены в директ» + «да».")
        except Exception:  # noqa: BLE001
            pass
    return out


def dm_comment(comment_id: str, text: str) -> None:
    """Private reply на комментарий (официально: POST /<ig-id>/messages, recipient.comment_id; 1 сообщение, 7 дней)."""
    import httpx
    r = httpx.post(f"{GRAPH}/{_k('Instagram', 'user_id.txt')}/messages", timeout=30,
                   headers={"Authorization": f"Bearer {_k('Instagram', 'token.txt')}"},
                   json={"recipient": {"comment_id": comment_id}, "message": {"text": text[:1000]}})
    r.raise_for_status()
    try:
        import security as S
        S.undo.record(f"директ на комментарий {comment_id}", None, kind="send")
    except Exception:  # noqa: BLE001
        pass


def send_queue() -> str:
    q = _jload(MEM / "dm_queue.json", [])
    n, left = 0, []
    for r in q:
        try:
            dm_comment(r["comment"], r["answer"])
            n += 1
        except Exception:  # noqa: BLE001
            left.append(r)
    _jsave(MEM / "dm_queue.json", left)   # 21.12 hunt-b: несработавшие не стираем молча
    if not n and left:
        return f"Прайс в директ не ушёл никому ({len(left)}), оставил в очереди."
    return f"Отправил прайс в директ: {n}" + (f", не ушло: {len(left)} (остались в очереди)" if left else "") + "."


# ---------- голос / чат ----------
IG = re.compile(r"инстаграм\w*|instagram|инсту|рилс\w*|reels|карусел\w*|директ(?!ор)|tiktok|тикток", re.I)   # 21.12 hunt-b: не «директор»


def handle2(text: str, low: str, state: dict) -> str | None:
    try:
        import studio
        r = studio.route(text, low, state)
        if r is not None:
            return r
    except Exception:  # noqa: BLE001
        pass
    if not IG.search(low):
        return None
    if m := re.search(r"опубликуй\w*\s+черновик\w*\s+(\d+)", low):
        did = int(m.group(1))
        if not (graph_ready() or postiz_ready()):
            return NEED_KEY
        x = next((v for v in _jload(DRAFTS, []) if v["id"] == did), None)
        if x:
            probs = draft_problems(x)
            if probs:
                return "Не спрашиваю «да», сначала поправьте:\n- " + "\n- ".join(probs)
        when = None
        if re.search(r"запланируй", low):
            import content
            when, _ = content.when_from(text)
        state["pending"] = (f"{'запланировать' if when else 'опубликовать'} черновик Instagram №{did}",
                            lambda: publish_draft(did, when), time.time(), "publish:ig", "high")
        at = f" на {time.strftime('%d.%m %H:%M', time.localtime(when))}" if when else ""
        return f"{'Запланировать' if when else 'Опубликовать'} черновик №{did}{at}? Скажите «да» или «нет»."
    if re.search(r"черновик", low) and re.search(r"покажи|какие|список", low):
        d = [x for x in _jload(DRAFTS, []) if x["status"] == "draft"]
        return "\n".join(f"№{x['id']} {x['kind']}: {x['caption'][:80]}" for x in d[-10:]) or "Черновиков нет."
    if re.search(r"цен\w*\s+в\s+директ|прайс\w*\s+в\s+директ", low):
        q = _jload(MEM / "dm_queue.json", [])
        if not q:
            return "Очередь пустая: новых вопросов о цене в комментариях нет."
        if not graph_ready():
            return NEED_KEY
        state["pending"] = (f"отправить прайс в директ {len(q)} людям", send_queue, time.time(), "send:ig_dm", "high")
        return "\n".join(f"@{r['user']}: {r['answer'][:120]}" for r in q[:8]) + f"\n\nОтправить {len(q)}? Скажите «да»."
    if (m := re.search(r"(автоответ\w*|комментари\w*).{0,30}(выключ|включ|черновик)", low)) and ("директ" not in low or "коммент" in low):   # 21.12 hunt-b
        mode_ = "off" if "выключ" in m.group(2) else "auto" if "включ" in m.group(2) and "черновик" not in low else "draft"
        MEM.mkdir(parents=True, exist_ok=True)
        CMODE.write_text(mode_)
        return {"off": "Ответы на «цена» в комментариях выключены.", "auto": "Комментарии «цена/narx» → прайс в директ сразу.",
                "draft": "Комментарии «цена/narx» → сначала вам черновик."}[mode_]
    if m := re.search(r"(?:выложи|опубликуй|запости|сделай\s+пост|черновик)\w*.{0,40}?((?:~|/)\S+(?:\s*,\s*(?:~|/)\S+)*)(?:\s+(?:подпись|текст)\s*[:—-]?\s*(.+))?", text, re.I):
        files = [f.strip() for f in m.group(1).split(",")]
        nets = ["instagram"] + (["tiktok"] if re.search(r"tiktok|тикток|везде|кросс", low) else []) + \
            (["youtube"] if re.search(r"шортс|shorts|везде|кросс", low) else [])
        return make_draft(files, (m.group(2) or "").strip() or OWN.shop('name', 'мой магазин'), nets=nets, notify=False)
    if re.search(r"(?<!авто)ответ\w*\s+в\s+директ", low) and not re.search(r"выключ|включ", low):   # 21.12 hunt-b: «выключи автоответ в директе» — не отправка
        q = _jload(MEM / "dm_drafts.json", [])
        if not q:
            return "Черновиков ответов в директ нет."
        if not graph_ready():
            return NEED_KEY
        state["pending"] = (f"отправить {len(q)} ответов в директ Instagram", send_dm_drafts, time.time(), "send:ig_dm", "high")
        return "\n".join(f"@{r['name']}: {r['answer'][:120]}" for r in q[:8]) + f"\n\nОтправить {len(q)}? Скажите «да»."
    if m := re.search(r"директ(?!ор)\w*.{0,20}(выключ|включ|черновик)|(выключ|включ)\w*.{0,30}директ(?!ор)", low):
        mode_ = "off" if "выключ" in (m.group(1) or m.group(2)) else "draft" if "черновик" in low else "auto"
        MEM.mkdir(parents=True, exist_ok=True)
        DMMODE.write_text(mode_)
        return {"off": "Автоответ в директ выключен.", "auto": "Директ: отвечаю клиентам сам (горячих передаю вам).",
                "draft": "Директ: сначала вам черновик."}[mode_]
    if re.search(r"ice\s*breaker|айс\s*брейк|кнопк\w*\s+(в\s+)?директ", low):
        return ice_breakers()
    if re.search(r"модер|спам\w*\s+в\s+коммент|скрой\s+спам", low):
        if not graph_ready():
            return NEED_KEY
        r = moderate(auto=True)
        return f"Скрыл спам-комментариев: {len(r)}." + ("" if not r else " Вернуть: «отмени последнее».")
    if re.search(r"что\s+(заходит|работает)|аналитик|статистик", low) and re.search(r"инст|instagram", low):
        return weekly_learn(push=False)
    if re.search(r"лайк\w*|подпис\w*\s+на\s+(всех|людей)|массфоллов|автолайк", low):
        return ("Автолайки и массподписки не делаю: у Instagram нет такого API, а боты за это блокируют аккаунт. "
                "Могу скрывать спам в комментариях и отвечать в директ.")
    if re.search(r"статус|подключ|\bключ", low):   # 21.12 hunt-b: «включи/выключи рилс» — не статус ключей
        return ("Instagram API: " + ("есть ключ" if graph_ready() else "нет ключа") + "; Postiz: " +
                ("есть ключ" if postiz_ready() else "нет ключа") + f"; комменты «цена»: {comment_mode()}.")
    return None


# ---------- директ: автоответ продавца (как в Telegram Business) ----------
DMMODE = MEM / "dm_mode.txt"              # off | draft (по умолч.) | auto


def dm_mode() -> str:
    try:
        return DMMODE.read_text().strip() or "draft"
    except OSError:
        return "draft"


def dm_send(igsid: str, text: str) -> None:
    import httpx
    r = httpx.post(f"{GRAPH}/me/messages", timeout=30, headers={"Authorization": f"Bearer {_k('Instagram', 'token.txt')}"},
                   json={"recipient": {"id": igsid}, "message": {"text": text[:1000]}})
    r.raise_for_status()
    try:
        import security as S
        S.undo.record(f"директ Instagram {igsid}: {text[:50]}", None, kind="send")
    except Exception:  # noqa: BLE001
        pass


def dm_reply_text(igsid: str, name: str, text: str, channel: str = "ig") -> tuple[str, bool]:
    """Ответ продавца по прайсу (тот же мозг и проверки, что у tg_business). → (текст, нужен_хозяин)."""
    import sales
    import tg_business as TB
    import security as S
    lg = TB.lang(text)
    L = sales.get(channel, igsid) or {}
    msgs = TB.prompt(-1, text, lg)[:1]
    for m in (L.get("msgs") or [])[-8:]:
        msgs.append({"role": "user" if m["who"] == "in" else "assistant", "content": m["text"]})
    if msgs[-1].get("content") != text:
        msgs.append({"role": "user", "content": text})
    msgs[0]["content"] += "\n\nПРАЙС:\n" + (sales.facts_for(text) or "нет подходящих строк — цену не называй, ответь УТОЧНЮ")
    urgent = bool(TB.ESCALATE.search(text))
    out = TB.UNSURE if urgent else TB.brain(msgs)
    unsure = urgent or out.upper().startswith(TB.UNSURE)
    if not unsure:
        out = TB.deslop(out)
        if S.check_draft(out, " ".join(m["text"] for m in L.get("msgs") or []), sales.facts_for(text)).get("escalate"):
            unsure = True
    if unsure:
        out = TB.HOLD[lg]
    return out, unsure or (L.get("need") or {}).get("stage") == "hot"


def poll_dms(send=None) -> list[dict]:
    """Раз в 2 мин: новые сообщения в директ → CRM → ответ продавца (черновик хозяину или авто). Нужен ключ Instagram."""
    if not graph_ready() or dm_mode() == "off":
        return []
    import sales
    seen = set(_jload(MEM / "dm_seen.json", []))
    me = _k("Instagram", "user_id.txt")
    out = []
    conv = g_call("GET", "me/conversations", platform="instagram", fields="participants,messages.limit(5){id,message,from,created_time}")
    for c in conv.get("data", []):
        for m in reversed((c.get("messages") or {}).get("data", [])):
            fr = m.get("from") or {}
            if m["id"] in seen or str(fr.get("id")) == me or not m.get("message"):
                seen.add(m["id"])
                continue
            seen.add(m["id"])
            try:
                import security as S
                S.taint_mark("instagram", fr.get("username", ""))
            except Exception:  # noqa: BLE001
                pass
            igsid, name = str(fr.get("id")), fr.get("username") or "клиент"
            sales.touch("ig", igsid, name, m["message"])
            if sales.silent("ig", igsid):
                continue
            txt, need_owner = dm_reply_text(igsid, name, m["message"])
            rec = {"igsid": igsid, "name": name, "text": m["message"], "answer": txt, "owner": need_owner}
            out.append(rec)
            if need_owner:
                hand = sales.handoff("ig", igsid, "директ Instagram")
                _push(f"{hand}\nКлиенту предложено: «{txt}». Ответьте в Instagram сами.")
            elif dm_mode() == "auto":
                try:   # 21.12 hunt-b: сбой отправки рушил опрос до сохранения seen → прочим клиентам ответ уходил повторно
                    (send or dm_send)(igsid, txt)
                    _jsave(MEM / "dm_seen.json", sorted(seen)[-5000:])
                    sales.touch("ig", igsid, name, txt, "out")
                except Exception as e:  # noqa: BLE001
                    rec["failed"] = str(e)[:100]
                    _push(f"⚠️ Instagram @{name}: автоответ не ушёл ({str(e)[:100]}). Клиент: «{m['message'][:300]}». Ответьте сами.")
            else:
                q = _jload(MEM / "dm_drafts.json", [])
                q.append(rec)
                _jsave(MEM / "dm_drafts.json", q[-100:])
                _push(f"📩 Instagram @{name}: «{m['message'][:300]}»\n✍️ Черновик: {txt}\nОтправить: «отправь ответы в директ» + «да».")
    _jsave(MEM / "dm_seen.json", sorted(seen)[-5000:])
    return out


def _push(text: str) -> None:
    try:
        import tg_bot
        tg_bot.push(text)
    except Exception:  # noqa: BLE001
        pass


def send_dm_drafts() -> str:
    q = _jload(MEM / "dm_drafts.json", [])
    n, left = 0, []
    for r in q:
        try:
            dm_send(r["igsid"], r["answer"])
            n += 1
        except Exception:  # noqa: BLE001
            left.append(r)
    _jsave(MEM / "dm_drafts.json", left)   # 21.12 hunt-b: несработавшие не стираем молча
    if not n and left:
        return f"Ответы в директ не ушли ({len(left)}): директ открыт только 24 ч после сообщения клиента. Оставил в черновиках."
    return f"Отправил ответов в директ: {n} из {len(q)} (директ открыт 24 ч после сообщения клиента)."


def ice_breakers(questions: list[str] | None = None) -> str:
    """Кнопки-вопросы в пустом директе (Ice Breakers, до 4)."""
    if not graph_ready():
        return NEED_KEY
    qs = questions or ["iPhone narxlari qancha?", "Nasiyaga olsa bo'ladimi?", "Do'kon qayerda?", "Trade-in bormi?"]
    import httpx
    r = httpx.post(f"{GRAPH}/me/messenger_profile", timeout=30, headers={"Authorization": f"Bearer {_k('Instagram', 'token.txt')}"},
                   json={"platform": "instagram", "ice_breakers": [{"locale": "default", "call_to_actions": [
                       {"question": q, "payload": f"IB{i}"} for i, q in enumerate(qs[:4])]}]})
    r.raise_for_status()
    return "Ice Breakers поставлены: " + " | ".join(qs[:4])


# ---------- модерация комментариев ----------
SPAM = re.compile(r"https?://|t\.me/|wa\.me|заработ|earn\s+\$|crypto|крипт|казино|casino|1xbet|ставк|подпишись\s+на|"
                  r"pul\s+ishla|daromad|sex|секс|порн|onlyfans|\b(сука|бля|нахуй|пидор|jalab|qanjiq)\w*", re.I)


def moderate(auto: bool | None = None) -> list[dict]:
    """Спам/мат/чужие ссылки в комментариях → скрыть (hide, обратимо). auto=None → по режиму комментариев."""
    if not graph_ready():
        return []
    uid = _k("Instagram", "user_id.txt")
    auto = comment_mode() == "auto" if auto is None else auto
    out = []
    for med in g_call("GET", f"{uid}/media", fields="id", limit=10).get("data", []):
        for c in g_call("GET", f"{med['id']}/comments", fields="id,text,username,hidden", limit=50).get("data", []):
            if c.get("hidden") or not SPAM.search(c.get("text") or ""):
                continue
            out.append(c)
            if auto:
                g_call("POST", c["id"], hide="true")
                try:
                    import security as S
                    S.undo.record(f"скрыл комментарий @{c.get('username')}", lambda cid=c["id"]: g_call("POST", cid, hide="false"),
                                  kind="action")
                except Exception:  # noqa: BLE001
                    pass
    return out


# ---------- аналитика и самообучение ----------
def insights(n: int = 20) -> list[dict]:
    uid = _k("Instagram", "user_id.txt")
    rows = []
    for med in g_call("GET", f"{uid}/media", fields="id,caption,media_type,timestamp,permalink,like_count,comments_count",
                      limit=n).get("data", []):
        try:
            ins = g_call("GET", f"{med['id']}/insights", metric="reach,saved,shares,views")
            med.update({m["name"]: (m.get("values") or [{}])[0].get("value") for m in ins.get("data", [])})
        except Exception:  # noqa: BLE001
            pass
        rows.append(med)
    return rows


def weekly_learn(push: bool = True) -> str:
    """Раз в неделю: что заходит (охват, сохранения, репосты) → правила для следующих постов в memory/insta/learn.md."""
    if not graph_ready():
        return NEED_KEY
    stamp = MEM / "learn_stamp"
    if push and stamp.exists() and time.time() - stamp.stat().st_mtime < 6.5 * 86400:
        return ""
    rows = insights()
    if not rows:
        return "Постов не нашёл."
    for r in rows:
        r["score"] = (r.get("reach") or 0) + 5 * (r.get("saved") or 0) + 8 * (r.get("shares") or 0) + 3 * (r.get("comments_count") or 0)
    rows.sort(key=lambda r: -r["score"])
    data = "\n".join(f"{r.get('media_type')} охват {r.get('reach')} сохр {r.get('saved')} репост {r.get('shares')} "
                     f"комм {r.get('comments_count')}: {(r.get('caption') or '')[:120]}" for r in rows)
    import open_brain as OB
    txt = OB.chat("notes", [{"role": "user", "content": "Аккаунт магазина телефонов " + (OWN.shop("instagram") or OWN.shop_desc()) + ". По цифрам постов ниже (лучшие сверху) "
                             "дай 5 коротких правил: какие темы, форматы, хуки, подписи заходят, что убрать, что снять на этой неделе.\n\n" + data}],
                  max_tokens=700)[0]
    MEM.mkdir(parents=True, exist_ok=True)
    (MEM / "learn.md").write_text(f"# {time.strftime('%F')}\n{txt}\n", encoding="utf-8")
    stamp.write_text("1")
    if push:
        _push("📸 Instagram за неделю — что работает:\n" + txt[:1500])
    return txt


def selftest() -> bool:
    import tempfile
    g = globals()
    saved = {k: g[k] for k in ("MEM", "DRAFTS", "SEEN", "CMODE", "_k", "g_call")}
    tmp = Path(tempfile.mkdtemp())
    try:
        g.update(MEM=tmp, DRAFTS=tmp / "d.json", SEEN=tmp / "s.json", CMODE=tmp / "m.txt",
                 _k=lambda *p: "X" if p[0] == "Instagram" else "")
        fake = {"me/media": {"data": [{"id": "M1", "caption": "iPhone 16 Pro sotuvda"}]},
                "M1/comments": {"data": [{"id": "C1", "text": "narxi qancha?", "username": "ali"},
                                         {"id": "C2", "text": "zo'r", "username": "b"}]}}
        g["g_call"] = lambda meth, path, **kw: fake.get(path.replace("X/", "me/"), {})
        import sales
        saved_touch = sales.touch
        sales.touch = lambda *a, **k: {}                                     # реальную CRM не трогаем
        import tg_bot
        saved_push = tg_bot.push
        tg_bot.push = lambda *a, **k: True                                   # в тесте ничего не шлём хозяину
        ok = []
        (tmp / "a.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 20)
        r = poll_comments()
        ok.append(len(r) == 1 and r[0]["user"] == "ali" and "Narx" in r[0]["answer"] or "aniqlab" in r[0]["answer"])
        ok.append(poll_comments() == [])                                  # уже видели
        st: dict = {}
        ok.append("Отправить 1" in (handle2("отправь цены в директ", "отправь цены в директ", st) or "") and "pending" in st)
        ok.append("№1" in make_draft([str(tmp / "a.mp4")], "Test", nets=["instagram", "tiktok"], notify=False))
        st = {}
        ok.append("да" in handle2("опубликуй черновик 1 в инстаграм", "опубликуй черновик 1 в инстаграм", st) and "pending" in st)
        ok.append(bool(PRICE_WORDS.search("Цена?")) and not PRICE_WORDS.search("класс"))
        _jsave(DRAFTS, _jload(DRAFTS, []) + [{"id": 9, "kind": "carousel", "files": [str(tmp / "a.mp4")], "caption": "#a " * 31,
                                              "nets": ["instagram"], "status": "draft"}])
        st = {}
        ok.append("Не спрашиваю" in handle2("опубликуй черновик 9 в инстаграм", "опубликуй черновик 9 в инстаграм", st) and "pending" not in st)
        st = {}
        ok.append("Запланировать" in handle2("опубликуй черновик 1 запланируй на завтра 18:00 в инстаграм", "опубликуй черновик 1 запланируй на завтра 18:00 в инстаграм", st))
        return all(ok)
    finally:
        g.update(saved)
        try:
            tg_bot.push = saved_push
            sales.touch = saved_touch
        except NameError:
            pass

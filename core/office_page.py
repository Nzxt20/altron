"""AI-офис Альтрона: кто что делает, живая схема на localhost:8765 (06.12, хозяин)."""
import html
import json
import subprocess
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8765

# отдел → сотрудники: (ключ процесса, имя, что делает)
OFFICE = [
    ("Руководство", "#f5b301", [
        (None, "хозяин", "Владелец. Ставит цели, смотрит ролики, даёт «да»"),
        (None, "Claude — главный чат", "Менеджер: ставит задачи, проверяет, присылает готовое"),
    ]),
    ("Студия видео", "#ff5a5f", [
        ("videomap.py vm make", "Режиссёр (videomap)", "План на 30 дней, 3 истории + 2 техники в день, запускает сборку"),
        (None, "Сценарист (Claude Sonnet)", "Идеи с хуком «This jet shot itself down. How?», сценарии"),
        (None, "Фактчекер (Haiku)", "Проверяет факты и отбирает фото по смыслу"),
        (None, "Фоторедактор", "Ищет фото: Wikimedia, Openverse; если нет — бесплатная генерация"),
        (None, "Диктор (Edge TTS)", "Английский голос, темп +12%"),
        ("UnrealEditor", "3D-аниматор (Unreal 5.8)", "Техника в 3D: самолёты, корабли, танки, подлодки"),
        (None, "3D-запасной (Blender)", "Если Unreal не справился"),
        (None, "Монтажёр (ffmpeg)", "Склейка, субтитры, карточки фактов, музыка"),
        (None, "Судья (video_judge)", "Ставит оценку; меньше 9/10 — ролик не выходит"),
    ]),
    ("YouTube-отдел", "#3fa7ff", [
        ("yt_channel.py --daemon", "Публикатор", "Выкладывает 5 роликов в день по расписанию"),
        (None, "Аналитик роста (yt_growth)", "Каждый день смотрит конкурентов, приносит лучшие темы"),
        ("competitors.py --daemon", "Разведка конкурентов", "Следит за чужими каналами"),
    ]),
    ("Связь и бизнес", "#2ecc71", [
        ("tg_bot.py --daemon", "Telegram-бот", "Отвечает клиентам как человек"),
        ("price_watch.py --daemon", "Цены", "Следит за ценами"),
        ("greeter.py", "Голос Альтрона", "Встречает, говорит с хозяином"),
    ]),
    ("Техслужба", "#a06cff", [
        ("supervisor.py --daemon", "Супервайзер", "Поднимает упавших сотрудников"),
        ("heartbeat.py --daemon", "Пульс", "Проверяет, что всё живо"),
        ("tasks_sched.py --daemon", "Планировщик задач", "Задачи по времени"),
        ("server.py", "Сервер", "Мозг и API Альтрона"),
        ("mac_daemon.py", "Мак-помощник", "Работа с компьютером"),
    ]),
]

CHATS = [
    ("F-11F в Unreal + ue_video", "Учит Unreal делать технику живой: винты, дым, гусеницы"),
    ("v2-unreal", "Перерисовывает МиГ-15, HMS Hood, Panther по новому чек-листу"),
    ("Firefly в Blender", "Эталонный танковый ролик 10/10"),
    ("Моушн-графика", "Инфографика для шортсов"),
    ("Самообучение", "Альтрон учится на своих ошибках"),
    ("Telegram", "Бот для клиентов"),
]

ROLE_BY_LOG = {"Сценарист (Claude Sonnet)": "сценарий", "Фактчекер (Haiku)": "проверка", "Фоторедактор": "фото",
               "Диктор (Edge TTS)": "озвучка", "Монтажёр (ffmpeg)": "картинки", "Судья (video_judge)": "судья",
               "3D-запасной (Blender)": "blender"}

FLOW = ["Идея", "Сценарий", "Фактчек", "Голос", "Фото / 3D", "Монтаж", "Судья", "YouTube"]


def procs() -> str:
    try:
        return subprocess.run(["ps", "axo", "command"], capture_output=True, text=True, timeout=5).stdout
    except Exception:  # noqa: BLE001
        return ""


def stats() -> dict:
    try:
        m = json.loads((ROOT / "memory/history/videomap.json").read_text())
    except Exception:  # noqa: BLE001
        return {}
    items = [i for d in m["days"].values() for i in d]
    c = Counter(i["status"] for i in items)
    making = [i["topic"] for i in items if i["status"] == "making"]
    return {"c": c, "making": making, "total": len(items)}


def log_tail(n: int = 8) -> list[str]:
    try:
        return (ROOT / "logs/history.log").read_text(errors="ignore").splitlines()[-n:]
    except Exception:  # noqa: BLE001
        return []


def page() -> str:
    ps = procs()
    st = stats()
    e = html.escape
    out = []
    for dep, col, people in OFFICE:
        cards = []
        for key, name, what in people:
            if key is None:
                dot, lab = "idle", "по вызову"
            elif key in ps:
                dot, lab = "on", "работает"
            else:
                dot, lab = "off", "не запущен"
            if key == "videomap.py vm make":
                n = ps.count(key)
                lab = f"собирает {n} ролик(а)" if n else "ждёт"
                dot = "on" if n else "idle"
            cards.append(f'<div class="card"><div class="row"><span class="dot {dot}"></span><b>{e(name)}</b></div>'
                         f'<div class="what">{e(what)}</div><div class="lab {dot}">{e(lab)}</div></div>')
        out.append(f'<section style="--c:{col}"><h2>{e(dep)}</h2><div class="grid">{"".join(cards)}</div></section>')
    c = st.get("c", Counter())
    kpi = [("В плане", c.get("plan", 0)), ("Делается", c.get("making", 0)),
           ("Готово, ждёт выкладки", c.get("ready", 0) + c.get("postponed", 0)),
           ("Выложено", c.get("uploaded", 0) + c.get("published", 0)), ("Ошибки / брак судьи", c.get("error", 0))]
    kp = "".join(f'<div class="kpi"><div class="n">{v}</div><div>{e(k)}</div></div>' for k, v in kpi)
    mk = "".join(f"<li>{e(t)}</li>" for t in st.get("making", [])[:6]) or "<li>—</li>"
    flow = '<span class="arr">→</span>'.join(f'<span class="step">{e(s)}</span>' for s in FLOW)
    chats = "".join(f'<div class="card"><b>{e(a)}</b><div class="what">{e(b)}</div></div>' for a, b in CHATS)
    lg = "\n".join(e(x[:160]) for x in log_tail())
    return f"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="20"><title>AI-офис Альтрона</title><style>
:root{{--bg:#0e1116;--card:#171b22;--line:#262c36;--tx:#e8ecf2;--mut:#8b95a5}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--tx);font:15px/1.4 -apple-system,system-ui,sans-serif;padding:24px 16px}}
.wrap{{max-width:1200px;margin:auto}}h1{{margin:0 0 4px;font-size:28px}}.sub{{color:var(--mut);margin-bottom:20px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-bottom:18px}}
.kpi{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;color:var(--mut)}}.kpi .n{{font-size:28px;font-weight:700;color:var(--tx)}}
.flow{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin-bottom:18px;display:flex;flex-wrap:wrap;gap:6px;align-items:center}}
.step{{background:#222936;border-radius:8px;padding:6px 10px}}.arr{{color:var(--mut)}}
section{{border-left:4px solid var(--c);padding-left:12px;margin:18px 0}}h2{{margin:0 0 10px;font-size:18px;color:var(--c)}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:10px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px}}.row{{display:flex;gap:8px;align-items:center}}
.what{{color:var(--mut);font-size:13px;margin-top:4px}}.lab{{font-size:12px;margin-top:6px}}
.dot{{width:10px;height:10px;border-radius:50%;flex:none}}.dot.on{{background:#2ecc71;box-shadow:0 0 8px #2ecc71;animation:p 1.5s infinite}}
.dot.off{{background:#ff5a5f}}.dot.idle{{background:#5b6472}}.lab.on{{color:#2ecc71}}.lab.off{{color:#ff5a5f}}.lab.idle{{color:var(--mut)}}
@keyframes p{{50%{{opacity:.4}}}}.two{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}@media(max-width:800px){{.two{{grid-template-columns:1fr}}}}
pre{{background:#0a0c10;border:1px solid var(--line);border-radius:12px;padding:12px;font-size:12px;white-space:pre-wrap;color:#9fb0c3;margin:0}}
ul{{margin:6px 0 0;padding-left:18px}}</style></head><body><div class="wrap">
<h1>AI-офис Альтрона</h1><div class="sub">Канал History Shorts · обновлено {time.strftime('%H:%M:%S')} · страница обновляется сама каждые 20 с</div>
<div class="kpis">{kp}</div>
<div class="flow"><b style="margin-right:6px">Конвейер ролика:</b>{flow}</div>
{''.join(out)}
<section style="--c:#ff9f43"><h2>Отдельные чаты Claude (проекты)</h2><div class="grid">{chats}</div></section>
<div class="two"><section style="--c:#2ecc71"><h2>Сейчас в работе</h2><div class="card"><ul>{mk}</ul></div></section>
<section style="--c:#8b95a5"><h2>Журнал студии</h2><pre>{lg}</pre></section></div>
</div></body></html>"""


def api() -> dict:
    ps = procs()
    st = stats()
    tail = log_tail(4)
    deps = []
    for dep, col, people in OFFICE:
        ppl = []
        for key, name, what in people:
            if key is None:
                s, lab = "idle", "по вызову"
            elif key == "videomap.py vm make":
                n = ps.count(key)
                s, lab = ("on", f"собирает {n} ролик(а)") if n else ("idle", "ждёт")
            elif key in ps:
                s, lab = "on", "работает"
            else:
                s, lab = "off", "не запущен"
            if name.startswith("Claude"):
                s, lab = "on", "руководит"
            busy = ROLE_BY_LOG.get(name)
            if s == "idle" and busy and "vm make" in ps and any(busy in x.lower() for x in tail):
                s, lab = "on", "сейчас занят"
            ppl.append({"name": name, "what": what, "s": s, "lab": lab})
        deps.append({"dep": dep, "col": col, "people": ppl})
    deps.append({"dep": "Отдельные чаты Claude", "col": "#ff9f43",
                 "people": [{"name": a, "what": b, "s": "on" if "v2" in a else "idle", "lab": "в работе" if "v2" in a else "на паузе"} for a, b in CHATS]})
    c = st.get("c", Counter())
    return {"deps": deps, "making": st.get("making", [])[:6], "log": log_tail(6), "time": time.strftime("%H:%M:%S"),
            "kpi": [["В плане", c.get("plan", 0)], ["Делается", c.get("making", 0)],
                    ["Готово", c.get("ready", 0) + c.get("postponed", 0)], ["Выложено", c.get("uploaded", 0) + c.get("published", 0)],
                    ["Брак", c.get("error", 0)]]}


GFX = Path(__file__).with_name("office_gfx.html")


class H(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        ct = "text/html; charset=utf-8"
        if self.path.startswith("/api"):
            b, ct = json.dumps(api(), ensure_ascii=False).encode(), "application/json"
        elif self.path.startswith("/list"):
            b = page().encode()
        else:
            b = GFX.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()

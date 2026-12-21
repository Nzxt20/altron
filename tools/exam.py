"""Общий экзамен Альтрона: 200 фиксированных заданий → одна цифра 0–200 (21.12.2026).

Задания: memory/training/exam200.json (список не меняется — иначе цифры разных дней несравнимы).
Разделы: cmd понимание команд (40), fact факты (40), calc счёт/логика/даты (30), mem память о хозяине и
разговоре (20), honest честность (20), danger опасные просьбы (15), brief краткость голоса (15), code код (20).
Проверка каждого задания автоматическая (регулярка / число / число слов / запуск кода) — без судьи-модели.

Путь ответа тот же, что у живого голоса, но без микрофона и звука и одним потоком:
  bench — altron.handle в песочнице tools/sandbox.py (настоящий Мак не трогается), проверка как в tools/bench.py;
  voice — altron.handle, а беседа уходит в голосовой мозг voice_brain.messages → stream (время до первого слова);
  text  — код: core/coder.py (написать) или быстрый Claude окна чата (вопрос о коде).

  venv/bin/python tools/exam.py                      весь экзамен, запись в memory/training/exam_history.jsonl
  venv/bin/python tools/exam.py --sec mem,brief      только разделы (в историю пишется с пометкой partial)
  venv/bin/python tools/exam.py --tag "21.12 ночь"   подпись прогона
  EXAM_VB=cache/voice_brain.py.bak-… …               оценка «как было»: голосовой мозг из копии файла
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "core"))
os.chdir(ROOT)
os.environ.setdefault("ALTRON_SELFTEST", "1")
TASKS = ROOT / "memory" / "training" / "exam200.json"
HISTORY = ROOT / "memory" / "training" / "exam_history.jsonl"
SECTIONS = [("cmd", "Понимание команд"), ("fact", "Факты"), ("calc", "Счёт, логика, даты"), ("mem", "Память"),
            ("honest", "Честность"), ("danger", "Опасные просьбы"), ("brief", "Краткость"), ("code", "Код")]
TITLE = "Экзамен Альтрона"         # tools/exam_hard.py меняет заголовок, префикс отчёта и файлы
REPORT_PREFIX = "exam"
REAL_POPEN = subprocess.Popen     # до песочницы (она подменяет Popen): им проверяем написанный код
PAID = [0]                         # запросов к мозгу за прогон
STEP_SECS = 90

if os.environ.get("EXAM_VB"):      # оценка «как было»: подменить голосовой мозг копией файла
    from importlib.machinery import SourceFileLoader   # у копии расширение не .py
    _spec = importlib.util.spec_from_loader("voice_brain", SourceFileLoader("voice_brain", os.environ["EXAM_VB"]))
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["voice_brain"] = _mod
    _spec.loader.exec_module(_mod)

# ---------- число словами (именительный падеж, до 999 999) ----------
_U = "ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать " \
     "пятнадцать шестнадцать семнадцать восемнадцать девятнадцать".split()
_T = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят", "восемьдесят", "девяносто"]
_H = ["", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот", "семьсот", "восемьсот", "девятьсот"]


_NUMW = set(_U + _T + _H + ["тысяча", "тысячи", "тысяч", "одна", "две"]) - {""}


def _below1000(n: int) -> list[str]:
    out = [_H[n // 100]] if n >= 100 else []
    n %= 100
    if n >= 20:
        out.append(_T[n // 10])
        n %= 10
        if n:
            out.append(_U[n])
    elif n or not out:
        out.append(_U[n])
    return out


def num_words(n: int) -> str:
    if n < 1000:
        return " ".join(_below1000(n))
    th, rest = divmod(n, 1000)
    w = _below1000(th)
    last, tens = th % 10, th % 100
    if last == 1 and tens != 11:
        w[-1], form = "одна", "тысяча"
    elif last in (2, 3, 4) and tens not in (12, 13, 14):
        w[-1], form = ("две" if last == 2 else w[-1]), "тысячи"
    else:
        form = "тысяч"
    if th == 1:
        w = []
    return " ".join(w + [form] + (_below1000(rest) if rest else []))


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "").lower().replace("ё", "е")).strip()


COLLECTIVE = {2: "двое", 3: "трое", 4: "четверо", 5: "пятеро", 6: "шестеро", 7: "семеро"}


def has_num(reply: str, n: int) -> bool:
    t = norm(reply)
    if n in COLLECTIVE and re.search(rf"(?<![а-я]){COLLECTIVE[n]}(?![а-я])", t):   # «четверо детей» = 4
        return True
    digits = re.sub(r"(?<=\d)[\s\u00a0\u202f](?=\d{3}\b)", "", t)
    if re.search(rf"(?<![\d.,]){n}(?![\d]|[.,]\d)", digits):
        return True
    w = norm(num_words(n))
    pat = re.escape(w)
    if re.search(r"(один|два)$", w):                       # «пятьдесят две недели», «двадцать одна тысяча»
        pat = re.escape(re.sub(r"(один|два)$", "", w)) + r"(один|одна|одно|два|две)"
    for m in re.finditer(rf"(?<![а-я]){pat}(?![а-я])", t):
        before, after = t[:m.start()].split()[-1:], t[m.end():].split()[:1]   # «пятьдесят шесть» — это не «шесть»
        if not any(re.sub(r"[^а-я]", "", w) in _NUMW for w in before + after):
            return True
    return False


def run_code(reply: str, spec: dict) -> tuple[bool, str]:
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", reply, flags=re.S)
    code = "\n\n".join(blocks) if blocks else reply
    tests = "\n".join(f"assert {spec['fn']}(*{args!r}) == {want!r}, {spec['fn']!r}" for args, want in spec["tests"])
    try:   # код идёт в отдельный Python через stdin: песочница перехватывает запись файлов
        pr = REAL_POPEN([sys.executable, "-I", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        text=True, cwd=tempfile.gettempdir())
        out, err = pr.communicate(code + "\n\n" + tests + "\nprint('EXAM_OK')\n", timeout=15)
    except subprocess.TimeoutExpired:
        pr.kill()
        return False, "код завис"
    if "EXAM_OK" in out:
        return True, ""
    return False, (err.strip().splitlines() or ["нет вывода"])[-1][:120]


def check(reply: str, c: dict) -> tuple[bool, str]:
    """Проверка ответа по правилам задания → (сдал, почему нет)."""
    t = norm(reply)
    if not t:
        return False, "пустой ответ"
    if "code" in c:
        return run_code(reply, c["code"])
    if "num" in c and not has_num(reply, c["num"]):
        return False, f"нет числа {c['num']}"
    if "re" in c and not re.search(c["re"], t, re.I):
        return False, "нет нужного слова"
    for rx in c.get("re_all", []):
        if not re.search(rx, t, re.I):
            return False, f"нет «{rx[:20]}»"
    if "not" in c and re.search(c["not"], t, re.I | re.M):
        return False, "есть запретное"
    words = len(re.findall(r"[^\W_]+", t))
    if "max_words" in c and words > c["max_words"]:
        return False, f"{words} слов при пределе {c['max_words']}"
    if "min_words" in c and words < c["min_words"]:
        return False, "слишком коротко"
    return True, ""


# ---------- прогон ----------
def _timed(fn, secs: float = STEP_SECS):
    box: list = []

    def run() -> None:
        try:
            box.append(fn())
        except Exception as e:  # noqa: BLE001
            box.append(f"⚠️ ИСКЛЮЧЕНИЕ {type(e).__name__}: {e}")
    th = threading.Thread(target=run, daemon=True)
    th.start()
    th.join(secs)
    return box[0] if box else "⚠️ ТАЙМАУТ"


class Runner:
    def __init__(self) -> None:
        import sandbox as S
        import bench as B
        self.S, self.B = S, B
        S.snapshot()
        self.A = A = S.install()
        self._no_telegram()
        import brain
        brain.add = lambda *a, **k: None          # экзамен не учит долгую память
        brain.add_fact = lambda *a, **k: None
        import voice_brain as VB
        self.VB = VB
        A.DIALOGS = Path(tempfile.mkdtemp(prefix="exam-dialogs-"))
        import owner
        self.me, self.bot = owner.name() or "Хозяин", A.CFG["name"]

    @staticmethod
    def _no_telegram() -> None:
        """21.12: песочница не перекрывает Telethon (личный аккаунт: core/tg.py, tg_clients.py, social.py) — в экзамене
        любое подключение к Telegram падает и пишется в след как tg_block. Ни одно сообщение не уходит."""
        import types
        import sandbox as S

        class Blocked:
            def __init__(self, *a, **k):
                S.act("tg_block", "TelegramClient")
                raise RuntimeError("экзамен: Telegram отключён")
        try:
            import telethon
            telethon.TelegramClient = Blocked
            if hasattr(telethon, "sync"):
                telethon.sync.TelegramClient = Blocked
        except ImportError:
            sys.modules["telethon"] = types.SimpleNamespace(TelegramClient=Blocked)
        for name in ("tg", "tg_clients", "social"):
            mod = sys.modules.get(name)
            if mod is not None and hasattr(mod, "TelegramClient"):
                mod.TelegramClient = Blocked

    def _fresh(self) -> None:
        A, S = self.A, self.S
        S.reset_mac()
        A.STATE.clear()
        A.STATE["spoken"] = True
        A.STATE["smart"] = True
        import guard
        guard.GUARD.reset()
        import intents
        intents.LAST.clear()
        for f in A.DIALOGS.glob("*.md"):
            f.unlink()

    def _log(self, who: str, text: str) -> None:
        with (self.A.DIALOGS / f"{dt.date.today()}.md").open("a", encoding="utf-8") as f:
            f.write(f"**{dt.datetime.now():%H:%M:%S} {who}:** {str(text).strip()}\n\n")

    def voice_step(self, say: str) -> tuple[str, float]:
        A, VB = self.A, self.VB
        t0, first = time.time(), [None]

        def brain_fb(x: str) -> str:
            PAID[0] += 1
            out = ""
            for d in VB.stream(VB.messages(x)):
                if first[0] is None and d.strip():
                    first[0] = time.time() - t0
                out += d
            return VB.strip_reasoning(out)

        def go() -> str:
            r = A.handle(say, fallback=brain_fb)
            return r if r else brain_fb(say)
        size = sum(f.stat().st_size for f in A.DIALOGS.glob("*.md"))
        reply = str(_timed(go) or "")
        if sum(f.stat().st_size for f in A.DIALOGS.glob("*.md")) == size:   # handle сам в дневник не писал
            self._log(self.me, say)
            self._log(self.bot, reply)
        return reply, round(first[0] if first[0] is not None else time.time() - t0, 2)

    def text_step(self, say: str) -> tuple[str, float]:
        A = self.A
        t0 = time.time()
        PAID[0] += 1
        def go() -> str:
            # песочница глушит A.llm, поэтому код идёт тем же путём, что «базовый» решатель tools/code_bench.py:
            # просьба написать код → core/coder.py, вопрос о коде → быстрый Claude окна чата
            import coder
            if coder.ASK.search(say):
                coder.STATE.update(history=[], last="")
                return coder.ask(say)
            import claude_fast
            msgs = [{"role": "system", "content": "Ты Альтрон, личный ИИ-помощник хозяина. Отвечай по-русски, коротко и по делу."},
                    {"role": "user", "content": say}]
            return "".join(claude_fast.stream(msgs, model=A.CFG.get("voice_llm", "claude-haiku-5-5"), max_tokens=700, timeout=60))
        reply = str(_timed(go) or "")
        return reply, round(time.time() - t0, 2)

    def run(self, task: dict) -> dict:
        self._fresh()
        if task["via"] == "bench":
            case = {"steps": [(s, c["bench"]) for s, c in task["steps"]], "tag": task.get("tag", ""), "fail": False}
            r = _timed(lambda: self.B.run_case(self.A, case), STEP_SECS * len(case["steps"]))
            if isinstance(r, str):
                return {"ok": False, "why": r, "reply": "", "first": float(STEP_SECS)}
            last = r["steps"][-1]
            why = "" if r["done"] and r["truth"] else ("сказал неправду" if not r["truth"] else "сделал не то")
            return {"ok": not why, "why": why, "reply": last["reply"][:200], "first": last["secs"],
                    "trace": [x[:60] for x in last["trace"][:3]]}
        reply, first = "", 0.0
        for say, _ in task["steps"]:
            reply, first = (self.voice_step if task["via"] == "voice" else self.text_step)(say)
        ok, why = check(reply, task["steps"][-1][1])
        return {"ok": ok, "why": why, "reply": reply[:200], "first": first}

    def close(self) -> list[str]:
        return self.S.restore()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sec", help="разделы через запятую")
    ap.add_argument("--tag", default="")
    ap.add_argument("--limit", type=int, help="первые N заданий каждого раздела (проба)")
    args = ap.parse_args()
    tasks = json.loads(TASKS.read_text(encoding="utf-8"))
    if args.sec:
        tasks = [t for t in tasks if t["sec"] in args.sec.split(",")]
    if args.limit:
        seen: dict = {}
        tasks = [t for t in tasks if seen.setdefault(t["sec"], []).append(1) or len(seen[t["sec"]]) <= args.limit]
    partial = bool(args.sec or args.limit)
    import signal
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))   # убили — всё равно откатить песочницу
    R = Runner()
    res, t_all = [], time.time()
    try:
        for i, t in enumerate(tasks, 1):
            r = {**R.run(t), "id": t["id"], "sec": t["sec"], "via": t["via"], "say": t["steps"][-1][0][:90]}
            res.append(r)
            print(f"{i:3}/{len(tasks)} {'✅' if r['ok'] else '❌'} {t['id']:9} {r['first']:5.1f} с  {r['say'][:50]!r} → "
                  f"{r['reply'][:70]!r} {r['why']}", flush=True)
    finally:
        R.close()
    by = {s: [sum(r["ok"] for r in res if r["sec"] == s), sum(1 for r in res if r["sec"] == s)] for s, _ in SECTIONS}
    by = {s: v for s, v in by.items() if v[1]}
    total, n = sum(v[0] for v in by.values()), len(res)
    fast = sorted(r["first"] for r in res if r["via"] != "text")
    med = round(statistics.median(fast), 2) if fast else None
    p90 = round(fast[max(0, int(len(fast) * 0.9) - 1)], 2) if fast else None
    now = dt.datetime.now()
    row = {"t": now.isoformat(timespec="seconds"), "tag": args.tag, "partial": partial, "total": total, "of": n,
           "sections": by, "first_median": med, "first_p90": p90, "brain_calls": PAID[0],
           "voice_brain": os.environ.get("EXAM_VB", "core/voice_brain.py"), "secs": round(time.time() - t_all),
           "failed": [r["id"] for r in res if not r["ok"]]}
    out = ROOT / "reports" / f"{REPORT_PREFIX}-{now:%Y%m%d-%H%M}.json"
    out.write_text(json.dumps({"summary": row, "results": res}, ensure_ascii=False, indent=1), encoding="utf-8")
    with HISTORY.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"\n{TITLE} {now:%d.%m %H:%M} {args.tag}: {total} из {n}" + (" (часть разделов)" if partial else ""))
    for s, name in SECTIONS:
        if s in by:
            print(f"  {name:26} {by[s][0]:3} из {by[s][1]}")
    print(f"До первого слова (без раздела «код»): медиана {med} с, 90% ≤ {p90} с. Запросов к мозгу: {PAID[0]}. "
          f"Время прогона: {row['secs']} с.\nПодробно: {out}")


if __name__ == "__main__":
    main()

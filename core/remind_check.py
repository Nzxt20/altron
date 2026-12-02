"""Проверки надёжности напоминаний (для core/selftest.py и ручного запуска).
Всё во временной папке: настоящие напоминания хозяина не трогаются."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import skills
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent


def _tmp() -> Path:
    return Path(tempfile.mkdtemp(prefix="remind-")) / "reminders.json"


def checks() -> list[tuple[str, callable]]:
    def table():
        sys.path.insert(0, str(ROOT / "tools"))
        import when_table
        rows = when_table.run()
        return all(r[3] for r in rows) and len(rows) >= 20

    def claim_ack():
        skills._add_item({"at": time.time() - 1, "text": "чай"})
        a = skills.claim_due()
        b = skills.claim_due()          # уже взято голосом — второй раз не отдаёт
        old, skills.CLAIM_TTL = skills.CLAIM_TTL, -1
        try:
            c = skills.claim_due()      # голос упал, не подтвердил → снова в очереди
        finally:
            skills.CLAIM_TTL = old
        skills.ack([c[0]["id"]])
        ev = [e["event"] for e in skills.recent_journal(1)]
        return len(a) == 1 and not b and len(c) == 1 and not skills._load() and ev[-1] == "spoken"

    def asleep():   # Мак спал час: сторож уведомил, но не удалил; голос потом говорит «пока меня не было»
        skills._add_item({"at": time.time() - 3600, "text": "продлить домен"})
        n = skills.fallback_due(60)
        left = skills._load()
        items = skills.claim_due()
        say = skills.speech(items, OWN.name())
        return n == ["продлить домен"] and left and left[0].get("notified") and "Пока меня не было" in say \
            and "продлить домен" in say and not skills.fallback_due(60)

    def closed_two_days():   # «напомни через 2 дня», Мак закрыт 4 дня → после открытия сказано, файл .md есть
        skills.handle("напомни через 2 дня купить подарок", {})
        items = skills._load()
        items[0]["at"] = time.time() - 2 * 86400   # срок прошёл двое суток назад
        skills._save(items)
        skills.fallback_due(60)                   # сторож при пробуждении: только уведомление
        md = skills.REMINDERS.with_suffix(".md").read_text(encoding="utf-8")
        got = skills.claim_due()
        say = skills.speech(got, OWN.name())
        skills.ack([r["id"] for r in got])
        return ("купить подарок" in md and len(got) == 1 and "Пока меня не было" in say
                and "купить подарок" in say and not skills._load())

    def corrupt():
        skills._save([{"at": time.time() + 999, "text": "a"}])
        skills._save([{"at": time.time() + 999, "text": "b"}])
        skills.REMINDERS.write_text("{битый", encoding="utf-8")
        return [r["text"] for r in skills._load()] == ["a"]

    def two_processes():   # два процесса пишут одновременно (как два selftest) — ничего не теряется
        code = ("import sys,time;sys.path.insert(0,%r);import skills;from pathlib import Path;"
                "skills.REMINDERS=Path(%r)\nfor i in range(40): skills._add_item({'at':time.time()+999,'text':'x%%d'%%i})"
                % (str(ROOT / "core"), str(skills.REMINDERS)))
        ps = [subprocess.Popen([sys.executable, "-c", code]) for _ in range(2)]
        for p in ps:
            p.wait(60)
        return len(skills._load()) == 80

    def during_talk():    # напоминание наступило во время ответа → сказано сразу после, не потеряно
        import listen_tasks as LT
        import altron as A
        said = []
        old = (LT.speak, LT.log, skills.notify, LT.subprocess)

        class _Sub:
            @staticmethod
            def run(*a, **k):
                return None
        LT.speak, LT.log, skills.notify, LT.subprocess = said.append, lambda *a: None, lambda *a: None, _Sub
        import tasks_sched
        real_take = tasks_sched.take_say
        tasks_sched.take_say = lambda: []     # не трогать настоящую очередь «сказать» задач по расписанию
        A.STATE["busy"] = True
        import threading
        stop = threading.Event()
        th = None
        try:
            skills._add_item({"at": time.time() + 1, "text": "проверка во время разговора"})
            th = LT.reminders(stop)
            time.sleep(4)
            quiet = not said
            A.STATE["busy"] = False
            t0 = time.time()
            while not said and time.time() - t0 < 8:
                time.sleep(0.2)
            return quiet and said and "проверка во время разговора" in said[0] and not skills._load()
        finally:
            stop.set()
            if th:
                th.join(10)     # поток остановлен до возврата настоящего файла напоминаний
            A.STATE["busy"] = False
            tasks_sched.take_say = real_take
            LT.speak, LT.log, skills.notify, LT.subprocess = old

    def phrases():
        st: dict = {}
        a = skills.handle("напомни через 20 дней продлить домен", st) or ""
        b = skills.handle("напомни 15 декабря в 10:00 оплатить интернет", st) or ""
        c = skills.handle("20 kundan keyin domenni uzaytirishni eslat", st) or ""
        return "Поставил" in a and "продлить домен" in a and "15 декабря" in b and "Поставил" in c

    return [("напоминания: 33 фразы с датами", table), ("напоминания: claim/ack, сбой голоса", claim_ack),
            ("напоминания: Мак спал → «пока меня не было»", asleep), ("напоминания: битый файл → копия", corrupt),
            ("напоминания: Мак закрыт 2+ дня → сказано", closed_two_days),
            ("напоминания: два процесса сразу", two_processes), ("напоминания: во время разговора", during_talk),
            ("напоминания: 20 дней / 15 декабря / узб.", phrases)]


def run() -> list[tuple[str, bool]]:
    out = []
    for name, fn in checks():
        real = skills.REMINDERS
        skills.REMINDERS = _tmp()
        try:
            ok = bool(fn())
        except Exception as e:  # noqa: BLE001
            ok, name = False, f"{name} — {type(e).__name__}: {e}"
        finally:
            skills.REMINDERS = real
        out.append((name, ok))
    return out


if __name__ == "__main__":
    for n, ok in run():
        print("✅" if ok else "❌", n)

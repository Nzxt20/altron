"""Фоновые задачи слуха Альтрона: ночная учёба, напоминания вслух, тёплые соединения.
Вынесено из listen.py; запускается оттуда: listen_tasks.start(speak, log)."""
from __future__ import annotations

import subprocess
import threading
import os
import time

import altron as A
import voice_brain as VB

speak = log = None   # задаются в start()


def start(speak_fn, log_fn) -> None:
    global speak, log
    speak, log = speak_fn, log_fn
    night_school()
    reminders()
    threading.Thread(target=warm, daemon=True).start()
    try:   # 21.12 r3-bugs: подогрев погоды и курса (warm() был написан, но нигде не запускался — кэш всегда холодный)
        import live_tools
        live_tools.warm()
    except Exception as e:  # noqa: BLE001
        log(f"подогрев погоды/курса не запустился: {e}")


def night_school() -> None:
    """Раз в полчаса ночью (1:00–7:00): переварить вчерашние разговоры, учёба, любопытство."""
    def loop() -> None:
        time.sleep(120)
        while True:
            if 1 <= time.localtime().tm_hour < 7:
                subprocess.Popen(["caffeinate", "-s", "-t", "2100"])   # не спать 35 мин (только на зарядке)
                try:
                    import learn
                    learn.backfill()
                    for day in learn.due():
                        log("сон: " + learn.sleep(day))
                    inbox = [p for p in A.INBOX.iterdir() if p.is_file() and not p.name.startswith((".", "._"))
                             and (p.name != "links.txt" or p.read_text(encoding="utf-8").strip())]
                    if inbox:
                        log("ночная учёба: " + A.study_inbox()[:300])
                    log("любопытство: " + A.curiosity()[:300])
                except Exception as e:  # noqa: BLE001
                    A.log("sleep_error", error=str(e)[:300])
            time.sleep(1800)

    threading.Thread(target=loop, daemon=True).start()


def reminders(stop: threading.Event | None = None) -> threading.Thread:
    """Напоминания вслух. Надёжно (01.12): голос берёт напоминание (claim), говорит и только потом
    подтверждает (ack) — упал посреди фразы → через 2 мин скажет снова. Занят разговором → ждёт и
    говорит сразу после ответа (проверка каждые 2 с). Мак спал / Альтрон был выключен → «пока меня не было…».
    Сторож (supervisor.reminders_fallback) шлёт уведомление, если голос не сказал за 60 с.
    Экономно (01.12, идея хозяина): файл НЕ читается каждые 5 с. Альтрон помнит время ближайшего
    напоминания и спит до него; macOS (kqueue) будит сразу, когда файл напоминаний меняется (поставили
    из голоса/чата/удалили) — тогда перечитывает. Раз в 5 с — только сверка часов (после сна Мака)."""
    import skills
    watch = _dir_watch(skills.REMINDERS.parent)

    def loop() -> None:
        nxt, fresh = skills.next_due(), False
        while not (stop and stop.is_set()):
            wait = 5.0
            try:
                if fresh:
                    nxt, fresh = skills.next_due(), False
                if nxt is not None and time.time() >= nxt and A.STATE.get("busy"):
                    wait = 2              # отвечаю — напоминание скажу сразу после ответа
                elif nxt is not None and time.time() >= nxt:
                    items = skills.claim_due()
                    fresh = True
                    if items:
                        for r in items:
                            log(f"напоминание: {r['text']} (опоздание {int(r['late'])} с)")
                            A.log("reminder", text=r["text"], late=int(r["late"]))
                        say = skills.speech(items, A.CFG["owner"])
                        if not all(r.get("notified") for r in items):
                            try:   # 21.12 r3-bugs: зависшее уведомление не должно отменять напоминание голосом
                                skills.notify(say)
                            except Exception as e:  # noqa: BLE001
                                A.log("reminder_notify_error", error=str(e)[:160])
                        subprocess.run(["afplay", "/System/Library/Sounds/Glass.aiff"], check=False)
                        try:
                            speak(say)
                            skills.ack([r["id"] for r in items])
                        except Exception as e:  # noqa: BLE001 — не сказал: через 2 мин ещё раз (до 3 попыток)
                            A.log("reminder_speak_error", error=str(e)[:300])
                            skills.ack([r["id"] for r in items if r.get("claims", 1) >= 3], how="уведомление")
            except Exception as e:  # noqa: BLE001
                A.log("reminder_error", error=str(e)[:300])
            try:   # результаты задач по расписанию (core/tasks_sched.py) — вслух, только когда не занят
                import tasks_sched
                if not A.STATE.get("busy"):
                    for what in tasks_sched.take_say():
                        speak(what)
            except Exception as e:  # noqa: BLE001
                A.log("tasks_say_error", error=str(e)[:300])
            if nxt is not None and nxt > time.time():   # проснуться ровно к сроку
                wait = max(0.2, min(wait, nxt - time.time()))
            fresh = watch(wait) or fresh    # True — файл напоминаний изменился

    th = threading.Thread(target=loop, daemon=True)
    th.start()
    return th


def _dir_watch(folder):
    """wait(сек) → True, если в папке что-то поменялось (новый reminders.json). Без опроса: kqueue macOS."""
    try:
        import select
        kq = select.kqueue()
        fd = os.open(str(folder), os.O_RDONLY)
        kq.control([select.kevent(fd, filter=select.KQ_FILTER_VNODE,
                                  flags=select.KQ_EV_ADD | select.KQ_EV_CLEAR,
                                  fflags=select.KQ_NOTE_WRITE | select.KQ_NOTE_EXTEND)], 0, 0)

        def wait(t: float) -> bool:
            return bool(kq.control(None, 4, t))
        return wait
    except Exception:  # noqa: BLE001 — нет kqueue: просто спим и перечитываем
        def wait(t: float) -> bool:
            time.sleep(t)
            return True
        return wait


def warm() -> None:
    """Держать соединения с ElevenLabs и Groq тёплыми: первая фраза звучит быстрее."""
    import httpx
    import voice
    while True:
        try:
            if voice._http["c"] is None:
                voice._http["c"] = httpx.Client(timeout=httpx.Timeout(30, connect=4))
            key = A.ROOT / "config" / "elevenlabs.key"
            if A.CFG.get("voice_engine") == "elevenlabs" and key.exists():
                voice._http["c"].get("https://api.elevenlabs.io/v1/models",
                                     headers={"xi-api-key": key.read_text().strip()})
            gq = A.CFG.get("groq") or {}
            gk = A.ROOT / gq.get("key_file", "config/groq.key")
            if gq and gk.exists():
                if "groq_http" not in A.STATE:
                    A.STATE["groq_http"] = httpx.Client(timeout=httpx.Timeout(30, connect=5))
                A.STATE["groq_http"].get(f"{gq['url']}/models",
                                         headers={"Authorization": f"Bearer {gk.read_text().strip()}"})
        except Exception:  # noqa: BLE001 — нет сети: ничего страшного
            pass
        VB.warm()
        try:                      # без интернета: дописать отклики офлайн-голосом и держать Silero прогретым
            import voice
            import voice_cache
            if voice.offline():
                voice_cache.warm(A.CFG)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(30)


def graceful_exit(aec, log) -> None:
    """Перезапуск (pkill) посреди ответа обрывал фразу. Теперь — сначала договорить (до 30 с)."""
    import signal

    def on_term(signum, frame):  # noqa: ARG001
        def wait_and_exit() -> None:
            t0 = time.time()
            while A.STATE.get("busy") and time.time() - t0 < 30:
                time.sleep(0.2)
            aec.stop()
            os._exit(0)
        if A.STATE.get("busy"):
            log("перезапуск: сначала договорю ответ")
        threading.Thread(target=wait_and_exit, daemon=True).start()
    signal.signal(signal.SIGTERM, on_term)

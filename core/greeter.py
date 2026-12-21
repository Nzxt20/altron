"""Приветствие и утренняя сводка без микрофона: при открытии крышки/разблокировке.
Работает, даже когда слух выключен (флаг mic_off). Флаг убрали (кнопка 🎙) — сразу становится listen.py."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import altron as A  # noqa: E402
import listen  # noqa: E402  (берём только голос speak, микрофон не открывается)
import mic  # noqa: E402
import morning  # noqa: E402


def mic_changed(on: bool) -> None:
    if on:
        A.log("mic", on=True)
        os.environ["ALTRON_MIC_ON"] = "1"
        mic.become("listen.py")


if __name__ == "__main__":
    os.chdir(A.ROOT)
    if mic.is_on():                       # флаг убрали, пока запускатель спал — сразу слушать
        mic_changed(True)
    A.log("greeter_start")
    try:   # 21.12 opt: быстрый сторож сети (≤1 с, TLS) — и при выключенном слухе
        __import__("netwatch").start_egress(lambda m: A.log("egress", msg=m))
    except Exception:  # noqa: BLE001
        pass
    mic.watch(mic_changed)
    import threading
    import notify
    import hud

    def typed() -> None:   # 20.12: пилюля (core/hud.py) — напечатанная команда работает и при выключенном микрофоне
        import time
        import voice_overlay
        while True:
            time.sleep(0.1)
            if A.STATE.get("busy"):          # audit #25: занят — не забирать команду, она дождётся в файле
                continue
            t = voice_overlay.take_command()
            if t:
                try:
                    listen.answer(t, "ru")
                except Exception as e:  # noqa: BLE001
                    A.log("greeter_typed_error", error=str(e)[:200])
    threading.Thread(target=typed, daemon=True).start()
    try:                                 # audit #29: напоминания вслух и без микрофона (раньше — только после включения)
        import listen_tasks
        listen_tasks.speak, listen_tasks.log = listen.speak, listen.log
        listen_tasks.reminders()
    except Exception as e:  # noqa: BLE001
        A.log("greeter_reminders_error", error=str(e)[:200])
    hud.start()
    threading.Thread(target=listen.flag_stop_watch, daemon=True).start()
    # микрофон выключен: уведомления копятся (listen.speak_quiet → cache/missed_speech.jsonl), при включении — сводка
    threading.Thread(target=notify.watch, args=(listen.speak_quiet, lambda: A.STATE.get("busy")), daemon=True).start()
    morning.watch(listen.speak, lambda: A.STATE.get("busy"))

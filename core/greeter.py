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
    mic.watch(mic_changed)
    import threading
    import notify
    # микрофон выключен: уведомления копятся (listen.speak_quiet → cache/missed_speech.jsonl), при включении — сводка
    threading.Thread(target=notify.watch, args=(listen.speak_quiet, lambda: A.STATE.get("busy")), daemon=True).start()
    morning.watch(listen.speak, lambda: A.STATE.get("busy"))

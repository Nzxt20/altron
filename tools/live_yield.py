"""21.12 opt: тяжёлый фон уступает живой речи.

Замер журнала 21.12: с 01:36 на GPU шло обучение (mlx_lm lora) — распознавание живой фразы (whisper-small на GPU)
стало 1,6–3,7 с вместо 0,2 с даже при нагрузке 6–11; nice тут не помогает: делят GPU, а не процессор.
Слух при каждой распознанной фразе трогает cache/live.flag (voice_asr._live). Пока флаг свежий (моложе HOLD с),
этот сторож ставит на паузу (SIGSTOP) тяжёлые фоновые процессы из списка, потом продолжает их (SIGCONT).
Продолжает только то, что сам остановил, и при выходе продолжает всё своё.

Запуск:  venv/bin/python tools/live_yield.py          — сторож (каждые 0,5 с)
         venv/bin/python tools/live_yield.py --dry    — только показать, что бы остановил
"""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FLAG = ROOT / "cache" / "live.flag"
HOLD = float(os.environ.get("LIVE_YIELD_HOLD", "45"))   # с после последней фразы — разговор ещё идёт
# Только фон на GPU/всех ядрах, который можно приостановить без потерь (обучение, рендер, сборка модели).
# Сверяем сам исполняемый файл и первые аргументы, а не подстроку всей командной строки: у «zsh -c …» другого чата
# в тексте команды тоже бывает «ollama create» (hub 21.12: --dry показывал такой zsh).
NEVER = ("core/server.py", "core/listen.py", "core/greeter.py", "core/hud.py")


def is_heavy(argv: list[str]) -> bool:
    if not argv:
        return False
    exe = os.path.basename(argv[0])
    a = argv[1:5]
    if exe in ("zsh", "sh", "bash", "fish") or any(n in " ".join(argv[:3]) for n in NEVER):
        return False
    if exe.startswith("python"):
        if "-m" in a and a[a.index("-m") + 1:a.index("-m") + 3][:2] == ["mlx_lm", "lora"]:
            return True
        if "-m" in a and "mlx_lm.lora" in a:
            return True
        return any(os.path.basename(x) == "own_brain.py" for x in a[:3]) and "export" in a
    if exe == "Blender":
        return "-b" in argv[1:3] or "--background" in argv[1:3]
    if exe == "ollama":
        return a[:1] == ["create"]
    return False


def heavy() -> list[int]:
    """Только работающие: процесс, уже остановленный кем-то другим (stat T — например hub из-за батареи), не трогаем,
    иначе наш SIGCONT потом снял бы чужую паузу."""
    out = subprocess.run(["ps", "-Ao", "pid=,stat=,command="], capture_output=True, text=True).stdout
    me = os.getpid()
    pids = []
    for line in out.splitlines():
        pid, stat, cmd = (line.strip().split(None, 2) + ["", ""])[:3]
        if pid.isdigit() and int(pid) != me and not stat.startswith("T") and is_heavy(cmd.split()):
            pids.append(int(pid))
    return pids


def fresh() -> bool:
    try:
        return time.time() - FLAG.stat().st_mtime < HOLD
    except OSError:
        return False


def main() -> None:
    if "--dry" in sys.argv:
        pids = heavy()
        print("флаг свежий:", fresh(), "| остановил бы:", pids)
        for p in pids:
            print("  ", subprocess.run(["ps", "-o", "pid=,stat=,command=", "-p", str(p)], capture_output=True, text=True).stdout.strip()[:140])
        return
    stopped: set[int] = set()

    def resume() -> None:
        for p in stopped:
            try:
                os.kill(p, signal.SIGCONT)
            except OSError:
                pass
        stopped.clear()

    signal.signal(signal.SIGTERM, lambda *a: (resume(), sys.exit(0)))
    try:
        while True:
            if fresh():
                for p in heavy():   # уже остановленные нами имеют stat T и сюда не попадут
                    if p not in stopped:
                        try:
                            os.kill(p, signal.SIGSTOP)
                            stopped.add(p)
                        except OSError:
                            pass
            elif stopped:
                resume()
            time.sleep(0.5)
    finally:
        resume()


if __name__ == "__main__":
    main()

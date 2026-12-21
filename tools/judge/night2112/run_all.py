"""Ночные стенды 21.12 одним прогоном: погода/время, напоминания, расчёты, команды Мака, отправка.
Каждый стенд — отдельный процесс (свои заглушки не мешают друг другу), по очереди. Всё под сторожем _egress:
сеть, отправка, запуск приложений и процессов перехвачены; курсы и погода — из fixtures/.
Запуск: venv/bin/python tools/judge/night2112/run_all.py  → таблица «стенд — N/M», отчёты в out/."""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BENCHES = [("Погода и время", "wx_bench"), ("Напоминания", "rem_bench"), ("Расчёты", "calc_bench"),
           ("Команды Мака", "mac_bench"), ("Отправка", "send_bench"),
           ("Файлы, музыка, YouTube", "files_bench")]


def main() -> int:
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    rows, bad = [], 0
    for title, name in BENCHES:
        t0 = time.time()
        env = dict(os.environ, ALTRON_SELFTEST="1", PYTHONUNBUFFERED="1")
        try:
            p = subprocess.run([sys.executable, str(HERE / f"{name}.py")], cwd=ROOT, env=env, capture_output=True, text=True, timeout=900)
            text = p.stdout + p.stderr
        except subprocess.TimeoutExpired as e:
            text = (e.stdout or "") + "\nТАЙМАУТ 900 с"
        (out / f"{name}.txt").write_text(text, encoding="utf-8")
        m = re.search(r"ИТОГО (\d+)/(\d+)", text)
        n, total = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
        bad += total - n if m else 1
        fails = [ln[2:80] for ln in text.splitlines() if ln.startswith("❌")]
        rows.append((title, f"{n}/{total}" if m else "ошибка", f"{time.time() - t0:.0f} с", "; ".join(fails)[:200]))
    w = max(len(r[0]) for r in rows)
    print(f"{'Стенд'.ljust(w)}  Итог    Время  Не прошли")
    for title, score, sec, fails in rows:
        print(f"{title.ljust(w)}  {score.ljust(6)}  {sec.rjust(5)}  {fails}")
    ok = sum(int(r[1].split('/')[0]) for r in rows if '/' in r[1])
    tot = sum(int(r[1].split('/')[1]) for r in rows if '/' in r[1])
    print(f"{'Всего'.ljust(w)}  {ok}/{tot}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

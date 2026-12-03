"""Тест действий на Маке нового человека (ничего не делает на настоящем Маке): venv/bin/python tools/test_mac_actions.py"""
import os, subprocess, sys
os.environ["ALTRON_SELFTEST"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
sys.path.insert(0, os.path.dirname(__file__))
CALLS = []


class R:
    def __init__(s, rc=0, err=""): s.returncode, s.stdout, s.stderr = rc, "", err


def fake(rc=0, err=""):
    def run(a, *x, **k):
        CALLS.append(list(a))
        return R(rc, err)
    return run


import apps  # noqa: E402
import mac_control  # noqa: E402
import doctor  # noqa: E402

real = subprocess.run
try:
    subprocess.run = fake()
    apps.has_chrome = lambda: False                       # у нового человека нет Chrome
    r = apps.handle("открой youtube.com")
    assert "браузере" in r and CALLS[-1] == ["open", "https://youtube.com"], (r, CALLS[-1:])
    subprocess.run = fake(1, "execution error: Not authorized to send Apple events (-1743)")
    r = apps.handle("включи музыку")
    assert "Автоматизация" in r, r                       # нет разрешения → говорит, где включить
    assert "Конфиденциальность" in mac_control.why("Not authorized (-1743)")
    assert "Универсальный доступ" in mac_control.why("not allowed assistive access (-25211)")
    assert "30" in mac_control.volume(value=30)
    assert "тест" in mac_control.screenshot()            # в тесте не снимает экран
finally:
    subprocess.run = real
assert doctor.run() in (0, 1) and "Итог" in doctor.report()
assert not any("sk-" in r[2] for r in doctor.rows)     # ключи не печатаются
print("OK: действия Мака")

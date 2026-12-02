"""Проверка знакомства на чистых настройках (без настоящего config, без сети и звука).

    venv/bin/python tools/test_onboarding.py
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
tmp = Path(tempfile.mkdtemp(prefix="altron-intro-"))
cfg = tmp / "config.yaml"
src = ROOT / "config.example" / "config.yaml"
cfg.write_text(src.read_text(encoding="utf-8") if src.exists() else "owner: \n", encoding="utf-8")
os.environ.update(ALTRON_CONFIG=str(cfg), ALTRON_SELFTEST="1", ALTRON_INTRO_TEST="1")
sys.path.insert(0, str(ROOT / "core"))
import onboarding  # noqa: E402
import owner  # noqa: E402

onboarding.INTRO = tmp / "intro.json"
ok = True


def step(said: str, expect: str) -> str:
    global ok
    r = onboarding.intro(said) or ""
    good = expect.lower() in r.lower()
    ok &= good
    print(("✅" if good else "❌"), f"«{said}» → {r}")
    return r


owner.save(owner="")
assert not owner.known(), "имя должно быть пустым"
step("привет", "как вас зовут")
step("Тимур", "в каком городе")
step("в Самарканде", "на каком языке")
step("узбекский", "«ты» или на «вы»")
step("на вы", "приятно познакомиться, тимур")
c = owner.cfg()
checks = {"owner": c.get("owner") == "Тимур", "city_ru": c.get("city_ru") == "Самарканд",
          "language": c.get("language") == "uz", "address": owner.formal(), "dat": owner.name("dat") == "Тимуру"}
for k, v in checks.items():
    ok &= v
    print(("✅" if v else "❌"), k, "=", c.get(k) if k in c else owner.name("dat"))
r = onboarding.intro("как дела")
ok &= r is None
print("✅" if r is None else "❌", "после знакомства обычные фразы не перехватываются")
step("зови меня Алишер", "алишер")
ok &= owner.name() == "Алишер" and owner.name("gen") == "Алишера"
print("✅" if owner.name() == "Алишер" else "❌", "новое имя:", owner.name(), owner.name("gen"))
print("ИТОГ:", "OK" if ok else "ОШИБКА")
sys.exit(0 if ok else 1)

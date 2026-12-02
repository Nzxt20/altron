"""Проверка голоса, третий круг (без Мака: ALTRON_SELFTEST=1)."""
import os, sys, glob, wave
os.environ["ALTRON_SELFTEST"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
os.chdir(os.path.join(os.path.dirname(__file__), ".."))
import numpy as np
import voice_turn as VT, voice_gate as VG, voice_extra as VX, voice_out as VO
ok = []
def chk(name, cond): ok.append(bool(cond)); print(("✅" if cond else "❌"), name)
chk("отмена = стоп", VG.STOP_WORDS.search("отмена"))
chk("fuzzy «стоб»", VG.fuzzy_stop("стоб") and not VG.fuzzy_stop("сто рублей стоит"))
chk("точное эхо", VG.exact_echo("сегодня солнечно", "погода сегодня солнечно и тепло") and not VG.exact_echo("солнечно сегодня", "погода сегодня солнечно"))
vm = VT.VadMachine(0.09, 0.3); ev = [vm.step(x) for x in [1]*5 + [0]*12]
chk("VAD-автомат события", "VoiceStarted" in ev and "VoiceStopped" in ev)
w = wave.open(sorted(glob.glob("cache/audio/*.wav"))[3]); a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
a = np.interp(np.arange(0, len(a), w.getframerate() / 16000), np.arange(len(a)), a).astype(np.float32)
gap = np.concatenate([a[:8000], np.zeros(9600, np.float32), a[8000:24000]])
chk("пауза после имени", VT.has_pause(gap, 0.45) and not VT.has_pause(a[:30000] + 0.02 * np.sin(np.arange(30000)), 0.45))
hum = np.concatenate([a[:16000], (0.1 * np.sin(np.arange(12000) * 2 * np.pi * 150 / 16000)).astype(np.float32)])
chk("интонация: протяжное «э-э» → ждать", VT.hesitation(hum))
chk("чувствительность", VT.extra_wait("открой мне", {"turn_sensitivity": "patient"}) > VT.extra_wait("открой мне", {}))
chk("частое слово не годится в имя", VX.wake_word_ok("привет") and not VX.wake_word_ok("джарвис"))
import listen as L
adv = VX.adversarial()
fa = [p for p in adv if (m := L.WAKE.search(p)) and len(p[:m.start()].split()) <= 3 and not L.addressed(p, m)]
good = ["Альтрон, открой ютуб", "альтрон открой ютуб", "Привет, Альтрон, как дела", "Эй, Альтрон!", "Слушай, Альтрон, какая погода", "Альтрон"]
miss = [p for p in good if not ((m := L.WAKE.search(p)) and not L.addressed(p, m))]
chk(f"настоящий зов не отсеян ({len(good) - len(miss)}/{len(good)})", not miss)
chk(f"враждебные фразы: ложных {len(fa)} из {len(adv)}", len(fa) <= 1)
chk("думаю-фильтр", "".join(L._no_think(iter(["При", "вет <thi", "nk>секрет</th", "ink> мир"]))) == "Привет  мир")
cfg = {}
L._directive("быстрее", cfg); chk("директива скорости", cfg.get("tts_speed") == 1.1)
chk("fx робот", len(VO.fx(np.ones(100, np.float32), "robot")) == 100)
st = {}
ctx = {"cfg": cfg, "speak": print, "speak_quiet": print, "log": print, "ears": None, "lang": "ru",
       "ask": lambda m: "x", "state": st, "rewake": lambda: None, "listen": lambda t: None}
before = VX.PREFS.read_text() if VX.PREFS.exists() else None
for c, want in [("говори по-испански", "испанском"), ("отвечай текстом", "текстом"), ("отвечай голосом", "вслух"),
                ("жди дольше", "дольше"), ("голос робота", "послушайте"), ("обычный голос", "обычный"),
                ("какой у тебя конвейер", "Слух"), ("приглушай музыку", "приглушать"), ("режим разговора", "без имени"),
                ("слушай по имени", "по имени"), ("распознавание через google", "Google"), ("распознавание через groq", "Groq"),
                ("запомни профиль вечер", "сохранён"), ("включи профиль вечер", "включён"), ("откликайся на привет", "частое")]:
    out = VX.handle(c, ctx) or ""
    chk(f"команда «{c}»", want.lower() in out.lower())
if before is None: VX.PREFS.unlink(missing_ok=True)
else: VX.PREFS.write_text(before)
print(f"\nИтого: {sum(ok)}/{len(ok)}")

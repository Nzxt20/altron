"""Альтрон слушает всегда. Скажите «Альтрон, как там MacBook?».

Микрофон → Whisper на этом Mac (core/voice_asr.py) → мозг (core/voice_brain.py: правила
для голоса) → голос потоком (core/voice_out.py) и подсветка клавиатуры в такт.
Без слова «Альтрон» после ответа — только если в config.yaml `conversation: true` (сейчас выключено;
окно `conversation_secs`, 6 с, тихий «дзинь»). «Стоп» — замолчать.

Запуск вручную: venv/bin/python core/listen.py
"""
from __future__ import annotations

import fcntl
import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import sounddevice as sd

sys.path.insert(0, str(Path(__file__).parent))
import no_launch  # noqa: F401,E402 — 02.12: Календарь/Почту/Контакты открыть по делу и закрыть за собой
import altron as A  # noqa: E402
import voice_asr as ASR  # noqa: E402
import voice_brain as VB  # noqa: E402
import voice_cache as VC  # noqa: E402
import voice_gate as VG  # noqa: E402
import gaze as GZ  # noqa: E402  камера внимания (03.12)
from voice_gate import STOP_WORDS, is_stop, plausible, stranger  # noqa: E402
import voice_out as VO  # noqa: E402
import voice_turn as VT  # noqa: E402
import voice_extra as VX  # noqa: E402
import voice_ack as VA  # noqa: E402  21.12: мгновенное подтверждение «Да, сэр, сейчас разберёмся», пока мозг думает
import voice_talk as VTK  # noqa: E402  22.12: болтовня («как дела», «ты тут?») — готовый живой ответ из кэша голоса, без облака
import realtime_mode as RT  # noqa: E402  21.12: «быстрый режим» — голос в голос через OpenAI Realtime (флаг cache/realtime.flag)
VA.install(VB)          # подсказка мозгу «подтверждение уже прозвучало» + фразы из voice/ack/ в память
import hud as HUD  # noqa: E402  индикатор у верхнего края экрана (20.12)
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

SR = 16000
FRAME = int(SR * 0.03)          # 30 мс
WAKE_BASE = (r"альтрон\w*|алтрон\w*|ультрон\w*|альтран\w*|олтрон\w*|алтырон\w*|altron\w*|altran\w*|ultron\w*|"
                  r"al'tron|oltron\w*|"
                  r"эльтрон\w*|элтрон\w*|альтарон\w*|альтрун\w*|аль трон\w*|альтр он|eltron\w*|altrun\w*")   # 21.12 r3: ослышки имени (критик)


def rewake() -> None:
    """Пересобрать WAKE: база + свои слова («откликайся на Джарвис», voice_extra)."""
    global WAKE
    extra = "".join("|" + re.escape(w) + r"\w*" for w in (VX.prefs().get("wake_aliases") or []))
    WAKE = re.compile(r"\b(" + WAKE_BASE + extra + r")\b", re.IGNORECASE)


rewake()
# audit2112 #43: приветствие перед командой срезаем только с запятой/«!» («привет, открой…»), не «привет передай маме»
GREET = re.compile(r"^(привет\w*|здравствуй\w*|добрый (день|вечер)|доброе утро|эй|hey|hi|hello|"
                   r"privet|salom|assalomu alaykum|салом|ассалому алайкум)[,!.\s]*$|^(привет|privet|salom|салом|эй|hey)\s*[,!]+\s*", re.I)
# audit2112 #30: «Спасибо, пока что спи», «стоп, спи» — тоже сон (вежливые слова и «стоп» перед словом сна)
SLEEP = re.compile(r"^((да|давай|ну|ладно|всё|все|можешь|иди|окей|ок|спасибо|стоп|альтрон|пока(\s+что)?)[,.!\s]+){0,3}"
                   r"(спи|спать|поспи|засыпай|усни|отдыхай|"
                   r"выключи\s+(микрофон|слух)|uxla|spi)\b(\s+(пока( что)?|давай|уже|сейчас))?$", re.I)
ENROLL = re.compile(r"(запомни|запиши|выучи|узнавай)\w* (мой |моего )?голос", re.I)
# 04.12 night: быстрое «Альтрон» → «А там» (стенд wake_bench) и «salom» → «Салон»
ATAM = re.compile(r"^\W*(а[,\s]+там|атам|отам)\b[,.!?…\s]*", re.I)
ATAM_CMD = re.compile(r"^(поставь|открой|включи|выключи|найди|напомни|покажи|скажи|сделай|запусти|позвони|"
                      r"напиши|расскажи|убавь|прибавь|останови|продолжи|переведи|посчитай)\b", re.I)
SALOM = re.compile(r"^[\s,.!—-]*(салон|salon|салам|salam|салям|салом|salom)[\s,.!?]*$", re.I)
TAIL = 16                       # 16 × 30 мс ≈ 0,5 с тишины = конец фразы (дольше — если фраза не закончена)
LIVE_TXT = A.ROOT / "cache" / "live_transcript.txt"
PRE_TAIL = 8                    # на 0,25 с тишины фраза уже распознаётся заранее (voice_turn, упреждение)
A.STATE["spoken"] = True        # отвечать коротко, для голоса
A.STATE["announce"] = lambda text: speak(text)   # «Исследую…» и т.п. — сразу голосом
CFG = A.CFG
VX.apply_prefs(CFG)             # настройки, заданные голосом (скорость, голос, хлопки…) — cache/voice_prefs.json


def log(msg: str) -> None:
    print(time.strftime("%m-%d %H:%M:%S"), msg, flush=True)   # audit2112 #36: с датой — строки разных дней различимы


# ---------- голос ----------
_speak_lock = threading.Lock()
STOP = threading.Event()
STOP_FLAG = A.ROOT / "cache" / "stop.flag"   # окно (/api/stop, кнопка ■, Esc) трогает этот файл
_speech = {"t": 0.0}
LAT: dict = {}                                 # замер этапов: конец фразы → … → первый звук
SPOKEN: list[str] = []     # что из последнего ответа реально прозвучало (в историю после «стоп»)
LAST_REPLY = [""]
EARS: list = [None]
STOPPED = [False]   # 03.12: ответ оборван «стоп» — разговор закрыть
GEN = [0]        # номер ответа: перебили — старый (долгая команда) уже не озвучивать
BUSY_TOK: list = [None]   # audit2112 #8: чей сейчас флаг «занят» (последний начатый answer)
TURN_T = [0.0]   # 22.12 (codex-review-2 #12): когда начался последний ход answer()
TURN_ID = [0]    # 22.12 (codex-review-2 #37): номер последнего хода answer(); перебитый ход не пишет в журнал от имени нового
_TURN_SEQ = __import__("itertools").count(1)


STOP_T = [0.0]   # audit2112 #155/#33: когда был последний «стоп» — речь, ждавшая замка, после него не звучит


def stop_speech() -> None:
    """Мгновенно замолчать: оборвать звук, синтез и очередь предложений."""
    STOP_T[0] = time.time()
    STOP.set()
    VO.AEC.flush()
    # audit2112 #41: только свой голос (cache/audio/…), не «белый шум» на ночь и не чужие afplay
    subprocess.run(["pkill", "-f", "afplay .*/cache/audio/"], check=False)


STOP_ONE = re.compile(r"(стоп|stop|хватит|замолчи\w*|тихо|довольно|отмена|отмени(те)?|cancel|to'xta\w*|toxta\w*|тўхта\w*|bas|"
                      r"прекрати|остановись|заткнись)", re.I)
STOP_FILL = {"пожалуйста", "уже", "всё", "все", "же", "ну", "да", "эй", "слушай", "говорить", "болтать", "сейчас", "давай",
             "ладно", "ок", "окей", "please", "it", "now", "пока", "сэр", "так"}
STOP_LEAD = re.compile(r"^\W*(стоп|хватит|замолчи\w*|stop)\s*[,.!—-]", re.I)


def stop_only(text: str, lead: bool = False) -> bool:
    """audit2112 #1/#12: фраза — это «стоп», а не команда со стоп-словом внутри («отмени таймер», «говори тихо»,
    «довольно интересно»). Целиком из стоп-слов (+ имя, «пожалуйста», «уже»…) или похожее короткое («стоб»).
    lead=True — ещё и «Стоп, …» в начале (поверх своего ответа это обрыв)."""
    words = re.findall(r"[\w']+", (text or "").lower())
    if not words:
        return False
    if lead and STOP_LEAD.match(text):
        return True
    if all(STOP_ONE.fullmatch(w) or w in STOP_FILL or WAKE.fullmatch(w) for w in words) \
            and any(STOP_ONE.fullmatch(w) for w in words):
        return True
    return len(words) <= 3 and any(VG.fuzzy_stop(w) for w in words) \
        and all(w in STOP_FILL or WAKE.fullmatch(w) or VG.fuzzy_stop(w) for w in words)


def flag_stop_watch() -> None:
    """20.12: кнопка ■ в пилюле / окне (cache/stop.flag) — отменить всё, не только речь. Запускают слух и greeter."""
    last = STOP_FLAG.stat().st_mtime if STOP_FLAG.exists() else 0.0
    while True:
        time.sleep(0.15)
        try:
            mt = STOP_FLAG.stat().st_mtime
        except OSError:
            continue
        if mt != last:
            last = mt
            A.log("flag_stop", busy=bool(A.STATE.get("busy")))
            GEN[0] += 1                    # идущий ответ устарел: «думаю» не озвучится
            stop_speech()
            HUD.idle()


def stopped() -> bool:
    if STOP.is_set():
        return True
    try:
        if STOP_FLAG.stat().st_mtime > _speech["t"]:
            STOP.set()
            return True
    except FileNotFoundError:
        pass
    return False


def _first_sound(tid=None) -> None:
    if tid is not None and LAT.get("t_end") != tid:   # audit2112 #157: звук старого (перебитого) ответа — не замер новой команды
        return
    if LAT.get("t_end") and time.time() - LAT["t_end"] > 90:
        # judge2: «зависание на 19 минут» 19.12 20:02 было не зависанием: замер начался на голом «Альтрон» (19:43),
        # ответа не было, и первая посторонняя фраза через 19 минут записалась как first_sound 1144 с.
        LAT.clear()
        return
    if LAT.get("cmd") and LAT.get("t_end") and "first_sound" not in LAT:   # только ответы на команды
        at = getattr(VO, "SOUND_AT", {}).get("t", 0.0)   # audit2112 #157б: с AEC — когда зазвучит, а не постановка в очередь
        at = at if 0 <= at - time.time() < 10 else time.time()
        LAT["first_sound"] = round(at - LAT["t_end"], 2)
        A.log("latency", **{k: v for k, v in LAT.items() if k not in ("t_end", "cmd")})
        log("задержка: " + ", ".join(f"{k} {v}" for k, v in LAT.items() if k not in ("t_end", "cmd")))
        LAT.clear()


def prewarm() -> None:
    """04.12 night: пока человек говорит — открыть соединения с ElevenLabs и Groq (каждое не чаще раза в 30 с).
    Замер: запрос по «холодному» соединению 0,49–0,55 с, по тёплому 0,24 с — это прибавка к первому звуку."""
    try:
        import voice
        import voice_cloud
        voice.warm_net(CFG)
        if (A.ROOT / "config" / "groq.key").exists():   # critics Н10: без ключа на Groq не ходить
            voice_cloud.warm()
    except Exception:  # noqa: BLE001
        pass
    try:   # 06.12: понимание смысла и Claude — тёплые соединения до конца фразы (−0,3–0,6 с к ответу)
        import meaning
        import claude_fast
        meaning.warm()
        claude_fast.prewarm()
    except Exception:  # noqa: BLE001
        pass


def speak(text: str, lang: str | None = None, gen: int | None = None) -> None:
    speak_stream(iter([text]), lang, gen=gen)


# audit2112 #167: не резать после инициала («А. С. Пушкин») и сокращений («1833 г.», «5 тыс. руб.», «т. е.»)
SENT_END = re.compile(r"(?<=[.!?…])(?<!\b[А-ЯЁA-Zа-яёa-z]\.)(?<!\bгг\.)(?<!\bтыс\.)(?<!\bруб\.)(?<!\bмлн\.)"
                      r"(?<!\bмлрд\.)(?<!\bдр\.)(?<!\bсм\.)(?<!\bок\.)(?<!\bул\.)(?<!\bим\.)(?<!\bст\.)(?<!\bвв\.)\s+|\n+")


THINK_OPEN, THINK_CLOSE = re.compile(r"<think>", re.I), re.compile(r"</think>", re.I)
DIRECTIVE = re.compile(r"\[\[\s*(tts|голос|voice)\s*:\s*([^\]]{1,60})\]\]", re.I)
OUTCOME = [""]


def _directive(arg: str, cfg: dict) -> None:
    """[[tts: speed=1.15]] / [[голос: быстрее|медленнее|шёпотом|робот]] — модель сама меняет подачу ответа."""
    a = arg.lower()
    m = re.search(r"speed\s*=\s*(\d+(?:\.\d+)?)", a)   # audit2112 #32: «speed=1.1.» роняло ответ (float('1.1.'))
    if m:
        try:
            cfg["tts_speed"] = max(0.7, min(1.2, float(m.group(1))))
        except ValueError:
            pass
    elif "быстр" in a or "fast" in a:
        cfg["tts_speed"] = min(1.2, float(cfg.get("tts_speed", 1.0)) + 0.1)
    elif "медлен" in a or "slow" in a:
        cfg["tts_speed"] = max(0.7, float(cfg.get("tts_speed", 1.0)) - 0.1)
    if "робот" in a or "robot" in a:
        cfg["voice_fx"] = "robot"


def _no_think(chunks):
    """Рассуждения <think>…</think> вырезать прямо из потока, пока они не попали в озвучку."""
    inside, buf = False, ""
    for d in chunks:
        buf += d
        out = ""
        while buf:
            if inside:
                m = THINK_CLOSE.search(buf)
                if not m:
                    buf = buf[-8:]
                    break
                buf, inside = buf[m.end():], False
            else:
                m = THINK_OPEN.search(buf)
                if not m:
                    keep = 7 if "<" in buf[-7:] else 0
                    out, buf = out + buf[: len(buf) - keep], buf[len(buf) - keep:]
                    break
                out, buf, inside = out + buf[: m.start()], buf[m.end():], True
        if out:
            yield out
    if buf and not inside:
        yield buf


LONG_OK = re.compile(r"\b(подробн\w*|прочитай|перечисли|список|подробнее|весь|вся|всю|целиком|полностью|до конца)\b", re.I)
# 21.12 r3: «расскажи о Мир Тимуре» звучало 635 знаков (~40 с). Рассказ — до voice_tell_sentences предложений, без предела только «подробно/целиком».
TELL_OK = re.compile(r"\b(расскажи\w*|объясни\w*|история|rasskaji|obyasni|aytib ber|tushuntir\w*)\b", re.I)


def speak_stream(chunks, lang: str | None = None, limit: int = 0, max_words: int = 0, hard_words: int = 0,
                 gen: int | None = None) -> str:
    """Говорить по предложениям, пока мозг пишет ответ. Возвращает весь текст.
    Синтез следующего предложения идёт, пока звучит текущее; звук — потоком.
    limit — не больше стольких предложений вслух (голосу — коротко; остальное в истории).
    gen — номер ответа (GEN): сменился, пока ждали замок/готовили речь («стоп», ■) — молчать."""
    full, buf, first, n_said = [], "", True, 0
    words = 0                                             # judge2: сколько слов уже сказано вслух
    t0 = time.time()
    t_call = t0
    if A.STATE.get("visual_mode"):                        # «отвечай текстом»: не говорить, показать
        text = "".join(_no_think(chunks)).strip()
        show_text(text)
        return text
    lang = lang or A.STATE.get("voice_lang")
    scfg = {**CFG, **(A.STATE.get("voice_override") or {})}   # голос агента-специалиста и директивы модели
    chunks = _no_think(chunks)
    with _speak_lock:
        # audit2112 #155/#33: «стоп»/■ пришёл, пока эта речь ждала замок или ответ готовился, — не стирать его и молчать
        if STOP_T[0] > t_call or (gen is not None and GEN[0] != gen):
            A.log("speak_skipped", why="stop" if STOP_T[0] > t_call else "gen")
            return ""
        STOP.clear()
        _speech["t"] = time.time()
        tid = LAT.get("t_end")
        ses = VO.Session(scfg, stopped, lang=lang if lang and lang != "ru" else None,
                         on_sound=(lambda: _first_sound(tid)) if tid else (lambda: None))   # audit2112 #157: замер — только своей команды

        def put(s: str) -> None:
            nonlocal first, n_said, words
            for dm in DIRECTIVE.finditer(s):
                _directive(dm.group(2), scfg)
            s = DIRECTIVE.sub("", s)
            if "[[" in s:                 # 21.12 r3: служебная метка («[[поиск: погода Самарканд сей») вслух не идёт никогда
                A.log("mark_in_speech", text=s[:120])
                s = re.sub(r"\[\[[^\]]*(?:\]\])?", " ", s).strip()
            if limit and n_said >= limit:
                return
            s = VB.speakable(s, lang)
            if not s or not re.search(r"\w", s):
                return
            if limit and hard_words and words and words + len(s.split()) > hard_words:
                n_said = limit            # 21.12 r3: следующее предложение вышло бы за потолок слов — вслух хватит
                return
            if first and LAT.get("t_end"):
                LAT["brain"] = round(time.time() - LAT["t_end"], 2)
                A.log("voice_first", secs=round(time.time() - t0, 2))
            first = False
            done = bool(SENT_END.search(s + " "))
            n_said += done                # 21.12 r3: кусок до запятой — не предложение (раньше считался и съедал лимит)
            words += len(s.split())
            if limit and words >= (max_words or CFG.get("voice_max_words", 18)) and done:
                n_said = max(n_said, limit)   # judge2: уже сказано 18+ слов и фраза закончена — второе предложение не вслух
            if stopped():                 # после ■ новые фразы не показываем и не говорим
                return
            try:   # 21.12: в пузыре то же, что звучит: «23 процента», без служебного хвоста агента
                HUD.show("speak", __import__("voice").clean(s) or s)
            except Exception:  # noqa: BLE001
                HUD.show("speak", s)
            ses.say(s)

        tail = None
        for d in chunks:
            if stopped() or (limit and n_said >= limit):
                if limit and n_said >= limit and not stopped():
                    full.append(d)
                    tail = chunks                     # дочитать текст (в историю) — уже после замка речи (ниже)
                break
            full.append(d)
            buf += d
            parts = SENT_END.split(buf)
            # 21.12 r3: хозяин «голос рвётся» — ранняя резка по запятой («…12,119 сум» | «и по сравнению…») давала паузу и смену
            # тембра между кусками. Тишину теперь закрывает фраза ack_wait, поэтому режем только очень длинную первую фразу.
            # audit2112 #168: резка по последней запятой давала паузу посреди фразы — по умолчанию не режем (0 = выкл.),
            # а если включено в config — по ПЕРВОЙ запятой после 60 знаков
            if first and len(parts) == 1 and CFG.get("voice_comma_after", 0) and len(buf) > int(CFG.get("voice_comma_after", 0)):
                m = re.search(r"^(.{60,}?[,;:—])\s", buf)
                if m:
                    parts = [m.group(1), buf[m.end():]]
            # первое предложение — сразу (даже короткое), дальше копим до ~40+ символов
            while len(parts) > 1 and (first or len(parts[0]) >= 40 or len(parts) > 2):
                s = parts.pop(0).strip()
                if s:
                    put(s)
            buf = " ".join(parts)
        if buf.strip() and not stopped():
            put(buf.strip())
        ses.close()
        OUTCOME[0] = ses.wait()
        SPOKEN[:] = ses.spoken
        if ses.spoken and not os.environ.get("ALTRON_SELFTEST"):   # audit2112 #189: субтитры показывают сказанный ответ
            try:
                (A.ROOT / "cache" / "visual_reply.md").write_text(" ".join(ses.spoken), encoding="utf-8")
            except OSError:
                pass
        HUD.show("act" if A.STATE.get("answer_phase") == "work" else "idle")   # «Берусь…» сказал — дело ещё идёт
    if tail is not None:   # 22.12 (codex-review-2 #6): хвост ответа дочитываем без замка речи и не дольше voice_tail_secs —
        t_lim = time.time() + float(CFG.get("voice_tail_secs", 8))   # зависшее облако держало замок до 60 с, следующий ответ молчал
        try:
            for d in tail:
                full.append(d)
                if stopped() or time.time() > t_lim:
                    A.log("voice_tail_cut", secs=round(time.time() - t_lim + float(CFG.get("voice_tail_secs", 8)), 1))
                    break
        except Exception as e:  # noqa: BLE001 — хвост нужен только для истории
            A.log("voice_tail_error", error=str(e)[:160])
        finally:
            getattr(tail, "close", lambda: None)()
    return "".join(full).strip()


def show_text(text: str) -> None:
    """Режим «текстом»: ответ — в cache/visual_reply.md (окно чата) и уведомлением macOS."""
    try:
        (A.ROOT / "cache" / "visual_reply.md").write_text(text, encoding="utf-8")
    except OSError:
        pass
    if not os.environ.get("ALTRON_SELFTEST") and text:
        short = re.sub(r'["\\]', "", text)[:220]
        subprocess.run(["osascript", "-e", f'display notification "{short}" with title "Альтрон"'],
                       capture_output=True, timeout=5)


# ---------- слушаем микрофон, режем на фразы ----------
def _dev_lock(ears) -> threading.Lock:
    """22.12 (codex-review-2 #10): замок входа — перезапуск/смена/запасной вход по одному. Создаётся при первом
    обращении: проверки подставляют вместо Ears простые объекты (SimpleNamespace) без него."""
    lk = getattr(ears, "_dev", None)
    if lk is None:
        lk = ears._dev = threading.Lock()
    return lk


class Ears:
    def __init__(self) -> None:
        # audit2112 #19: очередь с пределом (≈30 с звука): разбор встал — старые кадры выбрасываются и считаются
        self.q: queue.Queue = queue.Queue(maxsize=int(CFG.get("mic_queue_secs", 30) / 0.03))
        self.dropped = self.overflow = 0
        self.noise = 0.004
        self.coupling = float(CFG.get("echo_coupling", 0.6))   # громкость эха / громкость своего голоса
        self.ratios: list[float] = []
        self.stream = None
        self.last = time.time()
        self.t_end = self.t_start = 0.0
        self.vad = VT.Vad(CFG.get("vad_start", 0.3), CFG.get("vad_keep", 0.2), silero=CFG.get("vad_silero", True))  # 04.12 night: Silero v6   # стенд wake 03.12: 0.5 терял 2/48
        self.heard_t = 0.0               # когда в комнате последний раз звучала речь
        self.ptt = threading.Event()     # push-to-talk
        self.clap = VX.Clap(lambda: (A.log("ptt", src="clap"), self.ptt.set()))
        self.pre = None
        self.tail = 0.0
        import collections
        self.ring: collections.deque = collections.deque(maxlen=int(5 / 0.03))   # 5 с до фразы (отладка)
        self.t_open = time.time()
        self.lvl: list[float] = []
        self.lvl_t = time.time()
        self.silent_since = 0.0
        self.vm = VT.VadMachine(CFG.get("vad_start_secs", 0.09), CFG.get("vad_stop_secs", 0.5))
        self.ext = VT.ExternalWake(CFG.get("wake_cmd", ""), lambda w: (A.log("ptt", src="ext_wake", w=w[:40]),
                                                                       self.ptt.set()))
        self._dev = threading.Lock()     # 22.12 (codex-review-2 #10): перезапуск/смена/запасной вход — по одному за раз

    def start(self) -> None:
        """Микрофон через эхоподавление macOS (core/aec), не вышло — обычный."""
        if CFG.get("aec", True) and VO.AEC.start(self._push):
            log(f"эхоподавление включено ({VO.AEC.info})")
            A.log("aec", ok=True, info=VO.AEC.info)
            return
        if CFG.get("aec", True):
            A.log("aec", ok=False, info=VO.AEC.info)
            log(f"эхоподавление не запустилось ({VO.AEC.info}) — обычный микрофон")
        # 22.12 (codex-review-2 #8): Мак без микрофона / нет доступа — исключение роняло слух (exit 1) до сторожа.
        # Теперь — состояние «без входа»: сторож (watchdog) пробует снова раз в 10 с, через 20 с — «микрофон молчит».
        st = None
        try:
            st = sd.InputStream(samplerate=SR, channels=1, dtype="float32", blocksize=FRAME, callback=self._cb)
            st.start()
            self.stream = st
        except Exception as e:  # noqa: BLE001
            try:
                if st is not None:
                    st.close()
            except Exception:  # noqa: BLE001
                pass
            self.stream, self.wd_fail = None, time.time()
            log(f"микрофон не открылся ({str(e)[:80]}) — жду устройство")
            A.log("mic_open_err", err=str(e)[:200], where="start")

    def _push(self, t: float, f: np.ndarray) -> None:
        self.last = t
        if t - self.t_open < CFG.get("mic_mute_start", 0.3):   # щелчок открытия микрофона — обнулить
            f = np.zeros_like(f)
        try:
            self.q.put_nowait((t, f))
        except queue.Full:                   # audit2112 #19: не копить без конца — самый старый кадр долой
            try:
                self.q.get_nowait()
            except queue.Empty:
                pass
            self.dropped += 1
            try:
                self.q.put_nowait((t, f))
            except queue.Full:
                pass
        self.ring.append(f)
        self._level(t, f)
        if self.ext.p is not None:
            self.ext.feed(f)
        if VX.MEETING.on:                    # «запиши встречу» — пишем всё подряд
            VX.MEETING.feed(t, f)
        if CFG.get("clap"):                  # двойной хлопок = push-to-talk
            self.clap.feed(t, f)

    def _level(self, t: float, f: np.ndarray) -> None:
        """Телеметрия уровня входа: cache/mic_level (dBFS) раз в 2 с; 20 с полной тишины — пометка."""
        self.lvl.append(float(np.sqrt(np.mean(f ** 2))))
        if t - getattr(self, "hud_t", 0.0) >= 0.12:      # audit2112 #19: файлы — не в аудио-потоке, а в писателе _bg
            self.hud_t = t
            self._bg(HUD.level, self.lvl[-1])
        if t - self.lvl_t < 2:
            return
        lv = float(np.mean(self.lvl)) if self.lvl else 0.0
        self.lvl, self.lvl_t = [], t
        self._bg(self._write_level, t, lv)
        if lv < 1e-6:
            self.silent_since = self.silent_since or t
            if t - self.silent_since > 20 and not A.STATE.get("mic_silent"):
                A.STATE["mic_silent"] = True
                self._bg(A.log, "mic_silent", secs=round(t - self.silent_since))
                self._bg(tell_mic_silent)   # critics #3: phrase() ждёт речь без конца — сказать сразу, не дожидаясь фразы
            # 22.12 (codex-review-2 #10): повтор перезапуска не ждёт снятия mic_silent (было: один раз и всё);
            # частоту держит сам reopen — не чаще раза в минуту, не больше 3 подряд
            if t - self.silent_since > 20 and t - getattr(self, "reopen_t", 0.0) >= 60 and getattr(self, "reopen_n", 0) < 3:
                threading.Thread(target=self.reopen, args=("zero_level",), daemon=True).start()   # audit2112 #17
        else:
            self.silent_since = 0.0
            self.reopen_n = 0
            A.STATE.pop("mic_silent", None)
            A.STATE.pop("_silent_told", None)
        if self.dropped or self.overflow:    # audit2112 #19: потери кадров видны в журнале (раз в 2 с, если были)
            self._bg(lambda d=self.dropped, o=self.overflow: A.log("mic_drop", dropped=d, overflow=o))
            self.dropped = self.overflow = 0

    @staticmethod
    def _write_level(t: float, lv: float) -> None:
        try:
            (A.ROOT / "cache" / "mic_level").write_text(f"{t:.0f} {20 * np.log10(lv + 1e-9):.1f}")
        except OSError:
            pass

    def _bg(self, fn, *a, **k) -> None:
        """audit2112 #19: запись файла уровня, индикатора и журнала — в отдельном потоке-писателе, не в аудио-колбэке.
        Очередь короткая: писатель отстал — лишнее выбрасываем (кадры микрофона важнее телеметрии)."""
        q = self.__dict__.get("_bgq")
        if q is None:
            q = self._bgq = queue.Queue(maxsize=64)

            def run() -> None:
                while True:
                    fn_, a_, k_ = q.get()
                    try:
                        fn_(*a_, **k_)
                    except Exception:  # noqa: BLE001
                        pass
            threading.Thread(target=run, daemon=True, name="ears-bg").start()
        try:
            q.put_nowait((fn, a, k))
        except queue.Full:
            pass

    def _cb(self, indata, frames, t, status):  # noqa: ARG002
        if status and getattr(status, "input_overflow", False):   # audit2112 #19: звуковая карта теряла кадры
            self.overflow += 1
        self._push(time.time(), indata[:, 0].copy())

    def reopen(self, why: str) -> None:
        """audit2112 #17: микрофон молчит 20 с, хотя помощник эхоподавления жив, — перезапустить вход
        (как при смене микрофона). Не чаще раза в минуту и не больше 3 раз подряд, пока звука нет."""
        now = time.time()
        if now - getattr(self, "reopen_t", 0.0) < 60 or getattr(self, "reopen_n", 0) >= 3:
            return
        if not _dev_lock(self).acquire(blocking=False):   # 22.12 (codex-review-2 #10): вход уже перезапускает другой путь
            return
        self.reopen_t, self.reopen_n = now, getattr(self, "reopen_n", 0) + 1
        log(f"микрофон молчит ({why}) — перезапускаю вход")
        A.log("mic_reopen", why=why, n=self.reopen_n)
        try:
            if VO.AEC.alive:
                VO.AEC.stop()
                time.sleep(0.3)
                if VO.AEC.start(self._push):
                    self.last = time.time()
                    return
            self._close_stream()
            self.stream = self._open_stream()
            self.last = time.time()
        except Exception as e:  # noqa: BLE001
            A.log("mic_reopen_err", err=str(e)[:200])
        finally:
            _dev_lock(self).release()

    def _open_stream(self):
        """22.12 (codex-review-2 #8/#10): открыть обычный вход; не вышло — закрыть недооткрытый и бросить ошибку дальше."""
        st = sd.InputStream(samplerate=SR, channels=1, dtype="float32", blocksize=FRAME, callback=self._cb)
        try:
            st.start()
        except Exception:
            try:
                st.close()
            except Exception:  # noqa: BLE001
                pass
            raise
        return st

    def _close_stream(self) -> None:
        st, self.stream = self.stream, None
        if st is not None:
            try:
                st.stop()
                st.close()
            except Exception as e:  # noqa: BLE001
                A.log("mic_close_err", err=str(e)[:200])

    def watchdog(self) -> None:
        """Помощник эхоподавления умер насовсем — перейти на обычный микрофон.
        Кадров нет совсем 20 с (микрофон отняли/нет доступа) — сказать человеку (critics #3)."""
        now = time.time()
        if now - getattr(self, "wd_t", now) > 5:      # critics Р3: Mac спал — старый self.last не считать тишиной
            self.last = max(self.last, now) if self.last != float("inf") else self.last
        self.wd_t = now
        if time.time() - self.last > 20 and self.last != float("inf") and not A.STATE.get("mic_silent"):
            A.STATE["mic_silent"] = True
            A.log("mic_silent", secs=round(time.time() - self.last), why="no_frames")
            tell_mic_silent()
        if time.time() - self.last > 20 and self.last != float("inf") and (VO.AEC.alive or self.stream is not None):
            threading.Thread(target=self.reopen, args=("no_frames",), daemon=True).start()   # audit2112 #17
        if self.stream is None and time.time() - self.last > 5 and not VO.AEC.alive \
                and time.time() - getattr(self, "wd_fail", 0.0) > getattr(self, "wd_gap", 10):   # hunt-h HH4: пауза после сбоя
            if not _dev_lock(self).acquire(blocking=False):   # 22.12 (codex-review-2 #10): идёт перезапуск/смена входа
                return
            try:   # hunt-h HH4: микрофона нет/занят — исключение из phrase() роняло главный цикл слуха
                if self.stream is None and not VO.AEC.alive:
                    log("эхоподавление пропало — обычный микрофон")
                    self.stream = self._open_stream()
                    self.wd_gap = 10
            except Exception as e:  # noqa: BLE001
                # 22.12 (codex-review-2 #8): Мака без микрофона — повтор 10 → 20 → 40 → 60 с, не спам журнала раз в 10 с
                self.stream, self.wd_fail = None, time.time()
                self.wd_gap = min(60, getattr(self, "wd_gap", 10) * 2)
                A.log("mic_reopen_err", err=str(e)[:200], where="watchdog", next_secs=self.wd_gap)
            finally:
                _dev_lock(self).release()

    def drain(self) -> None:
        while not self.q.empty():
            self.q.get_nowait()

    def threshold(self, t: float, rms: float, loud_mult: float) -> tuple[float, bool]:
        """Порог «это речь». Пока Альтрон говорит сам — выше на ожидаемую громкость эха."""
        # 03.12 wake: нижняя граница 0.012 была под горячий микрофон хозяина (комната −36 дБ). На тихом встроенном
        # микрофоне другого Mac речь 0,005–0,01 вовсе не открывала фразу. С Silero VAD граница ниже — шум отсекает VAD.
        floor = CFG.get("speech_floor", 0.005 if self.vad.kind == "silero" and CFG.get("vad", True) else 0.012)
        thr = max(self.noise * 3.0, floor) * loud_mult
        ref = VO.ECHO.level(t)
        if ref < 0.003:
            return thr, False
        self.ratios = (self.ratios + [rms / ref])[-300:]
        if len(self.ratios) >= 30:   # учимся: обычно в микрофоне только эхо, медиана ≈ связь динамик→микрофон
            self.coupling = 0.95 * self.coupling + 0.05 * float(np.median(self.ratios))
        return max(thr, self.coupling * ref * CFG.get("echo_margin", 2.2)), True

    def phrase(self, timeout: float | None = None, loud_mult: float = 1.0,
               max_secs: float = 12, recog=None, on_speech=None) -> np.ndarray | None:
        """Ждать фразу: начало — громкость + VAD (гистерезис 0.5/0.2), конец — тишина 0,5 с.
        recog(audio)->dict — гибкий конец хода: на ~0,25 с тишины фраза распознаётся заранее (упреждение),
        незаконченная («найди и…», «Альтрон…») ждёт ещё до 2,5 с; готовый текст — в self.pre.
        on_speech() — один раз, когда речь длится ≥ 0,5 с (перебивание как пауза).
        Нажали push-to-talk — вернуть пустой массив."""
        buf, pre, speaking, loud, quiet = [], [], False, 0, 0
        start = t_frame = time.time()
        self.pre = None
        job: dict = {}
        extra, told = 0.0, False
        use_vad = self.vad.ok and CFG.get("vad", True)
        lagvad, vmax = use_vad and self.vad.kind == "silero", 0.0
        self.vad.reset()
        # подбор порога под среду: шумно (кафе, вентилятор) — VAD строже, тихо — как задано
        self.vad.start = CFG.get("vad_start", 0.3) + (0.15 if self.noise > CFG.get("noisy_level", 0.015) else 0.0)
        while True:
            # 20.12: напечатанная команда (пилюля/субтитры) не ждёт, пока микрофон дослушает шум в комнате (было 6–8 с)
            if self.ptt.is_set() and (not speaking or (getattr(self, "ptt_mode", "") == "overlay" and not on_speech)):
                self.ptt.clear()
                return np.zeros(0, np.float32)
            if timeout and not speaking and time.time() - start > timeout:
                return None
            try:
                t, f = self.q.get(timeout=0.2)
            except queue.Empty:
                self.watchdog()
                # 22.12 (codex-review-2 #9): микрофон пропал посреди фразы — кадров нет, и фраза не кончалась никогда
                # (конец — только по тишине/длине из НОВЫХ кадров). Кадров нет mic_gap_abort с — фразу бросить.
                if speaking and time.time() - t_frame > CFG.get("mic_gap_abort", 2.0):
                    A.log("phrase_abort", why="no_frames", secs=round(time.time() - t_frame, 1), buf=round(len(buf) * 0.03, 1))
                    if job:
                        spec_drop()
                    GZ.cancel()
                    if not on_speech:
                        HUD.idle()
                    buf, pre, speaking, loud, quiet = [], [], False, 0, 0
                    job, extra, told = {}, 0.0, False
                continue
            t_frame = time.time()
            rms = float(np.sqrt(np.mean(f ** 2)))
            thr, echo = self.threshold(t, rms, loud_mult)
            vp = self.vad(f) if use_vad else 1.0
            self.vm.step(rms > thr and vp >= self.vad.keep)
            if not speaking:
                pre = (pre + [f])[-(20 if lagvad else 10):]     # 04.12 night: Silero позже ловит начало — 0,6 с предзаписи
                need_vp = self.vad.start * (0.6 if loud else 1.0)
                # 04.12 night: Silero отстаёт на 2–3 кадра — короткое тихое «Альтрон» кончалось раньше, чем
                # вероятность дорастала (стенд: 2 пропуска). Кадр считаем при vp ≥ 0.1, а речь — если пик серии ≥ порога.
                if rms > thr and vp >= (min(need_vp, 0.1) if lagvad else need_vp):
                    loud += 1
                    vmax = max(vmax, vp) if loud > 1 else vp
                    if loud >= 3 and (not lagvad or vmax >= self.vad.start):
                        speaking, buf = True, list(pre)
                        self.heard_t = time.time()
                        if not on_speech:             # 20.12: индикатор «Слушаю» (не во время своего ответа)
                            HUD.show("listen")
                        if timeout is not None or on_speech is not None or GZ.want_idle():   # audit2112 #23
                            GZ.begin()                # камера внимания: включить на время фразы (не в пустом ожидании)
                        if CFG.get("net_prewarm", True) and CFG.get("asr_cloud") != "off":
                            threading.Thread(target=prewarm, daemon=True).start()   # 04.12 night: TLS заранее
                else:
                    loud = 0
                    if not echo and rms <= thr:
                        self.noise = 0.97 * self.noise + 0.03 * rms
                if loud == 0 and len(pre) >= 10 and not echo:  # ровный шум: медленно подстраиваем порог вверх
                    self.noise = max(self.noise, 0.995 * self.noise + 0.005 * rms)
            else:
                buf.append(f)
                silent = rms < thr * 0.8 or (use_vad and vp < self.vad.keep)
                quiet = quiet + 1 if silent else 0
                if not silent:
                    self.heard_t = time.time()
                    self.t_voice = t                  # 22.12 (codex-review-2 #1): когда записан последний звучащий кадр
                    if not on_speech:
                        HUD.show("listen")
                    if job:                                   # заговорил снова — черновик распознавания в мусор
                        spec_drop()                           # и упреждающий ответ по нему тоже
                        job = {}                              # 02.12: новый dict — старый поток пишет «r» в свой (было clear → KeyError 'th', падение слуха)
                        extra = 0.0
                if on_speech and not told and len(buf) * 0.03 >= CFG.get("bargein_pause_after", 0.5) \
                        and quiet == 0:
                    told = True
                    on_speech()
                if recog and quiet == PRE_TAIL and not job and len(buf) * 0.03 >= 0.45:
                    a0 = np.concatenate(buf)
                    job = {"n": len(buf), "r": None, "a": a0}
                    j = job

                    def run(a=a0, j=j) -> None:
                        try:
                            j["r"] = recog(a)
                            if job is j:              # речь не продолжилась — можно готовить ответ заранее
                                spec_offer(j["r"], getattr(self, "talk", False))
                            try:                      # живая расшифровка для окна (cache/live_transcript.txt)
                                LIVE_TXT.write_text(j["r"].get("text", ""), encoding="utf-8")
                            except OSError:
                                pass
                        except Exception as e:  # noqa: BLE001
                            j["r"] = {"text": "", "err": str(e)}
                    j["th"] = threading.Thread(target=run, daemon=True)
                    j["th"].start()
                th = job.get("th")                    # 04.12 night: взять один раз (между get и join job мог смениться)
                if th and quiet >= TAIL and extra == 0.0:
                    th.join(timeout=CFG.get("turn_asr_wait", 3.0))
                    r = job.get("r") or {}
                    extra = VT.extra_wait(r.get("text", ""), CFG, job.get("a")) or -1.0
                    if extra > 0:
                        extra = min(extra, CFG.get("turn_max", 2.5) - TAIL * 0.03)
                        # audit2112 #22: чужие разговоры в журнал не пишем — только длину черновика
                        A.log("turn_wait", words=len(r.get("text", "").split()), extra=round(extra, 2))
                need = TAIL + (int(extra / 0.03) if extra > 0 else 0)
                if quiet > need or len(buf) > max_secs / 0.03:
                    if len(buf) > 12 / 0.03 and loud_mult == 1.0 and not echo and not use_vad:  # 12 с без паузы — шум
                        # 03.12 (critics #21): только без VAD (по громкости). С Silero 12 с — это длинная речь,
                        # а не шум; поднятый порог потом глушил слух. И не выше 0.03.
                        self.noise = min(0.03, max(self.noise, rms / 2.5))
                    audio = np.concatenate(buf)
                    if len(audio) / SR >= 0.45:
                        self.t_end = time.time()
                        self.t_start = t - len(audio) / SR
                        self.tail = round(quiet * 0.03, 2)   # сколько ждали тишины (для замера)
                        if job and job.get("r") is not None:   # после черновика речи не было — он годится
                            self.pre = job["r"]
                        return audio
                    GZ.cancel()                       # шум, не фраза — камеру погасить
                    buf, pre, speaking, loud, quiet = [], [], False, 0, 0
                    job, extra, told = {}, 0.0, False

    def take(self, audio: np.ndarray, fn) -> dict:
        """Распознавание фразы: готовый черновик из phrase() или заново."""
        r, self.pre = self.pre, None
        if r is not None and r.get("text") is not None and "err" not in r:
            r = {**r, "steps": (r.get("steps") or "") + "+pre"}
            return r
        return fn(audio)

    def device_watch(self) -> None:
        """Сменился микрофон по умолчанию (AirPods и т.п.) — перезапустить вход, пока Альтрон молчит."""
        last = VT.default_input()
        while True:
            time.sleep(2)
            cur = VT.default_input()
            if not cur or cur == last:
                continue
            while A.STATE.get("busy"):
                time.sleep(0.5)
            log(f"сменился микрофон ({last} → {cur}) — перезапускаю слух")
            A.log("mic_device", old=last, new=cur)
            last = cur
            # 22.12 (codex-review-2 #10): одновременно со сторожем/reopen не трогать вход; сбой — поток None,
            # и сторож сам повторит открытие (раньше оставался закрытый поток, и запасной путь не включался)
            if not _dev_lock(self).acquire(timeout=5):
                A.log("mic_device_err", err="busy")
                continue
            try:
                if VO.AEC.alive:
                    VO.AEC.stop()
                    time.sleep(0.3)
                    if VO.AEC.start(self._push):
                        continue
                self._close_stream()
                sd._terminate()
                sd._initialize()
                self.stream = self._open_stream()
                self.last, self.wd_gap = time.time(), 10
            except Exception as e:  # noqa: BLE001
                self.stream, self.wd_fail = None, time.time()
                A.log("mic_device_err", err=str(e)[:200])
            finally:
                _dev_lock(self).release()


# ---------- ответ ----------
STREAM = "\x00stream"


def mark(ears: "Ears", audio: np.ndarray, asr: float | None = None) -> None:
    """Начать замер для команды: конец фразы → первый звук ответа."""
    LAT.clear()
    LAT.update(t_end=ears.t_end, audio=round(len(audio) / SR, 1), cmd=True, tail=getattr(ears, "tail", 0.0))
    tv = getattr(ears, "t_voice", 0.0)   # 22.12 (codex-review-2 #1): последнее слово → конец фразы, с ожиданием черновика
    if tv and 0 <= ears.t_end - tv < 30:
        LAT["endpoint"] = round(ears.t_end - tv, 2)
    if asr is not None:
        LAT["asr"] = asr


ACKED: dict = {}     # 21.12: когда прозвучало «Услышал, хозяин…» — чтобы после долгого дела сказать «Нашёл.»


def ack_later(text: str, lang: str | None) -> None:
    """Приём Jarvis: если ответ не зазвучал за ~1 с после конца фразы — сразу короткое «Секунду.» /
    «Сейчас поищу.» из кэша, а полный ответ следом."""
    t_end = LAT.get("t_end")
    if not t_end or not CFG.get("ack", True) or not CFG.get("ack_wait", True):
        return

    def run() -> None:
        # 21.12: не раньше 0,25 с после начала ответа — мгновенные навыки («открой», «который час») успевают без фразы
        # ответ уже ушёл в синтез («brain») — он зазвучит через ~0,4 с, отклик только задержит его
        silent = lambda: (A.STATE.get("busy") and A.STATE.get("ack_ok") and LAT.get("t_end") == t_end   # noqa: E731
                          and "first_sound" not in LAT and "brain" not in LAT and not stopped())
        va = None
        if VA.on(CFG) and VA.ready(CFG):
            # 21.12 voice_ack: порог, «когда молчать», фраза по языку и типу запроса — всё в core/voice_ack.py
            va = VA.go(text, lang, t_end, silent, CFG, A.STATE, LAT)
            if va:
                ACKED.update(t_end=t_end, t=time.time())
            va = "skip" if va is None or VA.spoke(t_end) else va     # молчим по правилам / полная фраза уже сказана
        else:
            try:      # вопрос точно идёт к мозгу (беседа) — ждать мгновенный навык незачем, фраза звучит сразу
                import meaning
                brainy = meaning.will_ask(text, A.STATE)      # fast()=="chain" не годится: так помечены и «открой сафари»
            except Exception:  # noqa: BLE001
                brainy = False
            time.sleep(max(0.0 if brainy else 0.25, t_end + CFG.get("ack_after", 0.4) - time.time()))
            if silent():
                phrase = VC.pick(VC.kind_of(text, lang))
                if VO.say_now(phrase, CFG):
                    ACKED.update(t_end=t_end, t=time.time())
                    A.log("ack", phrase=phrase, after=round(time.time() - t_end, 2))
        if va != "skip" and VC.kind_of(text, lang) == "think":     # думает дольше ~2,4 с — «Сейчас отвечу.»
            # audit2112 #114/#156 (модельный прогон r3): первое подтверждение могло прозвучать в 2,1 с (облако 1,5 с) —
            # и «Секунду.» шло через 0,3 с вплотную за ним, а готовый ответ ждал обе фразы (+0,3 с). Вторая — только
            # через ack_second_gap после конца первой.
            time.sleep(max(0.0, t_end + CFG.get("ack_second_after", 2.4) - time.time(),
                           VO.ACK_UNTIL["t"] + CFG.get("ack_second_gap", 1.0) - time.time()))
            if silent() and not A.STATE.get("pending"):
                phrase = VC.pick("think2")
                try:   # audit2112 #179: длинная вторая фраза (1,3–2,5 с) задерживала уже готовый ответ — только короткие
                    pcm = VC.get(phrase, CFG)
                    long_ack = pcm is not None and len(pcm) / VC.SR > CFG.get("ack_second_max", 0.9)
                except Exception:  # noqa: BLE001
                    long_ack = False
                if long_ack:
                    A.log("ack_skip", phrase=phrase, why="long")
                elif VO.say_now(phrase, CFG):
                    A.log("ack", phrase=phrase, after=round(time.time() - t_end, 2), which="second")   # r3: kind= роняло поток (TypeError)
        # мелодия «думаю»: тихое арпеджио каждые 2,5 с, пока ответ не зазвучал
        nxt = t_end + CFG.get("think_tone_after", 3.0)
        while CFG.get("think_tone", True) and nxt < t_end + CFG.get("ack_long_after", 7.0) - 0.5:
            time.sleep(max(0.0, nxt - time.time()))
            if not (A.STATE.get("busy") and LAT.get("t_end") == t_end and "first_sound" not in LAT
                    and "brain" not in LAT and not stopped()) or A.STATE.get("pending"):
                break
            VO.earcon("think")
            nxt += 2.5
        # долгое дело (поиск, агент): через ~7 с тишины — ещё одна короткая фраза, чтобы не казалось, что завис
        time.sleep(max(0.0, t_end + CFG.get("ack_long_after", 7.0) - time.time()))
        if A.STATE.get("busy") and LAT.get("t_end") == t_end and "first_sound" not in LAT and "brain" not in LAT \
                and not stopped() and not A.STATE.get("pending"):
            phrase = VC.pick("long")
            if VO.say_now(phrase, CFG):
                A.log("ack", phrase=phrase, after=round(time.time() - t_end, 2), which="long")
    threading.Thread(target=run, daemon=True).start()


def brief_aloud(reply: str, asked: str) -> str:
    """20.12: готовый ответ навыка (поиск, отчёт) читался вслух целиком — «найди идеи» звучало 114 с.
    Вслух — первые voice_max_sentences_skill предложений и «Остальное — в чате»; «подробно/прочитай/список» — целиком."""
    n = CFG.get("voice_max_sentences_skill", 5)
    if not n or LONG_OK.search(asked) or TELL_OK.search(asked):
        return reply
    parts = [x.strip() for x in SENT_END.split(reply) if re.search(r"\w", x)]
    # 20.12 judge: «что ты умеешь» (560 знаков, 5 предложений) звучало 37 с: скорость речи ~15 знаков/с,
    # поэтому предел по знакам voice_max_chars_skill (330 ≈ 20 с), а не только по числу предложений.
    cap = CFG.get("voice_max_chars_skill", 330)
    if len(parts) <= n + 1 and len(reply) <= cap + 60:
        return reply
    out, size = [], 0
    for x in parts[:n]:
        if size + len(x) > cap and out:
            break
        out.append(x)
        size += len(x)
    if len(" ".join(out).split()) < 12 and len(parts) > len(out):
        # 21.12 r3: «что ты умеешь» вслух сводилось к «Я Альтрон… Остальное — в чате» (второе предложение длиннее предела) —
        # берём его начало до запятой, чтобы ответ был по делу
        cut = parts[len(out)][:cap]
        cut = cut[:cut.rfind(",")] if "," in cut[40:] else cut.rsplit(" ", 1)[0]
        out.append(cut.rstrip(" ,;:—-") + ".")
    return " ".join(out) + " Остальное — в чате."


def reply_is_stream(reply) -> bool:
    return isinstance(reply, str) and reply == STREAM


class Prefetch:
    """20.12 (хозяин: «улучшай отклик»): пока мозг-переводчик смысла (~2 с) решает, беседа это или команда,
    ответ беседы уже готовится в фоне. Сказал «chat» — говорим готовое (первое слово на 1–2 с раньше);
    оказалась команда — заготовка выбрасывается, вслух и в историю она не попадает."""

    def __init__(self, text: str, lang: str | None) -> None:
        self.text, self.q, self.off, self.msgs, self.used = text, queue.Queue(), False, None, False
        self.ready = threading.Event()
        threading.Thread(target=self._run, args=(lang,), daemon=True).start()

    def _run(self, lang: str | None) -> None:
        try:
            self.msgs = VB.messages(self.text, lang)
            self.ready.set()
            if self.off:      # 22.12 (codex-review-2 #5): отменили, пока собиралась подсказка, — в мозг не ходить
                return
            for d in VB.stream(self.msgs, max_tokens=CFG.get("voice_max_tokens", 450)):
                if self.off:
                    break
                self.q.put(d)
        except Exception as e:  # noqa: BLE001
            self.q.put(e)
        finally:
            self.ready.set()
            # audit2112 #20: отменённая заготовка больше не чистит общий VB.LAST — он уже может принадлежать
            # настоящему ответу (терялась пометка «ответ Gemini — не учить»); answer() сам чистит LAST при отмене
            self.q.put(None)

    def cancel(self) -> None:
        self.off = True

    def fits(self, asked: str) -> bool:
        """Беседе ушла та же фраза (или её же исправленная запись, не другая часть составной команды)."""
        import difflib
        a, b = asked.strip().lower(), self.text.strip().lower()
        return a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.6

    def chunks(self, again):
        """Готовые кусочки; заготовка упала до первого слова — обычный запрос again()."""
        self.used, got = True, False
        try:
            while True:
                d = self.q.get(timeout=40)
                if d is None:
                    break
                if isinstance(d, Exception):
                    raise d
                got = True
                yield d
        except Exception:  # noqa: BLE001
            if got:
                raise
        if not got:
            yield from again()


SPEC: dict = {"pre": None, "t": 0.0}
_spec_lock = threading.Lock()


def spec_drop() -> None:
    with _spec_lock:
        pre, SPEC["pre"] = SPEC["pre"], None
    if pre:
        pre.cancel()


def spec_offer(r: dict, talk: bool = False) -> None:
    """20.12 judge2 (скорость): на 0,25 с тишины фраза уже распознана черновиком — если это беседа, ответ мозга
    стартует сразу, не дожидаясь конца паузы (0,5 с) и проверок зова. Пауза конца фразы не укорачивается: заговорил
    дальше — заготовка выбрасывается; вслух она идёт только через answer(), когда итоговый текст тот же."""
    try:
        if not CFG.get("voice_spec", True) or A.STATE.get("busy") or VB.voice_offline() or "err" in r:
            return
        if listen_mode() == "ptt":                    # 22.12 (codex-review-2 #22): «только по кнопке» — черновик в облако не шлём
            return
        t = (r.get("text") or "").strip()
        lang = r.get("lang")
        if lang not in (None, "ru") or r.get("need") or r.get("junk"):
            return
        m = WAKE.search(t)
        if m and m.start() <= 12:
            t = t[m.end():]
        elif not talk:
            return                                    # вне разговора — только «Альтрон, …» в начале фразы
        t = t.strip(" ,.!?—-")
        if len(t.split()) < 2:
            return
        import meaning
        if not (meaning.fast(t, A.STATE) == "chat" or meaning.will_ask(t, A.STATE)):
            return
        pre = Prefetch(t, "ru")
        with _spec_lock:
            old, SPEC["pre"], SPEC["t"] = SPEC["pre"], pre, time.time()
        if old:
            old.cancel()

        def ttl(pre=pre) -> None:                     # не взяли за 6 с (зов отклонён, шум) — не тратить запрос
            time.sleep(6)
            with _spec_lock:
                mine = SPEC["pre"] is pre
                if mine:
                    SPEC["pre"] = None
            if mine:
                pre.cancel()
        threading.Thread(target=ttl, daemon=True).start()
    except Exception:  # noqa: BLE001 — упреждение только ускоряет
        pass


def spec_take(text: str):
    """Заготовка по черновику, если итоговая фраза та же (сходство ≥ 0,8); иначе — выбросить."""
    import difflib
    with _spec_lock:
        pre, SPEC["pre"] = SPEC["pre"], None
    if not pre:
        return None
    a, b = text.strip(" ,.!?—-").lower(), pre.text.strip().lower()
    if a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.8:
        A.log("voice_spec", used=True, lead=round(time.time() - SPEC["t"], 2))
        return pre
    pre.cancel()
    return None


def answer(text: str, lang: str | None) -> None:
    gen = GEN[0]
    # 21.12 r3 (критик): «как там, в Турции, в Альтрон» → «в Турции нет города Альтрон». Имя-эхо в конце фразы срезаем.
    cut = re.sub(r"\s*,\s*(?:в\s+|и\s+|а\s+)?(?:альтрон\w{0,2}|altron)[\s.!?…]*$", "", text, flags=re.I)
    if cut != text and len(cut.split()) >= 2:
        text = cut.rstrip(" ,") + ("?" if text.rstrip().endswith("?") else "")
    toggled = "" if A.STATE.get("pending") else VA.command(text)   # 21.12: «не подтверждай» / «подтверждай»; nb2: не при ожидающем «да»
    if toggled:
        log(f"команда: {text}")
        speak(toggled, lang)
        return
    if not _speak_lock.locked():      # 21.12: старый «стоп» (до этой команды, в т.ч. до включения микрофона) глушил её подтверждение
        STOP.clear()
        _speech["t"] = time.time()
    A.STATE["busy"] = True
    tok = BUSY_TOK[0] = object()      # audit2112 #8: «занят» снимает только последний начатый ответ, не перебитый старый
    HUD.show("think", text)
    A.STATE["ack_ok"] = True          # фраза «Понял, хозяин.» уместна, пока дело не ответило само
    if not LAT.get("t_end") or time.time() - LAT["t_end"] > 15:   # 21.12: команда не с микрофона (субтитры, окно) — замера не было,
        LAT.clear()                                                # и подтверждение молчало; отсчёт — с этой секунды
        LAT.update(t_end=time.time(), audio=0, cmd=True, typed=1)
    ack_later(text, lang)
    try:
        log(f"команда: {text}")
        t_turn = TURN_T[0] = time.time()   # 22.12 (codex-review-2 #12): когда начался этот ход — старый ответ не трогает новый
        turn = TURN_ID[0] = next(_TURN_SEQ)   # codex-2 #37: id хода (GEN меняет и «стоп», а этот — только новый ход)
        A.record(A.CFG["owner"], text)
        t0 = time.time()
        asked: list[str] = []
        VB.LAST.update(provider="", model="")
        # 02.12: долгое дело (агент, сайт) говорит «Берусь: …» сразу, не дожидаясь конца (первое слово ≤2 с)
        A.STATE["on_progress"] = lambda p: GEN[0] == gen and (HUD.show("act", p),   # после «стоп» — молчать
                                           threading.Thread(target=speak, args=(p, lang), kwargs={"gen": gen},   # audit2112 #33
                                                            daemon=True).start())
        A.STATE["answer_phase"] = "work"
        quick = VTK.reply(text, lang, A.STATE)   # 22.12: болтовня — ответ за ~0,2 с; облако не зовём, заготовку гасим
        if quick:
            spec_drop()
        pre = None if quick else spec_take(text)
        try:
            import meaning
            if pre is None and not quick and CFG.get("voice_prefetch", True) and not VB.voice_offline() and meaning.will_ask(text, A.STATE):
                pre = Prefetch(text, lang)
        except Exception:  # noqa: BLE001 — предзапуск только ускоряет; без него всё как раньше
            pass
        try:
            reply = quick or A.handle(text, fallback=lambda t: asked.append(t) or STREAM)
        finally:
            if BUSY_TOK[0] is tok:            # audit2112 #8: старый перебитый ответ не трогает флаги нового
                A.STATE["ack_ok"] = locals().get("reply") == STREAM     # готовый ответ навыка — заполнитель уже не нужен
                A.STATE["answer_phase"] = "speak"
            if pre and not (reply_is_stream(locals().get("reply")) and asked and pre.fits(asked[0]) and GEN[0] == gen
                            and pre.ready.wait(2.0) and pre.msgs):
                pre.cancel()
                pre = None
                VB.LAST.update(provider="", model="")     # заготовка не пригодилась — её модель в журнал ответа не писать
        if pre:
            A.log("voice_prefetch", used=True)
        if GEN[0] == gen and reply == STREAM:
            HUD.show("think", text)
        if GEN[0] != gen:            # пока команда шла (ютуб-отчёт ~50 с), хозяин перебил — молчать
            log(f"ответ устарел, не озвучиваю: {str(reply)[:80]}")
            newer = TURN_T[0] if TURN_T[0] > t_turn else float("inf")   # codex-2 #12: начался более новый ход
            try:   # 21.12 hub: вопрос «Выполнить? да / нет», который хозяин не услышал, не должен ждать «да» (20:26 → 20:38)
                sa = sys.modules.get("shell_agent")
                p = sa.STATE.get("pending") if sa is not None else None
                if p and p.get("at", 0) >= t0 and sa.expire(before=None if newer == float("inf") else newer):
                    log("непрозвучавший вопрос «да / нет» снят")   # вопрос нового хода (позже его начала) — не трогаем
                # 22.12 (codex-review-2 #12): и свой устаревший ответ в историю не писать (пристал бы к новому вопросу)
                sp = A.STATE.get("pending")
                if sp and len(sp) > 2 and isinstance(sp[2], (int, float)) and t0 <= sp[2] < newer \
                        and A.STATE.get("pending") is sp:
                    A.STATE.pop("pending", None)
            except Exception:  # noqa: BLE001
                pass
            if newer != float("inf"):
                A.log("answer_stale", text=text[:80], newer=True)
            elif reply and reply != STREAM:
                VB.record_reply(str(reply))      # 03.12: в историю чата ответ всё же попадает
            elif reply == STREAM:                # audit2112 #26: беседа отменена (■/«стоп»/перебили) — не молча
                VB.record_reply("[отменено: остановили до ответа]")
                A.log("answer_stale", text=text[:80])
            return
        if reply == STREAM and VB.voice_offline():   # без интернета ответ дольше — сразу предупредить
            ph = VC.pick("offline")
            if not VO.say_now(ph, CFG):          # фразы нет в кэше (не успели записать при интернете)
                speak(ph)
        if reply == STREAM:        # обычный разговор: говорить по мере генерации
            import live_tools   # мозг сам может попросить поиск «[[поиск: …]]» — ищем и отвечаем
            tell = bool(TELL_OK.search(text))
            lim = 0 if LONG_OK.search(text) else CFG.get("voice_tell_sentences", 5) if tell else CFG.get("voice_max_sentences", 3)
            mw = CFG.get("voice_tell_words", 60) if tell else 0
            hw = CFG.get("voice_tell_hard_words", 80) if tell else CFG.get("voice_hard_words", 26)
            fresh = lambda mm: VB.stream(mm, max_tokens=CFG.get("voice_max_tokens", 450))   # noqa: E731
            if pre:                      # заготовка ответа уже идёт — берём её; повторный запрос (после поиска) — обычный
                msgs0 = pre.msgs
                make = lambda mm: pre.chunks(lambda: fresh(mm)) if mm is msgs0 and not pre.used else fresh(mm)   # noqa: E731
            else:
                msgs0, make = VB.messages(asked[0], lang), fresh
            reply = speak_stream(live_tools.searching(make, msgs0), lang, limit=lim, max_words=mw, hard_words=hw, gen=gen)
            failed = OUTCOME[0] == "failed"
            try:                         # 21.12 r3: рассказ обрезан по длине — сказать об этом, как делают навыки
                # audit2112 #169: и любой другой ответ, обрезанный по пределу, — не молча (раньше только «расскажи»)
                if lim and not stopped() and len(reply.split()) - sum(len(str(x).split()) for x in SPOKEN) > 12:
                    speak("Остальное — в чате.", lang, gen=gen)
            except Exception:  # noqa: BLE001
                pass
            try:                         # judge2: сказал «запомнил» — значит, правда записал (или честная поправка)
                fix = VB.keep_promise(asked[0] if asked else text, reply) \
                    or VB.honest_fix(asked[0] if asked else text, reply)   # r3: «поставил/отправил» без дела — поправка вслух
                if fix and not stopped():
                    speak(fix, lang, gen=gen)
                    reply += " " + fix
            except Exception as e:  # noqa: BLE001
                A.log("remember_kept", ok=False, why=str(e)[:120])
        else:
            reply = reply or "До связи."
            if ACKED.get("t_end") == LAT.get("t_end") and time.time() - ACKED.get("t", 0) > CFG.get("found_after", 3.0) \
                    and lang != "uz" and not stopped() and VC.kind_of(text, lang) == "search" \
                    and not NOT_FOUND.search(reply[:160]):   # 21.12 r3: «Нашёл. 56.» на громкость — не к месту; nb10: не «Нашёл.» перед «ничего не нашёл»
                VO.say_now(VC.pick("found"), CFG)      # «Услышал… — Нашёл. — ответ» (хозяин 21.12)
            speak_stream(iter([brief_aloud(VB.voice_safe(reply), text)]), lang, gen=gen)   # 03.12: пути, файлы, трейсбеки вслух не читаем
            failed = OUTCOME[0] == "failed"
        if failed and reply:             # audit2112 #174: звук не получился — ответ хотя бы текстом, и запись в журнал
            A.log("voice_failed", chars=len(reply))
            show_text(reply)
        mine = TURN_ID[0] == turn        # codex-2 #37: пока этот ход договаривал, начался новый (перебили вопросом)?
        if mine:
            LAST_REPLY[0] = reply
        if stopped() and CFG.get("history_spoken_only", True):   # перебили — в историю только сказанное
            said = " ".join(SPOKEN).strip()
            A.log("spoken_only", said=len(said), full=len(reply))
            reply = (said + " …[перебили]") if said else "[перебили до ответа]"
        if mine:
            VB.record_reply(reply)       # ответы Gemini — с пометкой, в обучение не идут
        else:   # record_reply берёт вопрос (A._LAST_USER) и модель (VB.LAST) уже нового хода — старый ответ пристал бы к ним
            A.log("answer_stale", text=text[:80], newer=True, turn=turn)
        try:                             # V4: голосовой разговор — в общую историю (Altron Chat и мини-чат)
            __import__("voice_chat").add(asked[0] if asked else text, reply)
        except Exception:  # noqa: BLE001
            pass
        log(f"ответ ({time.time() - t0:.1f} с{', ' + VB.LAST['model'] if VB.LAST.get('model') else ''}): {reply[:200]}")
    finally:
        if BUSY_TOK[0] is tok:
            A.STATE["busy"] = False
            HUD.idle()


def foreign(text: str, lang: str | None) -> bool:
    """Фраза без единой русской буквы и не узбекская — это видео/музыка/шум, а не хозяин."""
    return bool(text) and lang != "uz" and not re.search(r"[а-яё]", text, re.I)


def answer_listening(ears: Ears, text: str, lang: str | None) -> str | None:
    """Отвечать и одновременно слушать «стоп» / «Альтрон, …» (barge-in).
    Эхо своего голоса отсекается порогом громкости и сравнением с тем, что сейчас говорится.
    Возвращает новую команду, если хозяин перебил вопросом."""
    th = threading.Thread(target=answer, args=(text, lang), daemon=True)
    th.start()
    new = None

    pauses = [0]

    def on_speech() -> None:             # заговорили поверх ответа ≥0,5 с — пауза, а не обрыв (livekit)
        # 03.12: любой шум/чужая речь ≥0,5 с ставил ответ на паузу до 4 с (02.12: 11 ложных пауз за день —
        # «говорит — замолкает — продолжает»). Теперь пауз на один ответ не больше bargein_pause_budget (0 = нет):
        # «стоп» обрывает после распознавания, как было до 02.12.
        if CFG.get("bargein_pause", True) and VO.ECHO.active() and pauses[0] < CFG.get("bargein_pause_budget", 0):
            pauses[0] += 1
            VO.PAUSE_T[0] = time.time()
            VO.PAUSE.set()
            A.log("pause", n=pauses[0])
    try:
        new = _barge_loop(ears, th, lang, on_speech)
    except Exception as e:  # noqa: BLE001 — hunt-h HH2: сбой распознавания «стопа» ронял весь слух (как в speak_barge — не роняет)
        A.log("barge_error", error=str(e)[:200], where="answer")
    finally:
        VO.PAUSE.clear()
    if new is not None:
        GEN[0] += 1                      # старый ответ ещё может идти (долгая команда) — не ждать его 30 с
        th.join(timeout=1.5)
    else:
        th.join(timeout=30)
    return new


def speak_barge(ears: "Ears", text: str, lang: str | None = None) -> str | None:
    """audit2112 #18: готовый ответ навыка говорить, слушая поверх «стоп» / «Альтрон, …» (как answer_listening).
    Возвращает новую команду ("" — голое «Альтрон»), None — договорил или «стоп» (STOPPED)."""
    th = threading.Thread(target=speak, args=(text, lang), daemon=True)
    th.start()
    new = None
    try:
        new = _barge_loop(ears, th, lang, lambda: None)
    except Exception as e:  # noqa: BLE001 — прослушивание поверх речи не роняет разговор
        A.log("barge_error", error=str(e)[:200])
    th.join(timeout=60)
    return new


def _bridge() -> None:
    """После ложного перебивания (пауза >1 с) — связка «Так вот.» и ответ дальше с того же места."""
    if VO.PAUSE.is_set() and time.time() - VO.PAUSE_T[0] > CFG.get("bridge_after", 1.0) and CFG.get("bridge", True):
        VO.say_now(VC.pick("bridge"), CFG)


def _barge_trusted(heard: str) -> bool:
    """21.12: «Тихо.» без имени, а голос по 1 с не опознать (score None) и лица у Mac нет — это скорее музыка или видео
    (YouTube оборвал ответ Альтрона). Обрывать можно, если голос проверен как хозяйский или камера видит, что смотрят."""
    vs = A.STATE.get("voice_score")
    if vs and time.time() - vs[0] < 3 and vs[1] is not None:
        return True                                   # голос проверен — и он хозяйский (иначе stranger отсёк бы)
    if not GZ.enabled():
        return True                                   # камеры нет — как раньше
    v = GZ.verdict()
    if v == "looking":
        return True
    log(f"«{heard}» без имени: голос не опознан, у Mac никого — продолжаю (скажите «Альтрон, стоп»)")
    A.log("bargein_unverified", heard=heard[:60], gaze=v)
    return False


def _barge_loop(ears: "Ears", th: threading.Thread, lang: str | None, on_speech) -> str | None:
    new = None
    while th.is_alive():
        VO.PAUSE.clear()                 # ложное перебивание («ага», кашель, эхо) — ответ идёт дальше
        audio = ears.phrase(timeout=0.3, loud_mult=CFG.get("bargein_mult", 1.3), max_secs=3, on_speech=on_speech)
        if audio is None or not len(audio) or not th.is_alive():
            continue
        if A.STATE.get("no_barge"):          # непрерываемая речь (срочное напоминание) — звук отбросить
            continue
        r = ASR.decode(audio, CFG.get("asr_fast", ASR.FAST), lang if lang in ("ru", "uz") else "ru",
                       ASR.PROMPT["stop"])
        heard = r["text"]
        if not heard:
            A.log("bargein_noise", secs=round(len(audio) / SR, 1), paused=VO.PAUSE.is_set())   # шум без слов — для счёта
            continue
        echo_words = VO.ECHO.recent_words()
        words = re.findall(r"\w+", heard.lower())
        own = sum(w in echo_words for w in words) / max(1, len(words))
        A.log("bargein_heard", heard=heard[:120], secs=round(len(audio) / SR, 1), echo=round(own, 2),
              paused=VO.PAUSE.is_set())
        m = WAKE.search(heard)
        if VT.backchannel(heard) and not STOP_WORDS.search(heard):
            log(f"поддакнул: {heard} — продолжаю")
            A.log("backchannel", heard=heard[:60])
            _bridge()
            continue
        # 03.12: отвернулся от экрана (камера внимания) — «стоп» без имени не обрывает
        # audit2112 #12: стоп — только фраза из стоп-слов или «Стоп, …» в начале; «довольно интересно…» — не стоп
        hs = heard[m.end():] if m and m.start() <= 2 else heard
        if is_stop(heard, echo_words) and stop_only(hs, lead=True) and (m or not GZ.away()) \
                and not stranger(audio, barge=True) and (m or _barge_trusted(heard)):   # 02.12: «тихо» чужим голосом не обрывает
            # 03.12: «тихо» во время долгого дела — итог потом не зачитывать. audit2112 #155: и в фазе речи —
            # ответ, ещё не взявший замок речи, после «стоп» уже не начнётся (раньше speak_stream стирал STOP)
            GEN[0] += 1
            stop_speech()
            VO.earcon("stop")
            log(f"перебил: {heard}")
            A.log("barge_in", heard=heard[:100])
            STOPPED[0] = True            # 03.12: «стоп» — конец разговора, дальше только по «Альтрон»
            break
        # перебить вопросом — только «Альтрон, …» в начале фразы и не своё эхо
        if m and len(heard[:m.start()].split()) <= 1 and not any(WAKE.match(w) for w in echo_words):
            rest = GREET.sub("", heard[m.end():].strip(" ,.!?—-")).strip(" ,.!?—-")
            # голое «Альтрон» во время ответа — замолчать и слушать (раньше игнорировалось до конца ответа)
            if len(rest) < 3 and own < 0.4 and r["lp"] > -0.8 and not stranger(audio):
                stop_speech()
                log(f"перебил обращением: {heard}")
                A.log("barge_in", heard=heard[:100], wake=True)
                new = ""
                break
            if len(rest) >= 3 and own < 0.4 and r["lp"] > -0.8 and not stranger(audio):
                mark(ears, audio)
                stop_speech()
                log(f"перебил вопросом: {heard}")
                A.log("barge_in", heard=heard[:100], new=True)
                new = rest
                break
        # перебить можно и без «Альтрон» — несколькими новыми словами (не эхо, уверенно, голос хозяина).
        # audit2112 #3: по умолчанию ВЫКЛ (bargein_words: 0) — 7 из 7 таких «перебиваний» были разговором не с Альтроном
        nw = VT.new_words(heard, echo_words)
        if CFG.get("bargein_words", 0) and nw >= CFG.get("bargein_words", 0) and own < 0.3 \
                and r["lp"] > CFG.get("bargein_words_lp", -0.6) and r.get("nsp", 0) < 0.4 \
                and not foreign(heard, lang) and not GZ.away() and not stranger(audio, barge=True):
            mark(ears, audio)
            stop_speech()
            log(f"перебил словами: {heard}")
            A.log("barge_in", heard=heard[:100], words=nw)
            new = heard.strip(" ,.!?—-")
            break
    return new


def tell_mic_silent() -> None:
    if A.STATE.get("_silent_told") or os.environ.get("ALTRON_SELFTEST"):
        return
    A.STATE["_silent_told"] = True
    # 20.12 judge: фраза «Микрофон молчит уже 20 секунд…» звучала сама (в т.ч. когда микрофон выключили кнопкой) —
    # вслух не говорим: запись в журнал и надпись в индикаторе. Вернуть голос: mic_silent_voice: true.
    log("микрофон молчит 20 с — проверьте, что он не выключен и у Альтрона есть доступ")
    try:
        HUD.error("Микрофон молчит — проверьте доступ к микрофону")
    except Exception:  # noqa: BLE001
        pass
    if CFG.get("mic_silent_chat", True):   # audit2112 #17: сообщение в окно чата и уведомление (как «слух не готов»)
        try:
            show_text("Микрофон молчит уже 20 секунд — перезапускаю вход. Проверьте, что микрофон не выключен "
                      "и у Альтрона есть доступ (Настройки → Конфиденциальность → Микрофон).")
        except Exception:  # noqa: BLE001
            pass
    if CFG.get("mic_silent_voice", False):
        threading.Thread(target=speak_quiet, args=("Микрофон молчит уже 20 секунд. Проверьте, что он не "
                                                   "выключен и у Альтрона есть доступ.",), daemon=True).start()


def asr_watch() -> None:
    """critics #1: слух не готов (модель распознавания не скачалась) — сказать голосом и в чат один раз,
    потом раз в минуту пробовать снова; получилось — «Слух готов»."""
    time.sleep(20)
    told, retry = False, 0.0
    told_big = ""
    while True:                       # critics Р4: следим всё время, не один раз — поздняя ошибка тоже озвучивается
        big = ASR.WARM_ERR[1]         # audit2112 #34: сбой точной модели (turbo/облако) — в журнал и STATE, один раз на ошибку
        if big != told_big:
            told_big = big
            if big:
                log(f"точное распознавание не работает: {big}")
                A.log("asr_big_error", error=big[:200])
                A.STATE["asr_big_error"] = big
            else:
                A.STATE.pop("asr_big_error", None)
        err = ASR.WARM_ERR[0]
        if not err:
            if told:
                told = False
                A.STATE.pop("asr_error", None)
                speak_quiet("Слух готов. Скажите: «Альтрон», и я отвечу.")
            time.sleep(10)
            continue
        A.STATE["asr_error"] = err
        if not told:
            told = True
            log(f"СЛУХ НЕ ГОТОВ: {err}")
            show_text("Альтрон пока не слышит: не скачалась модель распознавания речи. Нужен интернет — "
                      "попробую снова через минуту (или перезапустите install.sh).")
            VO.earcon("wake")
            try:
                if not VO.say_now("Я пока не слышу: не скачалась модель распознавания речи. Нужен интернет.", CFG):
                    speak("Я пока не слышу: не скачалась модель распознавания речи. Нужен интернет.")
            except Exception:  # noqa: BLE001
                pass
        time.sleep(10)
        if time.time() - retry >= 60:
            retry = time.time()
            ASR.WARM_ERR[0] = ""              # проверить заново: warm() сам поставит ошибку, если модель не грузится
            ASR.warm(CFG, keep=False)


def voice_hint() -> None:
    """critics #20: voice_id auto, образца нет — после 3-го разговора один раз подсказать, как не отвечать чужим/ТВ."""
    vid = CFG.get("voice_id") or {}
    if vid.get("enabled") != "auto" or os.environ.get("ALTRON_SELFTEST"):
        return
    flag = A.ROOT / "cache" / "voice_hint_told"
    try:
        import voice_id
        if voice_id.enrolled() or flag.exists():
            return
    except Exception:  # noqa: BLE001
        return
    A.STATE["_wakes"] = A.STATE.get("_wakes", 0) + 1
    if A.STATE["_wakes"] == 3:
        try:                                   # critics Р8: в цикле слуха — без исключений
            flag.write_text(time.strftime("%F %T"))
        except OSError:
            pass
        threading.Thread(target=speak_quiet, args=("Кстати: скажите «Альтрон, запомни мой голос» — и я не буду "
                                                   "отвечать чужим голосам и телевизору.", False, 120), daemon=True).start()


NAMED = re.compile(r"^\W*(?:альтрон|altron)\b[\s,.!:—-]*(.+)$", re.I)


def named_command(text: str, r: dict) -> bool:
    """20.12 вечер: «Альтрон, открой Safari» сказано в сторону — камера отказала, ничего не произошло, хозяин недоволен.
    Фраза начинается с уверенно распознанного имени и дальше идёт готовая команда (быстрый путь её узнаёт) —
    выполняем независимо от взгляда. Имя без команды и разговор — по-прежнему по камере (фон 03.12)."""
    # audit2112 #5: имя — любое написание из WAKE («Алтрон», «Ультрон»), перед ним можно «привет/эй»;
    # «стоп», «спи» и «Привет, Альтрон» с именем выполняются всегда, камера их не глушит
    s = (text or "").strip()
    g = re.match(r"^\W*(привет\w*|здравствуй\w*|салом|salom|эй|hey)[\s,.!—-]+", s, re.I)
    s = (s[g.end():] if g else s).lstrip(" ,.!?—-")
    m = WAKE.match(s)
    if not m or (r.get("lp") is not None and r["lp"] < -0.7):
        return False
    rest = s[m.end():].strip(" ,.!?:;—-")
    if not rest:
        return bool(g)
    if stop_only(rest) or SLEEP.search(rest):
        return True
    try:
        import meaning
        return bool(meaning.open_app(rest)) or meaning.fast(rest, A.STATE) == "chain"
    except Exception:  # noqa: BLE001
        return False


def look_ok(follow: bool = False) -> bool:
    """03.12: обращение засчитывается по камере внимания. gaze.wake_need: away — молчать, только если отвернулся;
    look — только если камера видит лицо, повернутое к MacBook. Камера выключена или недоступна — всегда да.
    follow=True (продолжение без имени, wake_need: away) — «отвернулся» только при явном повороте (>30°)."""
    need = GZ.cfg().get("wake_need", "off")
    if not GZ.enabled() or need not in ("away", "look") or GZ.misplaced():   # critics Н2: off/камера сбоку — не мешать
        return True
    if follow and need == "away":
        return not GZ.clearly_away(CFG.get("follow_yaw_max", 30))
    v = GZ.verdict()
    if v == "away":
        return False
    return v == "looking" or need != "look"


END_TALK = re.compile(r"^(спасибо|благодарю|пока|всё,? спасибо|все,? спасибо|ладно,? пока|на этом всё|на этом все|"
                      r"rahmat|xayr)([,!.\s]+(всё|все|пока|альтрон))?[.!\s]*$", re.I)


def _ask(msgs: list[dict]) -> str:
    """Короткий ответ мозга без озвучки (перевод, резюме) — живой запрос хозяина."""
    return VB.strip_reasoning("".join(VB.stream(msgs, max_tokens=1200)))


# nb10: ответ — честный отказ («ничего не нашёл», «не получилось»): «Нашёл.»/«Готово.» перед ним не говорим
NOT_FOUND = re.compile(r"\b(не\s+наш|ничего|не\s+получ|не\s+смог|не\s+удал|нет\s+(данных|результат|связи|доступа)"
                       r"|ошибк|не\s+знаю|не\s+вышло|недоступ)", re.I)


def _ctx(ears: "Ears", lang: str | None) -> dict:
    return {"cfg": CFG, "speak": speak, "speak_quiet": speak_quiet, "log": log, "ears": ears, "lang": lang,
            "ask": _ask, "state": A.STATE, "rewake": rewake,
            "listen": lambda to: (ears.drain(), ears.phrase(timeout=to, max_secs=3))[1]}


def converse(ears: Ears, cmd: str | None, lang: str | None) -> None:
    """Разговор; музыка (Music/Spotify) на это время на паузе, потом играет дальше."""
    if CFG.get("duck_music", True):
        threading.Thread(target=VT.MUSIC.pause, daemon=True).start()
    try:
        ears.talk = True                 # в разговоре упреждающий ответ готовится и без «Альтрон»
        A.STATE["talking"] = True        # audit2112 #35: speak_quiet ждёт конца разговора (флаг раньше не ставился)
        _converse(ears, cmd, lang)
    except Exception as e:  # noqa: BLE001 — hunt-h HH3: сбой навыка/диктовки в разговоре ронял весь слух (main без try)
        import traceback
        A.log("converse_error", error=f"{type(e).__name__}: {str(e)[:200]}", where=traceback.format_exc()[-400:])
        log(f"ошибка в разговоре: {type(e).__name__}: {str(e)[:120]} — слушаю дальше")
        try:
            HUD.error("Сбой в разговоре — слушаю дальше")
        except Exception:  # noqa: BLE001
            pass
        try:
            VO.earcon("bye")
        except Exception:  # noqa: BLE001
            pass
    finally:
        ears.talk = False
        A.STATE.pop("talking", None)
        if CFG.get("duck_music", True):
            threading.Thread(target=VT.MUSIC.resume, daemon=True).start()


def _fast(a: np.ndarray, lang: str | None = None) -> dict:
    return ASR.recognize(a, CFG, hint=lang)


def _asking() -> bool:
    """21.12 hub (хозяин: «говорю да — он затих»): Альтрон ждёт «да / нет» — вопрос агента (shell_agent) или навыка."""
    sa = sys.modules.get("shell_agent")
    return bool(A.STATE.get("pending") or (sa is not None and sa.STATE.get("pending")))


def _yes_no(heard: str) -> str | None:
    sa = sys.modules.get("shell_agent")
    return sa.answer(heard) if sa is not None else None


def _drop_ask() -> str:
    """Окно ответа истекло / «стоп» — снять ожидающий вопрос в обоих местах и сказать об этом."""
    A.STATE.pop("pending", None)
    sa = sys.modules.get("shell_agent")
    if sa is not None:
        sa.expire()
    return "Не дождался ответа, команду отменил."


def _converse(ears: Ears, cmd: str | None, lang: str | None) -> None:
    """Разговор: после ответа 7 с можно говорить без «Альтрон». Тишина — разговор окончен.
    cmd=None — прозвучало только «Альтрон»: сразу слушать команду."""
    idle = 0
    named_until = time.time() + CFG.get("named_follow_secs", 12) if cmd is None else 0.0   # 21.12 hub: «Альтрон.» → вопрос
    ask_until = 0.0   # 21.12 hub: после «Выполнить? да / нет» — 20 с ждать ответ без «Альтрон», окно не закрывать молча
    while True:
        if cmd is None:
            if getattr(ears, "ptt_mode", "") == "overlay" and not OVERLAY_Q.empty():
                # hunt-h HH9: напечатанная в субтитрах/пилюле команда во время разговора раньше терялась (только «дзинь»)
                # и потом выполнялась невпопад при следующем нажатии — берём её сразу как команду
                ears.ptt_mode = ""
                cmd = OVERLAY_Q.get()
                log(f"из субтитров: {cmd}")
                continue
            if _asking():
                ask_until = ask_until or time.time() + CFG.get("confirm_wait_secs", 20)
            else:
                ask_until = 0.0
            wait = CFG.get("conversation_secs", 7) if idle == 0 else 4
            if idle == 0 and LAST_REPLY[0].rstrip().endswith("?"):   # Альтрон сам спросил — ждать ответа дольше
                wait = max(wait, CFG.get("conversation_secs_question", 10))
            if A.STATE.get("pilot_wait") and time.time() - A.STATE["pilot_wait"] < 120:   # 21.12: «Беру управление. Что сделать?»
                wait = max(wait, 25)
            if float(A.STATE.get("pilot_until") or 0) > time.time():   # 22.12: режим управления — ждём задачу без «Альтрон»
                wait = max(wait, A.STATE["pilot_until"] - time.time())
            hint = lang
            audio = ears.phrase(timeout=max(1.0, ask_until - time.time()) if ask_until else wait, recog=lambda a: _fast(a, hint))
            if audio is not None and not len(audio):          # push-to-talk посреди разговора — слушать дальше
                VO.earcon("wake")
                continue
            if audio is None and A.STATE.get("pilot_until"):
                if float(A.STATE["pilot_until"]) > time.time() + 0.5:   # срок продлили (пилот ещё работал) — слушать дальше
                    time.sleep(0.2)
                    continue
                import mac_plus
                if mac_plus.mode_off(A.STATE, "тишина"):                 # 22.12: 60 с тишины — отпустить вслух
                    log("режим управления: тишина — отпустил")
                    speak("Отпустил управление.")
                    return
            if audio is None:
                if ask_until and time.time() < ask_until - 0.3 and _asking():   # фраза кончилась раньше срока — ждать ответ дальше
                    time.sleep(0.2)
                    continue
                if _asking():
                    log("вопрос «да / нет»: ответа нет — отменил")
                    A.log("confirm_timeout", wait=CFG.get("confirm_wait_secs", 20))
                    speak(_drop_ask())
                elif idle == 0 and LAST_REPLY[0].rstrip().endswith("?") and CFG.get("still_there", True) \
                        and not A.STATE.get("asked_still"):
                    A.STATE["asked_still"] = True        # переспросить один раз
                    if not VO.say_now(VC.pick("still"), CFG):
                        speak("Вы ещё здесь?")
                    ears.drain()
                    idle = 1
                    continue
                else:
                    VO.earcon("bye")
                A.log("converse_end", why="silence", idle=idle, wait=wait, asked=bool(A.STATE.get("asked_still")),
                      last_q=LAST_REPLY[0].rstrip().endswith("?"))   # 21.12: раньше закрывался молча — не было видно почему
                A.STATE.pop("asked_still", None)
                return
            try:
                r = ears.take(audio, lambda a: _fast(a, lang))   # в разговоре фраза — уже команда: уточнить
            except Exception as e:  # noqa: BLE001 — critics Р5: ошибка распознавания не роняет слух
                ASR.WARM_ERR[0] = ASR.WARM_ERR[0] or str(e)[:160]
                A.log("asr_error", error=str(e)[:200], where="converse")
                continue
            if r.get("need"):
                r = ASR.refine(audio, r, CFG)
            heard = r["text"]
            m = WAKE.search(heard)
            why = "" if m else plausible(r, ears, lang)
            if m and (ASR.prompt_echo(heard) or (OWN.call() and re.search(re.escape(OWN.call()), heard[:m.start()], re.I))):
                why = "эхо подсказки Whisper"   # hunt-h HH10: «хозяин, Альтрон,» (30.11, 01.12) уходило в мозг командой «хозяин»
            if not m and not why and foreign(heard, r.get("lang")) and not (ask_until and _yes_no(heard)):   # «ok», «ha» на «да / нет»
                why = "не по-русски (видео/шум)"
            if not why and r.get("junk"):
                A.log("junk", heard=heard[:200], lp=r.get("lp"), steps=r.get("steps"))
                log(f"не расслышал: {heard}  [{r.get('lp')}, {r.get('steps')}]")
                idle += 1
                if idle >= 2 and not ask_until:                  # второй раз мусор — это не речь к Альтрону, замолчать
                    VO.earcon("bye")
                    return
                if not VO.say_now(VC.pick("repeat_uz" if r["lang"] == "uz" else "repeat"), CFG):
                    speak("Не расслышал, повтори.")
                ears.drain()
                continue
            A.log("follow_up", heard=heard[:200], lang=r["lang"], steps=r.get("steps"), lp=r.get("lp"),
                  nsp=r.get("nsp"), skip=why)
            if why:
                if heard:
                    log(f"пропустил «{heard}»: {why}")
                heard = ""
            if not heard:
                idle += 1
                if idle >= 2 and not ask_until:
                    VO.earcon("bye")
                    return
                continue
            if stranger(audio):
                idle += 1                  # hunt-h HH7: чужой голос (ТВ) без конца держал окно разговора открытым
                if idle >= 2 and not ask_until:            # (музыка на паузе, упреждающие ответы мозга на чужую речь)
                    VO.earcon("bye")
                    return
                continue
            named = time.time() < named_until or bool(ask_until and _yes_no(heard))   # 21.12 hub: после отдельного «Альтрон.» первый вопрос — обращение, взгляд не нужен
            named_until = 0.0
            if not m and not named and not look_ok(follow=True):    # 03.12: в разговоре без имени — только если смотрит на MacBook
                log(f"пропустил «{heard[:60]}»: взгляд не на MacBook")
                A.log("follow_skip", heard=heard[:120], why="not_looking", gaze=GZ.verdict())
                idle += 1
                if idle >= 2 and not ask_until:
                    VO.earcon("bye")
                    return
                continue
            lang = r["lang"]
            if m and len(heard[:m.start()].split()) <= 3:
                heard = heard[:m.start()] + " " + heard[m.end():]
            if VX.R["morning"].match(heard.strip(" ,.!?—-")):
                heard = "доброе утро"                 # не срезать как приветствие — это запуск брифинга
            else:
                heard = GREET.sub("", heard.strip(" ,.!?—-")).strip(" ,.!?—-")
            if heard and ASR.HALLU.match(heard):   # hunt-h HH1: «Альтрон, Продолжение следует.» — выдумка на шуме, не команда
                log(f"пропустил «{heard[:60]}»: выдумка Whisper")
                idle += 1
                if idle >= 2 and not ask_until:
                    VO.earcon("bye")
                    return
                continue
            if stop_only(heard) or END_TALK.match(heard):   # audit2112 #1: «отмени таймер» — команда, не стоп
                import mac_plus
                if mac_plus.mode_off(A.STATE, "стоп"):            # 22.12: «стоп» в режиме управления — отпустить вслух
                    log(f"режим управления: {heard} — отпустил")
                    speak("Отпустил управление.")
                    return
                if _asking():          # 21.12 hub: «отмена» / «стоп» на «Выполнить? да / нет» — снять команду вслух, не молча
                    _drop_ask()
                    log(f"стоп на вопрос «да / нет»: {heard} — отменил")
                    speak("Отменил.")
                    return
                log(f"стоп: {heard}")
                VO.earcon("bye")
                return
            save_train(audio, r.get("text") or heard, "follow", r)
            if CFG.get("voice_mood", True):
                A.STATE["voice_mood"] = (time.time(), VX.mood(audio, heard))
            if A.STATE.get("interpreter") and not VX.R["interp_off"].search(heard):
                tr = VX.interpret(heard, A.STATE["interpreter"], _ask)
                log(f"перевод: {heard} → {tr}")
                speak_barge(ears, tr, A.STATE["interpreter"] if A.STATE["interpreter"] in ("uz", "ru") else None)   # audit2112 #18
                ears.drain()
                idle = 0
                continue
            if len(heard) < 2:            # только «Альтрон» / «привет» — откликнуться, а не молчать
                speak("Слушаю, сэр.")
                ears.drain()
                continue
            log(f"продолжение: {heard}")
            mark(ears, audio, r["secs"])
            cmd = heard
        idle = 0
        ask_until = 0.0   # 21.12 hub (20:38): 20 с отсчитываются от НОВОГО вопроса, а не от старого окна
        try:   # 20.12 train: «Супат», «Отключись», «o'zbekcha gapir», «аткрой ютюб» → понятная команда
            import understand as _UN
            A.STATE["_uz_at"] = time.time() if A.is_uz(cmd) else 0   # 21.12: язык фразы до перевода — ответ на нём же
            cmd = _UN.normalize(cmd)
        except Exception:  # noqa: BLE001
            pass
        if SLEEP.search(cmd.strip(" ,.!?")) and len(cmd.split()) <= 5:   # «спи», «давай спи», «засыпай пока»
            import mic
            log(f"сон: {cmd}")
            speak("Сплю, сэр. Разбудить — кнопкой в строке меню или в мини-чате.")
            mic.set_on(False)            # слух сам закроется (mic.watch) и станет greeter.py
            time.sleep(5)
            return
        if RT.command(cmd) == "on":                 # 21.12: «Альтрон, быстрый режим» — микрофон уходит в Realtime до «обычный режим»
            log(f"быстрый режим: {cmd}")
            RT.run(ears, log=log, speak=speak, A=A, VO=VO, hud=HUD, stopped=stopped)
            ears.drain()
            return
        said = VX.handle(cmd, _ctx(ears, lang))     # запись встреч, живой режим, хлопки, голоса, камера, дом…
        if said is not None:
            log(f"голосовая команда: {cmd} → {said[:80]}")
            A.record(A.CFG["owner"], cmd)
            A.record(A.CFG["name"], said)
            STOPPED[0] = False
            new = speak_barge(ears, said)      # audit2112 #18: «стоп» / «Альтрон, …» слышны и во время ответа навыка
            ears.drain()
            if STOPPED[0]:
                return
            if new:
                cmd = new
                continue
            if new == "":
                cmd = None
                continue
            if not CFG.get("conversation", True):   # 03.12: без «Альтрон» больше не слушаем
                return
            cmd = None
            continue
        if DICTATE.search(cmd) and len(cmd.split()) <= 4:   # «Альтрон, диктовка» — речь печатается в окно
            dictate(ears, lang)
            return
        if ENROLL.search(cmd):           # «Альтрон, запомни мой голос» — хозяин сам записывает образец
            import voice_id
            ears.drain()
            speak(voice_id.enroll_voice(speak, lambda to: (ears.drain(), ears.phrase(timeout=to))[1], log))
            return
        LAST_REPLY[0] = ""
        STOPPED[0] = False
        cmd = answer_listening(ears, cmd, lang)
        ears.drain()
        if STOPPED[0] and cmd is None and CFG.get("stop_ends_talk", True):
            # 03.12: после «стоп» слух держал окно разговора и брал чужую речь рядом за команду
            # (16:50: «Альтрон, стоп» → следующая фраза хозяина к другому человеку ушла в мозг). Теперь — тишина.
            _drop_ask()                  # «стоп» на вопросе «да / нет» — команду не выполнять
            log("стоп: разговор закрыт, жду «Альтрон»")
            return
        if cmd == "":                    # перебили голым «Альтрон» — откликнуться и слушать команду
            if not VO.say_now(VC.pick("wake"), CFG):
                speak("Слушаю, сэр.")
            ears.drain()
            cmd = None
            continue
        if cmd is None and not _asking():
            # 22.12 главная причина бага: conversation=false — после «Беру управление. Что сделать?» разговор закрывался,
            # задачу без «Альтрон» не слушали. В режиме управления слушаем дальше (30 с на задачу, 60 с тишины)
            if not CFG.get("conversation", True) and not float(A.STATE.get("pilot_until") or 0) > time.time():
                return
            VO.earcon("more")
        elif cmd is None:                # 21.12 hub: ждём «да / нет» — звук «слушаю», окно 20 с без «Альтрон»
            VO.earcon("more")
            log("жду ответ «да / нет» (20 с, без «Альтрон»)")


DICTATE = re.compile(r"\b(диктовк\w*|диктуй|продиктую|под диктовку|режим диктовки|печатай за мной|пиши за мной)\b", re.I)
DICT_END = re.compile(r"^(конец диктовки|хватит|стоп|всё|все|закончи\w*|отмена|stop)[\s.!]*$", re.I)
# audit2112 #27: убираем только звуки-паузы «э-э», «м-м» («короче», «значит», «5 м» — настоящие слова);
# «точка/запятая/абзац» — знаком только в конце фразы или перед знаком препинания («моя точка зрения» — текст)
FILLERS = re.compile(r"(?<![\w-])(э+|э-э+|м-м+|мм+|ммм+)(?![\w-])[,]?\s*", re.I)
VOICE_PUNCT = [(r"\s*\bзапятая\b\s*[.,!?]*(?=\s*$|\s*[\n])|\s*\bзапятая\b\s*[.,!?]+", ","),
               (r"\s*\bточка\b\s*[.,!?]*(?=\s*$|\s*[\n])|\s*\bточка\b\s*[.,!?]+", "."),
               (r"\s*\bвопросительный знак\b", "?"), (r"\s*\bвосклицательный знак\b", "!"),
               (r"\s*\b(новая строка|с новой строки)\b\s*[.,]?\s*|\s*\bабзац\b\s*[.,!?]*(?=\s*$)", "\n")]


def clean_dictation(text: str) -> str:
    """Убрать «э», «ну», «как бы»; «запятая/точка/новая строка» — знаками."""
    t = FILLERS.sub("", text).strip()
    for a, b in VOICE_PUNCT:
        t = re.sub(a, b, t, flags=re.I)
    t = re.sub(r",\s*([.!?])", r"\1", re.sub(r"([,.!?])\s*,", r"\1", t))   # «Привет, ,» / «дела, .» — один знак
    t = re.sub(r"\s{2,}", " ", t).strip()
    return (t[:1].upper() + t[1:]) if t else t


def _pb_save():
    """audit2112 #28: снимок буфера обмена со всеми типами (NSPasteboard); нет AppKit — только текст."""
    try:
        from AppKit import NSPasteboard
        items = []
        for it in NSPasteboard.generalPasteboard().pasteboardItems() or []:
            d = {}
            for ty in it.types():
                data = it.dataForType_(ty)
                if data is not None:
                    d[str(ty)] = bytes(data)
            items.append(d)
        return ("ns", items)
    except Exception:  # noqa: BLE001
        return ("txt", subprocess.run(["pbpaste"], capture_output=True, timeout=2).stdout)


def _pb_restore(saved) -> None:
    kind, val = saved
    if kind == "ns":
        from AppKit import NSPasteboard, NSPasteboardItem
        from Foundation import NSData
        pb = NSPasteboard.generalPasteboard()
        pb.clearContents()
        objs = []
        for d in val:
            it = NSPasteboardItem.alloc().init()
            for ty, b in d.items():
                it.setData_forType_(NSData.dataWithBytes_length_(b, len(b)), ty)
            objs.append(it)
        if objs:
            pb.writeObjects_(objs)
    else:
        subprocess.run(["pbcopy"], input=val, timeout=2)


def _paste(text: str) -> bool:
    """Вставить текст в активное окно (буфер обмена + ⌘V), старый буфер вернуть."""
    if os.environ.get("ALTRON_SELFTEST"):
        return True
    try:
        old = _pb_save()                 # audit2112 #28: буфер целиком (картинка, файл), а не только текст pbpaste
        w = subprocess.run(["pbcopy"], input=text.encode(), timeout=2)
        if w.returncode != 0:            # 22.12 (codex-review-2 #13): буфер не записан — ⌘V вставил бы старое содержимое
            A.log("dictate_paste_err", why="pbcopy", code=w.returncode)
            return False
        mine = _pb_count()
        try:
            r = subprocess.run(["osascript", "-e", 'tell application "System Events" to keystroke "v" using command down'],
                               capture_output=True, timeout=4)
            time.sleep(0.6)              # вставка успевает забрать текст до возврата старого буфера
            return r.returncode == 0
        finally:                         # 22.12 (#13): вернуть старый буфер и при сбое, но не поверх новой копии человека
            if mine is None or _pb_count() == mine:
                try:
                    _pb_restore(old)
                except Exception:  # noqa: BLE001
                    pass
    except Exception:  # noqa: BLE001
        return False


def _pb_count():
    """Счётчик изменений буфера обмена (NSPasteboard.changeCount); нет AppKit — None."""
    try:
        from AppKit import NSPasteboard
        return int(NSPasteboard.generalPasteboard().changeCount())
    except Exception:  # noqa: BLE001
        return None


def dictate(ears: Ears, lang: str | None) -> None:
    """Режим диктовки: каждая фраза — точным распознаванием в активное окно. «Конец диктовки» / 20 с тишины — выход."""
    if not VO.say_now(VC.pick("dictate"), CFG):
        speak("Диктуйте.")
    ears.drain()
    log("диктовка: начало")
    n = 0
    while True:
        audio = ears.phrase(timeout=CFG.get("dictate_idle", 20), max_secs=25)
        if audio is None or not len(audio):
            break
        try:   # hunt-h HH5: сбой модели в диктовке (по клавише — прямо из main) ронял весь слух
            r = ASR.recognize(audio, CFG, hint=lang, command=True)
            if r.get("text") and not r.get("need"):
                r2, how = ASR._precise(audio, r.get("lang") if r.get("lang") in ("ru", "uz") else "ru", CFG)
                r = r2 or r
        except Exception as e:  # noqa: BLE001
            A.log("asr_error", error=str(e)[:200], where="dictate")
            continue
        text = (r.get("text") or "").strip()
        if not text or stranger(audio):
            continue
        if DICT_END.match(text.lower().strip()):
            break
        out = VX.personal_fix(clean_dictation(text))
        if CFG.get("dictate_grammar", True):
            out = VX.grammar(out, _ask)
        if out and _paste(out + ("" if out.endswith("\n") else " ")):
            n += 1
            A.log("dictate", chars=len(out))
            VX.save_dictation(out, audio if CFG.get("dictate_keep_audio", False) else None)
    log(f"диктовка: конец ({n} фраз)")
    VO.earcon("bye")


MISSED = A.ROOT / "cache" / "missed_speech.jsonl"


def speak_quiet(text: str, urgent: bool = False, max_wait: float | None = None, priority: str = "normal") -> None:
    """Планировщик речи. priority: urgent — сразу (и без перебивания); normal — дождаться тишины (не занят,
    ~4 с без речи, до 10 мин); low — до 30 мин и не ночью (иначе в очередь). Перед несрочным — предзвук.
    Микрофон выключен — в очередь cache/missed_speech.jsonl, при включении — «пока вас не было…»."""
    if urgent:
        priority = "urgent"
    import mic
    if priority != "urgent" and not mic.is_on() and CFG.get("missed_queue", True):
        _queue_missed(text)
        return
    if priority == "urgent" or not CFG.get("speak_priority", True):
        A.STATE["no_barge"] = priority == "urgent" and CFG.get("urgent_no_barge", True)
        try:
            speak(text)
        finally:
            A.STATE.pop("no_barge", None)
        return
    h = time.localtime().tm_hour
    if priority == "low" and (h >= 23 or h < 7):
        _queue_missed(text)
        return
    t0, quiet = time.time(), CFG.get("quiet_secs", 4.0)
    limit = max_wait if max_wait is not None else CFG.get("quiet_max_wait", 1800 if priority == "low" else 600)
    while time.time() - t0 < limit:
        e = EARS[0]
        if not A.STATE.get("busy") and not A.STATE.get("talking") and \
                (e is None or time.time() - e.heard_t > quiet):
            break
        time.sleep(0.5)
    else:
        A.log("speak_quiet_timeout", chars=len(text))
        if priority == "low":
            _queue_missed(text)
            return
    if CFG.get("notice_tone", True):
        VO.earcon("notice")
        time.sleep(0.35)
    speak(text)


def _queue_missed(text: str) -> None:
    import json
    try:
        with MISSED.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "text": text}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def missed_summary() -> str:
    """Что накопилось, пока микрофон был выключен (и забыть очередь)."""
    import json
    try:
        items = [json.loads(x) for x in MISSED.read_text(encoding="utf-8").splitlines() if x.strip()]
        MISSED.unlink()
    except (OSError, ValueError):
        return ""
    if not items:
        return ""
    if len(items) == 1:
        return "Пока вас не было: " + items[0]["text"]
    if len(items) > 3:   # audit2112 #43: остальные не теряются — полный список в окне чата/субтитрах
        try:
            (A.ROOT / "cache" / "visual_reply.md").write_text(
                "Пока вас не было:\n" + "\n".join("— " + str(i.get("text", "")) for i in items), encoding="utf-8")
        except OSError:
            pass
        return (f"Пока вас не было, {__import__('ru_plural').pl(len(items), 'сообщение', 'сообщения', 'сообщений')}. Последние: " + " ".join(i["text"] for i in items[-3:])[:600]
                + f" Ещё {len(items) - 3} — в чате.")
    return f"Пока вас не было, {__import__('ru_plural').pl(len(items), 'сообщение', 'сообщения', 'сообщений')}. " + " ".join(i["text"] for i in items[-3:])[:600]


def save_debug(audio: np.ndarray, ears: "Ears", tag: str) -> None:
    """Отладочная запись команды: 5 с до фразы (кольцевой буфер) + сама фраза, не больше 60 файлов."""
    if not CFG.get("debug_audio", True) or os.environ.get("ALTRON_SELFTEST"):
        return
    try:
        d = A.ROOT / "cache" / "debug_audio"
        d.mkdir(parents=True, exist_ok=True)
        files = sorted(d.glob("*.wav"))
        for old in files[:max(0, len(files) - 59)]:
            old.unlink()
        pre = np.concatenate(list(ears.ring)[: max(0, len(ears.ring) - int(len(audio) / FRAME))] or [np.zeros(1)])
        VX.save_wav16(d / f"{time.strftime('%Y%m%d-%H%M%S')}-{tag}.wav", np.concatenate([pre[-SR * 5:], audio]))
    except (OSError, ValueError):
        pass


CORPUS = A.ROOT / "cache" / "wake_corpus"


def save_false_wake(audio: np.ndarray, why: str) -> None:
    """WAV ложных «Альтрон» — корпус для будущей модели wake-слова (не больше 300 файлов)."""
    if not CFG.get("wake_corpus", True) or os.environ.get("ALTRON_SELFTEST"):
        return
    try:
        import wave
        CORPUS.mkdir(parents=True, exist_ok=True)
        files = sorted(CORPUS.glob("*.wav"))
        for old in files[:max(0, len(files) - 299)]:
            old.unlink()
        with wave.open(str(CORPUS / f"{time.strftime('%Y%m%d-%H%M%S')}-{why}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    except OSError:
        pass


_AT: list = []


def save_train(audio: np.ndarray, text: str, src: str, r: dict) -> None:
    """21.12 hub: фраза хозяина к Альтрону (после «Альтрон» / в разговоре, чужой голос уже отсеян) →
    cache/asr_train/ для дообучения открытого Whisper (tools/asr_train.py). Локально, 30 дней, в фоне."""
    if not CFG.get("asr_train_save", True):
        return
    try:
        if not _AT:
            if str(A.ROOT / "tools") not in sys.path:
                sys.path.append(str(A.ROOT / "tools"))
            import asr_train
            _AT.append(asr_train)
        _AT[0].save(audio, text, src, r.get("lang"), r.get("steps"), r.get("lp"))
    except Exception as e:  # noqa: BLE001 — запись для обучения не должна мешать слуху
        A.log("asr_train_error", error=str(e)[:160])


VOCAB_WORDS = {w.lower() for w in re.findall(r"[^\W\d_]+", ASR.VOCAB)} | {"salom", "salam", "privet", "hello", "hey"}


def wake_ack(only_wake: bool) -> None:
    """«я услышал» — как Jarvis: на голое «Альтрон» сразу «Да, хозяин?», с командой — короткий звук."""
    if only_wake and CFG.get("greet_daily", True) and VX.first_today(CFG):   # первое «Альтрон» за день
        speak(VX.greeting())
        return
    if not (only_wake and CFG.get("ack", True) and VO.say_now(VC.pick("wake"), CFG)):
        VO.earcon("wake")


PARTICLES = {"и", "а", "ну", "эй", "о", "ой", "так", "да", "вот", "слушай", "hey", "эх"}
INFLECTED = re.compile(r"(у|а|е|ом|ой|ым|ов\w+)$", re.I)


def addressed(src: str, m: re.Match) -> str:
    """Почему «Альтрон» во фразе — не зов ('' — зов): «про Альтрона», «Альтрону сказал» (падеж),
    «вчера Альтрон сломался» (слова перед именем без запятой и без запятой после — рассказ)."""
    word = m.group(0).lower()
    base = re.match(r"(альтрон|алтрон|ультрон|альтран|олтрон|altron|altran|ultron|oltron)", word)
    if base and INFLECTED.search(word[len(base.group(0)):] or "") and len(word) > len(base.group(0)):
        return "inflected"
    before = src[:m.start()].strip()
    after = src[m.end():m.end() + 2]
    if before and before.lower().strip(" ,.!?") not in PARTICLES and not re.search(r"[,.!?—-]$", before) and not re.match(r"\s*[,.!?—-]", after) \
            and not GREET.match(before + " ") and len(src[m.end():].split()) >= 1:
        return "narrative"
    # 03.12 wake: «А альтрон сегодня дорожает» (стенд: «Алтын…» чужим голосом) — частица без запятой, после имени
    # ни запятой, ни паузы, дальше не просьба и не вопрос — это рассказ, а не зов. «А, Альтрон, открой…» — зов.
    rest = src[m.end():].strip()
    if before and not re.search(r"[,.!?—-]$", before) and not re.match(r"[,.!?—-]", after.strip()[:1] or ",") \
            and len(rest.split()) >= 2 and not GZ.commandish(rest):
        return "narrative"
    return ""


def junk_rest(rest: str, secs: float) -> bool:
    """audit2112 #11: после имени — шум, а не команда: набор «буквы+цифры» без русских слов («TXN5, 5») или
    1–2 обрывка по 2–3 буквы из долгого звука («Ах, Лон» из 8,9 с)."""
    words = re.findall(r"[^\W_]+", rest)
    if not words:
        return False
    if not re.search(r"[а-яё]", rest, re.I) and any(re.search(r"[a-z]", w, re.I) and re.search(r"\d", w) for w in words) \
            and not any(w.lower() in VOCAB_WORDS for w in words):
        return True
    letters = [w for w in words if not w.isdigit()]
    return secs >= 4.0 and len(words) <= 2 and bool(letters) and all(len(w) <= 3 for w in letters) \
        and not VG.OK_SHORT.match(rest.strip()) and not stop_only(rest) and not SLEEP.search(rest.strip(" ,.!?"))


VOCAB_ITEMS = {" ".join(re.findall(r"\w+", i.lower())) for i in ASR.VOCAB.split(",")} - {""}


def vocab_echo(rest: str) -> bool:
    """hunt-h HH6: после имени — только перечень слов подсказки Whisper через запятую («Uzum, Texnomart, Asaxiy, Uzum»,
    «Uzum, Instagram»): шум, а не команда (27–30.11 такие уходили в мозг). Одно название («Альтрон, YouTube»,
    «Альтрон, iPhone 17 Pro Max») — команда, как раньше."""
    items = [" ".join(re.findall(r"\w+", i.lower())) for i in re.split(r"[,.;!?]+", rest)]
    items = [i for i in items if i]
    return len(items) >= 2 and all(i in VOCAB_ITEMS for i in items)


def wake_check(audio: np.ndarray, r: dict, ack=None) -> tuple[str, str, str, dict, str]:
    """Решение «ко мне обратились?» по распознанной фразе — один путь для живого слуха и стенда
    (tools/wake_bench.py). Возвращает (verdict, text, lang, r, rest):
    verdict = "wake" | "junk" (позвали, но не расслышал) | причина отказа ("" — нет «Альтрон»)."""
    text = r["text"]
    if not text:
        return "", "", r.get("lang"), r, ""
    m, src = WAKE.search(text), text
    if not m and WAKE.search(r.get("fast_text", "")):
        src = r["fast_text"]
        m = WAKE.search(src)
    if not m and CFG.get("wake_recheck", True):
        # «Атом», «Awesome», «Altyazı» вместо быстрого «Альтрон» — перепроверить с подсказкой «Альтрон.»
        ft = r.get("fast_text") or text
        if ASR.wake_like(text) and not ASR.wake_like(ft):
            ft = text                  # small по-английски «Awesome!», по-русски «Отам!»
        # 03.12: короткая чужая фраза («I'm sorry», «¡Gran!», «開設置好») больше НЕ перепроверяется с подсказкой —
        # подсказка «Альтрон.» сама рождала «Альтрон.» из шума: 7 ложных пробуждений за 03.12, хозяин: «ответил сам».
        if ASR.wake_like(ft) or (CFG.get("wake_recheck_foreign", False)
                                 and not re.search(r"[а-яё]", ft, re.I) and len(audio) / SR <= 2.0):
            r2 = ASR.wake_recheck(audio, biased=True)
            m2 = WAKE.search(r2["text"])
            # 20.12: 19.12 18:10 узбекская речь «Altı ayda hekkan basasak 100 otel.» с подсказкой стала «Альтрон.» →
            # «Слушаю, сэр» сам по себе. Голое имя из длинной фразы (≥4 слов или >3 с) — это подсказка, не зов.
            sus = bool(m2) and len(r2["text"][m2.end():].strip(" ,.!?—-")) < 3 and (len(ft.split()) >= 4 or len(audio) / SR > 3.0)
            if sus:
                A.log("wake_ignored", heard=ft[:200], why="rescue_long", sec=round(len(audio) / SR, 1))
            if m2 and not sus and len(r2["text"][:m2.start()].split()) <= 1 and r2["lp"] >= CFG.get("wake_recheck_lp", -0.5):
                A.log("wake_rescued", heard=r2["text"][:200], fast=ft[:120], lp=r2["lp"])
                r = {**r, **r2, "lang": "ru", "fast_text": r2["text"], "need": "", "steps": r.get("steps", "") + "+recheck"}
                text = src = r2["text"]
                m = m2
            elif len(audio) / SR <= 1.3 and len(GREET.sub("", ft.strip(" ,.!?—-")).split()) <= 1 and ASR.wake_like(ft):
                # одно короткое слово «Отам!» / «Атом!» само по себе — почти всегда зовут Альтрона:
                # откликнуться «Да, хозяин?» (команда всё равно спрашивается отдельно)
                A.log("wake_rescued", heard=ft[:120], why="short")
                text = src = "Альтрон"
                m = WAKE.search(src)
            elif CFG.get("wake_atam", True) and ATAM.match(ft) and len(audio) / SR <= 3.5:
                # 04.12 night: быстрое «Альтрон» Whisper (даже turbo с подсказкой) пишет «А там» — стенд 42/48.
                # «А там.» / «А там, привет!» коротко — зов; «А там поставь таймер…» — зов, если дальше
                # глагол-команда. «А там уже никого нет», «а там какая погода?» — обычная речь, не трогаем.
                rest0 = GREET.sub("", ATAM.sub("", ft, 1).strip(" ,.!?—-…")).strip(" ,.!?—-…")
                if (not rest0 and len(audio) / SR <= 1.7) or (rest0 and ATAM_CMD.match(rest0)):
                    A.log("wake_rescued", heard=ft[:120], why="atam")
                    text = src = ("Альтрон, " + rest0) if rest0 else "Альтрон"
                    m = WAKE.search(src)
    # Обращение — только если «Альтрон» в начале фразы (первые ~4 слова).
    if m and CFG.get("wake_addressed_check", True):
        why = addressed(src, m)
        if why:
            A.log("wake_ignored", heard=text[:200], why=why)
            return why, text, r.get("lang"), r, ""
    vocative = False
    if m and len(src[:m.start()].split()) > 3 and len(src[m.end():].strip(" ,.!?—-").split()) <= 1 \
            and len(src.split()) <= CFG.get("wake_vocative_words", 10) and re.search(r"[,—-]\s*$", src[:m.start()]):
        vocative = True                    # «открой ютуб, Альтрон» — имя в конце после запятой: это обращение
        A.log("wake_vocative", heard=text[:120])
    if not m or (len(src[:m.start()].split()) > 3 and not vocative):
        if m:
            A.log("wake_ignored", heard=text[:200])
        return ("far" if m else ""), text, r.get("lang"), r, ""
    if CFG.get("wake_pause_min", 0) and not vocative and len(src[m.end():].split()) >= 2 \
            and not VT.has_pause(audio, CFG["wake_pause_min"]):
        A.log("wake_ignored", heard=text[:200], why="no_pause")   # «Альтрон сделал…» без паузы — рассказ, а не зов
        return "no_pause", text, r.get("lang"), r, ""
    if stranger(audio):
        return "stranger", text, r.get("lang"), r, ""
    only_wake = len(GREET.sub("", src[m.end():].strip(" ,.!?—-")).strip(" ,.!?—-")) < 3
    # 20.12: «Альтрон, Альтрон, Альтрон,» — кроме имени ничего: это голое имя, а не команда «Альтрон, Альтрон»
    # (13.12 14:16 такое ушло в мозг: ответ через 16 с на шум). Чаще всего это эхо подсказки Whisper.
    repeat = len(WAKE.findall(src)) >= 2 and len(GREET.sub("", WAKE.sub(" ", src).strip(" ,.!?—-")).strip(" ,.!?—-")) < 3
    only_wake = only_wake or repeat
    # «хозяин, Альтрон» — начало подсказки Whisper: хозяин сам себя по имени не зовёт — это шум
    echo = (not only_wake and ASR.prompt_echo(src)) or (OWN.call() and re.search(re.escape(OWN.call()), src[:m.start()], re.I))
    low = only_wake and (r.get("lp") or 0) < CFG.get("wake_min_lp", -1.1)   # «Альтрон,» из шума?
    if (echo or low) and only_wake:
        # Голое «Альтрон» под подозрением (низкая уверенность или «хозяин, Альтрон» из подсказки):
        # переслушать БЕЗ подсказки. Слышно «альтрон/атом/альтерн…» — это человек, а не шум.
        # (01.12 10:18: «хозяин, Альтрон,» 5 раз за минуту — похоже, хозяин звал, а Альтрон молчал.)
        r0 = ASR.wake_recheck(audio, biased=False)
        # 20.12 вечер: запись шума 17:44 (9 с звука → «хозяин, Альтрон,») иногда «спасалась» и будила Альтрона.
        # Голое имя занимает 1–2 с; из звука длиннее 4 с его не спасаем — это эхо подсказки на фоне разговора.
        long_noise = audio is not None and len(audio) > 4 * 16000
        if long_noise:
            A.log("wake_ignored", heard=text[:200], why="rescue_long_echo", secs=round(len(audio) / 16000, 1))
        elif r0["text"] and (WAKE.search(r0["text"]) or ASR.wake_like(r0["text"])) and len(r0["text"].split()) <= 3:
            A.log("wake_rescued", heard=text[:200], plain=r0["text"][:80], lp=r.get("lp"), why="echo" if echo else "lp")
            echo = low = False
            text = src = src[m.start():]
            m = WAKE.search(src)
    if echo:
        A.log("wake_ignored", heard=text[:200], why="prompt_echo")
        return "prompt_echo", text, r.get("lang"), r, ""
    if low:
        A.log("wake_ignored", heard=text[:200], lp=r.get("lp"))
        return "low_lp", text, r.get("lang"), r, ""
    if only_wake and len(audio) / SR > CFG.get("wake_name_only_max_s", 4.0):
        # 03.12 23:26: из 12 с речи/шума вышло только «Альтрон, Альтрон,» — Whisper дописал имя из подсказки.
        # Настоящий зов «Альтрон» — 1–2 с. Длинный звук с одним лишь именем верим, только если без подсказки слышно имя.
        r0 = ASR.wake_recheck(audio, biased=False)
        if not (r0["text"] and (WAKE.search(r0["text"]) or ASR.wake_like(r0["text"]))):
            A.log("wake_ignored", heard=text[:200], plain=(r0["text"] or "")[:80],
                  sec=round(len(audio) / SR, 1), why="name_only_long")
            log(f"молчу: только имя в длинном звуке ({len(audio) / SR:.0f} с), без подсказки не слышно: {(r0['text'] or '')[:60]}")
            return "name_only_long", text, r.get("lang"), r, ""
    if repeat:
        r0 = ASR.wake_recheck(audio, biased=False)
        if not (r0["text"] and (WAKE.search(r0["text"]) or ASR.wake_like(r0["text"]))):
            A.log("wake_ignored", heard=text[:200], plain=(r0["text"] or "")[:80], why="name_repeat")
            log(f"молчу: имя повторами, без подсказки не слышно: {(r0['text'] or '')[:60]}")
            return "name_repeat", text, r.get("lang"), r, ""
    # 20.12: отклик «Слушаю, сэр» раньше звучал ЗДЕСЬ — до точной проверки, проверки «имя первым» и взгляда.
    # 19.12 14:30–14:59: 6 откликов на чужую речь, каждый затем «ложный Альтрон». Теперь отклик — после всех проверок.
    lang = r["lang"]
    if src is not text:               # большая модель «потеряла» обращение — верим быстрой
        text, lang = src, "ru" if lang not in ("ru", "uz") else lang
    if r.get("need") and len(audio) / SR >= 1.2:    # узбекский/неуверенно — точнее (облако → turbo)
        r = ASR.refine(audio, r, CFG)
        if r["text"]:
            fine = r["text"]
            if not WAKE.search(fine):          # облако пишет «Альтрон» по-своему («Altran») — заменить
                w = fine.split(None, 1)
                if len(w) > 1 and not re.match(r"^(al|ал|ол|ul|ул|ol|эл|el)", w[0], re.I) and len(w[0]) <= 3 \
                        and re.match(r"^\W*(al|ал|ол|ul|ул|ol|эл|el)", w[1], re.I):     # «Э, Альфа, …» = «Эй, Альтрон»
                    w = (w[0] + " " + w[1]).split(None, 1)[1].split(None, 1) if " " in w[1] else [w[1], ""]
                if len(w) > 1 and not re.match(r"^(al|ал|ол|ul|ул|ol|эл|el)", w[0], re.I) \
                        and WAKE.match(src.lstrip(" ,.!?—-")) \
                        and (re.fullmatch(r"\W*\d[\d\W]*", w[0]) or ASR.wake_like(w[0])):
                    # 04.12 night: облако на узбекском «Altron» пишет «610, Bugun obhava kanday?» —
                    # быстрая модель слышала «Альтрон» первым словом, а вместо имени цифры/«Атом»: верим быстрой
                    A.log("wake_rescued", heard=fine[:120], fast=src[:80], why="precise_digits")
                    w = ["Альтрон", w[1]]
                if not (len(w) > 1 and re.match(r"^(al|ал|ол|ul|ул|ol|эл|el|альтрон)", w[0], re.I)):
                    # Точная модель «Альтрон» не слышит — его выдумал маленький Whisper из подсказки
                    # (30.11 19:58–20:33: узбекская речь за едой → «Альтрон, Mahalami taşı…» → ответы сами по себе)
                    A.log("wake_ignored", heard=fine[:200], fast=src[:120], why="precise_no_wake")
                    log(f"ложный «Альтрон» (точная модель не слышит): {fine[:80]}")
                    return "precise_no_wake", fine, r["lang"], r, ""
                fine = "Альтрон, " + w[1]
            text, lang = fine, r["lang"]
        if r.get("junk"):                   # бессмыслица — коротко переспросить, без долгого ответа мозга
            A.log("junk", heard=r["text"][:200], lp=r.get("lp"), steps=r.get("steps"))
            log(f"не расслышал: {r['text']}  [{r.get('lp')}, {r.get('steps')}]")
            if foreign(r["text"], r.get("lang")):      # это не хозяин, а видео/шум — молчать
                return "junk_foreign", text, lang, r, ""
            return "junk", text, lang, r, ""
    m2 = WAKE.search(text)
    if m2 and CFG.get("wake_first", True):
        pre = GREET.sub("", text[:m2.start()].strip(" ,.!?—-")).strip(" ,.!?—-")
        if len(pre.split()) > 1 and re.search(r"[.!?…]\s*$", text[:m2.start()]) and named_command(text[m2.start():], r):
            # 20.12 18:09: «Озбайте, клют. Альтрон, перейди на русский.» — перед обращением попал обрывок чужой речи/шума.
            # Имя начинает НОВОЕ предложение и за ним готовая команда → берём только это предложение.
            A.log("wake_tail", heard=text[:200], kept=text[m2.start():][:120])
            text, pre = text[m2.start():], ""
            m2 = WAKE.search(text)
        if len(pre.split()) > 1:             # 03.12: имя только в начале фразы, как у Джарвиса
            A.log("wake_ignored", heard=text[:200], why="name_not_first")
            log(f"не отвечаю: имя не в начале: {text[:80]}")
            return "name_not_first", text, r.get("lang"), r, ""
    if m2 and SALOM.match(text[m2.end():]):     # 04.12 night: «Altron, salom» → «Альтрон, Салон» — это привет
        text = text[:m2.end()] + ", салом"
    rest = (text[:m2.start()] + " " + text[m2.end():]) if m2 else text
    rest = rest.strip(" ,.!?—-") if VX.R["morning"].match(rest.strip(" ,.!?—-")) else \
        GREET.sub("", rest.strip(" ,.!?—-")).strip(" ,.!?—-")
    # «Альтрон, I'm sorry…» — ни одной русской буквы: видео/шум. Но «Альтрон, YouTube!» / «Altron, salom» —
    # это хозяин: бренды из словаря и одно слово не считаем (стенд 01.12: 2 пропуска из-за этого).
    latin = [w for w in re.findall(r"[^\W\d_]+", rest) if w.lower() not in VOCAB_WORDS]
    ft = r.get("fast_text", "")
    mf = WAKE.search(ft)
    if len(rest) >= 3 and foreign(rest, lang) and len(latin) >= 2 and len(latin) <= 3 and mf \
            and mf.start() <= 4 and re.search(r"[а-яё]{3}", ft[mf.end():], re.I) and lang != "uz":
        # 04.12 night: «Эй, Альтрон, ты тут?» тихо — turbo «Альтрон, Ante, Tut.», а быстрая модель
        # слышала по-русски «Альтрон татут» — это хозяин, не видео: берём русский вариант
        A.log("wake_rescued", heard=text[:120], fast=ft[:80], why="latin_refine")
        text, lang = ft, "ru"
        rest = ft[mf.end():].strip(" ,.!?—-")
        latin = []
    if len(rest) >= 3 and foreign(rest, lang) and len(latin) >= 2:
        A.log("wake_ignored", heard=text[:200], why="foreign")
        log(f"пропустил «{text[:80]}»: после «Альтрон» не по-русски (видео/шум)")
        return "foreign", text, lang, r, ""
    if not GREET.sub("", WAKE.sub(" ", rest).strip(" ,.!?—-")).strip(" ,.!?—-"):
        rest = ""                          # после имени только повторы имени — команды нет
    if rest and junk_rest(WAKE.sub(" ", rest), len(audio) / SR):   # audit2112 #11: «Альтрон, TXN5, 5», «…Ах, Лон» (8,9 с)
        A.log("junk", heard=text[:200], why="noise_after_name")
        return "junk", text, lang, r, ""
    if rest and ASR.HALLU.match(rest):   # hunt-h HH1: «Альтрон, Субтитры делал DimaTorzok» —
        A.log("wake_ignored", heard=text[:200], why="hallu_rest")           # имя из подсказки + выдумка Whisper на шуме
        return "hallu", text, lang, r, ""
    if rest and vocab_echo(WAKE.sub(" ", rest)):   # hunt-h HH6: «Альтрон, Uzum, Texnomart, Asaxiy, Uzum.» — хвост подсказки
        A.log("wake_ignored", heard=text[:200], why="vocab_echo")
        return "prompt_echo", text, lang, r, ""
    if ack:
        ack(len(rest) < 3)
    return "wake", text, lang, r, rest


def name_first(r: dict) -> bool:
    """Быстрая модель слышала «Альтрон» первым словом (перед ним разве что «эй/привет»), фраза короткая, не видео."""
    ft = r.get("fast_text") or ""
    m = WAKE.search(ft)
    if not m or GREET.sub("", ft[:m.start()].strip(" ,.!?—-")).strip(" ,.!?—-"):
        return False
    return len(ft.split()) <= 8 and not foreign(ft[m.end():], "ru") or len(ft[m.end():].strip(" ,.!?—-")) < 3


def listen_mode() -> str:
    """wake (по имени) | always (без имени, на время) | ptt (только кнопка)."""
    m = CFG.get("listen_mode", "wake")
    if m == "always" and time.time() > CFG.get("listen_mode_until", 0):
        VX.set_pref(CFG, listen_mode="wake")
        return "wake"
    return m


HUD_FLAG = A.ROOT / "cache" / "hud_listening.flag"
OWNER_FILE = A.ROOT / "cache" / "listening.owner"


def hud_listening() -> bool:
    """Окно (вкладка HUD) само слушает микрофон — флаг свежее 10 с: не отвечать дважды."""
    try:
        return time.time() - HUD_FLAG.stat().st_mtime < 10
    except FileNotFoundError:
        return False


def heartbeat_owner() -> None:
    """Кто сейчас слушает микрофон: окно читает cache/listening.owner и не включает свой микрофон."""
    while True:
        try:
            OWNER_FILE.write_text(f"native {os.getpid()} {time.time():.0f}")
        except OSError:
            pass
        time.sleep(5)


OVERLAY_Q: queue.Queue = queue.Queue()


def overlay_watch(ears: "Ears") -> None:
    """Исправленная в оверлее фраза → как сказанная команда (через push-to-talk-сигнал)."""
    import voice_overlay
    while True:
        time.sleep(0.1)                 # 20.12: было 0,5 с — напечатанная команда уходит сразу
        t = voice_overlay.take_command()
        if t:
            OVERLAY_Q.put(t)
            ears.ptt_mode = "overlay"
            ears.ptt.set()


def mic_probe(ears: "Ears", frames: int = 33, limit: float = 10.0) -> np.ndarray:
    """audit2112 #16: уровень фона при старте. Кадров нет — сторож (обычный микрофон, «микрофон молчит»),
    но не больше limit секунд: дальше слух работает и без замера."""
    got, t0 = [], time.time()
    while len(got) < frames and time.time() - t0 < limit:
        try:
            got.append(ears.q.get(timeout=0.5)[1])
        except queue.Empty:
            ears.watchdog()
    if not got:
        A.log("mic_probe_empty", secs=round(time.time() - t0, 1))
        return np.zeros(FRAME, np.float32)
    return np.concatenate(got)


def chain_warm() -> None:
    """21.12 fast (хозяин: «чтобы не думал 3–10 секунд»): первая фраза после включения микрофона платила за холодную
    цепочку — поиск по памяти 1,5 с (загрузка эмбеддингов), разбор команд 0,4 с, новые соединения с мозгом.
    Греем один раз в фоне, пока грузится слух. Только чтение: в память и историю ничего не пишется."""
    t0 = time.time()
    for name, fn in (("brain", lambda: __import__("brain").search("прогрев")),
                     ("embed", lambda: __import__("intent_embed").decide("сделай погромче")),
                     ("meaning", lambda: __import__("meaning").fast("который сейчас час в городе", A.STATE)),
                     ("agent", lambda: __import__("task_agent").heuristic("прогрев")),
                     # 21.12 opt: первая сборка подсказки голоса после старта 1,06 с против 0,44 с — импорты модулей
                     # подсказки, первое подключение sqlite памяти Википедии, регулярки. Только чтение (проверено).
                     ("prompt", lambda: VB.messages("прогрев", "ru")),
                     ("net", prewarm), ("brain_net", VB.warm),
                     ("cache", VB.warm_cache)):   # 21.12 opt: кэш подсказки Claude — до первого вопроса
        try:
            fn()
        except Exception as e:  # noqa: BLE001 — прогрев только ускоряет
            A.log("chain_warm", step=name, error=str(e)[:100])
    A.log("chain_warm", secs=round(time.time() - t0, 2))


def startup_probe() -> None:
    """Пробный замер при старте: распознавание 1 с тишины и первый звук голоса (кэш «Секунду.»)."""
    try:
        time.sleep(8)
        t0 = time.time()
        ASR.decode(np.zeros(SR, np.float32), CFG.get("asr_fast", ASR.FAST), "ru")
        asr = round(time.time() - t0, 2)
        import voice
        t1, first = time.time(), None
        day = A.ROOT / "cache" / "startup_probe.day"   # audit2112 #21: платный пробный синтез — не чаще раза в сутки
        try:
            fresh = day.read_text().strip() != time.strftime("%F")
        except OSError:
            fresh = True
        if fresh and not VB.voice_offline():
            try:
                day.write_text(time.strftime("%F"))
            except OSError:
                pass
            for _b in voice.eleven_stream("Тест.", CFG, fast=True):
                first = round(time.time() - t1, 2)
                break
        A.log("startup_latency", asr=asr, tts_first=first)
        log(f"замер при старте: слух {asr} с, первый звук голоса {first} с")
    except Exception as e:  # noqa: BLE001
        A.log("startup_latency", error=str(e)[:100])


def main() -> None:
    import listen_tasks
    listen_tasks.graceful_exit(VO.AEC, log)
    GZ.install(sys.modules[__name__])        # камера внимания: после каждой фразы забрать числа и погасить камеру
    lock = open(A.ROOT / "cache" / "listen.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("Альтрон уже слушает (второй экземпляр не нужен).")
        return
    try:   # 03.12 release: погода родного города и курс — тёплые, голосом ответ без ожидания сети
        __import__("live_tools").warm()
    except Exception:  # noqa: BLE001
        pass
    import mic
    if not mic.is_on():                   # микрофон выключен кнопкой — вместо слуха приветствие без микрофона
        mic.become("greeter.py")
    try:   # 21.12 opt (hub, отказ сети): быстрый сторож — первым; «сети нет» за ~1 с, вернулась — облако без перезапуска
        __import__("netwatch").start_egress(lambda m: A.log("egress", msg=m))
    except Exception as e:  # noqa: BLE001
        A.log("egress", error=str(e)[:100])
    log("загружаю слух…")
    VG.speak, VG.log = speak, log
    threading.Thread(target=ASR.warm, args=(CFG,), daemon=True).start()   # модели слуха — в фоне (decode ждёт lock)
    threading.Thread(target=VC.warm, args=(CFG,), daemon=True).start()   # мгновенные отклики — заранее
    threading.Thread(target=startup_probe, daemon=True).start()          # замер TTFA при старте
    threading.Thread(target=asr_watch, daemon=True).start()              # слух не готов — сказать человеку
    threading.Thread(target=chain_warm, daemon=True).start()             # 21.12 fast: память и разбор команд — тёплые к первой фразе
    ears = Ears()
    EARS[0] = ears
    ears.start()
    RT.set_on(False, "start")             # 21.12: быстрый режим после перезапуска — выключен (по умолчанию)
    RT.watch(ears)                        # пункт меню пилюли включил быстрый режим — разбудить цикл
    log(f"детектор речи: {ears.vad.kind or 'нет (по громкости)'}")
    A.STATE["speak_quiet"] = speak_quiet     # heartbeat и др.: несрочное — когда в комнате тихо
    if CFG.get("mic_device_watch", True):
        threading.Thread(target=ears.device_watch, daemon=True).start()

    def ptt(src: str) -> None:            # push-to-talk: правый Option (зажать) или cache/ptt.flag
        A.log("ptt", src=src)
        if VO.ECHO.active():              # audit2112 #177: и уведомление (busy не ставит) — нажатие = «стоп, слушай»
            stop_speech()                 # говорит — нажатие = «стоп, слушай»
        ears.ptt_mode = "dictate" if src == "dictate" else ""
        ears.ptt.set()

    def hot_stop() -> None:               # Ctrl+Space — замолчать мгновенно
        if VO.ECHO.active() or A.STATE.get("busy"):
            A.log("hot_stop")
            GEN[0] += 1                   # 22.12 (codex-review-2 #11): ответ, ещё не начавший речь, после Ctrl+Space не звучит
            stop_speech()
            VO.earcon("stop")

    threading.Thread(target=flag_stop_watch, daemon=True).start()   # 20.12: ■ отменяет и «думаю», и речь
    if CFG.get("ptt", True):
        VT.Hotkey(ptt, hold=CFG.get("ptt_hold", 0.4), on_stop=hot_stop).start()
    if ears.ext.start():
        log(f"внешний детектор wake: {CFG.get('wake_cmd')}")
    threading.Thread(target=heartbeat_owner, daemon=True).start()
    if CFG.get("overlay"):
        import voice_overlay
        voice_overlay.start()
    if CFG.get("hud", True):               # 20.12: индикатор состояний под вырезом камеры
        HUD.start()
    threading.Thread(target=overlay_watch, args=(ears,), daemon=True).start()
    probe = mic_probe(ears)               # audit2112 #16: без вечного ожидания, если микрофон не отдаёт звук
    level = float(np.sqrt(np.mean(probe ** 2)))
    log(f"микрофон: уровень фона {level:.5f}" + ("  (ТИШИНА: нет доступа к микрофону?)" if level < 1e-6 else ""))
    A.log("listen_start", mic_level=round(level, 6))
    listen_tasks.start(speak, log)

    def mic_changed(on: bool) -> None:    # кнопка 🎙 / ◉ выключила микрофон — закрыть слух сразу
        if on:
            return
        stop_speech()
        log("микрофон выключен кнопкой")
        A.log("mic", on=False)
        VO.earcon("bye")
        time.sleep(0.3)
        VO.AEC.stop()
        lock.close()
        mic.become("greeter.py")
    mic.watch(mic_changed)
    if os.environ.pop("ALTRON_MIC_ON", ""):
        # audit2112 #9: «дзинь» только когда слух прогрет — иначе первая фраза ждала загрузки модели 6,5 с
        if not ASR.READY.is_set():
            HUD.show("act", "Загружаю слух…")
            ASR.READY.wait(CFG.get("mic_on_warm_wait", 15))
            HUD.idle()
        VO.earcon("more")                 # включили кнопкой — тихий «дзинь»: слушаю
    missed = missed_summary()
    if missed:
        threading.Thread(target=speak_quiet, args=(missed,), daemon=True).start()
    import morning
    import notify
    threading.Thread(target=morning.watch, args=(speak_quiet, lambda: A.STATE.get("busy")), daemon=True).start()
    threading.Thread(target=notify.watch, args=(speak_quiet, lambda: A.STATE.get("busy")), daemon=True).start()
    log("слушаю. Скажите: «Альтрон, …»")
    while True:                           # audit2112 #37: мёртвая ветка «if False and mic_silent» убрана (есть tell_mic_silent)
        audio = ears.phrase(recog=_fast if CFG.get("turn_detect", True) else None)
        if RT.wanted() and not RT.STATE["running"]:   # 21.12: быстрый режим из меню пилюли
            ears.ptt.clear()
            ears.ptt_mode = ""
            RT.run(ears, log=log, speak=speak, A=A, VO=VO, hud=HUD, stopped=stopped)
            ears.drain()
            continue
        if not len(audio):                   # push-to-talk — как голое «Альтрон», без слова
            mode, ears.ptt_mode = getattr(ears, "ptt_mode", ""), ""
            ears.drain()
            if mode == "dictate":            # два коротких нажатия правого ⌥ — диктовка
                log("диктовка по клавише")
                dictate(ears, "ru")
            elif mode == "overlay" and not OVERLAY_Q.empty():   # правка в субтитрах + Enter
                t = OVERLAY_Q.get()
                log(f"из субтитров: {t}")
                converse(ears, t, "ru")
            else:
                log("push-to-talk")
                VO.earcon("wake")
                converse(ears, None, "ru")
            ears.drain()
            continue
        if hud_listening():                  # микрофон сейчас у окна (HUD) — нативный слух не отвечает
            continue
        try:
            r = ears.take(audio, lambda a: ASR.recognize(a, CFG))
        except Exception as e:  # noqa: BLE001 — critics Н1: модель не грузится — слух не падает, ждём asr_watch
            ASR.WARM_ERR[0] = ASR.WARM_ERR[0] or str(e)[:160]
            A.log("asr_error", error=str(e)[:200])
            continue
        text = r["text"]
        if not text:
            continue
        # audit2112 #177: звучит свой голос вне ответа на команду (напоминание, сводка) — простое «стоп» тоже обрывает
        if VO.ECHO.active() and stop_only(text) and is_stop(text, VO.ECHO.recent_words()) \
                and not A.STATE.get("no_barge") and not stranger(audio, barge=True):
            stop_speech()
            VO.earcon("stop")
            log(f"стоп поверх уведомления: {text}")
            A.log("barge_in", heard=text[:100], notice=True)
            continue
        mode = listen_mode()
        if mode == "ptt":                    # «слушай только по кнопке» — имя не ловим
            continue
        if mode == "always" and not WAKE.search(text) and not plausible(r, ears, r.get("lang")) \
                and not foreign(text, r.get("lang")) and not stranger(audio):
            log(f"режим разговора: {text}")
            save_debug(audio, ears, "always")
            mark(ears, audio, r["secs"])
            converse(ears, GREET.sub("", text.strip(" ,.!?—-")).strip(" ,.!?—-") or None, r.get("lang"))
            ears.drain()
            continue
        try:
            pend: list = []                  # 20.12: отклик откладываем до конца всех проверок (и взгляда)
            verdict, text, lang, r, rest = wake_check(audio, r, pend.append)
        except Exception as e:  # noqa: BLE001 — critics Н1: перепроверка упала (модель) — слух живёт дальше
            A.log("asr_error", error=str(e)[:200], where="wake_check")
            continue
        if verdict == "" and GZ.address(r, lambda: not plausible(r, ears, r.get("lang")) and not foreign(text, r.get("lang"))
                                        and not stranger(audio)):   # 03.12: смотрит на экран — обращение без «Альтрон»
            verdict, lang, rest = "wake", "ru", GREET.sub("", text.strip(" ,.!?—-")).strip(" ,.!?—-")
            VO.earcon("wake")
        if verdict in ("", "wake") and len(audio) / SR <= 3.0:   # своё слово активации: шаблоны (DTW)
            ws = VX.wake_score(audio)
            if ws is not None:
                A.log("wake_dtw", score=round(ws, 3), verdict=verdict or "none", heard=text[:60])
                thr = CFG.get("wake_dtw_rescue", 0)        # 0 — только метрика; ~0.9 — спасать по шаблону
                if verdict == "" and thr and ws < thr and not stranger(audio):
                    A.log("wake_rescued", heard=text[:120], why="dtw", score=round(ws, 3))
                    wake_ack(True)
                    verdict, rest, lang = "wake", "", "ru"
        if verdict == "junk" and CFG.get("junk_silent", True):
            # 03.12 хозяин: «как Джарвис — включается только когда зову». Невнятное «…Альтрон…» — молчать,
            # не переспрашивать (17:39: «Абисс, Санкто, Альтрон» → «Не расслышал, повтори»).
            # 03.12 wake: но если «Альтрон» ясно первым словом, а дальше неразборчиво (акцент, тихий микрофон) —
            # это зов: короткое «Да?» и ждём команду, как на голое «Альтрон».
            if CFG.get("junk_ask", True) and name_first(r):
                A.log("wake", heard=text[:200], lang=lang, why="junk_name_first", lp=r.get("lp"))
                log(f"имя услышал, дальше неразборчиво — переспрошу: {text[:60]}")
                wake_ack(True)
                converse(ears, None, lang if lang in ("ru", "uz") else "ru")
                ears.drain()
                continue
            log(f"молчу (невнятно): {text[:60]}")
            continue
        if verdict == "junk":                # бессмыслица после «Альтрон» — коротко переспросить
            if not VO.say_now(VC.pick("repeat_uz" if lang == "uz" else "repeat"), CFG):
                speak("Не расслышал, повтори.")
            converse(ears, None, lang)
            ears.drain()
            continue
        if verdict == "wake" and GZ.wake_block() and not named_command(text, r):
            # 03.12, просьба хозяина: имя + смотрит на MacBook — отвечать; назвал имя, глядя в сторону, — молчать
            # (16:39–16:51: фон и разговоры рядом будили Альтрона). Камера выключена/нет доступа — как раньше.
            A.log("wake_ignored", heard=text[:120], why="not_looking", gaze=GZ.verdict(), lp=r.get("lp"))
            log(f"не отвечаю: «Альтрон», но взгляд не на MacBook ({GZ.verdict()}): {text[:60]}")
            verdict = "not_looking"
        if verdict != "wake":
            if verdict in ("precise_no_wake", "foreign", "junk_foreign", "prompt_echo", "low_lp", "stranger", "name_repeat"):
                save_false_wake(audio, verdict)
            if verdict in ("precise_no_wake", "foreign", "junk_foreign"):
                ears.drain()
            continue
        if pend:
            wake_ack(pend[0])
        mark(ears, audio, r["secs"])
        save_debug(audio, ears, "wake")
        A.log("wake", heard=text[:200], lang=lang, asr=r["secs"], steps=r.get("steps"), lp=r.get("lp"))
        save_train(audio, text, "wake", r)
        log(f"услышал: {text}  [{lang}, {r['secs']} с, {r.get('steps')}]")
        if stop_only(rest):                  # audit2112 #1: «Альтрон, отмени таймер» — команда навыку, не «стоп»
            stop_speech()
            log(f"стоп: {text}")
            continue
        converse(ears, rest if len(rest) >= 3 else None, lang)
        ears.drain()
        voice_hint()


if __name__ == "__main__":
    os.chdir(A.ROOT)
    # 04.12 night: 174 «exited 139» за 02.12 — SIGSEGV при ВЫХОДЕ: exit() → деструктор кэша libmlx
    # (CompileCache) лезет в уже остановленный Python (21 из 25 crash-отчётов). Выходим через os._exit —
    # без деструкторов C++; код выхода и трейсбек сохраняем (supervisor видит 0/1 как раньше).
    _code = 0
    try:
        main()
    except KeyboardInterrupt:
        pass
    except SystemExit as e:
        _code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    except BaseException:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        _code = 1
    finally:
        try:
            import atexit
            atexit._run_exitfuncs()           # no_launch: закрыть открытые за собой программы — как при обычном выходе
        except Exception:  # noqa: BLE001
            pass
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:  # noqa: BLE001
            pass
        os._exit(_code)

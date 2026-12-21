"""Узбекская озвучка видео (03.12.2026, по ручному прогону в ~/Altron-code/uz-dub).

Цепочка: копия видео → Whisper (mlx large-v3, таймкоды слов) → блоки по паузам →
перевод на узбекский латиницей (LLM, сжатый под длину отрезка) → файл на проверку хозяину →
после «да» → ElevenLabs eleven_v4 (голос Davronbek) → подгонка темпа → demucs (музыка без голоса) →
сведение → uz_dub.mp4 + 720p + лёгкая копия для Telegram.

Команды:
  «озвучь на узбекском <путь к видео>» / «озвучь последнее видео на узбекском» (из Загрузок)
  видео в Telegram (до 20 МБ) с подписью «озвучь на узбекском»
  пока ждёт проверки: «да, озвучивай» · «правка 5: <новый узбекский текст>» · «убери 12» ·
  «вырежи 0:35-0:39» (кусок видео, например заставку чужого канала) · «отмена озвучки»
  «как озвучка» — статус.
Тяжёлая работа идёт в отдельном процессе: python core/uz_dub.py prepare|render <папка>.
Ключ ElevenLabs не выводится и не пишется в логи.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = ROOT / "venv" / "bin" / "python"
WORK = Path.home() / "Altron-code" / "uz-dub"
SEPVENV = WORK / "sepvenv" / "bin" / "python"      # demucs: отдельный venv на Python 3.12 (torch не ставится на 3.15)
PENDING = ROOT / "memory" / "uz_dub_pending.json"

VOICE = "agoC45V78njTIxYzwmSb"                       # Davronbek — естественный узбекский мужской голос
MODEL = "eleven_v4"
CPS = 17.5            # знаков узбекского в секунду окна (голос ~14/с × speed 1.15 × atempo)
MAX_TEMPO = 1.30
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
SHOP_PRICE = "Narxini bizning do'kondan bilsangiz bo'ladi."

TRIG = re.compile(r"(озвуч\w*|дубл\w*|переозвуч\w*|ovozla\w*|ozvuch\w*).{0,40}(узбек|uzbek|o'?zbek|узб)"
                  r"|(узбек|uzbek|o'?zbek)\w*.{0,20}(озвуч\w*|ovoz)", re.I)
PATH_IN = re.compile(r"(~?/[^\s«»\"'`<>|\]]+\.(?:mp4|mov|m4v|webm|mkv))", re.I)


# ---------------- общие ----------------
def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def sh(*cmd, **kw) -> str:
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, text=True, **kw).stdout


def dur(f: Path) -> float:
    return float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f).strip() or 0)


def tell(text: str, files: list[str] | None = None) -> None:
    """Сообщение хозяину: в Telegram (очередь бота) и в лог задачи."""
    log("TELL " + text.replace("\n", " ")[:300])
    if os.environ.get("UZDUB_QUIET"):      # тесты: не писать в Telegram
        return
    try:
        sys.path.insert(0, str(ROOT / "core"))
        import tg_bot
        tg_bot.push(text, files)
    except Exception as e:  # noqa: BLE001
        log(f"tell failed: {e}")


def load(job: Path, name: str):
    return json.loads((job / name).read_text(encoding="utf-8"))


def save(job: Path, name: str, data) -> None:
    (job / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def uz_norm(t: str) -> str:
    """Узбекская латиница: oʻ gʻ (U+02BB) и тутуқ белгиси ʼ (U+02BC)."""
    t = t.replace("‘", "'").replace("’", "'").replace("`", "'").replace("ʻ", "'").replace("ʼ", "'")
    t = re.sub(r"([OoGg])'", lambda m: m.group(1) + "ʻ", t)
    return t.replace("'", "ʼ").strip()


def fmt(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:05.2f}"


def ts(s: str) -> float:
    p = [float(x) for x in s.split(":")]
    return p[0] * 60 + p[1] if len(p) == 2 else p[0]


# ---------------- 1. распознавание и блоки ----------------
def transcribe(job: Path) -> list[dict]:
    wav = job / "a16.wav"
    sh("ffmpeg", "-v", "error", "-y", "-i", job / "src.mp4", "-vn", "-ac", "1", "-ar", "16000", wav)
    import mlx_whisper
    r = mlx_whisper.transcribe(str(wav), path_or_hf_repo="mlx-community/whisper-large-v3-mlx",
                               word_timestamps=True, condition_on_previous_text=False)
    words = [w for s in r["segments"] for w in s.get("words", [])]
    sents, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[.!?]$", w["word"].strip()):
            sents.append(cur)
            cur = []
    if cur:
        sents.append(cur)
    S = [{"s": c[0]["start"], "e": c[-1]["end"], "ru": "".join(x["word"] for x in c).strip(),
          "p": min(x.get("probability", 1) for x in c)} for c in sents]
    save(job, "sent.json", S)
    return S


def blocks_of(S: list[dict], total: float) -> list[dict]:
    """Склеить предложения в блоки ~2–8 с: рвём на паузе ≥0.3 с или когда блок длинный."""
    B, cur = [], []
    for i, s in enumerate(S):
        cur.append(s)
        nxt = S[i + 1]["s"] if i + 1 < len(S) else total
        span = s["e"] - cur[0]["s"]
        if nxt - s["e"] >= 0.3 and span >= 1.8 or span >= 6 or i + 1 == len(S):
            B.append({"s": round(cur[0]["s"], 2), "e": round(s["e"], 2), "ru": " ".join(x["ru"] for x in cur),
                      "unclear": any(x["p"] < 0.4 for x in cur)})
            cur = []
    for i, b in enumerate(B):
        b["id"] = i + 1
        b["w"] = round((B[i + 1]["s"] if i + 1 < len(B) else total) - b["s"], 2)
        b["max"] = int(b["w"] * CPS)
    return B


# ---------------- 2. перевод ----------------
PROMPT = """Ты профессиональный переводчик-дубляжист с русского на узбекский (латиница, живой разговорный язык, без машинных ошибок).
Переводишь озвучку видео (обзор техники для магазина). Правила:
1. Каждый блок — отдельная реплика. Длина перевода блока НЕ БОЛЬШЕ max знаков (иначе не влезет по времени): сжимай, убирай «воду», но сохраняй все факты, цифры, названия.
2. Цифры, проценты, единицы пиши СЛОВАМИ по-узбекски (uch yuz millimetr, ikki yarim soat, yetmish ikki butun o'ndan uch desibel).
3. Whisper искажает названия брендов и моделей — исправь на правильные (напр. «SRS-20/SARS-20» → Roborock Saros 20, «HelloRocket» → Hello Rocky). Если не уверен — оставь как есть и добавь пометку в notes.
4. Цена в рублях/долларах → замени на: «{price}»
5. Убери всё про чужой канал: «подпишитесь», «лайк», «смотрите обзор на канале», «ссылки в описании», название чужого канала/проекта. Такой блок можно сделать короче или пустым "".
6. Буквы oʻ gʻ пиши через апостроф: o' g'. Никакой кириллицы в узбекском тексте.
7. Термины техники: робот-пылесос — robot-changyutgich, пылесборник — changdon, салфетки (мопы) — salfetkalar,
   станция — stansiya, держатель — ushlagich, мешок для мусора — chiqindi qopi, моющее средство — yuvish vositasi,
   сила всасывания — so'rish kuchi, проходимость — o'tag'onlik, порожки — ostonalar, щётка — cho'tka,
   встраиваемый — o'rnatiladigan, канализация — kanalizatsiya, водопровод — suv quvuri, приложение — ilova.
   Пример стиля: «Stansiya changdonni bo'shatadi, salfetkani issiq suvda yuvib, iliq havoda quritadi.»
Ответ — только JSON: {{"uz": {{"<id>": "<текст>"}}, "notes": ["<сомнительное место, по-русски>"]}}

Блоки:
{blocks}"""


def _llm(prompt: str) -> str:
    """Самый сильный мозг для перевода (OpenAI), запасной — обычная цепочка Альтрона."""
    sys.path.insert(0, str(ROOT / "core"))
    msgs = [{"role": "user", "content": prompt}]
    try:
        import providers
        return providers.chat("openai", "gpt-6-luna", msgs, max_tokens=6000, temperature=0.2, timeout=240)
    except Exception as e:  # noqa: BLE001
        log(f"openai failed, fallback chain: {str(e)[:120]}")
    import altron as A
    return A.llm(msgs, max_tokens=4000, temperature=0.2)


def _json(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    return json.loads(m.group(0)) if m else {}


def owner_rules() -> str:
    """MD-навык «озвучка-видео-на-узбекском» (memory/skills): правила хозяина, его правки главнее."""
    try:
        sys.path.insert(0, str(ROOT / "core"))
        import md_skills
        s = md_skills.find("озвучка-видео-на-узбекском")
        return re.sub(r"^---\n.*?\n---\n*", "", s["text"], flags=re.S)[:2500] if s else ""
    except Exception:  # noqa: BLE001
        return ""


def translate(job: Path, B: list[dict]) -> list[str]:
    notes: list[str] = []
    rules = owner_rules()
    for k in range(0, len(B), 18):
        part = B[k:k + 18]
        body = "\n".join(f'{b["id"]} (max {b["max"]}): {b["ru"]}' for b in part)
        for attempt in range(3):
            try:
                d = _json(_llm(PROMPT.format(price=SHOP_PRICE, blocks=body)
                                + (f"\n\nПравила хозяина (навык, главнее общих):\n{rules}" if rules else "")))
                for b in part:
                    b["uz"] = uz_norm(str(d.get("uz", {}).get(str(b["id"]), b.get("uz", ""))))
                notes += d.get("notes") or []
                break
            except Exception as e:  # noqa: BLE001
                log(f"translate retry {attempt}: {e}")
        long = [b for b in part if len(b.get("uz", "")) > b["max"] * 1.1]
        if long:   # одна попытка ужать слишком длинные
            body = "\n".join(f'{b["id"]} (max {b["max"]}): {b["uz"]}' for b in long)
            try:
                d = _json(_llm("Сократи узбекские реплики до max знаков, сохрани смысл, цифры словами, латиница. "
                               'Ответ JSON {"uz": {"<id>": "<текст>"}}\n' + body))
                for b in long:
                    b["uz"] = uz_norm(str(d.get("uz", {}).get(str(b["id"]), b["uz"])))
            except Exception as e:  # noqa: BLE001
                log(f"shorten failed: {e}")
    for b in B:
        if re.search(r"[А-Яа-яЁё]", b.get("uz", "")):
            notes.append(f"Блок {b['id']}: в узбекском тексте осталась кириллица")
        if b.get("unclear"):
            notes.append(f"Блок {b['id']} ({fmt(b['s'])}): речь местами неразборчива, сверь с оригиналом")
    return notes


def review_file(job: Path, B: list[dict], notes: list[str]) -> Path:
    L = ["# Узбекская озвучка — проверка перевода", "",
         "Ответь Альтрону: **«да, озвучивай»** — или правки: «правка 5: новый текст», «убери 12», "
         "«вырежи 0:35-0:39» (кусок видео), «отмена озвучки».", ""]
    if notes:
        L += ["**Сомнительные места:**"] + [f"- {n}" for n in dict.fromkeys(notes)] + [""]
    L += ["| # | Время | Оригинал (RU) | Узбекский (UZ) |", "|---|---|---|---|"]
    for b in B:
        L.append(f"| {b['id']} | {fmt(b['s'])}–{fmt(b['s'] + b['w'])} | {b['ru']} | {b.get('uz') or '—'} |")
    f = job / "perevod.md"
    f.write_text("\n".join(L) + "\n", encoding="utf-8")
    return f


def prepare(job: Path) -> None:
    try:
        total = dur(job / "src.mp4")
        tell(f"🎬 Озвучка: распознаю речь ({int(total // 60)}:{int(total % 60):02d})…")
        S = transcribe(job)
        if not S:
            tell("Озвучка: речи в видео не нашёл.")
            return
        B = blocks_of(S, total)
        notes = translate(job, B)
        save(job, "blocks.json", B)
        f = review_file(job, B, notes)
        st = json.loads(PENDING.read_text()) if PENDING.exists() else {}
        st.update(job=str(job), stage="review", t=time.time())
        PENDING.write_text(json.dumps(st, ensure_ascii=False))
        tell(f"Перевод готов: {len(B)} фраз. Проверь каждое слово и ответь «да, озвучивай» или пришли правки.\n{f}",
             [str(f)])
    except Exception as e:  # noqa: BLE001
        tell(f"Озвучка сломалась на переводе: {str(e)[:200]}")
        raise


# ---------------- 3. озвучка и сборка ----------------
def _key() -> str:
    sys.path.insert(0, str(ROOT / "core"))
    import owner as OWN
    for f in (OWN.api_dir() / "ElevenLabs" / "api_key.txt", ROOT / "config" / "elevenlabs.key"):
        if f.exists():
            return f.read_text().strip()
    raise RuntimeError("нет ключа ElevenLabs: положите его в config/elevenlabs.key")


def credits_left() -> int:
    import httpx
    u = httpx.get("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": _key()}, timeout=20).json()
    return int(u.get("character_limit", 0)) - int(u.get("character_count", 0))


def tts(job: Path, B: list[dict]) -> None:
    import httpx
    (job / "tts").mkdir(exist_ok=True)
    for i, b in enumerate(B):
        f = job / "tts" / f"b{b['id']:03d}.mp3"
        if not b.get("uz") or f.exists() and f.stat().st_mtime > b.get("edited", 0):
            continue
        p = {"text": b["uz"], "model_id": MODEL, "language_code": "uz",
             "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "speed": 1.15}}
        prev = next((x["uz"] for x in reversed(B[:i]) if x.get("uz")), None)
        nxt = next((x["uz"] for x in B[i + 1:] if x.get("uz")), None)
        if prev:
            p["previous_text"] = prev
        if nxt:
            p["next_text"] = nxt
        r = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE}?output_format=mp3_44100_128",
                       headers={"xi-api-key": _key()}, json=p, timeout=120)
        if r.status_code != 200:
            raise RuntimeError(f"ElevenLabs {r.status_code}: {r.text[:150]}")
        f.write_bytes(r.content)


def separate(job: Path) -> Path:
    out = job / "sep" / "htdemucs" / "a44" / "no_vocals.wav"
    if out.exists():
        return out
    sh("ffmpeg", "-v", "error", "-y", "-i", job / "src.mp4", "-vn", "-ar", "44100", "-ac", "2", job / "a44.wav")
    sh(SEPVENV, "-m", "demucs", "--two-stems=vocals", "-n", "htdemucs", "-d", "mps", "-o", job / "sep", job / "a44.wav")
    return out


def schedule(job: Path, B: list[dict], total: float, cut: tuple[float, float] | None) -> list[tuple]:
    """Разложить фразы по времени: старт чуть раньше оригинала, темп ≤1.3, без наложений."""
    (job / "trim").mkdir(exist_ok=True)
    (job / "fit").mkdir(exist_ok=True)
    live = [b for b in B if b.get("uz")]
    for b in live:
        t = job / "trim" / f"b{b['id']:03d}.wav"
        sh("ffmpeg", "-v", "error", "-y", "-i", job / "tts" / f"b{b['id']:03d}.mp3", "-af",
           "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
           "silenceremove=start_periods=1:start_threshold=-50dB,areverse", "-ar", "44100", "-ac", "1", t)
        b["d"] = dur(t)
    plan, prev = [], 0.0
    for i, b in enumerate(live):
        t = max(b["s"] - 0.25, prev + 0.12)
        if cut and cut[0] <= t < cut[1]:
            t = cut[1] + 0.03
        nxt = live[i + 1]["s"] if i + 1 < len(live) else total
        lim = (nxt + 0.5) if i + 1 < len(live) else total - 0.1
        if cut and t < cut[0] < lim:
            lim = cut[0]
        k = min(max(1.0, b["d"] / max(lim - 0.12 - t, 0.3)), MAX_TEMPO)
        f = job / "fit" / f"b{b['id']:03d}.wav"
        sh("ffmpeg", "-v", "error", "-y", "-i", job / "trim" / f"b{b['id']:03d}.wav", "-af", f"atempo={k:.4f}",
           "-ar", "44100", "-ac", "1", f)
        prev = t + dur(f)
        plan.append((b["id"], t, k, f))
    return plan


def render(job: Path) -> None:
    try:
        B = load(job, "blocks.json")
        st = json.loads(PENDING.read_text()) if PENDING.exists() else {}
        cut = tuple(st["cut"]) if st.get("cut") else None
        need = sum(len(b.get("uz", "")) for b in B if b.get("uz") and not (job / "tts" / f"b{b['id']:03d}.mp3").exists())
        left = credits_left()
        if need > left:
            tell(f"Озвучка: на ElevenLabs осталось {left} знаков, а нужно {need}. Пополни тариф и скажи «да, озвучивай» ещё раз.")
            return
        tell(f"🎙 Озвучиваю ({need} знаков ElevenLabs) и отделяю музыку…")
        tts(job, B)
        bg = separate(job)
        total = dur(job / "src.mp4")
        plan = schedule(job, B, total, cut)
        import numpy as np
        import soundfile as sf
        sr = 44100
        v = np.zeros(int((total + 1) * sr), np.float32)
        for _, t, _, f in plan:
            x, _ = sf.read(str(f), dtype="float32")
            a = int(t * sr)
            v[a:a + len(x)] += x[:len(v) - a]
        sf.write(str(job / "voice_uz.wav"), v, sr)
        sh("ffmpeg", "-v", "error", "-y", "-i", job / "voice_uz.wav", "-i", bg, "-filter_complex",
           "[0:a]loudnorm=I=-16:TP=-1.5,aformat=channel_layouts=stereo[v];[1:a]volume=0.9[m];"
           "[v][m]amix=inputs=2:normalize=0:duration=longest,alimiter=limit=0.95[a]",
           "-map", "[a]", "-ar", "48000", job / "mix.wav")
        out = job / "uz_dub.mp4"
        if cut:
            a, b = cut
            fc = (f"[0:v]trim=0:{a},setpts=PTS-STARTPTS[v1];[0:v]trim={b},setpts=PTS-STARTPTS[v2];"
                  f"[v1][v2]concat=n=2:v=1:a=0[v];[1:a]atrim=0:{a},asetpts=PTS-STARTPTS[a1];"
                  f"[1:a]atrim={b},asetpts=PTS-STARTPTS[a2];[a1][a2]concat=n=2:v=0:a=1[a]")
            sh("ffmpeg", "-v", "error", "-y", "-i", job / "src.mp4", "-i", job / "mix.wav", "-filter_complex", fc,
               "-map", "[v]", "-map", "[a]", "-c:v", "hevc_videotoolbox", "-b:v", "16M", "-tag:v", "hvc1",
               "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out)
        else:
            sh("ffmpeg", "-v", "error", "-y", "-i", job / "src.mp4", "-i", job / "mix.wav", "-map", "0:v", "-map", "1:a",
               "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", out)
        p720 = job / "uz_dub_720p.mp4"
        sh("ffmpeg", "-v", "error", "-y", "-i", out, "-vf", "scale=-2:720", "-c:v", "libx264", "-crf", "23",
           "-preset", "veryfast", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", p720)
        phone = job / "uz_dub_phone.mp4"
        kbps = min(2500, max(400, int(40 * 8 * 1024 / max(dur(out), 1)) - 100))     # ≤ ~42 МБ для Telegram-бота
        sh("ffmpeg", "-v", "error", "-y", "-i", out, "-vf", "scale=-2:720", "-c:v", "libx264", "-b:v", f"{kbps}k",
           "-maxrate", f"{kbps}k", "-bufsize", f"{2 * kbps}k", "-preset", "medium", "-c:a", "aac", "-b:a", "96k",
           "-movflags", "+faststart", phone)
        fast = [b for b in plan if b[2] > 1.2]
        PENDING.unlink(missing_ok=True)
        tell(f"✅ Узбекская озвучка готова. Папка: {job}\nПолное качество: {out.name}, 720p: {p720.name}."
             + (f"\nУскорено больше 1.2× фраз: {len(fast)}." if fast else ""), [str(phone)])
    except Exception as e:  # noqa: BLE001
        tell(f"Озвучка сломалась на сборке: {str(e)[:200]}")
        raise


# ---------------- команды Альтрона ----------------
def _spawn(stage: str, job: Path) -> None:
    logf = open(job / f"{stage}.log", "a")
    subprocess.Popen([str(PY), str(Path(__file__)), stage, str(job)], stdout=logf, stderr=subprocess.STDOUT,
                     cwd=str(ROOT), start_new_session=True)


def _busy() -> bool:
    try:
        return bool(re.search(r"(?m)^\S*python\S* \S*uz_dub\.py (prepare|render) ", sh("ps", "-axo", "command")))
    except Exception:  # noqa: BLE001
        return False


def _latest_video() -> Path | None:
    vids = [p for d in (Path.home() / "Downloads", Path.home() / "Desktop", Path.home() / "Movies") if d.exists()
            for p in d.iterdir() if p.suffix.lower() in VIDEO_EXT]
    return max(vids, key=lambda p: p.stat().st_mtime) if vids else None


def start(src: Path) -> str:
    if not src.is_file():
        return f"Не нашёл видео: {src}"
    if _busy():
        return "Уже озвучиваю другое видео — дождись, пожалуйста."
    if shutil.disk_usage(Path.home()).free < 3 * src.stat().st_size + 3 * 2**30:
        return "Мало места на диске для озвучки. Освободи хотя бы несколько ГБ."
    job = WORK / time.strftime("%Y%m%d-%H%M%S")
    job.mkdir(parents=True)
    ext = src.suffix.lower()
    if ext == ".mp4":
        shutil.copy2(src, job / "src.mp4")
    else:
        sh("ffmpeg", "-v", "error", "-y", "-i", src, "-c", "copy", job / "src.mp4")
    PENDING.write_text(json.dumps({"job": str(job), "stage": "prepare", "src": str(src), "t": time.time()},
                                  ensure_ascii=False))
    _spawn("prepare", job)
    return (f"Взял видео «{src.name}», оригинал не трогаю. Распознаю и перевожу на узбекский — "
            "пришлю текст на проверку (обычно 5–10 минут). Озвучу только после твоего «да».")


def command(text: str, state: dict) -> str | None:
    low = text.lower().strip(" .!?")
    try:   # 21.12 hunt-b: битый файл ожидания ронял КАЖДУЮ фразу (uz_dub.command зовётся на всё)
        st = json.loads(PENDING.read_text()) if PENDING.exists() else None
    except (OSError, ValueError):
        st = None
    if TRIG.search(low) or (st and re.search(r"озвучк|ovoz", low)):
        if re.search(r"(как|статус|где).{0,10}озвучк", low) and st:
            return f"Озвучка: этап «{st.get('stage')}», папка {st.get('job')}."
        if re.search(r"отмен\w* озвучк|stop ovoz", low) and st:
            PENDING.unlink(missing_ok=True)
            return "Озвучку отменил. Файлы остались в папке."
        if TRIG.search(low):
            m = PATH_IN.search(text)
            src = Path(os.path.expanduser(m.group(1))) if m else (_latest_video() if re.search(r"последн|oxirgi", low) else None)
            if not src:
                return ("Какое видео озвучить? Напиши путь (например ~/Downloads/video.mp4), "
                        "скажи «озвучь последнее видео на узбекском» или пришли видео до 20 МБ в Telegram с этой подписью. "
                        "Большое видео положи на Мак — Telegram-бот берёт только до 20 МБ.")
            return start(src)
    if not st or st.get("stage") != "review":
        return None
    job = Path(st.get("job") or "")
    if not (job / "blocks.json").exists():
        return None   # 21.12 hunt-b: папку задачи удалили — раньше FileNotFoundError на любую фразу
    fresh = time.time() - float(st.get("t") or 0) < 3 * 3600   # голое «да» — только пока перевод свежий (озвучка платная)
    if (re.fullmatch(r"(да,? )?(озвучивай|озвучь|ovozla)\w*|ha,? ovozla\w*|все слова корректн\w*", low)
            or (fresh and re.fullmatch(r"да|да,? всё верно", low))) and not state.get("pending"):
        st["stage"] = "render"
        PENDING.write_text(json.dumps(st, ensure_ascii=False))
        _spawn("render", job)
        return "Понял, текст одобрен. Озвучиваю голосом Davronbek и собираю видео — пришлю, когда будет готово."
    B = load(job, "blocks.json")
    m = re.fullmatch(r"правк\w* (\d+)\s*[:\-—]\s*(.+)", text.strip(), re.S | re.I)
    if m:
        b = next((x for x in B if x["id"] == int(m.group(1))), None)
        if not b:
            return "Нет такой фразы."
        b["uz"], b["edited"] = uz_norm(m.group(2)), time.time()
        save(job, "blocks.json", B)
        review_file(job, B, [])
        warn = f" Длинновато: {len(b['uz'])} знаков при норме {b['max']} — будет ускорено." if len(b["uz"]) > b["max"] * 1.15 else ""
        return f"Фраза {b['id']} исправлена.{warn} Ещё правки или «да, озвучивай»?"
    m = re.fullmatch(r"(убери|удали) (?:фразу )?(\d+)", low)
    if m:
        for b in B:
            if b["id"] == int(m.group(2)):
                b["uz"] = ""
        save(job, "blocks.json", B)
        review_file(job, B, [])
        return f"Фразу {m.group(2)} убрал (там будет только музыка). Ещё правки или «да, озвучивай»?"
    m = re.fullmatch(r"вырежи (\d+:\d+(?:\.\d+)?)\s*[-–—]\s*(\d+:\d+(?:\.\d+)?)", low)
    if m:
        a, b2 = ts(m.group(1)), ts(m.group(2))
        if not 0 <= a < b2:
            return "Не понял отрезок. Пример: «вырежи 0:35-0:39»."
        st["cut"] = [a, b2]
        PENDING.write_text(json.dumps(st, ensure_ascii=False))
        return f"Вырежу кусок {m.group(1)}–{m.group(2)} из видео. Ещё правки или «да, озвучивай»?"
    return None


# ---------------- самопроверка (без сети и кредитов) ----------------
def selftest() -> bool:
    ok = [uz_norm("o'tag'onlik ma'nosi") == "oʻtagʻonlik maʼnosi",
          bool(TRIG.search("озвучь на узбекском ~/Downloads/a.mp4")),
          bool(TRIG.search("ozvuchi na uzbekskom")),
          not TRIG.search("какая погода"),
          ts("1:05.5") == 65.5]
    S = [{"s": 0, "e": 2, "ru": "Раз.", "p": 1}, {"s": 2.5, "e": 4.5, "ru": "Два.", "p": 1}]
    B = blocks_of(S, 5.0)
    ok.append(len(B) == 2 and B[0]["w"] == 2.5 and B[1]["max"] == int(2.5 * CPS))
    return all(ok)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] in ("prepare", "render"):
        (prepare if sys.argv[1] == "prepare" else render)(Path(sys.argv[2]))
    elif sys.argv[1:] == ["selftest"]:
        print("ok" if selftest() else "FAIL")

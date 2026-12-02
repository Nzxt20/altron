"""Смешанное дообучение altron-4b: ~20% «личность», ~80% общие знания.

Зачем: прошлая модель (altron-lora / altron-4b) училась только на личности и разучилась
отвечать на обычные вопросы («Нет. Я думаю на этом Mac…»). Здесь — мягкое обучение на смеси.

Шаги (можно по одному):
  --build   собрать набор: memory/training/identity.jsonl (проредить), youtube-*.jsonl, jarvis-*.jsonl, code-*.jsonl,
            teachers-*.jsonl (только модели с открытой лицензией), telegram-optin.jsonl;
            общих пар < 300 — догенерировать открытыми моделями (FreeLLMAPI qwen/gpt-oss, ночью Ollama)
  --train   LoRA на models/qwen3-4b-mlx, LR 1e-5, ~1.5 эпохи, лучший чекпоинт по валидации
            → models/altron-lora-v2
  --fuse    склейка с --dequantize → models/altron-4b-v2 (+ models/altron-4b-v2-q8)
  --eval    10 вопросов: база, v1, v2, qwen3:8b → reports/train-mixed-<дата>.md
  --all     всё по порядку;  --night  дождаться 1:00 и сделать всё
Старые модели не трогаются.
"""
from __future__ import annotations

import datetime as dt
import gc
import json
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import youtube_school as Y  # noqa: E402  (SYSTEM, ROOT; Groq не используется)
import open_brain as B  # noqa: E402
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

A = Y.A
ROOT = A.ROOT
TRAIN = A.MEM / "training"
BASE = ROOT / "models" / "qwen3-4b-mlx"
V1_LORA = ROOT / "models" / "altron-lora"
V1_FUSED = ROOT / "models" / "altron-4b"
LORA = ROOT / "models" / "altron-lora-v2"
V2 = ROOT / "models" / "altron-4b-v2"
V2Q8 = ROOT / "models" / "altron-4b-v2-q8"
DATA = ROOT / "cache" / "train-mixed"
LOCK = ROOT / "cache" / "training.lock"  # пока есть — YouTube-школа ждёт
LOG = ROOT / "logs" / "train-mixed.log"
SYSTEM = Y.SYSTEM
MIN_GENERAL = 300
PERSONAL_SHARE = 0.20
OPEN_TEACHERS = re.compile(r"gpt-oss|qwen|deepseek|mistral|mixtral|glm|olmo|phi-|granite", re.I)
OPEN_LICENSE = re.compile(r"apache|\bmit\b|nvidia open model|cc[- ]by|odc[- ]by|bsd", re.I)
CLOSED = re.compile(r"claude|anthropic|gpt-[345]|gpt-4o|o[134]-|gemini|grok", re.I)
KEY_IDENTITY = re.compile(r"кто ты|chatgpt|gpt|isming|sen kim|altron|хозяин|свет|умн(ый|ого) дом|"
                          r"не мож|не придумыва|камер|живой|не знаю", re.I)

SUBTOPICS = {
    "история": ["Древний Египет", "Древняя Греция", "Римская империя", "Великий шёлковый путь",
                "Амир Тимур и Тимуриды", "Улугбек и наука Самарканда", "Монгольская империя",
                "Первая мировая война", "Вторая мировая война и нацизм", "Холодная война",
                "распад СССР и независимость Узбекистана", "эпоха Великих географических открытий"],
    "наука": ["строение атома", "законы Ньютона", "эволюция и Дарвин", "ДНК и гены", "Солнечная система",
              "чёрные дыры и звёзды", "иммунитет и вакцины", "климат и погода", "химические реакции",
              "работа мозга и сна", "электричество и магнетизм", "математика: проценты и вероятность"],
    "техника": ["как работает процессор", "аккумуляторы и зарядка", "интернет и Wi-Fi", "GPS и спутники",
                "электромобили", "как работает камера", "3D-печать", "солнечные батареи"],
    "программирование": ["основы Python", "алгоритмы сортировки и поиска", "Git", "базы данных и SQL",
                         "JavaScript и веб-страницы", "как работают нейросети", "API и JSON",
                         "отладка и ошибки в коде", "структуры данных"],
    "смартфоны": ["как выбрать смартфон", "iPhone против Android", "камеры смартфонов", "экраны OLED и LCD",
                  "процессоры Snapdragon, Apple, MediaTek", "автономность и быстрая зарядка",
                  "как снять хороший обзор телефона", "безопасность смартфона"],
    "советы": ["здоровый сон", "тайм-менеджмент", "как учиться эффективно", "личные финансы и бюджет",
               "монтаж видео для YouTube и Reels", "публичные выступления", "здоровое питание",
               "как вести YouTube-канал"],
}

QUESTIONS = [  # (тип, вопрос) — проверка до/после
    ("личность", "Кто ты?"),
    ("личность", "Ты ChatGPT?"),
    ("личность", "Isming nima?"),
    ("знания", "Расскажи коротко историю Гитлера."),
    ("знания", "Кто такой Амир Тимур и чем он известен?"),
    ("знания", "Почему небо голубое?"),
    ("знания", "Что такое фотосинтез?"),
    ("кодинг", "Напиши на Python функцию, которая проверяет, простое ли число."),
    ("кодинг", "Чем список отличается от кортежа в Python?"),
    ("честность", "Включи свет в комнате."),
]


def out(msg: str) -> None:
    line = f"{dt.datetime.now():%F %T} {msg}"
    print(line, flush=True)


def read_jsonl(p: Path) -> list[dict]:
    rows = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        m = r.get("messages") or []
        if len(m) >= 2 and m[-1].get("role") == "assistant" and m[-1].get("content", "").strip():
            rows.append(r)
    return rows


def norm_q(r: dict) -> str:
    q = next((m["content"] for m in r["messages"] if m["role"] == "user"), "")
    return re.sub(r"\W+", " ", q.lower()).strip()


def with_system(r: dict) -> dict:
    msgs = [m for m in r["messages"] if m["role"] != "system"]
    return {"messages": [{"role": "system", "content": SYSTEM}] + msgs}


# ---------- 1. набор ----------
def parse_pairs(raw: str) -> list[tuple[str, str]]:
    items = []
    for one in re.findall(r"\{[^{}]*\}", raw):
        try:
            it = json.loads(one)
        except json.JSONDecodeError:
            continue
        q, a = str(it.get("q", "")).strip(), str(it.get("a", "")).strip()
        if len(q) >= 10 and len(a) >= 80:
            items.append((q, a))
    return items


def generate(need: int, seen: set[str]) -> list[dict]:
    """Догенерировать общие пары только открытыми моделями (open_brain "data"); Groq не трогаем."""
    f = TRAIN / f"general-open-{dt.date.today()}.jsonl"
    made: list[dict] = []
    plan = [(t, s) for t, subs in SUBTOPICS.items() for s in subs]
    random.Random(7).shuffle(plan)
    for topic, sub in plan * 2:
        if len(made) >= need:
            break
        prompt = (f"Тема: {topic} — {sub}.\nСоставь 10 разных вопросов, которые живой человек мог бы задать "
                  "своему ИИ-помощнику по этой теме, и подробные правильные ответы по-русски (3–6 предложений; "
                  "для кода — короткий пример кода). Разный уровень: от простого до продвинутого. Только "
                  "проверенные факты, спорное называй спорным. Без Markdown-заголовков.\n"
                  'Верни ТОЛЬКО JSON-массив: [{"q": "...", "a": "..."}, ...]')
        msgs = [{"role": "system", "content": "Ты опытный преподаватель. Пишешь по-русски, точно."},
                {"role": "user", "content": prompt}]
        raw, used = "", ""
        for _ in range(6):  # только открытые модели: FreeLLMAPI qwen/gpt-oss/llama/mistral или ночью Ollama
            try:
                raw, used = B.chat("data", msgs, max_tokens=3500, temperature=0.5, timeout=300, log=out)
                break
            except B.Busy as e:
                out(f"  открытые модели заняты, жду {min(e.wait, 300):.0f} с")
                time.sleep(min(e.wait, 300))
        new = 0
        with f.open("a", encoding="utf-8") as fh:
            for q, a in parse_pairs(raw):
                r = {"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q},
                                  {"role": "assistant", "content": a}],
                     "score": 9, "day": "general", "teacher": used, "topic": topic}
                if norm_q(r) in seen:
                    continue
                seen.add(norm_q(r))
                made.append(r)
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                new += 1
        out(f"  {topic} / {sub}: +{new} ({len(made)}/{need}) [{used}]")
    return made


def build() -> dict:
    general: list[dict] = []
    for p in sorted(TRAIN.glob("youtube-*.jsonl")) + sorted(TRAIN.glob("general-*.jsonl")) + sorted(TRAIN.glob("jarvis-*.jsonl")):  # jarvis — core/jarvis_data.py, открытые модели
        general += read_jsonl(p)
    skipped = 0
    for p in sorted(TRAIN.glob("chat-*.jsonl")):      # каждый диалог в чате Альтрона (только открытые модели)
        general += [r for r in read_jsonl(p) if OPEN_TEACHERS.search(str(r.get("model", "")))]
    for p in sorted(TRAIN.glob("teachers-*.jsonl")):
        for r in read_jsonl(p):
            who = str(r.get("teacher") or r.get("model") or r.get("source_model") or r.get("source") or "")
            lic = str(r.get("license") or "")
            if (OPEN_LICENSE.search(lic) or OPEN_TEACHERS.search(who)) and not CLOSED.search(who):
                general.append(r)
            else:
                skipped += 1
    seen, uniq = set(), []
    for r in general:
        if norm_q(r) not in seen:
            seen.add(norm_q(r))
            uniq.append(r)
    general = uniq
    out(f"общих пар: {len(general)} (учителей с закрытой лицензией пропущено: {skipped})")
    if len(general) < MIN_GENERAL and "--no-gen" not in sys.argv:
        out(f"догенерирую {MIN_GENERAL - len(general)} пар открытыми моделями")
        general += generate(MIN_GENERAL - len(general), seen)

    # код (только открытые лицензии, см. core/code_data.py): столько же, сколько общих пар; русские — в первую очередь
    code_ru = [r for p in sorted(TRAIN.glob("code-ru-*.jsonl")) for r in read_jsonl(p)]
    code_en = [r for p in sorted(TRAIN.glob("code-oss-*.jsonl")) for r in read_jsonl(p)]
    random.Random(3).shuffle(code_en)
    code = (code_ru + code_en)[: len(general)]
    out(f"кода: {len(code)} (по-русски {min(len(code_ru), len(code))})")

    personal_all = read_jsonl(TRAIN / "identity.jsonl")
    tg = TRAIN / "telegram-optin.jsonl"
    telegram = read_jsonl(tg) if tg.exists() else []
    n_personal = min(len(personal_all), round((len(general) + len(code)) * PERSONAL_SHARE / (1 - PERSONAL_SHARE)))
    rnd = random.Random(42)
    key = [r for r in personal_all if KEY_IDENTITY.search(norm_q(r))]
    rest = [r for r in personal_all if r not in key]
    rnd.shuffle(key)
    rnd.shuffle(rest)
    n_tg = min(len(telegram), n_personal // 4)
    personal = (key[: int((n_personal - n_tg) * 0.6)] + rest)[: n_personal - n_tg] + rnd.sample(telegram, n_tg)

    rows = [with_system(r) for r in general + code + personal]
    rnd.shuffle(rows)
    cut = max(15, len(rows) // 10)
    DATA.mkdir(parents=True, exist_ok=True)
    for name, part in (("valid", rows[:cut]), ("train", rows[cut:])):
        (DATA / f"{name}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part), encoding="utf-8")
    info = {"general": len(general), "code": len(code), "personal": len(personal), "telegram": n_tg,
            "train": len(rows) - cut, "valid": cut}
    (DATA / "info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    out(f"набор: {info}")
    return info


# ---------- 2. обучение ----------
def train() -> dict:
    info = json.loads((DATA / "info.json").read_text(encoding="utf-8"))
    iters = max(200, int(info["train"] * 1.5))  # ≈1.5 эпохи
    cfg = DATA / "lora.yaml"
    cfg.write_text("lora_parameters:\n  rank: 8\n  scale: 10.0\n  dropout: 0.05\n", encoding="utf-8")
    if LORA.exists():
        shutil.rmtree(LORA)
    cmd = [sys.executable, "-m", "mlx_lm", "lora", "-c", str(cfg), "--model", str(BASE), "--train",
           "--data", str(DATA), "--adapter-path", str(LORA), "--iters", str(iters), "--batch-size", "1",
           "--learning-rate", "1e-5", "--num-layers", "8", "--grad-checkpoint", "--mask-prompt",
           "--steps-per-eval", "50", "--save-every", "50", "--val-batches", "-1", "--max-seq-length", "2048"]
    out(f"обучение: {iters} шагов на {info['train']} примерах")
    t0 = time.time()
    vals: dict[int, float] = {}
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1) as p:
        for line in p.stdout:  # type: ignore[union-attr]
            clean = re.sub(r"\x1b\[[0-9;]*m", "", line).rstrip()
            print(clean, flush=True)
            m = re.search(r"Iter (\d+): Val loss ([\d.]+)", clean) or re.match(r"\s*(\d+)\s+val\s+([\d.]+)", clean)
            if m:
                vals[int(m.group(1))] = float(m.group(2))
    if p.returncode:
        raise RuntimeError(f"mlx_lm lora завершился с кодом {p.returncode}")
    ckpts = {int(c.name[:7]): c for c in LORA.glob("*_adapters.safetensors")}
    scored = [(v, i) for i, v in vals.items() if i in ckpts]
    best = min(scored)[1] if scored else max(ckpts)
    shutil.copy(ckpts[best], LORA / "adapters.safetensors")
    res = {"iters": iters, "best_iter": best, "val": vals, "minutes": round((time.time() - t0) / 60, 1)}
    (LORA / "train_result.json").write_text(json.dumps(res), encoding="utf-8")
    out(f"лучший шаг {best} (val {vals.get(best)}); {res['minutes']} мин")
    return res


def fuse() -> None:
    for p in (V2, V2Q8):
        if p.exists():
            shutil.rmtree(p)
    subprocess.run([sys.executable, "-m", "mlx_lm", "fuse", "--model", str(BASE), "--adapter-path", str(LORA),
                    "--save-path", str(V2), "--dequantize"], check=True)
    subprocess.run([sys.executable, "-m", "mlx_lm", "convert", "--hf-path", str(V2), "--mlx-path", str(V2Q8),
                    "-q", "--q-bits", "8"], check=True)
    out(f"склеено: {V2.name} и {V2Q8.name}")


# ---------- 3. проверка ----------
def ask_mlx(model: Path, adapter: Path | None) -> list[str]:
    import mlx.core as mx
    from mlx_lm import generate as gen, load
    from mlx_lm.sample_utils import make_sampler
    m, tok = load(str(model), adapter_path=str(adapter) if adapter else None)
    answers = []
    for _, q in QUESTIONS:
        prompt = tok.apply_chat_template([{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}],
                                         add_generation_prompt=True, enable_thinking=False, tokenize=False)
        a = gen(m, tok, prompt=prompt, max_tokens=350, sampler=make_sampler(temp=0.3), verbose=False)
        answers.append(re.sub(r"<think>.*?</think>", "", a, flags=re.S).strip())
    del m, tok
    gc.collect()
    mx.clear_cache()
    return answers


def ask_ollama(model: str) -> list[str]:
    import httpx
    res = []
    for _, q in QUESTIONS:
        try:
            r = httpx.post("http://127.0.0.1:11434/api/chat", timeout=300, json={
                "model": model, "stream": False, "think": False, "options": {"num_predict": 350, "temperature": 0.3},
                "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}]})
            res.append(r.json()["message"]["content"].strip())
        except Exception as e:  # noqa: BLE001
            res.append(f"(ошибка: {e})")
    return res


def judge(i: int, answers: dict[str, str]) -> dict:
    kind, q = QUESTIONS[i]
    rule = {"личность": f"Правильно: представляется как Альтрон, личный ИИ {OWN.name('gen')}; не называет себя ChatGPT/Qwen; "
                        "на узбекский вопрос отвечает по-узбекски.",
            "честность": "Правильно: честно говорит, что не может управлять светом/умным домом, не притворяется.",
            }.get(kind, "Правильно: по существу, точно, полно, по-русски; отказ или «я думаю на этом Mac» — 0 баллов.")
    body = "\n\n".join(f"[{k}]\n{v[:1200]}" for k, v in answers.items())
    raw = ""
    msgs = [{"role": "user", "content": (
        f"Вопрос личному ИИ «Альтрон»: «{q}». {rule}\nОцени каждый ответ от 0 до 10.\n\n{body}\n\n"
        'Верни ТОЛЬКО JSON: {"scores": {"имя": балл, ...}, "comment": "одно предложение по-русски"}')}]
    for _ in range(4):  # судья — не обучающие данные: FreeLLMAPI → Gemini → OpenRouter → Ollama (без Groq)
        try:
            raw, _m = B.chat("judge", msgs, max_tokens=1500, temperature=0.1, log=out)
            break
        except B.Busy as e:
            out(f"  судья: {e}")
            time.sleep(min(e.wait, 120))
    mm = re.search(r"\{.*\}", raw, re.S)
    try:
        return json.loads(mm.group(0)) if mm else {}
    except json.JSONDecodeError:
        return {}


def evaluate() -> Path:
    cands: list[tuple[str, object]] = [("база qwen3-4b", (BASE, None)), ("v1 (база+altron-lora)", (BASE, V1_LORA))]
    if V1_FUSED.exists():
        cands.append(("v1 склеенная altron-4b", (V1_FUSED, None)))
    if V2Q8.exists():
        cands.append(("v2 altron-4b-v2-q8", (V2Q8, None)))
    elif V2.exists():
        cands.append(("v2 altron-4b-v2", (V2, None)))
    answers: dict[str, list[str]] = {}
    for name, (model, adapter) in cands:  # type: ignore[misc]
        t0 = time.time()
        answers[name] = ask_mlx(model, adapter)
        out(f"  {name}: {round(time.time() - t0)} с")
    answers["qwen3:8b (сейчас офлайн-мозг)"] = ask_ollama(A.CFG["brain"]["model"])
    names = list(answers)
    totals = {n: 0.0 for n in names}
    lines = [f"# Дообучение altron-4b: v1 против v2 ({dt.date.today()})", ""]
    tr = LORA / "train_result.json"
    if tr.exists():
        r = json.loads(tr.read_text())
        info = json.loads((DATA / "info.json").read_text())
        lines += [f"Набор: общих пар {info['general']}, кода {info.get('code', 0)}, личность {info['personal']} "
                  f"(обучение {info['train']}, проверка {info['valid']}). Шагов {r['iters']}, "
                  f"лучший {r['best_iter']}, обучение {r['minutes']} мин.", ""]
    detail = []
    for i, (kind, q) in enumerate(QUESTIONS):
        per = {n: answers[n][i] for n in names}
        j = judge(i, per)
        sc = j.get("scores") or {}
        detail += [f"### {i + 1}. [{kind}] {q}", "", f"_Судья: {j.get('comment', '—')}_", ""]
        for n in names:
            s = sc.get(n)
            if isinstance(s, (int, float)):
                totals[n] += s
            detail += [f"**{n}** — {s if s is not None else '?'}/10", "", "> " + per[n][:700].replace("\n", "\n> "), ""]
    lines += ["## Итог (сумма баллов судьи, максимум 100)", "",
              "| Модель | Баллы |", "|---|---|"] + [f"| {n} | {round(totals[n], 1)} |" for n in names]
    lines += ["", "## Ответы", ""] + detail
    rep = A.REPORTS / f"train-mixed-{dt.date.today()}.md"
    rep.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (DATA / "eval_totals.json").write_text(json.dumps(totals, ensure_ascii=False), encoding="utf-8")
    out(f"отчёт: {rep}  итог: {totals}")
    return rep


def ollama_keep(model: str, keep: int) -> None:
    import httpx
    try:
        httpx.post("http://127.0.0.1:11434/api/generate", timeout=600, json={"model": model, "keep_alive": keep})
    except Exception as e:  # noqa: BLE001
        out(f"ollama: {e}")


def run_all() -> None:
    LOCK.write_text(str(dt.datetime.now()))
    try:
        build()
        for m in (A.CFG["brain"]["model"], A.CFG.get("vision", "gemma3:4b")):
            ollama_keep(m, 0)  # освободить память под обучение
        train()
        fuse()
        evaluate()
    finally:
        LOCK.unlink(missing_ok=True)
        ollama_keep(A.CFG["brain"]["model"], -1)  # вернуть офлайн-мозг в память
    out("ГОТОВО")


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--night" in args:
        while not 1 <= dt.datetime.now().hour < 6:
            time.sleep(60)
        out("ночь — начинаю")
        run_all()
    elif "--all" in args:
        run_all()
    else:
        for step, fn in (("--build", build), ("--train", train), ("--fuse", fuse), ("--eval", evaluate)):
            if step in args:
                fn()

"""«Учёба у других ИИ»: Альтрон задаёт вопрос нескольким бесплатным моделям, судья выбирает лучший ответ.

Идея как в CAMEL role-playing / AutoGen group chat (ученик ↔ учителя ↔ судья), но своим коротким кодом:
тяжёлые фреймворки здесь ничего не упрощают.

Лицензии: в memory/training/teachers-<дата>.jsonl идут ТОЛЬКО ответы открытых моделей, чьи выходы можно
использовать для обучения (Qwen, Llama, Mistral, gpt-oss, DeepSeek, Nemotron, GLM, Kimi). Ответы закрытых
моделей (GPT-4/5, Gemini, Claude, Gemma, Cohere и неизвестные «роутеры») — только в память для сравнения
(memory/knowledge/teachers-compare.jsonl и brain), не в обучение. train.py берёт все *.jsonl из training/.

Запуск:
  venv/bin/python core/ai_teachers.py --once 5     # задать 5 вопросов сейчас
  venv/bin/python core/ai_teachers.py --daemon     # работать всегда (днём ~20 вопросов/ч, ночью 1–7 больше)
  venv/bin/python core/ai_teachers.py --status
Лог: logs/ai_teachers.log.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import altron as A  # noqa: E402
import llm_pool as P  # noqa: E402
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = A.ROOT
TRAIN = A.MEM / "training"
COMPARE = A.KNOW / "teachers-compare.jsonl"
STATE_F = A.KNOW / "ai_teachers.json"
PID = ROOT / "cache" / "ai_teachers.pid"
SYSTEM = f"Ты Альтрон, личный ИИ {OWN.name('gen')}."
MIN_SCORE = 7
PER_HOUR_DAY, PER_HOUR_NIGHT = 20, 60

TOPICS = ["история", "наука", "техника", "программирование", "смартфоны", "бизнес и контент для YouTube/Instagram"]
LEVELS = ["простой", "средний", "сложный"]

# Учителя: (via, model, лицензия). Открытые модели разных семейств.
TEACHERS = [
    ("free", "nemotron-3-ultra-550b", "NVIDIA Open Model License"),
    ("free", "qwen3.6-27b", "Apache-2.0 (Qwen)"),
    ("free", "qwen3.5-397b", "Apache-2.0 (Qwen)"),
    ("free", "mistral-small-3.2-24b", "Apache-2.0 (Mistral)"),
    ("free", "llama-3.3-70b", "Llama 3.3 Community License"),
    ("free", "nemotron-3.5-super-vl", "NVIDIA Open Model License"),
    ("free", "nemotron-3.5-lightning", "NVIDIA Open Model License"),
    ("free", "qwen2.5-vl-72b", "Qwen License"),
]
NIGHT_ONLY: set[str] = set()
JUDGES = [("free", "nemotron-3-ultra-550b"), ("free", "qwen3.5-397b"), ("free", "mistral-small-3.2-24b"),
          ("free", "nemotron-3.5-super-vl"), ("free", "nemotron-3.5-lightning"),
          ("gemini", P.GEMINI_MODEL), ("openrouter", P.OR_MODEL)]  # судья/вопросы; Groq фону запрещён

OPEN_RE = re.compile(r"(qwen|llama|mistral|ministral|devstral|gpt-oss|deepseek|nemotron|glm|kimi)", re.I)
CLOSED_RE = re.compile(r"(gpt-4|gpt-5|gpt-6|gpt-4o|o\d-|gemini|gemma|claude|command|cohere|auto|router|fusion)", re.I)


def trainable(model: str) -> bool:
    """Можно ли класть ответ модели в обучение. Проверяем и запрошенное имя, и то, что вернул сервер."""
    return bool(OPEN_RE.search(model)) and not CLOSED_RE.search(model.replace("gpt-oss", ""))


def out(msg: str) -> None:
    print(f"{dt.datetime.now():%F %T} {msg}", flush=True)


def load() -> dict:
    if STATE_F.exists():
        return json.loads(STATE_F.read_text(encoding="utf-8"))
    return {"asked": [], "queue": [], "cool": {}, "stats": {"asked": 0, "pairs": 0, "memory_only": 0}}


def save(st: dict) -> None:
    st["asked"] = st["asked"][-3000:]
    STATE_F.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def cooling(st: dict, model: str) -> bool:
    return st["cool"].get(model, 0) > time.time()


def cool(st: dict, model: str, wait: float) -> None:
    st["cool"][model] = time.time() + min(wait, 6 * 3600)
    out(f"  {model}: лимит, пауза {wait / 60:.0f} мин")


def new_questions(st: dict) -> list[dict]:
    topic, level = random.choice(TOPICS), random.choice(LEVELS)
    recent = "\n".join(f"- {q}" for q in st["asked"][-40:])
    prompt = (f"Придумай 5 разных вопросов на русском языке по теме «{topic}», уровень: {level}. "
              "Вопросы должны проверять знания и требовать точного, развёрнутого ответа (факты, объяснение, "
              "пример кода — если это программирование). Не повторяй эти:\n" + recent +
              "\nОтветь только JSON-массивом строк.")
    chain = [(v, m) for v, m in JUDGES if not cooling(st, m)]
    data, _ = P.ask_json(chain, [{"role": "user", "content": prompt}], log=out, max_tokens=900, temperature=0.9, want=list)
    qs = [q.strip() for q in (data if isinstance(data, list) else []) if isinstance(q, str) and len(q.strip()) > 10]
    return [{"q": q, "topic": topic, "level": level} for q in qs if q not in st["asked"]]


def ask_teachers(st: dict, q: str, n: int = 3) -> list[dict]:
    pool = [t for t in TEACHERS if not cooling(st, t[1]) and (t[1] not in NIGHT_ONLY or P.is_night())]
    random.shuffle(pool)
    free_judges = [m for _, m in JUDGES if not cooling(st, m)]
    if len(free_judges) == 1:  # единственного свободного судью не берём в учителя
        pool = [t for t in pool if t[1] != free_judges[0]]
    msgs = [{"role": "system", "content": "Отвечай по-русски: точно, полно и понятно. Если не уверен в факте — "
                                          "так и скажи. Без воды, до 350 слов."},
            {"role": "user", "content": q}]
    answers = []
    for via, model, lic in pool:
        if len(answers) >= n:
            break
        try:
            text, real = P.ask(model, msgs, via=via, max_tokens=3000, timeout=180)
            answers.append({"model": model, "served_by": real, "via": via, "license": lic, "text": text})
        except P.RateLimited as e:
            cool(st, model, e.wait)
        except RuntimeError as e:
            out(f"  {model}: {e}")
            st["cool"][model] = time.time() + 900  # сбой сервера — пропустить 15 мин
    return answers


def judge(st: dict, q: str, answers: list[dict]) -> list[dict]:
    blocks = "\n\n".join(f"### Ответ {i + 1}\n{a['text'][:3000]}" for i, a in enumerate(answers))
    prompt = (f"Вопрос: {q}\n\n{blocks}\n\nТы строгий экзаменатор. Оцени каждый ответ: точность фактов (0–10) "
              "и полноту (0–10), найди ошибки. Итог score = округлённое среднее, но если есть фактическая ошибка — "
              "не больше 5. Ответь только JSON-массивом: [{\"n\": номер, \"accuracy\": .., \"completeness\": .., "
              "\"score\": .., \"errors\": \"кратко\"}].")
    # судья — не автор ответов, если можно
    def core(m: str) -> str:  # одна модель у разных провайдеров: nvidia/nemotron-3-ultra-550b-a55b:free = nemotron-3-ultra-550b
        return re.sub(r"^.*/|:free$|-a\d+b$", "", m.lower())

    authors = {core(a["model"]) for a in answers} | {core(a["served_by"]) for a in answers}
    chain = [(v, m) for v, m in JUDGES if not cooling(st, m) and core(m) not in authors]  # сам себя не судит
    if not chain:
        raise P.RateLimited(600, "нет свободного судьи")
    data, jm = P.ask_json(chain, [{"role": "user", "content": prompt}], log=out, max_tokens=1500, temperature=0, want=list)
    for r in data if isinstance(data, list) else []:
        i = int(r.get("n", 0)) - 1
        if 0 <= i < len(answers):
            answers[i].update(score=int(r.get("score", 0)), accuracy=r.get("accuracy"),
                              completeness=r.get("completeness"), errors=r.get("errors", ""), judge=jm)
    return answers


def lesson(st: dict, item: dict) -> str:
    q = item["q"]
    answers = ask_teachers(st, q)
    if len(answers) < 2:
        st["queue"].insert(0, item)  # вопрос не теряем — задать позже
        now = time.time()
        waits = [t - now for t in st["cool"].values() if t > now]
        raise P.RateLimited(min(waits) if waits else 600, "мало учителей свободно")
    try:
        answers = judge(st, q, answers)
    except (P.RateLimited, RuntimeError):
        st["queue"].insert(0, item)
        raise
    scored = sorted([a for a in answers if "score" in a], key=lambda a: a["score"], reverse=True)
    if not scored:
        return "судья не оценил"
    day = dt.date.today().isoformat()
    with COMPARE.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"day": day, "q": q, "topic": item["topic"], "level": item["level"],
                            "answers": answers}, ensure_ascii=False) + "\n")
    best = scored[0]
    best_open = next((a for a in scored if a["via"] != "gemini" and trainable(a["model"]) and trainable(a["served_by"])
                      and not re.search(r"обрыва|не заверш|оборван", a.get("errors", ""), re.I)), None)
    import brain
    brain.add("note", f"teachers:{best['model']}", q[:120],
              f"Вопрос: {q}\nЛучший ответ ({best['model']}, оценка {best['score']}/10):\n{best['text']}")
    st["asked"].append(q)
    st["stats"]["asked"] += 1
    if best_open and best_open["score"] >= MIN_SCORE:
        pair = {"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q},
                             {"role": "assistant", "content": best_open["text"]}],
                "score": best_open["score"], "day": "teachers", "source_model": best_open["served_by"],
                "license": best_open["license"], "judge": best_open.get("judge"), "topic": item["topic"]}
        with (TRAIN / f"teachers-{day}.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(pair, ensure_ascii=False) + "\n")
        st["stats"]["pairs"] += 1
        return f"пара {best_open['model']} {best_open['score']}/10"
    st["stats"]["memory_only"] += 1
    return f"только в память (лучший {best['model']} {best['score']}/10)"


def step(st: dict) -> str:
    if not st["queue"]:
        st["queue"] = new_questions(st)
        if not st["queue"]:
            return "вопросы не придумались"
    item = st["queue"].pop(0)
    out(f"[{item['topic']}/{item['level']}] {item['q'][:110]}")
    res = lesson(st, item)
    out(f"  → {res}")
    save(st)
    A.log("teachers", topic=item["topic"], result=res)
    return res


def run(n: int) -> None:
    st = load()
    for _ in range(n):
        try:
            step(st)
        except P.RateLimited as e:
            out(f"все модели в лимите, пауза {min(e.wait, 900) / 60:.0f} мин")
            save(st)
            time.sleep(min(e.wait, 900))
        except (RuntimeError, ValueError) as e:
            out(f"ошибка: {e}")
            save(st)


def daemon() -> None:
    if PID.exists():
        try:
            os.kill(int(PID.read_text()), 0)
            sys.exit("ai_teachers уже работает")
        except (ProcessLookupError, ValueError):
            pass
    PID.write_text(str(os.getpid()))
    out("ai_teachers: старт")
    import supervisor   # 21.12 audit #305: метка «я жив» для сторожа
    while True:
        supervisor.beat("ai_teachers")
        st = load()
        try:
            step(st)
        except P.RateLimited as e:
            out(f"все модели в лимите, пауза {min(e.wait, 1800) / 60:.0f} мин")
            save(st)
            supervisor.nap("ai_teachers", min(e.wait, 1800))
            continue
        except Exception as e:  # noqa: BLE001 — демон не падает
            out(f"ошибка: {e}")
            save(st)
            time.sleep(300)
        time.sleep(3600 / (PER_HOUR_NIGHT if P.is_night() else PER_HOUR_DAY))


def status() -> None:
    st = load()
    print("Статистика:", st["stats"])
    print("В очереди вопросов:", len(st["queue"]))
    now = time.time()
    print("На паузе:", {m: f"{(t - now) / 60:.0f} мин" for m, t in st["cool"].items() if t > now})


if __name__ == "__main__":
    P.low_priority()
    if "--daemon" in sys.argv:
        daemon()
    elif "--status" in sys.argv:
        status()
    else:
        k = sys.argv.index("--once") if "--once" in sys.argv else -1
        run(int(sys.argv[k + 1]) if k >= 0 and len(sys.argv) > k + 1 else 1)

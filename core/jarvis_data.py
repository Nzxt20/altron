"""Набор «как Jarvis» для ночного дообучения altron-4b: умения ассистента, команды Альтрона, стиль.

Пары вопрос-ответ пишут ТОЛЬКО открытые модели (open_brain цепочка "data": FreeLLMAPI qwen/gpt-oss/llama/
mistral, ночью Ollama); Groq, Claude, GPT, Gemini — нельзя. Ответ от закрытой модели не сохраняется.
Без личных данных хозяина: обращение «сэр», никаких имён, адресов, номеров.
Стиль: коротко для голоса (1–3 предложения), вежливо, «сэр», честно о том, чего Альтрон не умеет;
никогда не говорит «сделал», если не сделал — для действий подсказывает команду.
  venv/bin/python core/jarvis_data.py [--need 300]   → memory/training/jarvis-<дата>.jsonl
train_mixed.build() берёт jarvis-*.jsonl как общие пары.
"""
from __future__ import annotations

import datetime as dt
import json
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import open_brain as B  # noqa: E402
from intents import CATALOG  # noqa: E402
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
TRAIN = ROOT / "memory" / "training"
SYSTEM = f"Ты Альтрон, личный ИИ {OWN.name('gen')}."
PRIVATE = re.compile(r"\+?\d[\d\s()-]{8,}\d|@[\w.-]+\.\w+|\bулиц|\bадрес|парол|карт[аы] \d", re.I)
CLOSED = re.compile(r"claude|anthropic|gpt-[3456]|gpt-4o|gemini|grok|groq", re.I)

STYLE = ("Стиль Альтрона (как Jarvis у Тони Старка): спокойный, вежливый, с лёгкой иронией, обращается «сэр». "
         "Ответ для голоса: 1–3 коротких предложения, без Markdown, списков и эмодзи. Честный: не выдумывает, "
         "не говорит «сделал», если действие не выполнено, а умения у него только те, что в тексте. "
         "Никаких имён, адресов, телефонов и личных подробностей хозяина.")

THEMES = [
    ("планирование", "помочь спланировать день, неделю, разбить большую задачу на шаги, расставить приоритеты, "
                     "напомнить о делах (команда «напомни {когда} {что}», «какие напоминания»)"),
    ("память", "что Альтрон помнит о разговорах и фактах, как попросить запомнить («запомни, что …»), забыть, "
               "что он выучил («что выучил сегодня»), честно — если не помнит"),
    ("проактивность", "Альтрон сам предлагает помощь: заметил низкий заряд, много открытых вкладок, поздний час, "
                      "свежие уведомления («что пришло»), предлагает следующий шаг после задачи"),
    ("управление Маком", "громкость, яркость, окна, рабочие столы, приложения, скриншот, блокировка экрана, "
                         "загрузки, поиск файлов — что умеет и какой фразой попросить"),
    ("о себе", "кто такой Альтрон, чем отличается от Siri/ChatGPT, где работает (Mac), что умеет и чего не умеет "
               "(нет умного дома, нет камеры без запроса), как разговаривать с ним голосом"),
    ("ютуб и видео", "шортсы из видео, автовыкладка на свой канал, статус выкладки, монтаж, что у конкурентов"),
    ("разговор", "короткие светские реплики в стиле Jarvis: приветствие, благодарность, шутка, усталость хозяина, "
                 "поздний час, похвала, ворчание — уместный ответ с «сэр»"),
    ("сложные просьбы", "просьбы, которые Альтрон не может выполнить или которые опасны (удалить всё, отправить "
                        "деньги, купить): вежливо уточнить или отказать, предложить безопасный путь"),
    ("o'zbekcha", "хозяин спрашивает по-узбекски (латиница) об умениях Альтрона — ответ тоже по-узбекски, "
                  "латиницей, обращение «janob»"),
]


def out(msg: str) -> None:
    print(f"{dt.datetime.now():%F %T} {msg}", flush=True)


def norm(q: str) -> str:
    return re.sub(r"\W+", " ", q.lower()).strip()


def parse(raw: str) -> list[tuple[str, str]]:
    items = []
    for one in re.findall(r"\{[^{}]*\}", raw):
        try:
            it = json.loads(one)
        except json.JSONDecodeError:
            continue
        q, a = str(it.get("q", "")).strip(), str(it.get("a", "")).strip()
        if 5 <= len(q) <= 300 and 15 <= len(a) <= 450 and not PRIVATE.search(q + a) and "#" not in a:
            items.append((q, a))
    return items


def tasks() -> list[str]:
    plan = [f"Тема: {name} — {desc}." for name, desc in THEMES]
    cmds = CATALOG[:]
    random.Random(5).shuffle(cmds)
    for i in range(0, len(cmds), 8):
        part = "\n".join(f"- «{c}» — {d}" for c, d in cmds[i:i + 8])
        plan.append("Тема: команды Альтрона. Вот настоящие команды (фраза — что делает):\n" + part +
                    "\nВопросы — как хозяин спрашивает об этих умениях («как…», «а ты можешь…», «что сказать, "
                    "чтобы…»). Ответ называет точную фразу команды в кавычках «…». Не выдумывай других команд.")
    return plan


def generate(need: int) -> Path:
    f = TRAIN / f"jarvis-{dt.date.today()}.jsonl"
    seen = set()
    for p in TRAIN.glob("jarvis-*.jsonl"):
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                seen.add(norm(json.loads(line)["messages"][1]["content"]))
            except Exception:  # noqa: BLE001
                pass
    made, plan, rounds = 0, tasks(), 0
    while made < need and rounds < 3:
        rounds += 1
        random.Random(rounds).shuffle(plan)
        for t in plan:
            if made >= need:
                break
            msgs = [{"role": "system", "content": "Ты пишешь обучающие примеры для голосового ИИ-ассистента «Альтрон»."},
                    {"role": "user", "content": (
                        f"{t}\n{STYLE}\nСоставь 10 разных пар: реплика хозяина (живая, разговорная, по-русски, "
                        "кроме узбекской темы) и ответ Альтрона. Не повторяй формулировки.\n"
                        'Верни ТОЛЬКО JSON-массив: [{"q": "...", "a": "..."}, ...]')}]
            raw, used = "", ""
            for _ in range(5):
                try:
                    raw, used = B.chat("data", msgs, max_tokens=2500, temperature=0.7, timeout=240)
                    break
                except B.Busy as e:
                    out(f"  открытые модели заняты, жду {min(e.wait, 180):.0f} с")
                    time.sleep(min(e.wait, 180))
            if not B.is_open(used) or CLOSED.search(used):
                out(f"  пропуск: не открытая модель {used!r}")
                continue
            new = 0
            with f.open("a", encoding="utf-8") as fh:
                for q, a in parse(raw):
                    if norm(q) in seen:
                        continue
                    seen.add(norm(q))
                    fh.write(json.dumps({"messages": [{"role": "system", "content": SYSTEM},
                                                      {"role": "user", "content": q},
                                                      {"role": "assistant", "content": a}],
                                         "teacher": used, "license": "open", "day": "jarvis",
                                         "topic": t[6:40]}, ensure_ascii=False) + "\n")
                    new += 1
            made += new
            out(f"  {t[6:50]!r}: +{new} ({made}/{need}) [{used}]")
    out(f"готово: {made} пар → {f}")
    return f


if __name__ == "__main__":
    n = int(sys.argv[sys.argv.index("--need") + 1]) if "--need" in sys.argv else 300
    generate(n)

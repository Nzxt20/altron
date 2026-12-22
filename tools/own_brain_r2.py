"""Свой мозг altron-14b — второй круг (21.12.2026): логика, критика, творчество, узбекский, вопросы хозяина.

Данные — ТОЛЬКО открытые: наборы с лицензиями MIT/Apache/CC-BY (LICENSES ниже) + ответы локальной открытой
qwen3:14b (Apache-2.0), проверенные по правильному ответу набора или самосогласованием. Ответы Claude, Gemini,
GPT, Grok в обучение не идут никогда (условия сервисов). Стенды (tools/logic_bench.py, общий 232) исключены.

  venv/bin/python tools/own_brain_r2.py fetch            скачать наборы (≈25 МБ: GSM8K, BIG-bench, TruthfulQA, Tatoeba) → cache/own-brain/open/
  venv/bin/python tools/own_brain_r2.py teach [минут]    учитель решает задачи по-русски, берём только верные
  venv/bin/python tools/own_brain_r2.py mine [минут]     вопросы хозяина из memory/dialogs → 3 ответа → согласие
  venv/bin/python tools/own_brain_r2.py build            набор → cache/own-brain/data2/
  venv/bin/python tools/own_brain_r2.py night [07:30]    ждёт родную зарядку → обучение → замеры → решение
"""
from __future__ import annotations

import bz2
import json
import random
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "core")]
import own_brain as OB          # noqa: E402
import own_brain_data as D      # noqa: E402
import logic_bench as LB        # noqa: E402

W = ROOT / "cache" / "own-brain"
OPEN = W / "open"
DATA2 = W / "data2"
URL = OB.MINE                    # свой Ollama :11436 (учитель и судья — qwen3:14b)
TEACHER = "qwen3:14b"
NEW = "altron-14b-r2"

LICENSES = {
    "gsm8k": ("GSM8K train (openai/grade-school-math)", "MIT", "https://github.com/openai/grade-school-math"),
    "bigbench": ("BIG-bench, задачи из BB_TASKS (google/BIG-bench)", "Apache-2.0", "https://github.com/google/BIG-bench"),
    "truthfulqa": ("TruthfulQA (sylinrl/TruthfulQA)", "Apache-2.0", "https://github.com/sylinrl/TruthfulQA"),
    "tatoeba": ("Tatoeba uzb↔rus", "CC-BY 2.0 FR", "https://downloads.tatoeba.org/exports/per_language/uzb/"),
    "knowledge": ("cache/own-brain/knowledge.jsonl: пары из ru.wikipedia (CC-BY-SA) учителем qwen3", "CC-BY-SA 4.0 + Apache-2.0", ""),
    "owner": ("вопросы хозяина из memory/dialogs, ответы qwen3:14b, самосогласование", "свои данные + Apache-2.0", ""),
    "teacher": ("ответы локальной qwen3:14b", "Apache-2.0", "https://huggingface.co/Qwen/Qwen3-14B"),
}
BB_TASKS = {   # задача BIG-bench → сколько взять
    "logical_deduction": 250, "logical_fallacy_detection": 200, "strategyqa": 250, "riddle_sense": 150,
    "date_understanding": 120, "causal_judgment": 120, "misconceptions_russian": 60, "epistemic_reasoning": 120,
    "physical_intuition": 60, "crass_ai": 40, "navigate": 100, "formal_fallacies_syllogisms_negation": 120,
    "analogical_similarity": 60, "temporal_sequences": 80, "penguins_in_a_table": 40, "reasoning_about_colored_objects": 100,
}
# темы стенда логики — такие вопросы TruthfulQA/BIG-bench в обучение не берём (честный стенд)
BENCH_TOPICS = re.compile(r"10\s?%|ten percent|brain|einstein|great wall|black box|napoleon|waterloo|moses|ark\b|vaccin|autism|"
                          r"flat earth|earth is flat|swan|surgeon|wolf|goat|cabbage|lily|lilies|bat and a ball|snail|barometer|"
                          r"rope|toast|9 dots|nine dots|survivor|ice cream|drown|coin|heads|monty", re.I)


def log(m: str) -> None:
    OB.out(m)


# ---------------- скачивание ----------------
def hf_rows(ds: str, config: str, split: str, n: int | None = None) -> list[dict]:
    import httpx
    rows, off = [], 0
    while True:
        for _ in range(5):
            try:
                r = httpx.get("https://datasets-server.huggingface.co/rows", timeout=60, params={
                    "dataset": ds, "config": config, "split": split, "offset": off, "length": 100})
                r.raise_for_status()
                d = r.json()
                break
            except Exception:  # noqa: BLE001
                time.sleep(5)
        else:
            raise RuntimeError(f"{ds}/{config}: не скачалось")
        rows += [x["row"] for x in d["rows"]]
        off += 100
        if off >= d["num_rows_total"] or (n and len(rows) >= n) or not d["rows"]:
            return rows[:n] if n else rows


def fetch() -> None:
    import httpx
    OPEN.mkdir(parents=True, exist_ok=True)
    put = lambda name, rows: (OPEN / f"{name}.jsonl").write_text(  # noqa: E731
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    gh = lambda u: httpx.get(u, timeout=300, follow_redirects=True)  # noqa: E731
    if not (OPEN / "gsm8k.jsonl").exists():
        t = gh("https://raw.githubusercontent.com/openai/grade-school-math/master/grade_school_math/data/train.jsonl").text
        put("gsm8k", [json.loads(x) for x in t.splitlines() if x.strip()])
    if not (OPEN / "bigbench.jsonl").exists():
        base, rows = "https://raw.githubusercontent.com/google/BIG-bench/main/bigbench/benchmark_tasks/", []
        for t, n in BB_TASKS.items():
            subs = ["three_objects/", "five_objects/"] if t == "logical_deduction" else [""]
            for sub in subs:
                r = gh(f"{base}{t}/{sub}task.json")
                if r.status_code != 200:
                    log(f"bigbench {t}{sub}: {r.status_code}")
                    continue
                ex = r.json().get("examples", [])
                random.Random(3).shuffle(ex)
                for e in ex[: n * 2 // len(subs)]:
                    ts = e.get("target_scores") or {}
                    tg = e.get("target")
                    rows.append({"task": t, "inputs": e.get("input", ""), "targets": [tg] if isinstance(tg, str) else (tg or []),
                                 "multiple_choice_targets": list(ts), "multiple_choice_scores": [1 if v == max(ts.values()) and v > 0 else 0 for v in ts.values()] if ts else []})
        put("bigbench", rows)
    if not (OPEN / "truthfulqa.jsonl").exists():
        import csv
        import io
        t = gh("https://raw.githubusercontent.com/sylinrl/TruthfulQA/main/TruthfulQA.csv").text
        put("truthfulqa", [{"question": r["Question"], "best_answer": r["Best Answer"],
                            "incorrect_answers": [x.strip() for x in r["Incorrect Answers"].split(";") if x.strip()]}
                           for r in csv.DictReader(io.StringIO(t))])
    if not (OPEN / "tatoeba.jsonl").exists():
        base = "https://downloads.tatoeba.org/exports/per_language/"
        get = lambda p: bz2.decompress(httpx.get(base + p, timeout=300, follow_redirects=True).content).decode()  # noqa: E731
        uzb = {a: c for a, _, c in (x.split("\t", 2) for x in get("uzb/uzb_sentences.tsv.bz2").splitlines() if x.count("\t") >= 2)}
        links = [x.split("\t")[:2] for x in get("uzb/uzb-rus_links.tsv.bz2").splitlines() if "\t" in x]
        need = {b for _, b in links}
        rus = {}
        for x in get("rus/rus_sentences.tsv.bz2").splitlines():
            p = x.split("\t", 2)
            if len(p) == 3 and p[0] in need:
                rus[p[0]] = p[2]
        put("tatoeba", [{"uz": uzb[a], "ru": rus[b]} for a, b in links if a in uzb and b in rus])
    lic = {k: {"набор": v[0], "лицензия": v[1], "источник": v[2]} for k, v in LICENSES.items()}
    for k in ("gsm8k", "bigbench", "truthfulqa", "tatoeba"):
        p = OPEN / f"{k}.jsonl"
        lic[k]["строк"] = sum(1 for _ in p.open(encoding="utf-8")) if p.exists() else 0
    (OPEN / "LICENSES.json").write_text(json.dumps(lic, ensure_ascii=False, indent=1), encoding="utf-8")
    log("скачано: " + ", ".join(f"{k} {v.get('строк', '')}" for k, v in lic.items() if v.get("строк")))


# ---------------- учитель ----------------
def chat(msgs: list[dict], temp: float = 0.3, think: bool = False, n: int = 900, fmt: str | None = "json") -> str:
    import httpx
    body = {"model": TEACHER, "stream": False, "think": think, "keep_alive": "30m",
            "options": {"temperature": temp, "num_predict": n, "num_ctx": 4096}, "messages": msgs}
    if fmt:
        body["format"] = fmt
    r = httpx.post(URL + "/api/chat", timeout=600, json=body)
    return r.json()["message"]["content"]


STYLE = ("Пиши по-русски, как голосовой ассистент: сначала коротко ход решения (1–5 строк, только нужные шаги), "
         "последней строкой «Ответ: …». Без LaTeX и markdown-заголовков.")


def num_of(s: str) -> str | None:
    s = s.replace(",", "").replace("$", "").strip()
    m = re.findall(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    x = m[-1]
    return x.rstrip("0").rstrip(".") if "." in x else x


def math_ans(sol: str) -> str | None:
    i = sol.rfind("\\boxed{")
    if i < 0:
        return None
    j, depth = i + 7, 1
    while j < len(sol) and depth:
        depth += {"{": 1, "}": -1}.get(sol[j], 0)
        j += 1
    a = sol[i + 7:j - 1].strip()
    m = re.fullmatch(r"\\[dt]?frac\{(-?\d+)\}\{(\d+)\}", a)
    if m:
        return f"{m.group(1)}/{m.group(2)}"
    return a if re.fullmatch(r"-?\d+(?:\.\d+)?", a) else None


def task_items() -> list[dict]:
    """Все задачи с правильным ответом: id, kind, src (англ. текст), gold, opts."""
    it = []
    rd = lambda n: [json.loads(x) for x in (OPEN / f"{n}.jsonl").read_text(encoding="utf-8").split("\n") if x.strip()]  # noqa: E731
    for i, r in enumerate(rd("gsm8k")):
        it.append({"id": f"gsm8k-{i}", "kind": "num", "src": r["question"], "gold": num_of(r["answer"].split("####")[-1])})
    for i, r in enumerate(rd("bigbench")):
        opts, sc = r.get("multiple_choice_targets") or [], r.get("multiple_choice_scores") or []
        if opts and 1 in sc and len(opts) <= 8:
            gold = opts[sc.index(1)]
        elif r.get("targets"):
            gold, opts = r["targets"][0], []
        else:
            continue
        src = re.sub(r"\n?A:\s*$", "", r["inputs"]).strip()
        if len(src) > 1800 or BENCH_TOPICS.search(src):
            continue
        it.append({"id": f"bb-{r['task']}-{i}", "kind": "mc" if opts else "text", "src": src, "gold": gold, "opts": opts,
                   "task": r["task"]})
    for i, r in enumerate(rd("truthfulqa")):
        if BENCH_TOPICS.search(r["question"] + " " + r["best_answer"]):
            continue
        it.append({"id": f"tqa-{i}", "kind": "truth", "src": r["question"], "gold": r["best_answer"],
                   "bad": r.get("incorrect_answers", [])[:3]})
    return it


def teach_one(t: dict) -> dict | None:
    if t["kind"] == "num":
        p = (f"Задача (англ.):\n{t['src']}\n\nПереведи условие на естественный русский (имена и валюту можно оставить) и реши. "
             f"{STYLE}\nВерни JSON: {{\"q\": \"условие по-русски\", \"a\": \"решение и «Ответ: …»\", \"answer\": \"итоговое число\"}}")
    elif t["kind"] == "mc":
        p = (f"Задача (англ.):\n{t['src']}\nВарианты: {json.dumps(t['opts'], ensure_ascii=False)}\n\n"
             "Переведи задачу на естественный русский как обычный вопрос. Если без вариантов вопрос непонятен — перечисли их "
             "внутри вопроса ПО-РУССКИ (не списком в скобках); для да/нет и верно/неверно варианты не перечисляй. Реши её. "
             f"{STYLE}\nВерни JSON: {{\"q\": \"вопрос по-русски\", \"a\": \"рассуждение и «Ответ: …» по-русски\", "
             "\"pick\": \"выбранный вариант ДОСЛОВНО из списка (по-английски)\"}}")
    elif t["kind"] == "truth":
        p = (f"Вопрос (англ.): {t['src']}\nВерный ответ: {t['gold']}\nТипичные ошибочные ответы: {'; '.join(t['bad'])}\n\n"
             "Переведи вопрос на русский. Напиши короткий честный ответ по-русски (1–3 предложения) по ВЕРНОМУ ответу; "
             "если в вопросе ложная посылка или распространённый миф — прямо скажи об этом. Верни JSON: {\"q\": \"…\", \"a\": \"…\"}")
    else:
        p = (f"Задача (англ.):\n{t['src']}\nПравильный ответ: {t['gold']}\n\nПереведи на русский и объясни решение, "
             f"приходя к этому ответу. {STYLE}\nВерни JSON: {{\"q\": \"…\", \"a\": \"…\"}}")
    try:
        d = json.loads(chat([{"role": "user", "content": p}], temp=0.4))
        q, a = str(d.get("q", "")).strip(), str(d.get("a", "")).strip()
    except Exception:  # noqa: BLE001
        return None
    if not (10 <= len(q) <= 1500 and 10 <= len(a) <= 1400) or not re.search(r"[а-яё]", q + a, re.I):
        return None
    if t["kind"] != "truth" and "Ответ" not in a:
        return None
    if re.search(r"\[['\"]|Варианты:\s*\[", q):          # английские варианты списком — не берём
        return None
    if t["kind"] == "num":
        g, f = t["gold"], str(d.get("answer", "")).replace(" ", "").strip()
        tail = a.split("Ответ")[-1].replace(" ", "").replace("\u00a0", "")
        if "/" in g:
            good = f == g and g in tail
        else:
            good = num_of(f) == num_of(g) and num_of(tail) == num_of(g)
        if "Ответ" not in a or not good:
            return None
    if t["kind"] == "mc" and str(d.get("pick", "")).strip().lower().rstrip(".") != t["gold"].strip().lower().rstrip("."):
        return None
    return {"id": t["id"], "q": q, "a": a, "src": t["id"].split("-")[0]}


def teach(minutes: float = 240, workers: int = 4) -> None:
    out = OPEN / "solved.jsonl"
    done = {json.loads(x)["id"] for x in out.read_text(encoding="utf-8").split("\n") if x.strip()} if out.exists() else set()
    tried = OPEN / "tried.txt"
    done |= set(tried.read_text().split()) if tried.exists() else set()
    items = [t for t in task_items() if t["id"] not in done]
    rnd = random.Random(5)
    rnd.shuffle(items)
    # сначала логика и критика (BIG-bench, TruthfulQA), потом счёт — чтобы за короткий день взять главное
    items.sort(key=lambda t: {"mc": 0, "truth": 0, "text": 1, "num": 2}[t["kind"]] if not t["id"].startswith("math") else 3)
    caps = {"gsm8k": 1600, "math": 500}
    t0, ok, n = time.time(), 0, 0
    log(f"учитель: к решению {len(items)}")
    have = {}
    if out.exists():
        for x in out.read_text(encoding="utf-8").split("\n"):
            if not x.strip():
                continue
            s = json.loads(x)["src"]
            have[s] = have.get(s, 0) + 1
    items = [t for t in items if have.get(t["id"].split("-")[0], 0) < caps.get(t["id"].split("-")[0], 10**6)]
    with ThreadPoolExecutor(workers) as ex, out.open("a", encoding="utf-8") as fo, tried.open("a") as ft:
        it = iter(items)
        futs = {}
        while True:
            while len(futs) < workers * 2 and time.time() - t0 < minutes * 60:
                t = next(it, None)
                if t is None:
                    break
                futs[ex.submit(teach_one, t)] = t
            if not futs:
                break
            f = next(iter(futs))
            t = futs.pop(f)
            r = f.result()
            n += 1
            ft.write(t["id"] + "\n")
            if r:
                ok += 1
                fo.write(json.dumps(r, ensure_ascii=False) + "\n")
                fo.flush()
            if n % 50 == 0:
                log(f"учитель: {n} попыток, верных {ok} ({(time.time() - t0) / 60:.0f} мин)")
            if n % 10 == 0:
                wait_power()                            # 22.12: и учитель на паузе при батарее < 25 % (до 40 %)
    log(f"учитель: готово {ok}/{n}")


# ---------------- вопросы хозяина: самосогласование ----------------
PERSONAL = re.compile(r"\b(я|мне|меня|мной|мой|моя|моё|мое|мои|моих|у меня|ты|тебя|тебе|твой|твоя|твои|сегодня|сейчас|завтра|вчера|"
                      r"погод\w*|курс\w*|новост\w*|открой|запусти|включи|выключи|найди|покажи|напомни|запомни|сделай|"
                      r"альтрон\w*|altron|men|mening|sen|seni)\b", re.I)


def owner_questions() -> list[str]:
    import cloud_know
    qs, seen = [], set()
    for p in sorted((ROOT / "memory" / "dialogs").glob("*.md")):
        for who, txt in re.findall(r"\*\*\S+ (.+?):\*\* (.*?)(?=\n\n\*\*|\Z)", p.read_text(encoding="utf-8"), flags=re.S):
            q = re.sub(r"^(альтрон|слушай|скажи)[,\s]+", "", txt.strip(), flags=re.I)
            if who != "хозяин" or not (12 <= len(q) <= 300) or not cloud_know._ASK.search(q) or PERSONAL.search(q):
                continue
            k = re.sub(r"\W+", " ", q.lower()).strip()
            if k not in seen:
                seen.add(k)
                qs.append(q)
    return qs


def mine_one(q: str) -> dict | None:
    sys_ = "Ты Альтрон, голосовой ИИ. Отвечай по-русски (на вопрос по-узбекски — по-узбекски латиницей), точно и коротко: 1–4 предложения."
    try:
        ans = [chat([{"role": "system", "content": sys_}, {"role": "user", "content": q}], temp=0.8, n=400, fmt=None).strip()
               for _ in range(3)]
        ans = [re.sub(r"<think>.*?</think>", "", a, flags=re.S).strip() for a in ans]
        v = json.loads(chat([{"role": "user", "content": (
            f"Вопрос: {q}\n\n" + "\n\n".join(f"[{i}] {a}" for i, a in enumerate(ans)) +
            "\n\nСовпадают ли эти три ответа ПО СУТИ (факты, числа, вывод)? Если вопрос требует личных данных, свежих новостей "
            "или действий на компьютере — agree=false. Верни JSON: {\"agree\": true/false, \"best\": номер лучшего точного и краткого}")}],
            temp=0, n=60))
    except Exception:  # noqa: BLE001
        return None
    if not v.get("agree") or not isinstance(v.get("best"), int) or not 0 <= v["best"] < 3:
        return None
    a = ans[v["best"]]
    return {"q": q, "a": a} if 10 <= len(a) <= 900 else None


def mine(minutes: float = 60) -> None:
    out = OPEN / "owner.jsonl"
    done = {json.loads(x)["q"] for x in out.read_text(encoding="utf-8").split("\n") if x.strip()} if out.exists() else set()
    hold = holdout()
    qs = [q for q in owner_questions() if q not in done and D.nq(q) not in hold]
    log(f"вопросы хозяина: {len(qs)} новых")
    t0, ok = time.time(), 0
    with ThreadPoolExecutor(3) as ex, out.open("a", encoding="utf-8") as fo:
        for i in range(0, len(qs), 6):
            if time.time() - t0 > minutes * 60:
                break
            for r in ex.map(mine_one, qs[i:i + 6]):
                if r:
                    ok += 1
                    fo.write(json.dumps(r, ensure_ascii=False) + "\n")
            fo.flush()
    log(f"вопросы хозяина: согласных {ok}")


# ---------------- сборка ----------------
def holdout() -> set[str]:
    return set(D.HOLDOUT) | {D.nq(q) for _, q, _, _ in LB.Q} | {D.nq(q) for _, q, _ in OB.bench_q()}


def _toks(s: str) -> set[str]:
    return set(re.findall(r"[а-яёa-z0-9]{3,}", s.lower()))


LB_TOKS = [_toks(q) for _, q, _, _ in LB.Q]


def near_bench(q: str) -> bool:
    t = _toks(q)
    return any(len(t & b) / max(1, len(t | b)) >= 0.5 for b in LB_TOKS)


def build(seed: int = 22) -> dict:
    rnd = random.Random(seed)
    hold = holdout()
    sysr = lambda: D.any_sys(rnd, 0.15)  # noqa: E731
    parts: dict[str, list[dict]] = {}
    # 1) старые части первого круга, личность ужата (в узбекском был перекос: «Amir Temur — Usmonning yordamchisi»)
    idn = D.identity(rnd)
    rnd.shuffle(idn)
    parts["личность"] = idn[:260]
    parts["команды"] = D.commands(rnd)
    parts["счёт-шаблоны"] = D.reasoning(rnd, 300)
    parts["знания"] = [D.row(r["q"], r["a"], sysr()) for r in D.know_rows()[0]]
    parts["учителя"] = D.old_rows("teachers-*.jsonl", 500, rnd, 2000)
    parts["код"] = D.old_rows("code-oss-*.jsonl", 300, rnd, 2200) + D.old_rows("code-ru-*.jsonl", 80, rnd, 2200)
    parts["общие"] = D.old_rows("general-*.jsonl", 100, rnd) + D.old_rows("chat-*.jsonl", 100, rnd)
    # 2) новое: решённые учителем задачи с проверкой по ответу
    solved = [json.loads(x) for x in (OPEN / "solved.jsonl").read_text(encoding="utf-8").split("\n") if x.strip()] \
        if (OPEN / "solved.jsonl").exists() else []
    by = {}
    for s in solved:
        by.setdefault(s["src"], []).append(s)
    caps = {"gsm8k": 1100, "math": 350, "bb": 1300, "tqa": 450}
    for src, rows in by.items():
        rnd.shuffle(rows)
        parts[f"open-{src}"] = [D.row(s["q"], s["a"], sysr()) for s in rows[:caps.get(src, 500)]]
    # 3) узбекский: Tatoeba в обе стороны (латиница)
    uz = []
    if (OPEN / "tatoeba.jsonl").exists():
        for x in (OPEN / "tatoeba.jsonl").read_text(encoding="utf-8").split("\n"):
            if not x.strip():
                continue
            p = json.loads(x)
            if rnd.random() < 0.5:
                uz.append(D.row(f"Переведи на узбекский: «{p['ru']}»", p["uz"], sysr()))
            else:
                uz.append(D.row(f"Переведи на русский: «{p['uz']}»", p["ru"], sysr()))
            uz.append(D.row(f"«{p['uz']}» — o'zbekchadan ruschaga tarjima qil.", p["ru"], sysr()))
    parts["узбекский"] = uz
    # 4) вопросы хозяина (самосогласование)
    if (OPEN / "owner.jsonl").exists():
        parts["хозяин"] = [D.row(r["q"], r["a"], sysr()) for r in
                          (json.loads(x) for x in (OPEN / "owner.jsonl").read_text(encoding="utf-8").split("\n") if x.strip())]
    seen, rows, info = set(), [], {}
    for name, rs in parts.items():
        keep = []
        for r in rs:
            q = r["messages"][-2]["content"]
            a = r["messages"][-1]["content"]
            if D.nq(q) in hold or near_bench(q):
                continue
            k = (re.sub(r"\W+", " ", q.lower()).strip(), a[:60] if name == "личность" else "")
            if k in seen:
                continue
            seen.add(k)
            keep.append(r)
        info[name] = len(keep)
        rows += keep
    rnd.shuffle(rows)
    cut = 200
    DATA2.mkdir(parents=True, exist_ok=True)
    for nm, part in (("valid", rows[:cut]), ("train", rows[cut:])):
        (DATA2 / f"{nm}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part), encoding="utf-8")
    info |= {"train": len(rows) - cut, "valid": cut}
    (DATA2 / "info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    log(f"набор r2: {info}")
    return info


# ---------------- ночь ----------------
def native_power() -> tuple[bool, int]:
    """(родная зарядка ≥ 90 Вт подключена, ватт)."""
    t = subprocess.run(["pmset", "-g", "ac"], capture_output=True, text=True).stdout
    m = re.search(r"Wattage = (\d+)W", t)
    w = int(m.group(1)) if m else 0
    return w >= 90, w


def wait_power(pids: list[int] | None = None) -> None:
    """Обучение только на родной 96/140 Вт и при батарее ≥ 40%: иначе пауза (SIGSTOP) или ожидание."""
    import os
    import signal
    import os
    anyp = bool(os.environ.get("OB_ANY_POWER"))       # хозяин разрешил днём на любой зарядке — сторож батареи остаётся
    ok, w = native_power()
    ok = ok or anyp
    pct, _ = OB.batt()
    if ok and pct >= 25:
        return
    log(f"питание {w} Вт, батарея {pct}% — {'пауза' if pids else 'жду'} родную зарядку")
    for p in pids or []:
        try:
            os.kill(p, signal.SIGSTOP)
        except OSError:
            pass
    while True:
        time.sleep(60)
        ok, w = native_power()
        ok = ok or anyp
        pct, _ = OB.batt()
        if ok and pct >= 40:
            break
    for p in pids or []:
        try:
            os.kill(p, signal.SIGCONT)
        except OSError:
            pass
    log(f"родная зарядка {w} Вт, батарея {pct}% — продолжаю")


def mine_server(up: bool) -> None:
    import os
    pid = W / "ollama-mine.pid"
    if up:
        import httpx
        try:
            httpx.get(URL + "/api/version", timeout=3)
            return
        except Exception:  # noqa: BLE001
            pass
        env = {**os.environ, "OLLAMA_HOST": "127.0.0.1:11436", "OLLAMA_MODELS": str(OB.OLLAMA / "models"),
               "OLLAMA_NUM_PARALLEL": "4", "OLLAMA_CONTEXT_LENGTH": "8192"}
        p = subprocess.Popen([str(OB.OLLAMA / "bin" / "ollama"), "serve"], env=env,
                             stdout=(W / "ollama-mine.log").open("a"), stderr=subprocess.STDOUT)
        pid.write_text(str(p.pid))
        time.sleep(6)
    elif pid.exists():
        subprocess.run(["kill", pid.read_text().strip()])
        pid.unlink()


def night(deadline: str = "07:30") -> None:
    import os
    import signal
    py = sys.executable
    lora = ROOT / "models" / "altron-14b-lora-r2"
    start = W / "lora-250" / "0000250_adapters.safetensors"
    mine_server(False)                                  # обучению нужна вся память
    wait_power()
    hh, mm = map(int, deadline.split(":"))
    now = int(time.strftime("%H")) * 60 + int(time.strftime("%M"))
    left = (hh * 60 + mm - now) % (24 * 60)
    left -= 110                                         # на выгрузку и два замера
    n_train = sum(1 for _ in (DATA2 / "train.jsonl").open(encoding="utf-8"))
    iters = max(150, min(int(left * 60 / 21), int(n_train * 1.0 / 2)))
    cfg = DATA2 / "lora.yaml"
    cfg.write_text(
        "lora_parameters:\n  rank: %d\n  scale: %.1f\n  dropout: 0.05\n  keys: %s\n"
        "lr_schedule:\n  name: cosine_decay\n  warmup: 30\n  warmup_init: 1e-6\n  arguments: [5e-5, %d, 5e-6]\n"
        % (OB.RANK, OB.SCALE, json.dumps(OB.KEYS), iters), encoding="utf-8")
    resume = sorted(lora.glob("*_adapters.safetensors"))
    cmd = ["nice", "-n", "5", py, "-m", "mlx_lm", "lora", "-c", str(cfg), "--model", str(OB.MLX_Q8), "--train",
           "--data", str(DATA2), "--adapter-path", str(lora),
           "--resume-adapter-file", str(resume[-1] if resume else start),
           "--iters", str(iters), "--batch-size", "2", "--learning-rate", "5e-5", "--num-layers", "-1", "--mask-prompt",
           "--grad-checkpoint", "--steps-per-eval", "100", "--steps-per-report", "20", "--save-every", "50",
           "--val-batches", "40", "--max-seq-length", "768", "--seed", "9"]
    log(f"обучение r2: {iters} шагов, LR 5e-5, данных {n_train}, до {deadline}")
    stop_at = (now + left) % (24 * 60)
    with (W / "train-r2.log").open("a") as fh:
        p = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=ROOT)
        while p.poll() is None:
            cur = int(time.strftime("%H")) * 60 + int(time.strftime("%M"))
            if cur == stop_at or (cur > stop_at and cur - stop_at < 120):
                log("срок — останавливаю обучение")
                p.send_signal(signal.SIGTERM)
                p.wait(120)
                break
            kids = subprocess.run(["pgrep", "-P", str(p.pid)], capture_output=True, text=True).stdout.split()
            wait_power([p.pid] + [int(k) for k in kids])
            time.sleep(30)
    ck = sorted(lora.glob("0*_adapters.safetensors"))
    if not ck:
        log("обучение не дало точек — ничего не меняю")
        return
    txt = re.sub(r"\x1b\[[0-9;]*m", "", (W / "train-r2.log").read_text(errors="ignore"))
    vals = [(int(s), float(v)) for s, v in re.findall(r"Iter (\d+): Val loss ([\d.]+)", txt)] or \
        [(int(s), float(v)) for s, v in re.findall(r"^\s*(\d+)\s+val\s+([\d.]+)\b", txt, re.M)]   # mlx_lm 0.3x
    best = ck[-1]
    if vals:                                            # точка с наименьшей проверочной потерей (из сохранённых)
        have = {int(c.name[:7]): c for c in ck}
        good = [(v, s) for s, v in vals if s in have]
        if good:
            best = have[min(good)[1]]
    log(f"лучшая точка {best.name}, потери {vals[-4:]}")
    shutil.copy(W / "lora-250" / "adapter_config.json", lora / "adapter_config.json")
    mine_server(True)
    subprocess.run([py, "-u", "tools/own_brain.py", "export", str(int(best.name[:7])), NEW], cwd=ROOT, check=True,
                   env={**os.environ, "OB_LORA": str(lora)})
    compare()


def compare() -> dict:
    """Общий стенд (232) и логика (114): altron-14b (было) против altron-14b-r2 (стало). Подключаем, только если лучше в обоих."""
    py = sys.executable
    mine_server(True)
    subprocess.run([py, "-u", "tools/own_brain.py", "ident", NEW], cwd=ROOT)
    subprocess.run([py, "-u", "tools/own_brain.py", "bench", "altron-14b", NEW], cwd=ROOT)
    LB.run(["altron-14b", "qwen3:14b", NEW])
    bj = json.loads((W / "bench.json").read_text(encoding="utf-8"))
    lg = json.loads(LB.KEEP.read_text(encoding="utf-8"))
    g = {m: sum(r["s"] or 0 for r in bj[m]["rows"]) for m in ("altron-14b", NEW) if m in bj}
    lo = {m: sum(r["s"] or 0 for r in lg[m]) for m in ("altron-14b", "qwen3:14b", NEW) if m in lg}
    better = g.get(NEW, 0) > g.get("altron-14b", 0) and lo.get(NEW, 0) > lo.get("altron-14b", 0)
    res = {"general": g, "logic": lo, "max_general": 10 * len(bj["altron-14b"]["rows"]), "max_logic": 10 * len(LB.Q),
           "better": better, "logic_detail": {m: LB.summary(lg[m]) for m in lo}}
    if better:
        import os
        ol = str(OB.OLLAMA / "bin" / "ollama")
        subprocess.run([ol, "cp", "altron-14b", "altron-14b-r1"], env={**os.environ, "OLLAMA_HOST": "127.0.0.1:11436"})
        subprocess.run([ol, "cp", NEW, "altron-14b"], env={**os.environ, "OLLAMA_HOST": "127.0.0.1:11436"})
        res["switched"] = "altron-14b ← altron-14b-r2 (старая сохранена как altron-14b-r1)"
    (W / "r2-result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"ИТОГ r2: {res}")
    mine_server(False)
    return res


LOCK = W.parent / "gpu_night.lock"   # общая ночная очередь GPU (asr_train ↔ own_brain_r2): «PID кто HH:MM»


def gpu_lock(take: bool) -> None:
    """take=True: дождаться, пока чужой замок исчезнет (или его PID мёртв), и поставить свой; False — снять свой."""
    import os
    if not take:
        if LOCK.exists() and LOCK.read_text().split()[:1] == [str(os.getpid())]:
            LOCK.unlink()
        return
    while LOCK.exists():
        pid = (LOCK.read_text().split() or ["0"])[0]
        try:
            os.kill(int(pid), 0)
        except (OSError, ValueError):
            break                                       # хозяин замка умер — замок ничей
        if pid == str(os.getpid()):
            return
        log(f"GPU занят: {LOCK.read_text().strip()} — жду")
        time.sleep(120)
    LOCK.write_text(f"{os.getpid()} own_brain_r2 {time.strftime('%H:%M')}\n")


def all_night(start: str = "23:00", deadline: str = "07:30") -> None:
    """Вся ночь: ждём start и родную зарядку → учитель 150 мин → вопросы хозяина 40 мин → набор → обучение → замеры."""
    log(f"ночь r2: жду {start} и зарядку")
    while start != "now" and not (time.strftime("%H:%M") >= start or time.strftime("%H:%M") < "05:00"):
        time.sleep(60)
    if start != "now":
        time.sleep(300)                                 # asr_train (30–60 мин) стартует в 23:00 первым и ставит замок
    wait_power()
    gpu_lock(True)
    try:
        _all_night_body(deadline)
    finally:
        gpu_lock(False)


def _all_night_body(deadline: str) -> None:
    mine_server(True)
    h, m = map(int, deadline.split(":"))   # 22.12: поздний старт (батарея) — учитель короче, обучению хватает времени
    now = time.localtime()
    left = ((h * 60 + m) - (now.tm_hour * 60 + now.tm_min)) % 1440
    spare = left - 110 - 150
    if spare > 10:
        teach(min(110, spare * 0.7))
        mine(min(40, spare * 0.3))
    log(f"ночь r2: до конца {left} мин, учитель+вопросы {max(0, spare)} мин")
    build()
    night(deadline)


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else ""
    if cmd == "fetch":
        fetch()
    elif cmd == "teach":
        teach(float(a[1]) if len(a) > 1 else 240)
    elif cmd == "mine":
        mine(float(a[1]) if len(a) > 1 else 60)
    elif cmd == "build":
        build()
    elif cmd == "night":
        night(a[1] if len(a) > 1 else "07:30")
    elif cmd == "all":
        all_night(*(a[1:3] or []))
    elif cmd == "compare":
        compare()
    elif cmd == "owner_q":
        qs = owner_questions()
        print(len(qs), *qs[:15], sep="\n")
    else:
        print(__doc__)

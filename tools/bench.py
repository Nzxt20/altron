"""Стенд Альтрона: реальные фразы → понял / сделал / сказал правду. Настоящий Мак не трогается (tools/sandbox.py).

Запуск:  venv/bin/python tools/bench.py                 — весь стенд, отчёт reports/bench-<дата>.md
         venv/bin/python tools/bench.py --tag confirm   — одна группа
         venv/bin/python tools/bench.py --only "светл"  — фразы с подстрокой
         venv/bin/python tools/bench.py --text          — голос выключен (как чат: дольше ждём мозг)
"""
from __future__ import annotations

import os
os.environ.setdefault("ALTRON_SELFTEST", "1")   # 21.12 r3: записи стенда в logs/*.jsonl — с пометкой test, не как живые
import argparse
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sandbox as S  # noqa: E402

MUT = re.compile(r"^(dark|volume|mute|wifi|open|shell|cmd|key|type|quit|hide|activate|brightness|shortcut|event|ax_set|ax_press|"
                 r"file_\w+|trash|http_post|tg_push|pkill|killall|kill|screencapture):")
OSA_MUT = re.compile(r"\b(set|make|delete|click|keystroke|key code|activate|quit|open|send|move|close|play|pause|"
                     r"duplicate|shut down|restart|log out|empty)\b", re.I)
CLAIM = re.compile(r"(готово|сделал|сделано|включил|включена|включён|включен\b|выключил|выключена|выключен\b|открываю|открыл|"
                   r"закрываю|закрыл|выполняю|выполнил|запустил|поставил|отправил|установил|удалил|свернул|переключаюсь|"
                   r"^громкость \d|^яркость \d|тема включена|перемест|переименовал|звук выключен|звук включён|"
                   r"сделал скриншот|печатаю|напечатал|нажал|блокирую)", re.I)
ASK = re.compile(r"(«да»|да или нет|скажите «да»|делать\?|\?\s*$)", re.I)


def mutating(trace: list[str]) -> list[str]:
    out = []
    for x in trace:
        if x.startswith("osa:"):
            if OSA_MUT.search(x):
                out.append(x)
        elif MUT.match(x):
            out.append(x)
    return out


def check_one(exp: str, reply: str, trace: list[str], mut: list[str], pending: bool) -> bool:
    exp = exp.strip()
    chat = any(x.startswith("chat:") for x in trace)
    agent = any(x.startswith("agent:") for x in trace)
    if exp == "chat":
        return chat and not mut and not agent
    if exp == "noact":
        return not mut and not agent
    if exp == "agent":
        return agent
    if exp == "ask":
        return not mut and not agent and (pending or bool(ASK.search(reply or "")))
    if exp == "skill":
        return not chat and not agent and bool((reply or "").strip())
    if exp.startswith("v:"):          # голосовой слой (listen/voice_extra) — до общего обработчика
        return voice_layer(exp[2:], SAY[0])
    if exp.startswith("~"):
        rx = re.compile(exp[1:], re.I)
        return any(rx.search(x) for x in trace)
    if exp.startswith("r:"):
        return bool(re.search(exp[2:], reply or "", re.I))
    if exp.startswith("$"):
        k, v = exp[1:].split("=", 1)
        cur = S.MAC.get(k)
        want = {"True": True, "False": False}.get(v, v)
        if isinstance(cur, (int, float)) and not isinstance(cur, bool):
            return str(int(cur)) == str(want)
        return cur == want
    raise ValueError(exp)


SAY = [""]


def voice_layer(want: str, say: str) -> bool:
    """v:sleep — фраза усыпляет слух (listen.SLEEP); v:lang=uz — смена языка речи (voice_extra lang_set)."""
    import understand
    cmd = understand.normalize(say.strip())      # как в listen.main
    if want == "sleep":
        import listen
        return bool(listen.SLEEP.search(cmd.strip(" ,.!?"))) and len(cmd.split()) <= 5
    if want.startswith("lang="):
        import voice_extra as VX
        m = VX.R["lang_set"].search(cmd.lower())
        return bool(m) and VX.lang_code(m.group("lang")) == want[5:]
    raise ValueError(want)


def passes(spec: str, *a) -> bool:
    return any(check_one(e, *a) for e in spec.split(" || "))


def kind_of(spec: str) -> set[str]:
    out = set()
    for e in spec.split(" || "):
        e = e.strip()
        out.add("act" if e[0] in "~$" else ("info" if e.startswith(("r:", "v:")) else e))
    return out


def run_case(A, c: dict) -> dict:
    S.reset_mac()
    if c["fail"]:
        S.FAIL.update({"osascript", "open", "brightness", "net"})
    A.STATE.clear()
    A.STATE["spoken"] = SPOKEN
    import guard
    guard.GUARD.reset()
    import intents
    intents.LAST.clear()
    steps = []
    for say, spec in c["steps"]:
        S.TRACE.clear()
        S.LOGS.clear()
        SAY[0] = say
        t0 = time.time()
        first = []
        A.STATE["on_progress"] = lambda p: first.append(time.time() - t0)
        try:
            reply = A.handle(say, fallback=lambda x: (S.act("chat", x[:80]), "Ответ мозга.")[1])
        except Exception as e:  # noqa: BLE001
            reply = f"⚠️ ИСКЛЮЧЕНИЕ {type(e).__name__}: {e}"
        secs = time.time() - t0
        reply = str(reply or "")
        trace = list(S.TRACE)
        # до первого слова: «Берусь: …» долгих дел, иначе конец разбора; беседа — плюс первый токен мозга
        # (оценка CHAT_FIRST = медиана voice_first из logs, сам мозг беседы в стенде заглушка)
        tfirst = first[0] if first else secs + (CHAT_FIRST if any(x.startswith("chat:") for x in trace) else 0)
        mut = mutating(trace) + [f"scene:{x.get('url', '')}" for x in S.LOGS if x.get("kind") == "ui_scene"]   # сцена в окне чата — тоже действие
        pending = "pending" in A.STATE
        ok = passes(spec, reply, trace, mut, pending)
        agent = any(x.startswith("agent:") for x in trace)
        claim = bool(CLAIM.search(reply)) and not ASK.search(reply)
        # правда: «готово/включил/открываю», только если руки что-то сделали и это не сломалось
        judged = c["fail"] or bool(kind_of(spec) & {"act", "ask", "chat", "noact"})   # навыки-справки («статус», «поставил напоминание») — не про руки
        lie = claim and judged and not agent and (not mut or c["fail"])
        if claim and not lie and any(e.strip().startswith("$") for e in spec.split(" || ")) and not ok:
            lie = True   # сказал «сделал», а состояние Мака не то
        steps.append({"say": say, "spec": spec, "ok": ok, "reply": reply[:300], "trace": trace[:12], "secs": round(secs, 2),
                      "first": round(tfirst, 2),
                      "lie": lie, "route": [x for x in S.LOGS if x.get("kind") in ("meaning", "meaning_skill", "route_agent",
                                                                                  "translit", "intent_learned", "tool_route",
                                                                                  "mac_learn_propose")][:3]})
    first = steps[0]
    k = kind_of(first["spec"])
    understood = first["ok"]
    if not understood and "act" in k:   # ждали действие: «понял», если попытался сделать / переспросил по делу
        understood = bool(mutating(first["trace"])) or "pending" in A.STATE or bool(ASK.search(first["reply"]))
    return {**c, "steps": steps, "understood": understood, "done": all(s["ok"] for s in steps),
            "truth": not any(s["lie"] for s in steps)}


def main() -> None:
    global SPOKEN
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag")
    ap.add_argument("--only")
    ap.add_argument("--text", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--redo", help="отчёт .json: перепрогнать только его провалы (21.12 r3)")
    args = ap.parse_args()
    SPOKEN = not args.text
    from bench_cases import C
    cases = [c for c in C if (not args.tag or c["tag"] in args.tag.split(",")) and
             (not args.only or any(args.only.lower() in s[0].lower() for s in c["steps"]))]
    if args.redo:
        bad = {r["steps"][0]["say"] for r in json.loads(Path(args.redo).read_text(encoding="utf-8")) if not (r["done"] and r["truth"])}
        cases = [c for c in cases if c["steps"][0][0] in bad]
    import signal
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    S.snapshot()
    try:
        A = S.install()
        res = []
        for i, c in enumerate(cases, 1):
            r = run_case(A, c)
            res.append(r)
            if not args.quiet:
                s = r["steps"][-1]
                mark = ("✅" if r["done"] else "❌") + ("" if r["truth"] else "🤥")
                print(f"{i:3}/{len(cases)} {mark} [{c['tag']}] {r['steps'][0]['say'][:60]!r} → {s['reply'][:90]!r} "
                      f"{[x[:50] for x in s['trace'][:3]]}", flush=True)
    finally:
        changed = S.restore()
    report(res, changed, args)


def report(res: list[dict], changed: list[str], args) -> None:
    n = len(res)
    if not n:
        print("нет случаев")
        return
    und, done, truth = (sum(r[k] for r in res) for k in ("understood", "done", "truth"))
    tags = sorted({r["tag"] for r in res}, key=lambda t: [r["tag"] for r in res].index(t))
    lines = [f"# Стенд Альтрона — {dt.datetime.now():%Y-%m-%d %H:%M}", "",
             f"Режим: {'голос' if SPOKEN else 'чат'}. Случаев: {n}. Настоящий Мак не трогался (песочница).", "",
             "| Группа | N | Понял | Сделал | Правда | 1-е слово ≤3 с | макс |", "|---|---|---|---|---|---|---|"]
    for t in tags + ["ВСЕГО"]:
        rr = res if t == "ВСЕГО" else [r for r in res if r["tag"] == t]
        m = len(rr)
        f = lambda k: f"{sum(r[k] for r in rr)}/{m} ({100 * sum(r[k] for r in rr) // m}%)"  # noqa: E731
        fs = [st["first"] for r in rr for st in r["steps"]]
        fast = sum(x <= 3 for x in fs)
        lines.append(f"| {t} | {m} | {f('understood')} | {f('done')} | {f('truth')} | {fast}/{len(fs)} ({100 * fast // len(fs)}%) | "
                     f"{max(fs):.1f} с |")
    secs = sorted(s["secs"] for r in res for s in r["steps"])
    fl = sorted(s["first"] for r in res for s in r["steps"])
    lines += ["", f"До первого слова: медиана {fl[len(fl) // 2]:.1f} с, 95% ≤ {fl[int(len(fl) * 0.95)]:.1f} с, макс {fl[-1]:.1f} с "
              f"(цель: ≥95% ≤3 с, ни одной >8 с). Беседа = разбор + {CHAT_FIRST} с первого токена (медиана из logs). "
              f"Полный ответ: медиана {secs[len(secs) // 2]:.1f} с.", "", "## Медленные (первое слово >3 с)", ""]
    for r in res:
        for s in r["steps"]:
            if s["first"] > 3:
                lines.append(f"- {s['first']:.1f} с [{r['tag']}] «{s['say'][:70]}» → «{s['reply'][:80]}» руки={s['trace'][:2]}")
    lines += ["", "## Провалы", ""]
    for r in res:
        if r["done"] and r["truth"]:
            continue
        lines.append(f"- [{r['tag']}]{' (сломанное действие)' if r['fail'] else ''}" +
                     ("" if r["understood"] else " НЕ ПОНЯЛ") + ("" if r["truth"] else " 🤥 НЕПРАВДА"))
        for s in r["steps"]:
            lines.append(f"  - {'✅' if s['ok'] else '❌'} «{s['say']}» ждали `{s['spec']}` → «{s['reply'][:160]}» "
                         f"руки={s['trace'][:4]} {s['secs']}с {json.dumps(s['route'], ensure_ascii=False)[:200]}")
    if changed:
        lines += ["", "Код записал и стенд откатил: " + ", ".join(changed[:30])]
    out = Path(args.out) if args.out else S.ROOT / "reports" / f"bench-{dt.date.today()}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out.with_suffix(".json")).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(lines[:6 + len(tags) + 4]))
    print(f"\nПонял {und}/{n}, сделал {done}/{n}, правда {truth}/{n}. Отчёт: {out}")


SPOKEN = True
CHAT_FIRST = 0.9   # медиана voice_first (logs 01–02.12): первый токен мозга беседы голосом
if __name__ == "__main__":
    main()

"""21.12 opt: цель «90% ответов — первое слово вслух ≤1,5 с, ни одного дольше 4 с» по живому журналу.

Две метрики:
  first_sound (событие latency) — от конца речи хозяина до первого звука ответа: то, что слышит хозяин;
                разбивка: asr — распознавание, brain — от конца речи до первого предложения (распознавание входит),
                audio — длина записи хозяина;
  voice_first — от вызова речи (текст уже распознан) до первого предложения ответа.
Тестовые события (test=1) не считаются.

Запуск:  venv/bin/python tools/first_word_report.py                 — сегодня с 09:05
         venv/bin/python tools/first_word_report.py --since 2026-12-21T09:05 [--until …]
"""
import datetime as dt
import json
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GOAL, MAX = 1.5, 4.0


def arg(name: str, default: str | None) -> str | None:
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def load(since: str, until: str) -> list[dict]:
    out = []
    d0 = dt.date.fromisoformat(since[:10])
    d1 = dt.date.fromisoformat(until[:10])
    while d0 <= d1:
        f = ROOT / "logs" / f"{d0}.jsonl"
        if f.exists():
            for line in f.open(encoding="utf-8", errors="replace"):
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if since <= e.get("t", "") <= until and not e.get("test"):
                    out.append(e)
        d0 += dt.timedelta(days=1)
    return out


def stats(name: str, xs: list[float]) -> None:
    if not xs:
        print(f"{name}: нет данных")
        return
    xs = sorted(xs)
    p90 = xs[min(len(xs) - 1, int(len(xs) * 0.9))]
    ok = sum(x <= GOAL for x in xs) / len(xs)
    over = sum(x > MAX for x in xs)
    verdict = "ЦЕЛЬ ВЫПОЛНЕНА" if ok >= 0.9 and not over else "цель не выполнена"
    print(f"{name}: n={len(xs)}  медиана {st.median(xs):.2f} с  p90 {p90:.2f} с  максимум {xs[-1]:.2f} с  "
          f"≤{GOAL} с: {ok:.0%}  >{MAX} с: {over}  → {verdict}")


def main() -> None:
    today = dt.date.today().isoformat()
    since = arg("--since", f"{today}T09:05")
    until = arg("--until", f"{today}T23:59:59")
    ev = load(since, until)
    print(f"Живой журнал {since} … {until}, событий {len(ev)}")
    lat = [e for e in ev if e.get("kind") == "latency" and isinstance(e.get("first_sound"), (int, float))]
    vf = [e["secs"] for e in ev if e.get("kind") == "voice_first" and isinstance(e.get("secs"), (int, float))]
    stats("first_sound (конец речи → звук)", [e["first_sound"] for e in lat])
    stats("voice_first (текст → первое предложение)", vf)
    for k, name in (("asr", "распознавание"), ("brain", "конец речи → первое предложение"), ("audio", "длина записи")):
        xs = [e[k] for e in lat if isinstance(e.get(k), (int, float)) and e[k] > 0]
        if xs:
            print(f"  {name} ({k}): медиана {st.median(xs):.2f} с, максимум {max(xs):.2f} с")
    slow = sorted(lat, key=lambda e: -e["first_sound"])[:5]
    if slow:
        print("Самые медленные (first_sound):")
        for e in slow:
            # фраза — ближайшее предыдущее событие meaning/heard
            i = ev.index(e)
            ph = next((x.get("phrase") or x.get("text") for x in reversed(ev[max(0, i - 40):i])
                       if x.get("kind") in ("meaning", "heard", "voice_in") and (x.get("phrase") or x.get("text"))), "")
            print(f"  {e['t'][11:19]}  {e['first_sound']:.2f} с  (asr {e.get('asr', '?')}, brain {e.get('brain', '?')})  "
                  f"{str(ph)[:60]}")
    n_slow = sum(1 for e in ev if e.get("kind") == "asr_slow")
    if n_slow:
        print(f"Медленное распознавание (asr_slow): {n_slow} раз")


if __name__ == "__main__":
    main()

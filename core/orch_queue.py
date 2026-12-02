"""Очереди и защита фоновых агентов (круг 3, группа models): 967, 727, 729, 979, 1162, 924.

Чистые функции без сети; orchestra.py подключает их.
    pick(...)         — какую задачу из очереди запускать (полосы, лимит параллельности, FIFO + старение)   967
    owner_idle_for()  — сколько секунд хозяин молчит; фоновые «тихие» задачи ждут паузы                    727
    Alerts            — оповещения о сбоях с порогом и подавлением лавины                                  729
    depth/enter       — лимит глубины под-агентов                                                          979
    watch(proc, ...)  — ожидание процесса с idle- и wall-таймаутом                                         1162
    group_status      — состояние группы задач                                                             924
"""
from __future__ import annotations

import json
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MAX_PAR = 2                      # всего одновременно
LANE_MAX = {"cli": 1, "team": 1}  # лимит по полосам (остальные — только общий)
LANE_PRIO = {"team": 0, "cli": 0}
AGE_STEP = 30.0                  # +1 к приоритету за каждые 30 с ожидания (старение)
IDLE_PAUSE = 30.0                # хозяин говорил меньше N секунд назад — тихие задачи ждут
MAX_DEPTH = 2                    # под-агент может породить под-агента, дальше — нет
CLI_WALL = 15 * 60
CLI_IDLE = 5 * 60
BG_WALL = 60 * 60                # фоновая задача дольше часа помечается «таймаут»


# ---------------------------------------------------------------- 967 очередь
def pick(queue: list[dict], running: list[dict], now: float | None = None, idle_for: float = 1e9,
         max_par: int = MAX_PAR, lane_max: dict | None = None) -> dict | None:
    """queue: [{rid, lane, enq, prio, idle}], running: [{lane}]. Вернёт элемент очереди или None.
    Выбор: больший (prio + ожидание/AGE_STEP), при равенстве — раньше поставленный (FIFO)."""
    now = time.time() if now is None else now
    lane_max = LANE_MAX if lane_max is None else lane_max
    if len(running) >= max_par:
        return None
    best, best_key = None, None
    for it in queue:
        lane = it.get("lane") or "default"
        if it.get("idle") and idle_for < IDLE_PAUSE:
            continue
        if sum(1 for r in running if (r.get("lane") or "default") == lane) >= lane_max.get(lane, max_par):
            continue
        score = it.get("prio", 0) + max(0.0, now - it["enq"]) / AGE_STEP
        key = (-score, it["enq"], it["rid"])
        if best_key is None or key < best_key:
            best, best_key = it, key
    return best


# ---------------------------------------------------------------- 727 пауза в разговоре
def owner_idle_for(state: dict | None = None, now: float | None = None) -> float:
    """Секунды с последней фразы хозяина. Берёт A.STATE['last_heard'] (если есть) или журнал logs/<день>.jsonl (kind=heard)."""
    now = time.time() if now is None else now
    try:
        import altron as A
        st = A.STATE if state is None else state
    except Exception:  # noqa: BLE001
        st = state or {}
    t = st.get("last_heard") or st.get("last_input_t")
    if isinstance(t, (int, float)) and t > 1e9:
        return max(0.0, now - t)
    try:
        import datetime as dt
        f = ROOT / "logs" / f"{dt.date.today()}.jsonl"
        with f.open("rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 60000))
            lines = fh.read().decode("utf-8", "ignore").splitlines()
        for ln in reversed(lines):
            if '"kind": "heard"' in ln:
                rec = json.loads(ln)
                return max(0.0, now - dt.datetime.fromisoformat(rec["t"]).timestamp())
    except Exception:  # noqa: BLE001
        pass
    return 1e9


# ---------------------------------------------------------------- 729 оповещения о сбоях
class Alerts:
    """Сбои фоновых задач: сообщаем о первом, потом не чаще раза в cooldown, с числом пропущенных;
    при threshold и более сбоях за окно — отдельное предупреждение «что-то системное»."""

    def __init__(self, window: float = 3600, threshold: int = 3, cooldown: float = 600):
        self.window, self.threshold, self.cooldown = window, threshold, cooldown
        self.fails: list[float] = []
        self.last_alert = -1e18
        self.suppressed = 0

    def failure(self, label: str, err: str = "", now: float | None = None) -> str | None:
        now = time.time() if now is None else now
        self.fails = [t for t in self.fails if now - t < self.window] + [now]
        n = len(self.fails)
        if now - self.last_alert < self.cooldown:
            self.suppressed += 1
            return None
        extra = f" (и ещё {self.suppressed} сбоев я не озвучивала)" if self.suppressed else ""
        self.last_alert, self.suppressed = now, 0
        if n >= self.threshold:
            return f"Фоновые задачи ломаются: {n} сбоев за час. Последняя: {label}: {err[:100]}{extra}. Проверьте ключи и сеть."
        return f"Фоновая задача не вышла: {label}: {err[:120]}{extra}"


ALERTS = Alerts()


# ---------------------------------------------------------------- 979 глубина под-агентов
_tl = threading.local()


class DepthError(RuntimeError):
    pass


def depth() -> int:
    return getattr(_tl, "d", 0)


def set_depth(d: int) -> None:
    _tl.d = d


@contextmanager
def enter(max_depth: int | None = None):
    mx = MAX_DEPTH if max_depth is None else max_depth
    d = depth()
    if d >= mx:
        raise DepthError(f"агенты глубже {mx} уровней не запускаю")
    _tl.d = d + 1
    try:
        yield d + 1
    finally:
        _tl.d = d


# ---------------------------------------------------------------- 1162 таймауты процесса
def watch(proc: subprocess.Popen, wall: float = CLI_WALL, idle: float = CLI_IDLE, poll: float = 0.2,
          on_line=None) -> tuple[str, str]:
    """Читает stdout процесса. Вернёт (текст, причина): '' | 'idle' | 'wall'. Процесс при таймауте убивается."""
    buf: list[str] = []
    last = [time.time()]

    def reader():
        for ln in proc.stdout:   # type: ignore[union-attr]
            buf.append(ln)
            last[0] = time.time()
            if on_line:
                on_line(ln)

    th = threading.Thread(target=reader, daemon=True)
    th.start()
    t0, reason = time.time(), ""
    while proc.poll() is None:
        now = time.time()
        if now - t0 > wall:
            reason = "wall"
        elif now - last[0] > idle:
            reason = "idle"
        if reason:
            proc.kill()
            break
        time.sleep(poll)
    th.join(2)
    return "".join(buf), reason


# ---------------------------------------------------------------- 924 группы
def group_status(runs: list[dict]) -> str:
    st = [r.get("state") for r in runs]
    if not st:
        return "пусто"
    if any(s in ("идёт", "в очереди") for s in st):
        return "идёт"
    if all(s == "готово" for s in st):
        return "готово"
    if any(s == "готово" for s in st):
        return "частично"
    return "ошибка"


def selftest() -> bool:
    now = 1000.0
    q = [{"rid": 1, "lane": "cli", "enq": 900, "prio": 0}, {"rid": 2, "lane": "default", "enq": 950, "prio": 0},
         {"rid": 3, "lane": "default", "enq": 960, "prio": 5}]
    ok = pick(q, [], now)["rid"] == 3                                   # приоритет
    ok &= pick(q[:2], [], now)["rid"] == 1                              # FIFO/старение: 1 старше
    ok &= pick(q[:2], [{"lane": "cli"}], now)["rid"] == 2               # полоса cli занята
    ok &= pick(q, [{"lane": "x"}, {"lane": "y"}], now) is None          # общий лимит
    q2 = [{"rid": 4, "lane": "default", "enq": 0, "prio": 0, "idle": True}]
    ok &= pick(q2, [], now, idle_for=5) is None and pick(q2, [], now, idle_for=100)["rid"] == 4   # 727
    aging = [{"rid": 5, "lane": "default", "enq": 0, "prio": 0}, {"rid": 6, "lane": "default", "enq": 990, "prio": 3}]
    ok &= pick(aging, [], now)["rid"] == 5                              # старение обогнало приоритет
    ok &= owner_idle_for({"last_heard": 2e9 - 12}, 2e9) == 12
    a = Alerts(window=100, threshold=3, cooldown=50)
    m1 = a.failure("t1", "e", 0)
    ok &= m1 is not None and "не вышла" in m1
    ok &= a.failure("t2", "e", 10) is None and a.failure("t3", "e", 20) is None      # лавина подавлена
    m4 = a.failure("t4", "e", 60)
    ok &= m4 is not None and "ломаются" in m4 and "ещё 2" in m4
    try:
        with enter(1):
            with enter(1):
                ok = False
    except DepthError:
        pass
    ok &= depth() == 0
    with enter(2):
        with enter(2):
            ok &= depth() == 2
    p = subprocess.Popen(["sleep", "5"], stdout=subprocess.PIPE, text=True)
    out, why = watch(p, wall=10, idle=0.4, poll=0.05)
    ok &= why == "idle"
    p = subprocess.Popen(["sh", "-c", "echo hi; sleep 5"], stdout=subprocess.PIPE, text=True)
    out, why = watch(p, wall=0.5, idle=10, poll=0.05)
    ok &= why == "wall" and "hi" in out
    p = subprocess.Popen(["echo", "ok"], stdout=subprocess.PIPE, text=True)
    ok &= watch(p) == ("ok\n", "")
    ok &= group_status([{"state": "готово"}, {"state": "идёт"}]) == "идёт" and group_status([{"state": "готово"}, {"state": "ошибка"}]) == "частично"
    return bool(ok)


if __name__ == "__main__":
    print(selftest())

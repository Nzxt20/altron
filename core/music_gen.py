"""Своя фоновая музыка для шортсов (без чужих прав): кинематографичный «пульс» как в роликах-разборах.

Удар в самом начале (под крючок), ровный ритм бочки и тарелки, бас восьмыми по аккордам минорной гармонии,
струнный пад, низкие барабаны в конце такта и подъём перед финалом. Настроение: epic / dark / calm / sad.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 44100
MOODS = {   # bpm, тоника (Гц), прогрессия (полутоны от тоники), сила барабанов
    "epic": (100, 55.0, [0, 8, 3, 10], 1.0),
    "dark": (88, 49.0, [0, 1, 8, 7], 0.85),
    "sad": (76, 55.0, [0, 8, 5, 7], 0.45),
    "calm": (84, 58.27, [0, 5, 8, 7], 0.4),
}


def _env(n: int, a: float, d: float) -> np.ndarray:
    t = np.arange(n) / SR
    return np.minimum(1.0, t / max(a, 1e-4)) * np.exp(-t / d)


def _add(buf: np.ndarray, x: np.ndarray, at: float, g: float = 1.0) -> None:
    i = int(at * SR)
    if i >= len(buf):
        return
    m = min(len(x), len(buf) - i)
    buf[i:i + m] += g * x[:m]


def _lp(x: np.ndarray, cut: float) -> np.ndarray:
    a = np.exp(-2 * np.pi * cut / SR)
    from scipy.signal import lfilter
    return lfilter([1 - a], [1, -a], x)


def make(d: float, out: Path, mood: str = "epic", seed: int = 0) -> Path:
    bpm, root, prog, drums = MOODS.get(mood, MOODS["epic"])
    rng = np.random.default_rng(seed)
    n = int((d + 1.5) * SR)
    L, R = np.zeros(n), np.zeros(n)
    beat = 60.0 / bpm
    bar = 4 * beat
    t_all = np.arange(n) / SR

    # звуки
    kt = np.arange(int(0.45 * SR)) / SR
    kick = np.sin(2 * np.pi * (48 * kt + 90 * (1 - np.exp(-kt * 30)) / 30)) * np.exp(-kt * 9)
    tt = np.arange(int(1.2 * SR)) / SR
    taiko = (np.sin(2 * np.pi * (70 * tt + 60 * (1 - np.exp(-tt * 12)) / 12)) * np.exp(-tt * 4.5)
             + 0.25 * _lp(rng.standard_normal(len(tt)), 900) * np.exp(-tt * 14))
    ht = int(0.06 * SR)
    hat = np.diff(rng.standard_normal(ht + 1)) * _env(ht, 0.001, 0.012)
    boom_t = np.arange(int(3.0 * SR)) / SR
    boom = (np.sin(2 * np.pi * (38 * boom_t + 50 * (1 - np.exp(-boom_t * 5)) / 5)) * np.exp(-boom_t * 1.6)
            + 0.3 * _lp(rng.standard_normal(len(boom_t)), 400) * np.exp(-boom_t * 3))

    _add(L, boom, 0.0, 0.9); _add(R, boom, 0.0, 0.9)   # удар под крючок

    nbars = int(d / bar) + 2
    for b in range(nbars):
        t0 = b * bar
        f = root * 2 ** (prog[b % len(prog)] / 12)
        intro = b == 0
        # пад: три голоса, медленная атака
        seg = int(bar * SR) + int(0.8 * SR)
        st = np.arange(seg) / SR
        pad = np.zeros(seg)
        for k, iv in enumerate((0, 3 if mood != "calm" else 4, 7, 12)):
            fr = f * 4 * 2 ** (iv / 12)
            for det in (-0.12, 0.12):
                ph = 2 * np.pi * fr * (1 + det / 100) * st
                pad += (np.sin(ph) + 0.35 * np.sin(2 * ph) + 0.15 * np.sin(3 * ph)) / (1 + k * 0.4)
        pad *= np.minimum(1, st / 0.9) * np.minimum(1, (seg / SR - st) / 0.8) * 0.045
        _add(L, pad, t0, 1.0); _add(R, pad, t0 + 0.012, 1.0)
        # бас восьмыми
        if not intro:
            for e in range(8):
                bt = np.arange(int(beat / 2 * SR)) / SR
                bass = np.tanh(2.2 * np.sin(2 * np.pi * f * bt)) * _env(len(bt), 0.004, 0.16) * 0.22
                _add(L, bass, t0 + e * beat / 2); _add(R, bass, t0 + e * beat / 2)
        # барабаны
        for q in range(4):
            tq = t0 + q * beat
            if q in (0, 2) and not intro:
                _add(L, kick, tq, 0.55 * drums); _add(R, kick, tq, 0.55 * drums)
            for s16 in range(4):
                g = (0.09 if s16 % 2 else 0.05) * drums * (0.4 if intro else 1)
                _add(L, hat, tq + s16 * beat / 4, g); _add(R, hat, tq + s16 * beat / 4 + 0.003, g * 0.8)
        if b % 2 == 1:
            _add(L, taiko, t0 + 3 * beat, 0.45 * drums); _add(R, taiko, t0 + 3.5 * beat, 0.4 * drums)

    # подъём к финалу и мягкий конец
    rise_s = max(0.0, d - 9.0)
    m = (t_all > rise_s) & (t_all < d - 3)
    noise = _lp(rng.standard_normal(n), 3000) * 0.035
    rise = np.where(m, ((t_all - rise_s) / 6.0).clip(0, 1) ** 2, 0)
    L += noise * rise; R += noise[::-1] * rise
    _add(L, boom, d - 3.0, 0.6); _add(R, boom, d - 3.0, 0.6)

    mix = np.stack([L, R], 1)[: int(d * SR)]
    fade = np.minimum(1, np.minimum(np.arange(len(mix)) / (0.05 * SR), (len(mix) - np.arange(len(mix))) / (2.5 * SR)))
    mix *= fade[:, None]
    mix = np.tanh(mix * 1.4) / np.tanh(1.4)
    mix /= max(1e-6, np.abs(mix).max()) / 0.9
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix * 32767).astype("<i2").tobytes())
    return out


if __name__ == "__main__":
    import sys
    make(float(sys.argv[1]) if len(sys.argv) > 1 else 30, Path(sys.argv[2] if len(sys.argv) > 2 else "/tmp/music.wav"),
         sys.argv[3] if len(sys.argv) > 3 else "epic")

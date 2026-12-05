# Sound for the F11F short: voice (timeline), jet engine bed, cannon bursts, hits, crash, music. No spikes: soft-clip + loudnorm.
# venv/bin/python audio_jet.py <video_dir>
import sys, json, subprocess, wave
from pathlib import Path
import numpy as np
sys.path.insert(0, '<папка Альтрона>/core')
FF = str(Path.home() / '.local/bin/ffmpeg')
SR = 48000
d = Path(sys.argv[1])
tl = json.loads((d / 'timeline.json').read_text()); shots = json.loads((d / 'shots.json').read_text())
dur = shots['dur']; n = int(dur * SR); t = np.arange(n) / SR
S = {s['id']: s for s in shots['shots']}
rng = np.random.default_rng(3)


def lpf(x, cut):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR); X *= 1 / (1 + (f / cut) ** 4); return np.fft.irfft(X, len(x))


def hpf(x, cut):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR); X *= (f / cut) ** 4 / (1 + (f / cut) ** 4); return np.fft.irfft(X, len(x))


def env_pts(pts):
    p = np.array(pts, float); return np.interp(t, p[:, 0], p[:, 1])


def add(buf, x, at, g=1.0):
    i = int(at * SR)
    if i >= len(buf) or i + len(x) <= 0: return
    a = max(0, -i); m = min(len(x), len(buf) - i)
    buf[i + a:i + m] += g * x[a:m]


# ---- engine bed ----
def sh(id_, k='a'): return S[id_][k]


lvl = env_pts([(0, .75), (sh('B1'), .55), (sh('B3'), .85), (sh('B4'), .6), (sh('C1'), .7), (sh('D1'), 1.0), (sh('D3', 'b'), 1.0),
               (sh('E1'), .55), (sh('E2'), .25), (sh('DIAG'), .2), (sh('DIAG', 'b'), .2), (sh('F0'), .6), (sh('F1'), .8),
               (sh('G1') + 0.55, .8), (sh('G1') + 1.6, .08), (sh('G3'), .1), (sh('G4'), .05), (sh('H1'), .6), (dur, .75)])
whine_f = env_pts([(0, 2300), (sh('D1'), 2500), (sh('D3', 'b'), 2650), (sh('E1'), 2350), (sh('G1') + 0.55, 2350), (sh('G1') + 2.2, 600),
                   (sh('G4', 'b'), 600), (sh('H1'), 2300), (dur, 2300)])
whine_a = env_pts([(0, 1), (sh('G1') + 0.55, 1), (sh('G1') + 2.0, 0), (sh('H1') - 0.01, 0), (sh('H1'), 1), (dur, 1)])
roar = lpf(np.cumsum(rng.standard_normal(n)) * 0.02 + rng.standard_normal(n) * 0.6, 900)
roar = roar / np.abs(roar).max()
ph = 2 * np.pi * np.cumsum(whine_f * (1 + 0.002 * np.sin(2 * np.pi * 5 * t))) / SR
whine = (np.sin(ph) + 0.4 * np.sin(2 * ph + 1)) * 0.12 * whine_a
wind = hpf(lpf(rng.standard_normal(n), 2500), 300); wind /= np.abs(wind).max()
ab = env_pts([(0, 0), (sh('D1') - 0.05, 0), (sh('D1') + 0.15, 1), (sh('D3', 'b') - 0.1, 1), (sh('D3', 'b'), 0), (dur, 0)])
rumble = lpf(rng.standard_normal(n), 120); rumble /= np.abs(rumble).max()
bed = lvl * (0.55 * roar * (0.3 + 0.7 * whine_a) + whine) + 0.18 * wind * (0.4 + 0.6 * lvl) + 0.6 * ab * rumble
sfx = 0.5 * bed

# ---- whoosh on the head-on pass ----
L = int(1.6 * SR); k = np.arange(L) / SR
wh = hpf(rng.standard_normal(L), 400) * np.exp(-((k - 0.55) / 0.22) ** 2)
add(sfx, lpf(wh, 4000) * 0.9, sh('D3') + 0.3)


# ---- cannon: 4 x 20 mm, ~64 rounds/s total ----
def round_():
    L = int(0.09 * SR); k = np.arange(L) / SR
    x = rng.standard_normal(L) * np.exp(-k / 0.006) + 1.6 * np.sin(2 * np.pi * 95 * k) * np.exp(-k / 0.03)
    return lpf(x, 3500)


for sid, bursts in (('C2', [(0.15, 1.6)]), ('C3', [(0.05, 1.05)])):
    for a, b in bursts:
        tt = sh(sid) + a
        while tt < sh(sid) + b and tt < sh(sid, 'b'):
            add(sfx, round_(), tt, 0.3 * rng.uniform(0.8, 1.0)); tt += 1 / 64 * rng.uniform(0.85, 1.15)


# ---- hits ----
HITS = [(0.08, 'ws'), (0.36, 'nose'), (0.56, 'nose'), (0.80, 'ws'), (1.02, 'intake'), (1.22, 'nose'), (1.48, 'intake'),
        (1.70, 'ws'), (1.92, 'nose'), (2.15, 'intake'), (-0.35, 'nose'), (2.45, 'nose')]
TAU0 = {'A': 0.0, 'F0': -1.55, 'F1': -1.55, 'F2': -1.0, 'F3': 0.15, 'F4': 0.85, 'H1': -3.05}


def clang(kind):
    L = int(0.5 * SR); k = np.arange(L) / SR
    fs = rng.uniform(900, 1300) * np.array([1, 1.47, 2.09, 2.76])
    x = sum(np.sin(2 * np.pi * f * k + rng.uniform(0, 6)) * np.exp(-k / rng.uniform(0.05, 0.12)) / (i + 1) for i, f in enumerate(fs))
    x += rng.standard_normal(L) * np.exp(-k / 0.01) * 1.5 + np.sin(2 * np.pi * 70 * k) * np.exp(-k / 0.05) * 1.2
    if kind == 'ws':
        cr = hpf(rng.standard_normal(L), 3000) * (rng.random(L) < 0.02) * np.exp(-k / 0.15) * 3
        x += cr
    if kind == 'intake':
        x += lpf(rng.standard_normal(L), 400) * np.exp(-k / 0.2) * 1.5
    return x / np.abs(x).max()


for sid, tau0 in TAU0.items():
    s = S[sid]
    for th, kind in HITS:
        at = s['a'] + (th - tau0)
        if s['a'] <= at < s['b']:
            add(sfx, clang(kind), at, 0.5)
# loop tail: the last shot (H2) ends right before the first hit; A starts with it

# ---- crash ----
c0 = sh('G3') + 0.3
L = int(2.6 * SR); k = np.arange(L) / SR
crunch = lpf(rng.standard_normal(L), 700) * np.exp(-k / 0.7) * 1.4 + hpf(rng.standard_normal(L), 1500) * (rng.random(L) < 0.01) * np.exp(-k / 0.5) * 3
crunch += np.sin(2 * np.pi * 45 * k * np.exp(-k)) * np.exp(-k / 0.35) * 1.2
add(sfx, crunch / np.abs(crunch).max(), c0, 0.85)
for j in range(6):   # trees snapping
    L = int(0.25 * SR); k = np.arange(L) / SR
    add(sfx, hpf(rng.standard_normal(L), 900) * np.exp(-k / 0.04), c0 + 0.1 + j * 0.18 + rng.uniform(0, 0.08), 0.35)
fire = lpf(rng.standard_normal(n), 500) * env_pts([(0, 0), (c0, 0), (c0 + 0.5, .5), (sh('G4', 'b'), .4), (sh('G4', 'b') + 0.05, 0), (dur, 0)])
sfx += 0.35 * fire / (np.abs(fire).max() + 1e-9)

sfx = np.tanh(sfx * 1.2) * 0.8
fade = np.minimum(1, t / 0.05) * np.minimum(1, (dur - t) / 0.08)
sfx *= fade


def wav(p, x):
    x = np.clip(x, -1, 1); st = (np.stack([x, x], 1) * 32767).astype('<i2')
    with wave.open(str(p), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(st.tobytes())


wav(d / 'sfx.wav', sfx)
# ---- voice ----
ins, fc = [], []
for k, s in enumerate(tl['scenes']):
    ins += ['-ss', f"{s['a']:.3f}", '-t', f"{s['b'] - s['a']:.3f}", '-i', s['file']]
    ms = int(s['at'] * 1000)
    fc.append(f"[{k}]aresample={SR},aformat=channel_layouts=stereo,afade=in:d=0.02,areverse,afade=in:d=0.05,areverse,adelay={ms}|{ms}[v{k}]")
nv = len(tl['scenes'])
fc.append(''.join(f'[v{k}]' for k in range(nv)) + f'amix=inputs={nv}:normalize=0:duration=longest,apad=whole_dur={dur}[v]')
import music_gen
music_gen.make(dur + 1, d / 'music.wav', 'dark', seed=11)
ins += ['-i', str(d / 'sfx.wav'), '-i', str(d / 'music.wav')]
fc.append(f"[{nv}]volume=0.62[s];[{nv + 1}]atrim=0:{dur},afade=in:d=0.05,afade=out:st={dur - 0.3}:d=0.3,volume=0.2[m]")
fc.append("[s][m]amix=inputs=2:normalize=0[bg]")
fc.append("[v]asplit[v1][v2];[bg][v2]sidechaincompress=threshold=0.04:ratio=3:attack=60:release=500[bgd]")
fc.append(f"[v1][bgd]amix=inputs=2:normalize=0,atrim=0:{dur},alimiter=limit=0.9:attack=5:release=80,loudnorm=I=-14:TP=-1.5:LRA=9[out]")
subprocess.run([FF, '-v', 'error', '-y'] + ins + ['-filter_complex', ';'.join(fc), '-map', '[out]', '-ar', str(SR), str(d / 'audio.wav')], check=True)
# words for subtitles (absolute times)
words = [dict(w, sc=i) for i, s in enumerate(tl['scenes']) for w in s['words']]
(d / 'subs_words.json').write_text(json.dumps(words, indent=0))
print('ok', d / 'audio.wav', dur)

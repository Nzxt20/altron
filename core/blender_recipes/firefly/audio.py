# Звук ролика: голос (кусками по сценам), мотор танка, лязг гусениц, выстрелы, музыка.
# venv/bin/python audio.py <dir> <plan.json>
# plan: {"dur": 10, "voice": [{"at": 0.4, "w0": 0, "w1": 8}], "fire": [8.2], "engine": [[t, level], ...], "music": true}
import sys, json, subprocess, wave
from pathlib import Path
import numpy as np
sys.path.insert(0, '<папка Альтрона>/core')

SR = 48000
d = Path(sys.argv[1]); plan = json.loads(Path(sys.argv[2]).read_text())
dur = plan['dur']; n = int(dur * SR)
rng = np.random.default_rng(5)


def lp(x, cut):
    a = np.exp(-2 * np.pi * cut / SR); y = np.empty_like(x); s = 0.0
    for i in range(len(x)):
        s = (1 - a) * x[i] + a * s; y[i] = s
    return y


def lpf(x, cut):   # быстрый ФНЧ через FFT
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / (1 + (f / cut) ** 4)
    return np.fft.irfft(X, len(x))


def hpf(x, cut):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= (f / cut) ** 4 / (1 + (f / cut) ** 4)
    return np.fft.irfft(X, len(x))


t = np.arange(n) / SR
# громкость мотора по времени
ek = np.array(plan.get('engine', [[0, 1], [dur, 1]]), dtype=float)
lvl = np.interp(t, ek[:, 0], ek[:, 1])
# мотор: низкий гул с гармониками, частота растёт с нагрузкой
f0 = 31 + 9 * lvl
ph = 2 * np.pi * np.cumsum(f0) / SR
eng = sum((0.9 / k) * np.sin(k * ph + rng.uniform(0, 6)) for k in range(1, 9))
eng += 1.2 * lpf(rng.standard_normal(n), 180)
eng *= 1 + 0.25 * np.sin(2 * np.pi * 7.5 * t)
eng = lpf(eng, 900) * (0.25 + 0.75 * lvl)
# лязг гусениц: короткие металлические щелчки, чаще на скорости
clank = np.zeros(n)
tt = 0.0
while tt < dur - 0.05:
    l_ = np.interp(tt, ek[:, 0], ek[:, 1])
    if l_ > 0.2:
        i = int(tt * SR); L = int(0.03 * SR)
        burst = hpf(rng.standard_normal(L), 1500) * np.exp(-np.arange(L) / (0.006 * SR))
        clank[i:i + L] += burst[:max(0, min(L, n - i))] * l_ * rng.uniform(0.4, 1)
    tt += 1 / (6 + 8 * max(l_, 0.1)) * rng.uniform(0.8, 1.2)
sfx = 0.5 * eng / (np.abs(eng).max() + 1e-9) + 0.18 * clank / (np.abs(clank).max() + 1e-9)
# выстрел 17-фунтовки: удар + низкий раскат + эхо
def ping():
    L = int(0.9 * SR); k = np.arange(L) / SR
    x = (np.sin(2 * np.pi * 2300 * k) + 0.6 * np.sin(2 * np.pi * 3710 * k) + 0.4 * np.sin(2 * np.pi * 5200 * k)) * np.exp(-k / 0.12)
    x += hpf(rng.standard_normal(L), 2000) * np.exp(-k / 0.01) * 2
    return 0.6 * x / np.abs(x).max()


evs = [{'t': ft, 'kind': 'fire', 'slow': 1.0} for ft in plan.get('fire', [])] + plan.get('fires', [])
for ev in evs:
    ft = ev['t']
    if ev['kind'] == 'hit_bounce':
        x = ping(); i = int(ft * SR); m = min(len(x), n - i); sfx[i:i + m] += x[:m]; continue
    i = int(ft * SR); L = int(2.8 * SR)
    k = np.arange(L) / SR
    crack = rng.standard_normal(L) * np.exp(-k / 0.025)
    boom = lpf(rng.standard_normal(L), 140) * np.exp(-k / 0.5) * 9
    thump = np.sin(2 * np.pi * 42 * k * np.exp(-k * 1.5)) * np.exp(-k / 0.18) * 1.4
    shot = crack + boom + thump
    shot = shot / np.abs(shot).max()
    echo = np.zeros(L); dl = int(0.45 * SR); echo[dl:] = lpf(shot[:-dl], 600) * 0.3
    shot = shot + echo
    if ev.get('slow', 1.0) < 0.99:   # замедление: ниже и длиннее
        f = ev['slow'] ** 0.5
        shot = np.interp(np.arange(0, L, f), np.arange(L), shot)
    if ev['kind'] == 'hit':
        shot = shot * 1.15
    L2 = len(shot)
    m = min(L2, n - i)
    sfx[i:i + m] += 1.1 * shot[:m]
    lvl_duck = np.ones(n)
sfx = np.tanh(sfx * 1.1) * 0.9


def wav_write(p, x):
    x = np.clip(x, -1, 1)
    st = (np.stack([x, x], 1) * 32767).astype('<i2') if x.ndim == 1 else (x * 32767).astype('<i2')
    with wave.open(str(p), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(st.tobytes())


wav_write(d / 'sfx.wav', sfx)
# голос
if 'voice_segs' in plan:
    ins = []
    for seg in plan['voice_segs']: ins += ['-i', seg['src']]
    nv = len(plan['voice_segs'])
    fc = ';'.join(f"[{k}]aresample={SR},aformat=channel_layouts=stereo,adelay={int(seg['at'] * 1000)}|{int(seg['at'] * 1000)}[a{k}]" for k, seg in enumerate(plan['voice_segs']))
    fc += ';' + ''.join(f'[a{k}]' for k in range(nv)) + f'amix=inputs={nv}:normalize=0:duration=longest[o]'
    subprocess.run(['ffmpeg', '-v', 'error', '-y'] + ins + ['-filter_complex', fc, '-map', '[o]', str(d / 'vseg_all.wav')], check=True)
    plan['voice'] = [{'at': 0.0, 'file': 'vseg_all.wav'}]
words = json.loads((d / 'words.json').read_text())['words'] if (d / 'words.json').exists() else []
src = d / 'voice.mp3'
parts = []
subs = []
for k, seg in enumerate(plan['voice']):
    if 'file' in seg:
        parts.append(d / seg['file']); continue
    w0, w1 = seg['w0'], seg['w1']
    a = max(0, words[w0]['s'] - 0.05); b = words[w1]['e'] + 0.12
    if 'file' in seg:
        src_k = d / seg['file']; a = 0; b = None
    p = d / f'vseg{k}.wav'
    cmd = ['ffmpeg', '-v', 'error', '-y', '-ss', f'{a:.3f}'] + (['-t', f'{b - a:.3f}'] if b else []) + ['-i', str(seg.get('src', src))] + \
          ['-af', f'afade=in:d=0.02,areverse,afade=in:d=0.04,areverse,adelay={int(seg["at"] * 1000)}|{int(seg["at"] * 1000)},apad=whole_dur={dur}', '-ar', str(SR), '-ac', '2', str(p)]
    subprocess.run(cmd, check=True)
    parts.append(p)
    for w in words[w0:w1 + 1]:
        subs.append({'w': w['w'], 's': w['s'] - a + seg['at'], 'e': w['e'] - a + seg['at']})
if subs: (d / 'subs_words.json').write_text(json.dumps(subs, indent=0))
ins = []
for p in parts: ins += ['-i', str(p)]
nv = len(parts)
mix_v = ''.join(f'[{i}]' for i in range(nv)) + f'amix=inputs={nv}:normalize=0:duration=longest,apad=whole_dur={dur}[v]'
inputs = ins + ['-i', str(d / 'sfx.wav')]
fc = mix_v + f';[{nv}]volume=0.55[s]'
last = '[s]'
if plan.get('music', True):
    import music_gen
    mp = d / 'music.wav'
    music_gen.make(dur, mp, plan.get('mood', 'epic'), seed=4)
    inputs += ['-i', str(mp)]
    fc += f';[{nv + 1}]volume=0.22,atrim=0:{dur}[m];[s][m]amix=inputs=2:normalize=0[sm]'
    last = '[sm]'
# приглушение фона под голос
fc += f';[v]asplit[v1][v2];{last}[v2]sidechaincompress=threshold=0.03:ratio=5:attack=40:release=400[bg];[v1][bg]amix=inputs=2:normalize=0,atrim=0:{dur},loudnorm=I=-14:TP=-1.5:LRA=11[out]'
subprocess.run(['ffmpeg', '-v', 'error', '-y'] + inputs + ['-filter_complex', fc, '-map', '[out]', '-ar', str(SR), str(d / 'audio.wav')], check=True)
print('ok', d / 'audio.wav')

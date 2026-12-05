# Раскадровка полного ролика Firefly: каждая фраза → свои планы. python3 plan_full.py <video_dir> <out_shots.json>
import json, sys, subprocess
from pathlib import Path

d = Path(sys.argv[1]); out = Path(sys.argv[2])
V = json.loads((d / 'voice_scenes.json').read_text())
FPS = int(sys.argv[3]) if len(sys.argv) > 3 else 30
T0, GAP, TAIL = 0.3, 0.22, 1.3


def T(name, x0, **kw):
    """шаблоны планов (смещения камеры — относительно танка; танк едет по +X)"""
    base = {
        'front34': dict(v=5.0, follow=0.8, cam=[7.6, -2.7, 1.3], cam2=[7.0, -2.5, 1.2], tgt=[0.3, 0, 1.3], lens=22, fstop=2.8),
        'side': dict(v=6.0, follow=0.85, cam=[3.2, -5.1, 1.0], cam2=[1.2, -5.0, 0.95], tgt=[0, 0, 1.0], tgt2=[-1, 0, 1.05], lens=22, fstop=2.4),
        'rear': dict(v=5.0, follow=0.8, dust=False, cam=[-7.5, -3.4, 2.0], cam2=[-6.6, -3.1, 2.0], tgt=[0.3, 0, 1.3], lens=34, fstop=3.2),
        'flyby': dict(v=7.0, follow=False, cam=[2.0, -4.6, 0.9], cam2=[2.6, -4.4, 0.9], tgt=[0, 0, 1.3], lens=20, fstop=2.8),
        'drone': dict(v=5.0, cam=[-11, -4.5, 12], cam2=[-7, -4, 12.5], tgt=[3, 0, 1], lens=26, fstop=11, clamp=False, hand=0.08),
        'barrel': dict(v=3.0, follow=0.85, cam=[5.2, -3.2, 1.9], cam2=[6.0, -3.6, 1.95], tgt=[1.5, 0, 1.9], lens=24, fstop=2.8, hand=0.015),
        'turret': dict(v=3.0, follow=0.8, cam=[-3.5, -5.2, 3.0], cam2=[0.5, -5.0, 2.9], tgt=[0.3, 0, 1.8], lens=24, fstop=2.8, hand=0.02),
        'turret_left': dict(v=3.0, follow=0.8, cam=[-3.0, 3.9, 3.6], cam2=[0.5, 3.8, 3.5], tgt=[0.3, 0, 1.8], lens=24, fstop=2.8, hand=0.02),
        'troops': dict(v=1.6, cam=[4.5, -6.2, 1.5], cam2=[3.5, -5.8, 1.45], tgt=[0, -1.2, 1.4], lens=24, fstop=4.0,
                       troops=[[3.0, -2.7], [0.0, -3.0], [-3.5, -2.6], [-7.0, -2.9]]),
        'column_drone': dict(v=5.0, cam=[6, -4, 6], cam2=[3, -3.5, 6.5], tgt=[-8, 0, 0.5], lens=26, fstop=8, clamp=False,
                             column=[[-15, 0], [-30, 0]], hand=0.06),
        'gunfire': dict(v=1.5, follow=0.9, slow=0.4, fire=0.5, recoil=0.6, kick=1.0, cam=[7.5, -3.4, 2.1], cam2=[7.2, -3.2, 2.05],
                        tgt=[1.8, 0, 1.9], lens=24, fstop=3.2, hand=0.01),
        'column_side': dict(v=5.0, cam=[3, -4.2, 1.4], cam2=[-1, -4.0, 1.35], tgt=[-4, 0, 1.4], lens=22, fstop=4,
                            column=[[-15, 0], [-30, 0]]),
    }[name]
    base.update(x0=x0); base.update(kw)
    return base


def scene_shots(k, D):
    """список (начало_сек_в_сцене, шаблон-словарь) для сцены k длительностью D"""
    if k == 0:
        return [(0, T('front34', 40)), (2.75, T('side', 60)),
                (4.6, dict(T('front34', 80), stop=0.85, brake=0.7, fire=1.0,
                           cam=[6.6, -2.6, 1.3], cam2=[5.8, -2.4, 1.25], tgt=[0.8, 0, 1.6], lens=22, fstop=3.2)),
                (6.25, T('barrel', 100))]
    if k == 1:
        return [(0, T('drone', 20)),
                (1.8, dict(no_ff=True, x0=100, v=0, tiger=dict(x0=175, v=1.2), cam_on='tiger',
                           cam=[-7.5, -3.0, 1.0], cam2=[-6.3, -2.8, 0.95], tgt=[0, 0, 1.7], lens=24, fstop=2.8)),
                (4.05, dict(no_ff=True, x0=100, v=0, tiger=dict(x0=172, v=0.8), cam_on='tiger', bounce=True,
                            fire=2.33, hit=2.46, cam=[-6, -4.5, 1.3], cam2=[-5.5, -4.0, 1.25], tgt=[-1, 0, 1.6], lens=28, fstop=3.2,
                            hit_shake=0.05))]
    if k == 2:
        return [(0, T('gunfire', 30)), (1.85, T('turret', 50)), (4.35, T('rear', 70)), (6.7, T('side', 110))]
    if k == 3:
        return [(0, T('flyby', 20)), (2.75, T('front34', 60)),
                (5.15, dict(v=2.0, slow=0.35, fire=0.15, recoil=0.5, kick=1.4, x0=95, cam=[2.2, -5.6, 2.1], cam2=[2.4, -5.3, 2.1],
                            tgt=[1.6, 0, 2.1], lens=32, fstop=3.5, hand=0.01, dust_life=60)),
                (7.35, T('turret', 120))]
    if k == 4:
        return [(0, T('front34', 130)),
                (2.3, dict(v=4.0, x0=40, stop=1.9, brake=1.0, fire=2.2, recoil=0.0, kick=2.8,
                           cam=[6, -6.5, 1.3], cam2=[5.5, -6.0, 1.3], tgt=[0, 0, 1.3], lens=24, fstop=3.5))]
    if k == 5:
        return [(0, T('troops', 30)),
                (3.1, dict(T('front34', 70), v=4.0, troops=[[4.5, -2.8], [1.0, -3.0]], cam=[11, -3.4, 1.0], cam2=[8.5, -3.0, 0.95])),
                (5.5, T('side', 140))]
    if k == 6:
        return [(0, T('side', 20)), (2.3, T('turret', 50)), (5.2, T('barrel', 80)),
                (7.35, dict(v=2.0, slow=0.5, fire=0.77, recoil=0.3, x0=120, cam=[2.2, -5.6, 2.1], cam2=[2.4, -5.3, 2.1],
                            tgt=[1.6, 0, 2.1], lens=30, fstop=3.5, hand=0.01))]
    if k == 7:
        return [(0, T('turret_left', 60)), (2.85, T('rear', 150))]
    if k == 8:
        return [(0, T('column_drone', 60)), (3.0, T('column_side', 120))]
    if k == 9:
        return [(0, T('front34', 125)),
                (2.1, T('barrel', 30))]
    if k == 10:
        return [(0, dict(T('front34', 100), stop=0.7, brake=0.6, fire=0.82,
                         cam=[6.6, -2.6, 1.3], cam2=[5.8, -2.4, 1.25], tgt=[0.8, 0, 1.6], lens=22, fstop=3.2)),
                (1.0, dict(no_ff=True, x0=110, v=0, tiger=dict(x0=185, v=1.0), cam_on='tiger', fire=0.08, hit=0.21,
                           cam=[-6.5, -4.8, 1.4], cam2=[-5.6, -4.4, 1.35], tgt=[0.6, 0, 1.7], lens=24, fstop=3.5, hit_shake=0.15)),
                (3.7, T('gunfire', 150))]
    if k == 11:
        return [(0, T('flyby', 60)), (2.1, T('front34', 100))]


shots, words, voice_segs, fires, eng = [], [], [], [], []
t = T0
for sc in V['scenes']:
    k, D = sc['i'], sc['dur']
    S = t
    E = S + D + (GAP if k < len(V['scenes']) - 1 else TAIL)
    if k == 0: S_vis = 0.0
    else: S_vis = S
    voice_segs.append({'at': round(S, 3), 'src': str(d / sc['file'])})
    for w in sc['words']:
        words.append({'w': w['w'], 's': round(w['s'] + S, 3), 'e': round(w['e'] + S, 3)})
    lst = scene_shots(k, D)
    for j, (st, sh) in enumerate(lst):
        a = S + st if j else S_vis
        b = (S + lst[j + 1][0]) if j + 1 < len(lst) else E
        f0 = int(round(a * FPS)) + 1; f1 = int(round(b * FPS))
        sh = dict(sh); sh['f0'] = f0; sh['f1'] = f1; sh['scene'] = k
        if not sh.get('follow', True) and 'anchor_t' not in sh:
            sh['anchor_t'] = (f1 - f0) / FPS * sh.get('slow', 1.0) / 2
        shots.append(sh)
        sl = sh.get('slow', 1.0)
        for key in ('fire', 'hit'):
            if sh.get(key) is not None and not (key == 'fire' and sh.get('no_ff')):
                fires.append({'t': round((f0 - 1) / FPS + sh[key] / sl, 3), 'kind': 'hit_bounce' if (key == 'hit' and sh.get('bounce')) else key,
                              'slow': sl})
        lvl = 0.25 if sh.get('no_ff') else min(1.0, sh.get('v', 5) / 6)
        eng.append([round((f0 - 1) / FPS, 3), lvl]); eng.append([round(f1 / FPS, 3), lvl])
    t = E
dur = round(shots[-1]['f1'] / FPS, 3)
out.write_text(json.dumps(shots, indent=0))
(d / 'subs_words.json').write_text(json.dumps(words, indent=0))
(d / 'plan.json').write_text(json.dumps({'dur': dur, 'voice_segs': voice_segs, 'fires': fires, 'engine': eng, 'music': True, 'mood': 'epic'}, indent=1))
print('shots', len(shots), 'frames', shots[-1]['f1'], 'dur', dur)
for s in shots: print(s['scene'], s['f0'], s['f1'], round((s['f1'] - s['f0'] + 1) / FPS, 2), {k: v for k, v in s.items() if k in ('fire', 'hit', 'slow', 'no_ff', 'stop')})

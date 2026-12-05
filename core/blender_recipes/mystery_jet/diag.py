# 2D mechanism diagram over a blurred real frame: shells fall in an arc, the diving jet catches them.
# python diag.py <video_dir> <bg.png> <first_frame> <n_frames>
import sys, math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance
import numpy as np

D = Path(sys.argv[1]); BG = sys.argv[2]; F0 = int(sys.argv[3]); NF = int(sys.argv[4])
OUT = D / 'frames'; OUT.mkdir(exist_ok=True)
FONTS = '<папка Альтрона>/assets/fonts/'
W, H = 1080, 1920
SS = 2   # supersampling
f_lab = ImageFont.truetype(FONTS + 'Montserrat-ExtraBold.ttf', 60 * SS)
f_sm = ImageFont.truetype(FONTS + 'Montserrat-Bold.ttf', 44 * SS)

bg = Image.open(BG).convert('RGB').resize((W, H))
bg = bg.filter(ImageFilter.GaussianBlur(10))
bg = ImageEnhance.Brightness(bg).enhance(0.8)
bg = ImageEnhance.Color(bg).enhance(1.0)

# jet silhouette from the model's side view (own render)
sil = Image.open(sys.argv[5] if len(sys.argv) > 5 else str(D / 'jet_side.png')).convert('RGB')
a = np.asarray(sil).astype(float).max(axis=2)
ys, xs = np.where(a > 8)
sil = sil.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
mask = Image.fromarray((np.clip(np.asarray(sil).astype(float).max(axis=2) * 4, 0, 255)).astype(np.uint8))
JW = 230 * SS
mask = mask.resize((JW, int(mask.height * JW / mask.width)), Image.LANCZOS).transpose(Image.FLIP_LEFT_RIGHT)

P0 = np.array([120.0, 400.0]) * SS
ANG = math.radians(17)
d = np.array([math.cos(ANG), math.sin(ATAN := ANG)])
TOT = 11.0


def shell(t):   # along the dive line, slowing down (drag), dropping (gravity)
    s = 840 * SS * (1 - math.exp(-t / 4.0)) / (1 - math.exp(-TOT / 4.0))
    g = 420 * SS * (t / TOT) ** 2
    return P0 + d * s + np.array([0, g])


PM = shell(TOT)
CTRL = P0 + d * 0.32 * np.linalg.norm(PM - P0)


def jetp(t):     # steeper, faster: quadratic bezier with the same start tangent, speeding up
    u = (t / TOT) ** 1.35
    return (1 - u) ** 2 * P0 + 2 * (1 - u) * u * CTRL + u * u * PM


def ease(x):
    x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)


def arrow(dr, p_from, p_to, col, wdt):
    # curved arrow: quadratic bezier with a side bulge, then a head
    p_from, p_to = np.array(p_from), np.array(p_to)
    mid = (p_from + p_to) / 2 + np.array([-(p_to - p_from)[1], (p_to - p_from)[0]]) * 0.25
    pts = [tuple((1 - u) ** 2 * p_from + 2 * (1 - u) * u * mid + u * u * p_to) for u in np.linspace(0, 1, 40)]
    dr.line(pts[:-3], fill=col, width=wdt, joint='curve')
    tip = np.array(pts[-1]); back = np.array(pts[-5]); v = tip - back; v /= np.linalg.norm(v)
    nrm = np.array([-v[1], v[0]])
    L = wdt * 2.6
    dr.polygon([tuple(tip), tuple(tip - v * L + nrm * L * 0.6), tuple(tip - v * L - nrm * L * 0.6)], fill=col)


def label(dr, xy, txt, col, font, alpha=1.0, anchor='la'):
    x, y = xy
    c = tuple(int(v) for v in col) + (int(255 * alpha),)
    for dx, dy in ((3, 3), (2, 2), (-2, 2), (2, -2), (-2, -2)):
        dr.text((x + dx * SS, y + dy * SS), txt, font=font, fill=(0, 0, 0, int(170 * alpha)), anchor=anchor)
    dr.text((x, y), txt, font=font, fill=c, anchor=anchor)


for k in range(NF):
    t = k / 30.0
    T = NF / 30.0
    im = bg.copy().resize((W * SS, H * SS))
    ov = Image.new('RGBA', im.size, (0, 0, 0, 0)); dr = ImageDraw.Draw(ov)
    fade = ease(t / 0.3) * ease((T - t) / 0.08)
    # faint grid
    for gx in range(0, W * SS, 120 * SS):
        dr.line([(gx, 0), (gx, H * SS)], fill=(255, 255, 255, int(28 * fade)), width=SS)
    for gy in range(0, H * SS, 120 * SS):
        dr.line([(0, gy), (W * SS, gy)], fill=(255, 255, 255, int(28 * fade)), width=SS)
    # straight dive line (dashed) for reference
    for i in range(0, 26):
        a_ = P0 + d * (i * 40 * SS); b_ = P0 + d * (i * 40 * SS + 20 * SS)
        dr.line([tuple(a_), tuple(b_)], fill=(30, 40, 60, int(110 * fade)), width=3 * SS)
    # shells: arc drawn 0.25 .. 2.1 s
    ps = ease((t - 0.25) / 1.85)
    n = int(ps * 220)
    pts = [tuple(shell(TOT * i / 220)) for i in range(n + 1)]
    if len(pts) > 1:
        dr.line(pts, fill=(40, 20, 0, int(110 * fade)), width=13 * SS, joint='curve')
        dr.line(pts, fill=(255, 140, 30, int(255 * fade)), width=7 * SS, joint='curve')
    for s_ in range(0, 12):   # one dot per second: closer together = slower
        if s_ / TOT <= ps:
            p = shell(s_)
            r = 11 * SS
            dr.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=(255, 200, 90, int(255 * fade)), outline=(120, 50, 0, int(255 * fade)), width=2 * SS)
    if t > 0.9:
        al = ease((t - 0.9) / 0.35) * fade
        label(dr, (P0[0] + 300 * SS, P0[1] + 0 * SS), 'SHELLS', (255, 190, 70), f_lab, al)
        label(dr, (P0[0] + 300 * SS, P0[1] + 70 * SS), 'slow down + fall', (255, 225, 170), f_sm, al)
    # jet path 2.1 .. 3.9 s
    pj = ease((t - 1.95) / 1.5)
    nj = int(pj * 220)
    pts = [tuple(jetp(TOT * i / 220)) for i in range(nj + 1)]
    if len(pts) > 1:
        dr.line(pts, fill=(0, 20, 50, int(120 * fade)), width=13 * SS, joint='curve')
        dr.line(pts, fill=(255, 255, 255, int(255 * fade)), width=7 * SS, joint='curve')
        for s_ in range(0, 12):
            if s_ / TOT <= pj:
                p = jetp(s_); r = 9 * SS
                dr.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=(200, 240, 255, int(255 * fade)))
    if t > 2.3:
        al = ease((t - 2.3) / 0.35) * fade
        q = jetp(TOT * 0.45)
        label(dr, (q[0] - 330 * SS, q[1] + 90 * SS), 'JET', (255, 255, 255), f_lab, al)
        label(dr, (q[0] - 330 * SS, q[1] + 160 * SS), 'dives steeper,', (255, 255, 255), f_sm, al)
        label(dr, (q[0] - 330 * SS, q[1] + 212 * SS), 'faster', (255, 255, 255), f_sm, al)
    # jet icon: rides its path (or sits at the start)
    tj = TOT * pj
    pos = jetp(tj); pos2 = jetp(min(TOT, tj + 0.05)) if tj < TOT - 0.06 else pos + (pos - jetp(tj - 0.05))
    ang = math.degrees(math.atan2(pos2[1] - pos[1], pos2[0] - pos[0]))
    jm = mask.rotate(-ang, expand=True, resample=Image.BICUBIC)
    icon = Image.new('RGBA', jm.size, (235, 245, 255, 0)); icon.putalpha(jm.point(lambda v: int(v * fade)))
    ov.alpha_composite(icon, (int(pos[0] - jm.width / 2), int(pos[1] - jm.height / 2)))
    # fired-here marker
    al0 = fade
    label(dr, (P0[0] - 40 * SS, P0[1] - 150 * SS), 'FIRES HERE', (255, 255, 255), f_sm, al0)
    # impact: red ring + curved red arrow 3.7 s ..
    if t > 3.35:
        al = ease((t - 3.35) / 0.3) * fade
        pul = 1 + 0.15 * math.sin((t - 3.35) * 14)
        r = 34 * SS * pul
        dr.ellipse([PM[0] - r, PM[1] - r, PM[0] + r, PM[1] + r], outline=(235, 30, 30, int(255 * al)), width=8 * SS)
        arrow(dr, (PM[0] - 420 * SS, PM[1] - 40 * SS), (PM[0] - 46 * SS, PM[1] + 8 * SS), (230, 25, 25, int(255 * al)), 16 * SS)
        label(dr, (PM[0] - 470 * SS, PM[1] - 110 * SS), '11 s LATER: HIT', (255, 80, 70), f_lab, al, anchor='ma')
    im = im.convert('RGBA'); im.alpha_composite(ov)
    im = im.convert('RGB').resize((W, H), Image.LANCZOS)
    im.save(OUT / f'f_{F0 + k:04d}.png')
print('diag', NF, 'frames from', F0)

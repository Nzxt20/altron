# Вставки к фразам: чертёж пушки, карта Ла-Манша, карточки дат/чисел.
# venv/bin/python inserts.py <src_frames> <dst_frames> [--only K] [--sheet out.jpg]
# dst = копия src (симлинки), вставки пишутся поверх нужных кадров (кадры как в full_shots24: 24 fps).
import sys, os, math, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BL = Path(__file__).resolve().parent
INS = BL / 'ins'
FONTS = '<папка Альтрона>/assets/fonts/'
W0, H0 = 723, 1286
S = 2                       # суперсэмплинг
W, H = W0 * S, H0 * S
FPS = 24
YEL = (255, 215, 0); WHITE = (255, 255, 255); ORANGE = (255, 140, 30); RED = (235, 50, 40)
BLUE_D = np.array([8, 30, 56]); BLUE_L = np.array([150, 215, 255])


def font(sz, w='ExtraBold'):
    return ImageFont.truetype(FONTS + ('Anton-Regular.ttf' if w == 'Anton' else f'Montserrat-{w}.ttf'), int(sz * S))


def ease(u): u = min(1, max(0, u)); return u * u * (3 - 2 * u)


# ---------- чертёж ----------
def blueprint_layer(view):
    im = Image.open(INS / f'bp_{view}.png').convert('RGBA')
    a = np.asarray(im).astype(np.float32) / 255
    L = a[..., :3].mean(-1)
    col = BLUE_D[None, None] * 0.25 + (BLUE_L[None, None] - BLUE_D[None, None] * 0.25) * (0.35 + 0.65 * L[..., None])
    ed = np.asarray(Image.fromarray((L * 255).astype(np.uint8)).filter(ImageFilter.FIND_EDGES)).astype(np.float32) / 255
    ea = np.asarray(im.split()[3].filter(ImageFilter.FIND_EDGES)).astype(np.float32) / 255
    e = np.clip(ed * 2.2 + ea, 0, 1)[..., None]
    col = col * (1 - e) + np.array([235, 248, 255])[None, None] * e
    out = np.dstack([np.clip(col, 0, 255), a[..., 3:] * 255 * 0.92]).astype(np.uint8)
    return Image.fromarray(out, 'RGBA')


def gun_row(view):
    al = np.asarray(Image.open(INS / f'bp_{view}.png').split()[3])
    col = al[:, 1420]; ys = np.nonzero(col > 128)[0]
    return float(ys.mean()) if len(ys) else 400.0


BP = {}


def bp_bg(t):
    g = np.linspace(0, 1, H)[:, None]
    base = (np.array([10, 38, 70]) * (1 - g[..., None]) + np.array([6, 22, 44]) * g[..., None]) * np.ones((1, W, 1))
    img = Image.fromarray(base.astype(np.uint8), 'RGB').convert('RGBA')
    d = ImageDraw.Draw(img)
    step = 36 * S
    off = int(t * 6 * S) % step
    for x in range(-step, W + step, step): d.line([(x + off, 0), (x + off, H)], fill=(90, 150, 210, 40), width=S)
    for y in range(-step, H + step, step): d.line([(0, y + off), (W, y + off)], fill=(90, 150, 210, 40), width=S)
    for x in range(-step * 5, W + step * 5, step * 5): d.line([(x + off, 0), (x + off, H)], fill=(110, 170, 230, 70), width=S)
    for y in range(-step * 5, H + step * 5, step * 5): d.line([(0, y + off), (W, y + off)], fill=(110, 170, 230, 70), width=S)
    return img


def label(d, xy, text, sub=None, color=YEL, size=46, anchor_pt=None, a=1.0):
    if a <= 0: return
    x, y = xy
    fa = int(255 * a)
    if anchor_pt:
        d.line([anchor_pt, (x, y + 30 * S)], fill=color + (fa,), width=3 * S)
        r = 9 * S; d.ellipse([anchor_pt[0] - r, anchor_pt[1] - r, anchor_pt[0] + r, anchor_pt[1] + r], fill=color + (fa,))
    f = font(size)
    tw = d.textlength(text, font=f)
    d.text((x - tw / 2 + 3 * S, y + 3 * S), text, font=f, fill=(0, 0, 0, int(fa * 0.6)))
    d.text((x - tw / 2, y), text, font=f, fill=color + (fa,))
    if sub:
        f2 = font(size * 0.6, 'SemiBold'); tw2 = d.textlength(sub, font=f2)
        d.text((x - tw2 / 2, y + size * 1.15 * S), sub, font=f2, fill=WHITE + (fa,))


def blueprint(t, dur, kind):
    """kind: gun | recoil_removed | cylinders | breech"""
    u = t / dur
    img = bp_bg(t)
    d = ImageDraw.Draw(img)
    view = 'side' if kind == 'gun' else 'top'
    lay = BP.setdefault(view, blueprint_layer(view))
    gy = BP.setdefault(view + '_gy', gun_row(view))
    if view == 'side':
        crop = (330, 120, 1600, 700)
    else:
        crop = (560, int(gy - 260), 1300, int(gy + 260))
    zoom = 1.0 + 0.07 * ease(u)
    cw = crop[2] - crop[0]
    tw_ = int(W * 0.98 * zoom); sc_ = tw_ / cw
    th_ = int((crop[3] - crop[1]) * sc_)
    part = lay.crop(crop).resize((tw_, th_), Image.LANCZOS)
    cx, cy = W // 2, int(H * 0.40)
    ox, oy = cx - tw_ // 2, cy - th_ // 2
    img.alpha_composite(part, (ox, oy))
    P = lambda px, py: (ox + (px - crop[0]) * sc_, oy + (py - crop[1]) * sc_)
    hl = Image.new('RGBA', (W, H), (0, 0, 0, 0)); hd = ImageDraw.Draw(hl)
    pulse = 0.75 + 0.25 * math.sin(t * 6)
    a1 = ease((t - 0.25) / 0.35); a2 = ease((t - 0.7) / 0.35)
    title = {'gun': 'ORDNANCE QF 17-POUNDER', 'recoil_removed': "BRIGHTY'S FIX · 1943", 'cylinders': "KILBOURN'S REDESIGN", 'breech': "KILBOURN'S REDESIGN"}[kind]
    ft = font(34, 'Bold'); twt = d.textlength(title, font=ft)
    d.text((W / 2 - twt / 2, 90 * S), title, font=ft, fill=(170, 220, 255, 230))
    d.line([(W / 2 - twt / 2, 136 * S), (W / 2 + twt / 2, 136 * S)], fill=(170, 220, 255, 160), width=2 * S)
    if kind == 'gun':
        x0, x1 = 905, 1545
        hd.rounded_rectangle([*P(x0, gy - 16), *P(x1, gy + 16)], radius=8 * S, fill=ORANGE + (int(150 * pulse * a1),))
        hl = hl.filter(ImageFilter.GaussianBlur(6 * S)); img.alpha_composite(hl)
        d = ImageDraw.Draw(img)
        # размерная линия калибра у дульного тормоза
        mx_, my_ = P(1520, gy)
        label(d, (W * 0.5, oy + th_ + 40 * S), '17-POUNDER', 'Britain\'s most powerful tank gun', YEL, 64, P(1200, gy + 14), a1)
        label(d, (mx_ - 150 * S, oy - 60 * S), '76.2 mm', 'calibre', WHITE, 58, P(1520, gy - 18), a2)
    elif kind in ('recoil_removed', 'cylinders'):
        for sgn in (-1, 1):
            y0 = gy + sgn * 34
            L0, L1 = (760, 900) if kind == 'recoil_removed' else (790, 880)
            hd.rounded_rectangle([*P(L0, y0 - 11), *P(L1, y0 + 11)], radius=6 * S,
                                 fill=(RED if kind == 'recoil_removed' else ORANGE) + (int(200 * pulse * a1),))
        hl = hl.filter(ImageFilter.GaussianBlur(3 * S)); img.alpha_composite(hl)
        d = ImageDraw.Draw(img)
        if kind == 'recoil_removed':
            for sgn in (-1, 1):
                c_ = P(830, gy + sgn * 34); r = 26 * S * a2
                if a2 > 0:
                    d.line([(c_[0] - r, c_[1] - r), (c_[0] + r, c_[1] + r)], fill=RED + (255,), width=7 * S)
                    d.line([(c_[0] - r, c_[1] + r), (c_[0] + r, c_[1] - r)], fill=RED + (255,), width=7 * S)
            label(d, (W * 0.5, oy + th_ + 30 * S), 'RECOIL SYSTEM REMOVED', 'gun locked · hull takes the blast', YEL, 44, P(830, gy + 46), a1)
        else:
            label(d, (W * 0.5, oy + th_ + 30 * S), 'SHORTER CYLINDERS', 'one on each side of the gun', YEL, 54, P(835, gy + 46), a1)
    elif kind == 'breech':
        ang = 90 * ease((t - 0.3) / 1.0)
        c_ = P(840, gy); bw, bh = 60 * sc_, 40 * sc_
        pts = []
        for (px, py) in ((-bw / 2, -bh / 2), (bw / 2, -bh / 2), (bw / 2, bh / 2), (-bw / 2, bh / 2)):
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            pts.append((c_[0] + px * ca - py * sa, c_[1] + px * sa + py * ca))
        hd.polygon(pts, fill=ORANGE + (int(220 * pulse),)); hl = hl.filter(ImageFilter.GaussianBlur(2 * S)); img.alpha_composite(hl)
        d = ImageDraw.Draw(img)
        d.polygon(pts, outline=WHITE + (255,), width=3 * S)
        r = 80 * sc_
        d.arc([c_[0] - r, c_[1] - r, c_[0] + r, c_[1] + r], start=-90, end=-90 + ang, fill=YEL + (255,), width=5 * S)
        label(d, (W * 0.5, oy + th_ + 30 * S), 'BREECH TURNED 90°', 'loader moves to the left side', YEL, 54, P(840, gy + 30), a1)
    vig(img)
    return img


def vig(img):
    v = Image.new('L', (W, H), 0); dv = ImageDraw.Draw(v)
    dv.ellipse([-W * 0.3, -H * 0.15, W * 1.3, H * 1.15], fill=255)
    v = v.filter(ImageFilter.GaussianBlur(120 * S))
    dark = Image.new('RGBA', (W, H), (0, 0, 0, 255)); dark.putalpha(Image.eval(v, lambda p: int((255 - p) * 0.55)))
    img.alpha_composite(dark)


# ---------- карта ----------
ENG = [(-5.71, 50.06), (-5.2, 49.96), (-5.07, 50.15), (-4.6, 50.33), (-4.14, 50.37), (-3.64, 50.22), (-3.5, 50.4), (-3.4, 50.62), (-2.94, 50.72),
       (-2.6, 50.62), (-2.45, 50.52), (-2.4, 50.6), (-2.25, 50.62), (-2.06, 50.57), (-1.95, 50.69), (-1.75, 50.73), (-1.55, 50.71), (-1.3, 50.84), (-1.1, 50.79),
       (-0.79, 50.73), (-0.4, 50.81), (-0.14, 50.82), (0.24, 50.73), (0.57, 50.85), (0.97, 50.91), (1.18, 51.08), (1.37, 51.14), (1.44, 51.38),
       (0.9, 51.5), (0.6, 51.55), (1.0, 51.8), (1.75, 52.1), (1.8, 55.0), (-4.2, 55.0), (-4.4, 52.2), (-5.3, 51.88), (-5.05, 51.68), (-4.3, 51.66),
       (-3.94, 51.6), (-3.17, 51.47), (-2.7, 51.5), (-2.98, 51.35), (-3.47, 51.2), (-4.12, 51.21), (-4.52, 51.02), (-4.94, 50.54), (-5.08, 50.42),
       (-5.48, 50.21)]
IOW = [(-1.58, 50.67), (-1.3, 50.77), (-1.07, 50.68), (-1.2, 50.58), (-1.48, 50.63)]
FRA = [(3.0, 51.3), (2.37, 51.05), (1.85, 50.95), (1.6, 50.73), (1.55, 50.4), (1.6, 50.2), (1.08, 49.93), (0.37, 49.76), (0.1, 49.49), (0.2, 49.43),
       (0.07, 49.36), (-0.25, 49.29), (-0.62, 49.34), (-1.05, 49.39), (-1.2, 49.33), (-1.25, 49.42), (-1.26, 49.67), (-1.62, 49.65), (-1.94, 49.72),
       (-1.88, 49.53), (-1.6, 48.84), (-1.51, 48.64), (-2.02, 48.65), (-2.76, 48.53), (-3.45, 48.83), (-3.98, 48.73), (-4.75, 48.4), (-4.75, 45.0), (6.0, 45.0), (6.0, 51.3)]
LON0, LON1, LAT0, LAT1 = -5.2, 1.6, 48.6, 51.7


def mapcard(t, dur):
    u = t / dur
    zoom = 1.0 + 0.35 * ease(u)
    focus = (-2.25, 50.62)
    k = math.cos(math.radians(50))
    mw = W * 1.0; sx = mw / ((LON1 - LON0) * k) * zoom; sy = sx / k * k  # ед. на градус
    sy = sx * 1.0 / k * k
    cxp, cyp = W / 2, H * 0.40
    fx = (focus[0] - LON0) * k; fy = (LAT1 - focus[1])
    cx0 = ((LON1 - LON0) * k) / 2; cy0 = (LAT1 - LAT0) / 2
    mxp = cx0 + (fx - cx0) * ease(u) * 0.6; myp = cy0 + (fy - cy0) * ease(u) * 0.6
    def P(lon, lat):
        return (cxp + ((lon - LON0) * k - mxp) * sx, cyp + ((LAT1 - lat) - myp) * sx)
    img = Image.new('RGBA', (W, H), (12, 30, 52, 255))
    d = ImageDraw.Draw(img)
    for lo in range(-6, 3):
        d.line([P(lo, 47), P(lo, 53)], fill=(60, 100, 140, 80), width=S)
    for la in range(47, 54):
        d.line([P(-7, la), P(3, la)], fill=(60, 100, 140, 80), width=S)
    for poly in (ENG, IOW, FRA):
        d.polygon([P(*p) for p in poly], fill=(70, 82, 58, 255))
        ring = poly + [poly[0]]
        for a_, b_ in zip(ring, ring[1:]):
            if (a_[1] >= 54.9 and b_[1] >= 54.9) or (a_[1] <= 45.1 and b_[1] <= 45.1) or (a_[0] >= 2.9 and b_[0] >= 2.9) or (a_[1] >= 54.9 or b_[1] >= 54.9) and abs(a_[0] - b_[0]) < 0.2: continue
            d.line([P(*a_), P(*b_)], fill=(220, 230, 210, 255), width=3 * S)
    fl = font(30, 'SemiBold')
    for name, (lo, la) in (('ENGLAND', (-1.8, 51.3)), ('FRANCE', (0.6, 49.1))):
        x, y = P(lo, la); tw = d.textlength(name, font=fl)
        d.text((x - tw / 2, y), name, font=fl, fill=(200, 210, 200, 200) if name != 'ENGLISH CHANNEL' else (120, 170, 220, 220))
    # Нормандия: пунктирная стрелка (1944)
    a3 = ease((t - 1.2) / 0.6)
    if a3 > 0:
        p0 = P(-2.1, 50.5); p1 = P(-0.6, 49.45)
        n = 14
        for i in range(n):
            if i % 2: continue
            q0 = i / n * a3; q1 = (i + 1) / n * a3
            d.line([(p0[0] + (p1[0] - p0[0]) * q0, p0[1] + (p1[1] - p0[1]) * q0), (p0[0] + (p1[0] - p0[0]) * q1, p0[1] + (p1[1] - p0[1]) * q1)], fill=YEL + (230,), width=4 * S)
        x, y = P(-0.6, 49.38); fn = font(34)
        d.text((x - d.textlength('NORMANDY', font=fn) / 2, y + 10 * S), 'NORMANDY', font=fn, fill=WHITE + (int(255 * a3),))
    # Лулворт
    x, y = P(-2.25, 50.62)
    a1 = ease((t - 0.2) / 0.4)
    for k_ in range(2):
        rr = (20 + 40 * ((t * 1.2 + k_ * 0.5) % 1)) * S
        d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=RED + (int(255 * a1 * (1 - ((t * 1.2 + k_ * 0.5) % 1))),), width=3 * S)
    r = 12 * S; d.ellipse([x - r, y - r, x + r, y + r], fill=RED + (int(255 * a1),), outline=WHITE + (int(255 * a1),), width=3 * S)
    label(d, (x - 20 * S, y + 60 * S), 'LULWORTH', 'gunnery range · Dorset', YEL, 56, None, a1)
    # дата крупно сверху
    fd = font(110, 'Anton'); txt = 'EARLY 1943'
    d.text((W / 2 - d.textlength(txt, font=fd) / 2, 70 * S), txt, font=fd, fill=WHITE + (int(255 * ease(t / 0.4)),))
    vig(img)
    return img


# ---------- карточка поверх кадра ----------
def overcard(bg, t, dur, big, small, big_color=YEL):
    img = bg.convert('RGBA').resize((W, H), Image.LANCZOS)
    blur = img.filter(ImageFilter.GaussianBlur(5 * S))
    a_in = ease(t / 0.25); a_out = ease((dur - t) / 0.25); a = min(a_in, a_out)
    img = Image.blend(img, blur, 0.8 * a)
    dark = Image.new('RGBA', (W, H), (0, 0, 0, int(120 * a))); img.alpha_composite(dark)
    d = ImageDraw.Draw(img)
    fb = font(170 if len(big) < 8 else 120, 'Anton')
    sc_ = 1.0 + 0.04 * ease(t / dur)
    tw = d.textlength(big, font=fb)
    y = H * 0.30
    d.text((W / 2 - tw / 2 + 5 * S, y + 5 * S), big, font=fb, fill=(0, 0, 0, int(160 * a)))
    d.text((W / 2 - tw / 2, y), big, font=fb, fill=big_color + (int(255 * a),))
    if small:
        fs = font(44, 'ExtraBold'); tw2 = d.textlength(small, font=fs)
        a2 = min(ease((t - 0.25) / 0.3), a_out)
        d.text((W / 2 - tw2 / 2, y - 70 * S), small, font=fs, fill=WHITE + (int(255 * a2),))
    lw = tw * ease(t / 0.5)
    d.line([(W / 2 - lw / 2, y + fb.size * 1.25), (W / 2 + lw / 2, y + fb.size * 1.25)], fill=big_color + (int(220 * a),), width=5 * S)
    return img


def fade(img_ins, bg, t, dur, f=0.2):
    a = min(ease(t / f), ease((dur - t) / f))
    base = bg.convert('RGBA').resize((W, H), Image.LANCZOS)
    return Image.blend(base, img_ins, a)


# расписание: (t0, t1, тип, параметры)
SCHED = [
    (3.10, 5.05, 'card', ('1944', 'NORMANDY')),
    (19.55, 22.05, 'bp', 'gun'),
    (27.00, 29.75, 'map', None),
    (37.50, 40.00, 'bp', 'recoil_removed'),
    (59.20, 60.70, 'bp', 'cylinders'),
    (63.15, 65.40, 'bp', 'breech'),
    (68.95, 71.50, 'card', ('EARLY 1944', 'PRODUCTION BEGINS')),
    (72.00, 75.00, 'card', ('2,100–2,200', 'FIREFLIES BUILT')),
]


def frames_of(t0, t1):
    return int(round(t0 * FPS)) + 1, int(round(t1 * FPS))


if __name__ == '__main__':
    src, dst = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    only = int(sys.argv[sys.argv.index('--only') + 1]) if '--only' in sys.argv else None
    sheet = sys.argv[sys.argv.index('--sheet') + 1] if '--sheet' in sys.argv else None
    dst.mkdir(exist_ok=True)
    if not sheet:
        for p in sorted(src.glob('f_*.png')):
            q = dst / p.name
            if q.is_symlink() or not q.exists():
                if q.is_symlink(): q.unlink()
                q.symlink_to(p)
    shots = []
    for k, (t0, t1, typ, par) in enumerate(SCHED):
        if only is not None and k != only: continue
        fa, fb = frames_of(t0, t1); dur = (fb - fa + 1) / FPS
        rng = range(fa, fb + 1) if not sheet else [fa + int((fb - fa) * q) for q in (0.15, 0.6)]
        for f in rng:
            t = (f - fa) / FPS
            bg = Image.open(src / f'f_{f:04d}.png')
            if typ == 'card': im = overcard(bg, t, dur, *par)
            elif typ == 'bp': im = fade(blueprint(t, dur, par), bg, t, dur)
            else: im = fade(mapcard(t, dur), bg, t, dur)
            im = im.convert('RGB').resize((W0, H0), Image.LANCZOS)
            if sheet: shots.append(im)
            else:
                q = dst / f'f_{f:04d}.png'
                if q.is_symlink(): q.unlink()
                im.save(q)
        print('insert', k, typ, fa, fb, flush=True)
    if sheet:
        n = len(shots); sw = Image.new('RGB', (n * 240, 427))
        for i, im in enumerate(shots): sw.paste(im.resize((240, 427), Image.LANCZOS), (i * 240, 0))
        sw.save(sheet)

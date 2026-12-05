# Thumbnail: real frame + 2 lines of huge text (white + yellow) + red curved arrow to the hit point.
# python thumb.py <frame.png> <out.jpg> <tx> <ty> "LINE ONE" "LINE TWO"
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

src, out, tx, ty, l1, l2 = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), sys.argv[5], sys.argv[6]
FONT = '<папка Альтрона>/assets/fonts/Anton-Regular.ttf'
W, H = 1080, 1920
im = Image.open(src).convert('RGB').resize((W, H), Image.LANCZOS)
im = ImageEnhance.Contrast(im).enhance(1.12); im = ImageEnhance.Color(im).enhance(1.12)
# darken the top for the text
grad = np.linspace(0.55, 1.0, 700)[:, None, None]
a = np.asarray(im).astype(float); a[:700] *= grad; im = Image.fromarray(a.clip(0, 255).astype(np.uint8))
dr = ImageDraw.Draw(im)


def fit(txt, maxw, size):
    while True:
        f = ImageFont.truetype(FONT, size)
        if dr.textlength(txt, font=f) <= maxw or size < 60: return f
        size -= 4


y = 120
for txt, col in ((l1, (255, 255, 255)), (l2, (255, 214, 0))):
    f = fit(txt, W - 90, 230)
    dr.text((W / 2, y), txt, font=f, fill=col, anchor='ma', stroke_width=10, stroke_fill=(0, 0, 0))
    y += f.size * 1.05
# curved red arrow from under the text to the target
p0 = np.array([W * 0.78, y + 30.0]); p2 = np.array([tx, ty]); p1 = np.array([W * 0.86, (y + ty) / 2 + 40])
pts = [tuple((1 - u) ** 2 * p0 + 2 * (1 - u) * u * p1 + u * u * p2) for u in np.linspace(0, 1, 50)]
body = pts[:-6]
dr.line(body, fill=(255, 255, 255), width=50, joint='curve')
dr.line(body, fill=(225, 20, 20), width=36, joint='curve')
tip = np.array(pts[-1]); v = tip - np.array(pts[-8]); v /= np.linalg.norm(v); n = np.array([-v[1], v[0]])
L = 95
tri = [tuple(tip), tuple(tip - v * L + n * L * 0.62), tuple(tip - v * L - n * L * 0.62)]
dr.polygon([tuple(tip + v * 9), tuple(tip - v * (L + 6) + n * (L * 0.62 + 10)), tuple(tip - v * (L + 6) - n * (L * 0.62 + 10))], fill=(255, 255, 255))
dr.polygon(tri, fill=(225, 20, 20))
im.save(out, quality=94)
print('thumb', out)

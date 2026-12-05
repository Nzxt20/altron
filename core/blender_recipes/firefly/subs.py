# Субтитры как в эталоне: одна строка по центру, 2–3 слова, белый жирный, ключевое слово жёлтым.
# python subs.py <dir> "kw1,kw2,..."
import sys, json, re
from pathlib import Path
d = Path(sys.argv[1]); kws = {k.lower() for k in sys.argv[2].split(',') if k}
words = json.loads((d / 'subs_words.json').read_text())
W, H = 1080, 1920
def ts(t):
    t = max(0, t); h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"
head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 2\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: S,Montserrat ExtraBold,76,&H00FFFFFF,&H00FFFFFF,&H64000000,&H78000000,0,0,0,0,100,100,0,0,1,3,4,5,60,60,0,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
# строки по смыслу: сначала режем на фразы (по . , ! ? : ; и паузам), длинную фразу делим поровну на 2–4 слова
clauses, cur = [], []
for w in words:
    if cur and (re.search(r"[.!?,:;]$", cur[-1]['w']) or w['s'] - cur[-1]['e'] > 0.45):
        clauses.append(cur); cur = []
    cur.append(w)
if cur: clauses.append(cur)
lines = []
for c in clauses:
    n = len(c); k = max(1, -(-n // 4))
    sz = [n // k + (1 if j < n % k else 0) for j in range(k)]
    i0 = 0
    for z in sz: lines.append(c[i0:i0 + z]); i0 += z
# одиночное слово — к соседней строке той же фразы/предложения, если строка не длиннее 4 слов
for i in range(len(lines) - 1, -1, -1):
    if len(lines[i]) == 1 and len(lines) > 1:
        prev_ok = i > 0 and len(lines[i - 1]) <= 3 and not re.search(r"[.!?]$", lines[i - 1][-1]['w'])
        next_ok = i + 1 < len(lines) and len(lines[i + 1]) <= 3 and not re.search(r"[.!?]$", lines[i][-1]['w'])
        if prev_ok: lines[i - 1] += lines.pop(i)
        elif next_ok: lines[i] += lines.pop(i + 1)
ev = []
for i, ln in enumerate(lines):
    s = ln[0]['s']; e = ln[-1]['e'] + 0.18
    if i + 1 < len(lines): e = min(e, lines[i + 1][0]['s'] - 0.02)
    txt = []
    for w in ln:
        t = re.sub(r"[^\w'’\-]", '', w['w']) if not re.search(r"\d", w['w']) else w['w'].strip(',.')
        key = re.sub(r"\W", '', t).lower()
        if ' ' in t:   # «In 1944» одним токеном — жёлтым только число
            t = re.sub(r"([\d,–-]+)", lambda m_: "{\\c&H00D7FF&}" + m_.group(1) + "{\\c&HFFFFFF&}", t)
            txt.append(t); continue
        txt.append("{\\c&H00D7FF&}" + t + "{\\c&HFFFFFF&}" if key in kws or re.search(r"\d", t) else t)
    ev.append(f"Dialogue: 0,{ts(s)},{ts(e)},S,,0,0,0,,{{\\an5\\pos({W // 2},{int(H * 0.66)})\\blur1.2\\fad(70,50)}}" + " ".join(txt))
(d / 'subs.ass').write_text(head + "\n".join(ev) + "\n", encoding='utf-8')
print(len(ev), 'lines')

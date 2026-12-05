# Subtitles: 1-2 words per line, centre below the middle, white extra-bold, keyword yellow.
# python subs_jet.py <dir> "kw1,kw2"
import sys, json, re
from pathlib import Path
d = Path(sys.argv[1]); kws = {k.lower() for k in sys.argv[2].split(',') if k}
words = json.loads((d / 'subs_words.json').read_text())
W, H = 1080, 1920


def ts(t):
    t = max(0, t); return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 2\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: S,Montserrat ExtraBold,96,&H00FFFFFF,&H00FFFFFF,&H00101010,&H90000000,0,0,0,0,100,100,0,0,1,6,5,5,40,40,0,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
FUNC = {'the', 'a', 'an', 'of', 'to', 'and', 'his', 'into', 'over', 'up', 'is', 'at', 'he', 'their', 'them', 'own', 'after'}
lines, cur = [], []
for w in words:
    hard = cur and (re.search(r"[.!?,:;]$", cur[-1]['w']) or w['s'] - cur[-1]['e'] > 0.35 or w.get('sc') != cur[-1].get('sc')
                    or (' ' in w['w']) or (' ' in cur[-1]['w']))
    if hard:
        lines.append(cur); cur = []
    elif cur and len(cur) >= 2:
        if cur[-1]['w'].lower().strip(",.") in FUNC or (w['w'][:1].isupper() and cur[-1]['w'][:1].isupper()):
            lines.append(cur[:-1]); cur = [cur[-1]]
        else:
            lines.append(cur); cur = []
    cur.append(w)
if cur: lines.append(cur)
ev = []
for i, ln in enumerate(lines):
    s = ln[0]['s'] - 0.03; e = ln[-1]['e'] + 0.12
    if i + 1 < len(lines): e = min(e, lines[i + 1][0]['s'] - 0.03)
    txt = []
    for w in ln:
        t = w['w'].strip(',.') if re.search(r"\d", w['w']) else re.sub(r"[^\w'’\- ]", '', w['w'])
        key = re.sub(r"[^\w]", '', t).lower()
        hit = key in kws or re.search(r"\d", t)
        txt.append("{\\c&H00D7FF&}" + t.upper() + "{\\c&HFFFFFF&}" if hit else t.upper())
    ev.append(f"Dialogue: 0,{ts(s)},{ts(e)},S,,0,0,0,,{{\\an5\\pos({W // 2},{int(H * 0.63)})\\fscx92\\fscy92\\t(0,90,\\fscx100\\fscy100)}}" + " ".join(txt))
(d / 'subs.ass').write_text(head + "\n".join(ev) + "\n", encoding='utf-8')
print(len(ev), 'lines'); print('\n'.join(e.split(',,')[-1][-40:] for e in ev[:12]))

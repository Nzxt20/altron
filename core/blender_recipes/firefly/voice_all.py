import sys, json, subprocess
sys.path.insert(0, 'core')
from pathlib import Path
import history_channel as hc
d = Path(sys.argv[1]); voice = sys.argv[2]
sc = json.loads(Path('videos/history/sherman_firefly_the_british_trick_that_let_a_sherm_motion/script.json').read_text())
out = []
for i, s in enumerate(sc['scenes']):
    p = d / f'v{i:02d}.mp3'
    w = hc.tts(s['text'], voice, f"+{hc.BOOST[voice]}%", p, only='edge')
    w = hc._punct(w, s['text'])
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(p)], capture_output=True, text=True).stdout)
    out.append({'i': i, 'text': s['text'], 'file': p.name, 'dur': dur, 'words': w, 'engine': hc.TTS_LAST.get('engine')})
    print(i, round(dur, 2), hc.TTS_LAST.get('engine'))
(d / 'voice_scenes.json').write_text(json.dumps({'voice': voice, 'scenes': out}, indent=1))

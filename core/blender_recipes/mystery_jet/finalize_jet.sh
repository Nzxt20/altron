#!/bin/zsh
# finalize_jet.sh <video_dir> <keywords>   — upscale frames, subs, encode final.mp4 + preview ≤30 MB + copy to Desktop preview
set -e
D=$1; KW=$2
ROOT=<папка Альтрона>
PY=$ROOT/venv/bin/python
FF=~/.local/bin/ffmpeg; FP=~/.local/bin/ffprobe
FONTS=$ROOT/assets/fonts
R=$ROOT/core/blender_recipes/mystery_jet
cd $D
mkdir -p up
$PY - <<'EOF'
from PIL import Image
from pathlib import Path
src, dst = Path('frames'), Path('up')
for f in sorted(src.glob('f_*.png')):
    o = dst / f.name
    if o.exists() and o.stat().st_mtime >= f.stat().st_mtime: continue
    im = Image.open(f).convert('RGB')
    if im.size != (1080, 1920): im = im.resize((1080, 1920), Image.LANCZOS)
    im.save(o, compress_level=1)
print('frames', len(list(dst.glob('f_*.png'))))
EOF
python3 $R/subs_jet.py . "$KW"
$FF -v error -y -framerate 30 -start_number 1 -i up/f_%04d.png -i audio.wav \
  -vf "unsharp=5:5:0.35,ass=subs.ass:fontsdir=$FONTS,format=yuv420p" -c:v libx264 -crf 16 -preset slow -c:a aac -b:a 192k -shortest -movflags +faststart final.mp4
DUR=$($FP -v error -show_entries format=duration -of csv=p=0 final.mp4)
SZ=$(stat -f %z final.mp4)
if [ $SZ -gt 29000000 ]; then
  BR=$(python3 -c "print(int(28.5e6*8/$DUR - 192e3))")
  $FF -v error -y -i final.mp4 -c:v libx264 -b:v $BR -maxrate $((BR*3/2)) -bufsize $((BR*2)) -preset slow -pass 1 -an -f mp4 /dev/null
  $FF -v error -y -i final.mp4 -c:v libx264 -b:v $BR -maxrate $((BR*3/2)) -bufsize $((BR*2)) -preset slow -pass 2 -c:a copy -movflags +faststart preview.mp4
  rm -f ffmpeg2pass-0.log ffmpeg2pass-0.log.mbtree
else
  cp final.mp4 preview.mp4
fi
ls -la final.mp4 preview.mp4

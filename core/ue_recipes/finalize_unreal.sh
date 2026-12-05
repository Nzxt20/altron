#!/bin/zsh
# finalize_unreal.sh <video_dir> [out_name=final_unreal] — копия finalize_jet.sh под кадры Unreal (frames_ue/):
# готовые subs.ass и audio.wav ролика, final_v2/final_v1_liked НЕ трогает.
set -e
D=$1; ON=${2:-final_unreal}
ROOT=<папка Альтрона>
PY=$ROOT/venv/bin/python
FF=~/.local/bin/ffmpeg; FP=~/.local/bin/ffprobe
FONTS=$ROOT/assets/fonts
cd $D
[[ "$ON" == final_v* || "$ON" == final ]] && { echo "отказ: $ON — эталон"; exit 2; }
mkdir -p up_ue
$PY - <<'PYEOF'
from PIL import Image
from pathlib import Path
src, dst = Path('frames_ue'), Path('up_ue')
for f in sorted(src.glob('f_*.png')):
    o = dst / f.name
    if o.exists() and o.stat().st_mtime >= f.stat().st_mtime: continue
    im = Image.open(f).convert('RGB')
    if im.size != (1080, 1920): im = im.resize((1080, 1920), Image.LANCZOS)
    im.save(o, compress_level=1)
print('frames', len(list(dst.glob('f_*.png'))))
PYEOF
$FF -v error -y -framerate 30 -start_number 1 -i up_ue/f_%04d.png -i audio.wav \
  -vf "unsharp=5:5:0.25,ass=subs.ass:fontsdir=$FONTS,format=yuv420p" -c:v libx264 -crf 16 -preset slow -c:a aac -b:a 192k -shortest -movflags +faststart $ON.mp4
PV=preview_${ON#final_}.mp4
DUR=$($FP -v error -show_entries format=duration -of csv=p=0 $ON.mp4)
SZ=$(stat -f %z $ON.mp4)
if [ $SZ -gt 29000000 ]; then
  BR=$(python3 -c "print(int(28.5e6*8/$DUR - 192e3))")
  $FF -v error -y -i $ON.mp4 -c:v libx264 -b:v $BR -maxrate $((BR*3/2)) -bufsize $((BR*2)) -preset slow -pass 1 -passlogfile /tmp/ue2pass -an -f mp4 /dev/null
  $FF -v error -y -i $ON.mp4 -c:v libx264 -b:v $BR -maxrate $((BR*3/2)) -bufsize $((BR*2)) -preset slow -pass 2 -passlogfile /tmp/ue2pass -c:a copy -movflags +faststart $PV
else
  cp $ON.mp4 $PV
fi
ls -la $ON.mp4 $PV

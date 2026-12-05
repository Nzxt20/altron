#!/bin/zsh
# finalize.sh <frames_dir> <video_dir> <keywords>
set -e
FR=$1; D=$2; KW=$3; FPS=${4:-30}
BL=/private/tmp/claude-501/-Users-Owner-Altron-chat/6b109eb1-f029-439c-9fff-cae0a0709c1d/scratchpad/bl
REF=<папка Альтрона>/memory/history/ref
FONTS=<папка Альтрона>/assets/fonts
cd $D
python3 $BL/subs.py . "$KW"
ffmpeg -v error -y -framerate $FPS -start_number 1 -i $FR/f_%04d.png -i audio.wav \
  -vf "hqdn3d=1.5:1.2:4:3,scale=1080:1920:flags=lanczos,ass=subs.ass:fontsdir=$FONTS,format=yuv420p" -c:v libx264 -crf 16 -preset slow -c:a aac -b:a 192k -shortest -movflags +faststart final.mp4
DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 final.mp4)
SZ=$(stat -f %z final.mp4)
if [ $SZ -gt 29000000 ]; then
  BR=$(python3 -c "print(int(28.5e6*8/$DUR - 192e3))")
  ffmpeg -v error -y -i final.mp4 -c:v libx264 -b:v $BR -maxrate $((BR*3/2)) -bufsize $((BR*2)) -preset slow -pass 1 -an -f mp4 /dev/null
  ffmpeg -v error -y -i final.mp4 -c:v libx264 -b:v $BR -maxrate $((BR*3/2)) -bufsize $((BR*2)) -preset slow -pass 2 -c:a copy -movflags +faststart preview.mp4
  rm -f ffmpeg2pass-0.log ffmpeg2pass-0.log.mbtree
else
  cp final.mp4 preview.mp4
fi
ffmpeg -v error -y -ss $(python3 -c "print(min(2.0, $DUR/3))") -i final.mp4 -frames:v 1 -q:v 2 thumb.jpg
# лист сравнения: наш ролик / главный эталон / МиГ-29 / F-4
N=6
ffmpeg -v error -y -i final.mp4 -vf "fps=$N/$DUR,scale=240:426,tile=${N}x1,pad=iw+200:ih:200:0:black,drawtext=fontfile=$FONTS/Montserrat-Bold.ttf:text='OURS':fontcolor=yellow:fontsize=34:x=30:y=190" -frames:v 1 cmp_ours.jpg
i=0
for R in CQilh1-x6iY vy4hAuqux9Y Q2zkxt0jxBw; do
  RD=$(ffprobe -v error -show_entries format=duration -of csv=p=0 $REF/$R.mp4)
  ffmpeg -v error -y -ss 1 -i $REF/$R.mp4 -vf "fps=$N/$RD,scale=240:426,tile=${N}x1,pad=iw+200:ih:200:0:black,drawtext=fontfile=$FONTS/Montserrat-Bold.ttf:text='${R:0:6}':fontcolor=white:fontsize=30:x=20:y=190" -frames:v 1 cmp_$i.jpg
  i=$((i+1))
done
ffmpeg -v error -y -i cmp_ours.jpg -i cmp_0.jpg -i cmp_1.jpg -i cmp_2.jpg -filter_complex vstack=4 compare.jpg
rm -f cmp_ours.jpg cmp_0.jpg cmp_1.jpg cmp_2.jpg
ls -la final.mp4 preview.mp4 compare.jpg

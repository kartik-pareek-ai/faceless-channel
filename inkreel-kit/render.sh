#!/bin/zsh
# Renders a story end to end: story.py -> timeline -> frames -> sound -> MP4.
#   ./render.sh story.py                 full render to out.mp4   (./render.sh story.py name -> name.mp4)
#   ./render.sh story.py still 2 9.5     stills at those seconds -> stills/s_<t>.png (quick look)
# Settings (environment variables):
#   MUSIC=/path/track.mp3   music bed under the whole film (optional; without it you get quiet cues only)
#   PYTHON=python3          a Python with numpy (and Pillow for tools/qa_video.py)
#   PORT=8748               local port used while capturing
set -e
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
PORT="${PORT:-8748}"

STORY="${1:-story.py}"; shift || true
python3 plan.py "$STORY" >/dev/null                         # story + timing -> timeline.json
python3 tools/check_timeline.py timeline.json | tail -1     # read-time and structure checks
node build.mjs 2>/dev/null                                   # TypeScript -> dist/
lsof -ti:$PORT | xargs kill 2>/dev/null || true
(cd dist && python3 -m http.server $PORT >/dev/null 2>&1 &)  # serve THIS project
sleep 1
URL="http://localhost:$PORT/index.html?debug"

if [[ "$1" == "still" ]]; then
  shift; mkdir -p stills
  for T in "$@"; do
    node capture.ts "$URL" "stills/tmp_$T" 1 30 1080 1920 "__step($T)" >/dev/null 2>stills/err.txt || { echo "FAIL at $T"; grep -v -i experimental stills/err.txt; }
    mv "stills/tmp_$T/f0000.png" "stills/s_$T.png" 2>/dev/null; rm -rf "stills/tmp_$T" 2>/dev/null || true
  done
  echo "stills/ updated"; exit 0
fi
OUT="${1:-out}"

N=$(python3 -c "import json;print(round(json.load(open('timeline.json'))['meta']['dur']*30))")
rm -rf frames
node capture.ts "$URL" frames $N 30 1080 1920
$PY sound.py "${MUSIC:-}" mix.wav
if [[ -n "$MUSIC" ]]; then
  # loudness to -14 LUFS, true peak under -1 dBTP: measure, apply gain, limit
  I=$(ffmpeg -hide_banner -i mix.wav -af ebur128 -f null - 2>&1 | awk '/I:/{v=$2} END{print v}')
  G=$(python3 -c "print(round(-14.0 - ($I), 2))")
  ffmpeg -v error -y -i mix.wav -af "aresample=192000,volume=${G}dB,alimiter=limit=0.82:attack=4:release=60:level=false,aresample=48000" master.wav
else
  cp mix.wav master.wav
fi
ffmpeg -v error -y -framerate 30 -i frames/f%04d.png -i master.wav -map 0:v -map 1:a -c:v libx264 -preset slow -crf 16 \
  -pix_fmt yuv420p -tune animation -c:a aac -b:a 256k -shortest -movflags +faststart "$OUT.mp4"
ffmpeg -hide_banner -i master.wav -af ebur128=peak=true -f null - 2>&1 | grep -E "^\s+(I|Peak):" | tail -2
echo "done: $OUT.mp4"

#!/bin/zsh
# Sakura park: a 24 s ambient line-art scene (no captions). Renders to sakura-park.mp4.
#   ./render.sh                 full render  (MUSIC=/path/track.mp3 for a music bed; PYTHON=python with numpy)
#   ./render.sh still 5 12.5    stills -> stills/
#   ./render.sh sheets          character sheets + transparent cutouts -> sheets/
set -e
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"; PORT="${PORT:-8749}"
CAP=../../capture.ts
node build.mjs 2>/dev/null
lsof -ti:$PORT | xargs kill 2>/dev/null || true
(cd dist && python3 -m http.server $PORT >/dev/null 2>&1 &)
sleep 1
U="http://localhost:$PORT"
if [[ "$1" == "still" ]]; then
  shift; mkdir -p stills
  for T in "$@"; do node $CAP "$U/index.html?debug" "stills/tmp_$T" 1 30 1080 1920 "__step($T)" >/dev/null 2>&1; mv "stills/tmp_$T/f0000.png" "stills/s_$T.png"; rm -rf "stills/tmp_$T" 2>/dev/null || true; done
  echo "stills/ updated"; exit 0
fi
if [[ "$1" == "sheets" ]]; then
  mkdir -p sheets
  for who in kid dog; do
    for mode in sheet green; do
      q="who=$who"; [[ $mode == green ]] && q="green&who=$who"
      node $CAP "$U/sheet.html?debug&$q" "sheets/tmp_$who$mode" 1 30 1080 1920 "__step(2)" >/dev/null 2>&1
      mv "sheets/tmp_$who$mode/f0000.png" "sheets/$who-$mode.png"; rm -rf "sheets/tmp_$who$mode" 2>/dev/null || true
    done
  done
  echo "sheets/ updated"; exit 0
fi
rm -rf frames
node $CAP "$U/index.html?debug" frames 720 30 1080 1920
$PY sound.py "${MUSIC:-}" mix.wav
if [[ -n "$MUSIC" ]]; then
  I=$(ffmpeg -hide_banner -i mix.wav -af ebur128 -f null - 2>&1 | awk '/I:/{v=$2} END{print v}')
  G=$(python3 -c "print(round(-14.0 - ($I), 2))")
  ffmpeg -v error -y -i mix.wav -af "aresample=192000,volume=${G}dB,alimiter=limit=0.82:attack=4:release=60:level=false,aresample=48000" master.wav
else cp mix.wav master.wav; fi
ffmpeg -v error -y -framerate 30 -i frames/f%04d.png -i master.wav -map 0:v -map 1:a -c:v libx264 -preset slow -crf 16 \
  -pix_fmt yuv420p -tune animation -c:a aac -b:a 256k -shortest -movflags +faststart sakura-park.mp4
echo "done: sakura-park.mp4"

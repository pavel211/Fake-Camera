#!/bin/sh
set -e

RTSP_PORT=${RTSP_PORT:-8554}
FPS=${FPS:-5}
WIDTH=${WIDTH:-1280}
HEIGHT=${HEIGHT:-720}
STREAM_PATH=${STREAM_PATH:-"cam1"}

cat <<EOF > /mediamtx.yml
rtspAddress: :${RTSP_PORT}
rtspTransports: [udp, multicast, tcp]
writeQueueSize: 512
rtmp: no
hls: no
webrtc: no
srt: no
paths:
  all_others:
EOF

python3 -u /app.py &

until [ -f /tmp/current.rgb ]; do
    sleep 0.5
done

mediamtx /mediamtx.yml &
sleep 1

echo "RTSP поток готов: rtsp://<IP>:${RTSP_PORT}/${STREAM_PATH}"

FRAME_BYTES=$((WIDTH * HEIGHT * 3))

while true; do
    python3 -c "
import time, sys
delay = 1.0 / ${FPS}
expected = ${FRAME_BYTES}
last_data = b'\x00' * expected
while True:
    t0 = time.monotonic()
    try:
        with open('/tmp/current.rgb', 'rb') as f:
            data = f.read()
        if len(data) == expected:
            last_data = data
    except Exception:
        pass
    sys.stdout.buffer.write(last_data)
    sys.stdout.buffer.flush()
    dt = time.monotonic() - t0
    if dt < delay:
        time.sleep(delay - dt)
" | ffmpeg -hide_banner -loglevel error \
        -f rawvideo -pixel_format rgb24 -video_size "${WIDTH}x${HEIGHT}" -framerate "$FPS" -i - \
        -vf "format=yuv420p" \
        -c:v libx264 -threads 1 -preset ultrafast -tune stillimage \
        -profile:v baseline -level 3.1 \
        -b:v 600k -maxrate 600k -bufsize 300k \
        -g "$FPS" -keyint_min "$FPS" -bf 0 \
        -x264-params "repeat-headers=1:scenecut=0:nal-hrd=cbr" \
        -pkt_size 1200 \
        -f rtsp -rtsp_transport tcp "rtsp://127.0.0.1:${RTSP_PORT}/${STREAM_PATH}" || true

    echo "[$(date +'%H:%M:%S')] Перезапуск FFmpeg через 1 сек..."
    sleep 1
done

#!/bin/sh
set -e

cd /app
/app/mklinks.sh
rm -f /app/runconfig.xml /app/multionvifserver.log

IP=${HOST_IP:-$(ip route get 8.8.8.8 | awk '{for(i=1;i<=NF;i++) if ($i=="src") print $(i+1)}')}
ONVIF_PORT=${ONVIF_PORT:-8080}
RTSP_PORT=${RTSP_PORT:-8554}
STREAM_PATH=${STREAM_PATH:-"cam1"}
WIDTH=${WIDTH:-720}
HEIGHT=${HEIGHT:-576}
CAMERA_MODEL=${CAMERA_MODEL:-"Sad"}

[ -f /app/config.xml.tpl ] || cp /app/config.xml /app/config.xml.tpl
cp -f /app/config.xml.tpl /app/config.xml

sed -i "s|__HOST_IP__|${IP}|g" /app/config.xml
sed -i "s|__ONVIF_PORT__|${ONVIF_PORT}|g" /app/config.xml
sed -i "s|__RTSP_PORT__|${RTSP_PORT}|g" /app/config.xml
sed -i "s|__STREAM_PATH__|${STREAM_PATH}|g" /app/config.xml
sed -i "s|__WIDTH__|${WIDTH}|g" /app/config.xml
sed -i "s|__HEIGHT__|${HEIGHT}|g" /app/config.xml
sed -i "s|__CAMERA_MODEL__|${CAMERA_MODEL}|g" /app/config.xml

echo "Запуск Happytime ONVIF на порт ${ONVIF_PORT} -> rtsp://${IP}:${RTSP_PORT}/${STREAM_PATH}"
touch /app/multionvifserver.log
/app/multionvifserver

sleep 1
tail -F /app/multionvifserver.log &
TAIL_PID=$!

# Проверяем наличие демона по /proc/*/cmdline (с флагом -a для бинарных строк с \0)
while grep -qa "multionvifserver" /proc/[0-9]*/cmdline 2>/dev/null; do
    sleep 5
done

kill $TAIL_PID 2>/dev/null || true
exit 1

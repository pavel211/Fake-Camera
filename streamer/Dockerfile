FROM alpine:3.20

RUN apk add --no-cache ffmpeg curl tar python3 py3-paho-mqtt font-dejavu

ARG MEDIAMTX_VERSION=v1.22.1
ARG MTX_ARCH=amd64

RUN ARCH=$(uname -m) && \
    if [ "$ARCH" = "x86_64" ]; then MTX_ARCH="amd64"; \
    elif [ "$ARCH" = "aarch64" ]; then MTX_ARCH="arm64v8"; \
    else echo "Unsupported arch: $ARCH" && exit 1; fi && \
    curl -sSLf "https://github.com/bluenviron/mediamtx/releases/download/${MEDIAMTX_VERSION}/mediamtx_${MEDIAMTX_VERSION}_linux_${MTX_ARCH}.tar.gz" \
    | tar -xz -C /usr/local/bin mediamtx

COPY app.py /app.py
COPY run.sh /run.sh
RUN chmod +x /run.sh

ENTRYPOINT ["/run.sh"]

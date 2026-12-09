FROM alpine:3.20

RUN apk add --no-cache bash gcompat libstdc++ iproute2

WORKDIR /app

COPY multionvifserver mklinks.sh lib*.so* config.xml /app/
COPY entrypoint.sh /entrypoint.sh

RUN chmod +x /app/multionvifserver /app/mklinks.sh /entrypoint.sh && \
    /app/mklinks.sh

ENV LD_LIBRARY_PATH=/app

ENTRYPOINT ["/entrypoint.sh"]


# La imagen oficial de Python, desde la réplica que Docker mantiene en Amazon ECR.
FROM public.ecr.aws/docker/library/python:3.13-alpine

# tzdata: horas locales. openssl: el certificado del HTTPS propio. mediainfo: resolución y códecs. chromaprint (fpcalc): huella de audio.
RUN apk upgrade --no-cache && apk add --no-cache tzdata mediainfo chromaprint openssl \
    && rm -rf /usr/local/lib/python3.13/site-packages/pip* /usr/local/lib/python3.13/ensurepip /usr/local/bin/pip* \
    && mkdir -p /config && chmod 777 /config

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 CONFIG_DIR=/config PUERTO=8765 TZ=Europe/Madrid

WORKDIR /opt/organizador
COPY app ./app
RUN python -m compileall -q app

# Nunca se ejecuta como root; en el NAS se fija el usuario con «user:».
USER 1000:1000
EXPOSE 8765
VOLUME ["/config"]
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s \
  CMD wget -qO /dev/null "http://127.0.0.1:${PUERTO}/api/estado" || exit 1

CMD ["python", "-m", "app"]

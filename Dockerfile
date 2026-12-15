FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    CONFIG_DIR=/config \
    PUERTO=8765 \
    TZ=Europe/Madrid

# mediainfo: resolución y códecs. libchromaprint-tools (fpcalc): huella de audio.
RUN apt-get update && apt-get install -y --no-install-recommends tzdata mediainfo libchromaprint-tools \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /config && chmod 777 /config

WORKDIR /opt/organizador
COPY app ./app

# Por defecto no se ejecuta como root; en el NAS se fija con «user: "1026:100"».
USER 1000:1000
EXPOSE 8765
VOLUME ["/config"]
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:%s/api/estado' % os.environ.get('PUERTO','8765'))" || exit 1

CMD ["python", "-m", "app"]

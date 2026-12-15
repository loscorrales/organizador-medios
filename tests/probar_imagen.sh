#!/usr/bin/env bash
# Arranca la imagen ya construida y comprueba la web, MediaInfo y fpcalc.
set -euo pipefail
imagen="$1"
docker image inspect "$imagen" --format 'Tamaño: {{.Size}} bytes'
docker run -d --name prueba --user 1026:100 -p 8765:8765 -v prueba-config:/config "$imagen"
trap 'docker logs prueba; docker rm -f prueba >/dev/null' EXIT
for _ in $(seq 30); do curl -fs localhost:8765/api/estado && break; sleep 1; done
curl -fs localhost:8765/ | grep -q Organizador
curl -fs -X POST -H 'Content-Type: application/json' -d '{"contrasena":"de-prueba"}' localhost:8765/api/primera-vez
docker exec -i prueba python - <<'PY'
import math, struct, wave
from app import mediainfo, musica
w = wave.open("/tmp/a.wav", "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100)
w.writeframes(b"".join(struct.pack("<hh", *[int(9000 * math.sin(i * (440 + i // 20000 * 60) / 7000))] * 2) for i in range(44100 * 15)))
w.close()
datos = mediainfo.leer("/tmp/a.wav")
print(datos)
assert datos["codec_audio"] == "PCM" and datos["canales"] == "2.0" and round(datos["segundos"]) == 15, datos
duracion, huella = musica.AcoustID._fpcalc("/tmp/a.wav")
print(duracion, huella[:30])
assert duracion == 15 and len(huella) > 20
PY
# Un vídeo de verdad, para comprobar la resolución y los códecs.
sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg >/dev/null
ffmpeg -loglevel error -f lavfi -i testsrc=s=1920x800:d=2 -f lavfi -i sine=d=2 -c:v libx265 -x265-params log-level=error \
  -c:a ac3 -ac 6 -metadata:s:a:0 language=spa /tmp/v.mkv
docker cp /tmp/v.mkv prueba:/tmp/v.mkv
docker exec -i prueba python - <<'PY'
from app import mediainfo
d = mediainfo.leer("/tmp/v.mkv")
print(d)
assert (d["resolucion"], d["codec_audio"], d["canales"], d["idiomas_audio"]) == ("1080p", "AC3", "5.1", ["ES"]), d
assert d["codec_video"] in ("x265", "HEVC"), d
PY
echo "Imagen correcta."

#!/usr/bin/env bash
# Arranca la imagen ya construida y comprueba la web, MediaInfo y fpcalc.
set -euo pipefail
imagen="$1"
docker image inspect "$imagen" --format 'Tamaño: {{.Size}} bytes'
docker history "$imagen" --format '{{.Size}}\t{{.CreatedBy}}' | cut -c1-110
docker run -d --name prueba --user 1026:100 -p 8765:8765 -v prueba-config:/config -v "$(mktemp -d):/mnt/mis datos" \
  --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true --memory 384m "$imagen"
trap 'docker logs prueba; docker rm -f prueba >/dev/null' EXIT
for _ in $(seq 30); do curl -fs localhost:8765/api/estado && break; sleep 1; done
curl -fs localhost:8765/ | grep -q Organizador
curl -fs -X POST -H 'Content-Type: application/json' -d '{"contrasena":"de-prueba"}' localhost:8765/api/primera-vez
docker exec prueba python -c "from app.motor import raices_permitidas as r; assert r() == ['/mnt/mis datos'], r()"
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
docker exec prueba openssl version              # para el certificado del HTTPS
# Un vídeo de verdad, para comprobar la resolución y los códecs.
# Un repositorio ajeno caído (pasó con el de Microsoft) no debe tirar la prueba: se ignora y se instala lo que se pueda.
sudo apt-get update -qq -o APT::Update::Error-Mode=any 2>/dev/null || sudo apt-get update -qq || true
sudo apt-get install -y -qq ffmpeg >/dev/null || true
if ! command -v ffmpeg >/dev/null; then
  echo "AVISO: no se pudo instalar ffmpeg en el equipo de pruebas; se salta la prueba del vídeo."
else
ffmpeg -loglevel error -f lavfi -i testsrc=s=1920x800:d=2 -f lavfi -i sine=d=2 -c:v libx265 -x265-params log-level=error \
  -c:a ac3 -ac 6 -metadata:s:a:0 language=spa /tmp/v.mkv
docker exec -i prueba sh -c "cat > /tmp/v.mkv" < /tmp/v.mkv
docker exec -i prueba python - <<'PY'
from app import mediainfo
d = mediainfo.leer("/tmp/v.mkv")
print(d)
assert (d["resolucion"], d["codec_audio"], d["canales"], d["idiomas_audio"]) == ("1080p", "AC3", "5.1", ["ES"]), d
assert d["codec_video"] in ("x265", "HEVC"), d
PY
fi
# Enlaces de verdad: mismo disco (no ocupa el doble) y entre dos discos distintos.
mkdir -p /tmp/medios/{Descargas,Peliculas} && head -c 300M /dev/urandom > /tmp/medios/Descargas/Dune.2021.1080p.mkv && sudo chown -R 1026:100 /tmp/medios
docker run --rm -i --user 1026:100 -v /tmp/medios:/volume2/Datos --mount type=tmpfs,destination=/volume4,tmpfs-mode=1777 -e RAICES=/volume4,/volume2 \
  "$imagen" python - <<'PY'
import hashlib, os
from app import operaciones as o
D = "/volume2/Datos/Descargas/Dune.2021.1080p.mkv"
huella = lambda r: hashlib.file_digest(open(r, "rb"), "sha256").hexdigest()
libre = lambda: os.statvfs("/volume2/Datos").f_bavail * os.statvfs("/volume2/Datos").f_frsize // 2**20
antes, buena, n = libre(), huella(D), os.path.getsize(D)
P = "/volume2/Datos/Peliculas/Dune (2021)/Dune (2021).mkv"
assert o.aplicar(D, P, "enlace_duro") == "enlace_duro"
assert os.path.samefile(D, P) and antes - libre() < 20 and o.comprobar_descarga(D, n) and huella(D) == buena
print("Enlace duro: correcto,", antes - libre(), "MB de más")
o.deshacer(D, P, "enlace_duro")
assert o.aplicar(D, P, "mover_y_enlazar") == "mover_y_enlazar" and os.path.islink(D) and huella(D) == buena
print("Acceso directo:", os.readlink(D))
o.deshacer(D, P, "mover_y_enlazar")
Q = "/volume4/Dune (2021).mkv"
assert o.admite_enlace("/volume2/Datos/Descargas", "/volume4") is False
assert o.aplicar(D, Q, "enlace_duro", "mover_y_enlazar") == "mover_y_enlazar" and os.readlink(D) == Q and huella(D) == buena
o.deshacer(D, Q, "mover_y_enlazar")
assert not os.path.islink(D) and huella(D) == buena
print("Entre discos: correcto")
PY
# Disco montado con otro nombre: no debe dejar un acceso directo inútil para el NAS.
docker run --rm -i --user 1026:100 -v /tmp/medios:/volume9 --mount type=tmpfs,destination=/volume4,tmpfs-mode=1777 -e RAICES=/volume4,/volume9 \
  "$imagen" python - <<'PY'
from app import operaciones as o
assert o.montaje_coincide("/volume9/Descargas") is False
open("/volume4/a.mkv", "w").write("x")
try:
    o.aplicar("/volume4/a.mkv", "/volume9/Peliculas/a.mkv", "mover_y_enlazar")
    raise SystemExit("ha creado un enlace que no sirve")
except o.ErrorOperacion as e:
    print("Montaje distinto:", e)
assert open("/volume4/a.mkv").read() == "x"
print(o.probar_enlaces("/volume9/Descargas", "/volume9/Peliculas"))
PY
docker stats --no-stream --format 'Memoria en reposo: {{.MemUsage}}' prueba
test "$(docker inspect -f '{{.State.Health.Status}}' prueba)" = healthy
echo "Imagen correcta."

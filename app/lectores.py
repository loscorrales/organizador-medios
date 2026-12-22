"""Lo que se hace con los libros después de ordenarlos.

Avisar a Kavita o Komga para que los vean al momento, dejar una copia en la carpeta de importación de
Calibre-Web Automated, mandar uno al lector por correo (Kindle, Kobo, PocketBook…) y ver qué falta de cada serie."""
from __future__ import annotations

import json
import time
import hashlib
import logging
import os
import shutil
import smtplib
import ssl
import threading
import zipfile
from email.message import EmailMessage

from . import libros, operaciones
from .analizador import EXT_AUDIO
from .comics import EXT_COMIC
from .red import ClienteJSON, ErrorFuente

log = logging.getLogger("lectores")
MAX_CORREO = 45 * 1024 * 1024        # los lectores rechazan los adjuntos muy grandes
TIPOS = {".epub": "application/epub+zip", ".pdf": "application/pdf", ".mobi": "application/x-mobipocket-ebook",
         ".azw3": "application/vnd.amazon.ebook", ".fb2": "application/x-fictionbook+xml"}


class Servidor(ClienteJSON):
    servicio = "El servidor de libros"

    def __init__(self, url: str, clave: str, cabecera: str, descargar=None):
        super().__init__(descargar)
        self.url, self.clave, self.cabecera = (url or "").strip().rstrip("/"), (clave or "").strip(), cabecera

    @property
    def configurado(self) -> bool:
        return bool(self.url and self.clave)

    def _post(self, camino: str):
        return self._descargar(self.url + camino, {self.cabecera: self.clave, "Accept": "application/json"}, b"{}")


class Lectores:
    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "libros.json")
        self._lock = threading.Lock()
        try:
            with open(self.ruta, encoding="utf-8") as f:
                self.fichas = json.load(f)
        except (OSError, ValueError):
            self.fichas = {}

    # ---- avisar a los servidores de libros --------------------------------------------------
    def _kavita(self, valor=None) -> Servidor:
        v = valor or self.motor.config.get
        return Servidor(v("kavita_url"), v("kavita_clave"), "x-api-key")

    def _komga(self, valor=None) -> Servidor:
        v = valor or self.motor.config.get
        return Servidor(v("komga_url"), v("komga_clave"), "X-API-Key")

    def _abs(self, valor=None) -> Servidor:
        v = valor or self.motor.config.get
        s = Servidor(v("abs_url"), v("abs_clave"), "Authorization")
        s.clave = f"Bearer {s.clave}" if s.clave else ""
        return s

    def _avisar_abs(self) -> list[str]:
        a = self._abs()
        if not a.configurado:
            return []
        try:
            r = a.pedir_json(a.url + "/api/libraries", cabeceras={a.cabecera: a.clave}, cache=False) or {}
            for b in r.get("libraries") or []:
                if isinstance(b, dict) and b.get("id") and b.get("mediaType", "book") == "book":
                    a._post(f"/api/libraries/{b['id']}/scan")
        except ErrorFuente as e:
            return [f"Audiobookshelf: {e}"]
        return []

    def avisar(self, nuevos: list[str]) -> list[str]:
        """Tras ordenar libros, cómics o audiolibros. Devuelve los fallos, que también quedan en el registro."""
        fallos, audio = [], [r for r in nuevos if os.path.splitext(r)[1].lower() in EXT_AUDIO]
        if audio:
            fallos += self._avisar_abs()
        nuevos = [r for r in nuevos if r not in audio]
        if not nuevos:
            for f in fallos:
                log.warning("%s", f)
            return fallos
        k = self._kavita()
        if k.configurado:
            try:
                k._post("/api/Library/scan-all")
            except ErrorFuente as e:
                fallos.append(f"Kavita: {e}")
        g = self._komga()
        if g.configurado:
            try:
                for b in g.pedir_json(g.url + "/api/v1/libraries", cabeceras={g.cabecera: g.clave}, cache=False) or []:
                    if isinstance(b, dict) and b.get("id"):
                        g._post(f"/api/v1/libraries/{b['id']}/scan")
            except ErrorFuente as e:
                fallos.append(f"Komga: {e}")
        carpeta = self.motor.config.get("cwa_carpeta")
        if carpeta and os.path.isdir(carpeta):
            for ruta in (r for r in nuevos if os.path.splitext(r)[1].lower() not in EXT_COMIC):            # una copia: Calibre-Web Automated la importa y la borra de ahí
                try:
                    shutil.copy2(ruta, os.path.join(carpeta, os.path.basename(ruta)))
                except OSError as e:
                    fallos.append(f"Calibre-Web: {e.strerror}")
        for f in fallos:
            log.warning("%s", f)
        return fallos

    def probar(self, cual: str, valor=None) -> str:
        """Con lo que hay escrito en el formulario, aunque aún no esté guardado."""
        if cual == "correo":
            return self.probar_correo(valor)
        if cual == "abs":
            s = self._abs(valor)
            if not s.configurado:
                raise ErrorFuente("Pon la dirección y la clave.")
            s.servicio = "Audiobookshelf"
            r = s.pedir_json(s.url + "/api/libraries", cabeceras={s.cabecera: s.clave}, cache=False) or {}
            return f"Audiobookshelf responde: {len(r.get('libraries') or [])} bibliotecas."
        s = self._kavita(valor) if cual == "kavita" else self._komga(valor)
        if not s.configurado:
            raise ErrorFuente("Pon la dirección y la clave.")
        s.servicio = cual.capitalize()
        if cual == "kavita":
            s._post("/api/Library/scan-all")
        else:
            s.pedir_json(s.url + "/api/v1/libraries", cabeceras={s.cabecera: s.clave}, cache=False)
        return f"{cual.capitalize()} responde y la clave funciona."

    # ---- mandar al lector ---------------------------------------------------------------------
    @staticmethod
    def _conectar(v):
        try:
            puerto = int(v("smtp_puerto") or 587)
        except ValueError:
            raise operaciones.ErrorOperacion("El puerto tiene que ser un número.") from None
        contexto = ssl.create_default_context()
        servidor = smtplib.SMTP_SSL(v("smtp_servidor"), puerto, timeout=60, context=contexto) if puerto == 465 \
            else smtplib.SMTP(v("smtp_servidor"), puerto, timeout=60)
        if puerto != 465:
            servidor.starttls(context=contexto)
        if v("smtp_usuario"):
            servidor.login(v("smtp_usuario"), v("smtp_contrasena") or "")
        return servidor

    def probar_correo(self, valor=None) -> str:
        """Entra en tu servidor de correo sin mandar nada."""
        v = valor or self.motor.config.get
        if not v("smtp_servidor"):
            raise operaciones.ErrorOperacion("Pon el servidor de correo.")
        try:
            with self._conectar(v):
                pass
        except smtplib.SMTPAuthenticationError:
            raise operaciones.ErrorOperacion("El servidor no acepta el usuario o la contraseña. En Gmail tiene que ser una contraseña de aplicación.") from None
        except (smtplib.SMTPException, OSError) as e:
            raise operaciones.ErrorOperacion(f"No se pudo entrar en el servidor de correo ({e.__class__.__name__}).") from e
        return "El servidor de correo acepta tu usuario. No se ha mandado nada."

    def enviar(self, ruta: str) -> str:
        c = self.motor.config
        if not (c.get("smtp_servidor") and c.get("lector_correo") and c.get("smtp_remitente")):
            raise operaciones.ErrorOperacion("Configura el correo en Ajustes → Conexiones → Libros, cómics y audiolibros.")
        if not self._es_suyo(ruta):
            raise operaciones.ErrorOperacion("Ese libro no está en tu carpeta de libros.")
        ext = os.path.splitext(ruta)[1].lower()
        if os.path.getsize(ruta) > MAX_CORREO:
            raise operaciones.ErrorOperacion("Ocupa demasiado para mandarlo por correo.")
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = c.get("smtp_remitente"), c.get("lector_correo"), os.path.splitext(os.path.basename(ruta))[0]
        m.set_content("Enviado desde el organizador de medios.")
        principal, secundario = TIPOS.get(ext, "application/octet-stream").split("/")
        with open(ruta, "rb") as f:
            m.add_attachment(f.read(), maintype=principal, subtype=secundario, filename=os.path.basename(ruta))
        try:
            with self._conectar(c.get) as s:
                s.send_message(m)
        except (smtplib.SMTPException, OSError) as e:
            raise operaciones.ErrorOperacion(f"El correo no ha salido: {getattr(e, 'smtp_error', b'').decode(errors='ignore') or e.__class__.__name__}") from e
        log.info("Enviado al lector: %s", os.path.basename(ruta))
        return f"Enviado a {c.get('lector_correo')}."

    # ---- la biblioteca de libros ----------------------------------------------------------------
    def _bases(self) -> list[str]:
        return [t["destino_libros"] for t in self.motor.config.tareas() if t.get("destino_libros") and os.path.isdir(t["destino_libros"])]

    def _es_suyo(self, ruta: str) -> bool:
        real = os.path.realpath(ruta)
        return os.path.isfile(real) and any(real.startswith(os.path.realpath(b) + os.sep) for b in self._bases())

    # ---- portadas ----------------------------------------------------------------------------
    def portada(self, ruta: str) -> tuple[bytes, str]:
        """La portada de un libro tuyo: se busca una vez y se guarda en /config/portadas.
        Si no tiene, se vuelve a mirar a la semana (por si internet ya la tiene)."""
        if not self._es_suyo(ruta):
            raise operaciones.ErrorOperacion("Ese libro no está en tus carpetas de libros.")
        real = os.path.realpath(ruta)
        st = os.stat(real)
        carpeta = os.path.join(self.motor.config.carpeta, "portadas")
        nombre = hashlib.sha1(f"{real}|{st.st_mtime_ns}".encode()).hexdigest()
        guardada = os.path.join(carpeta, nombre)
        try:
            with open(guardada, "rb") as f:
                datos = f.read()
            if datos or time.time() - os.path.getmtime(guardada) < 7 * 86400:
                return datos, libros.tipo_imagen(datos)
        except OSError:
            pass
        ficha = self.fichas.get(ruta) or {}
        fuentes = self.motor.fuentes_libros() if self.motor.config.get("libros_internet", True) else None
        datos = libros.buscar_portada(real, ficha.get("autor", ""), ficha.get("titulo", ""), fuentes)
        try:
            os.makedirs(carpeta, exist_ok=True)
            if len(os.listdir(carpeta)) > 5000:
                for viejo in sorted(os.scandir(carpeta), key=lambda e: e.stat().st_mtime)[:1000]:
                    os.remove(viejo.path)
            with open(guardada + ".tmp", "wb") as f:
                f.write(datos)
            os.replace(guardada + ".tmp", guardada)
        except OSError:
            pass
        return datos, libros.tipo_imagen(datos)

    def estado(self) -> dict:
        """Los libros que tienes y lo que falta de cada serie. Los metadatos se leen una vez por archivo."""
        lista, vistos = [], set()
        for base in self._bases():
            for raiz, dirs, archivos in os.walk(base):
                dirs[:] = [d for d in dirs if not d.startswith((".", "@", "#"))]
                for n in archivos:
                    ext = os.path.splitext(n)[1].lower()
                    if ext not in libros.EXT_LIBRO:
                        continue
                    ruta = os.path.join(raiz, n)
                    try:
                        st = os.stat(ruta)
                    except OSError:
                        continue
                    clave = f"{ruta}|{st.st_mtime_ns}"
                    vistos.add(ruta)
                    ficha = self.fichas.get(ruta)
                    if not ficha or ficha.get("marca") != clave:
                        b = libros.identificar(ruta, n, ext)
                        if not b.autor:
                            b.autor = os.path.basename(raiz) if raiz != base else ""
                        ficha = {"marca": clave, "autor": b.autor, "titulo": b.titulo, "serie": b.serie, "numero": b.numero, "anio": b.anio}
                        with self._lock:
                            self.fichas[ruta] = ficha
                    lista.append({"ruta": ruta, "tamano": st.st_size, "fecha": st.st_mtime, **{k: v for k, v in ficha.items() if k != "marca"}})
        with self._lock:
            if set(self.fichas) - vistos or any(f.get("marca") for f in self.fichas.values()):
                self.fichas = {r: f for r, f in self.fichas.items() if r in vistos}
                try:
                    with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
                        json.dump(self.fichas, f, ensure_ascii=False)
                    os.replace(self.ruta + ".tmp", self.ruta)
                except OSError:
                    pass
        series: dict[tuple[str, str], set[int]] = {}
        for x in lista:
            try:
                n = float(x["numero"]) if x["serie"] and x["numero"] else None
            except ValueError:
                n = None
            if n is not None and n.is_integer() and 0 < n < 500:
                series.setdefault((x["autor"], x["serie"]), set()).add(int(n))
        faltan = [{"autor": a, "serie": s, "tengo": sorted(t), "faltan": [i for i in range(1, max(t)) if i not in t]}
                  for (a, s), t in sorted(series.items()) if any(i not in t for i in range(1, max(t)))]
        lista.sort(key=lambda x: -x["fecha"])
        correo = bool(self.motor.config.get("smtp_servidor") and self.motor.config.get("lector_correo"))
        return {"libros": lista[:300], "total": len(lista), "faltan": faltan, "correo": correo}


def es_epub_valido(ruta: str) -> bool:
    try:
        with zipfile.ZipFile(ruta) as z:
            return z.testzip() is None
    except (OSError, zipfile.BadZipFile):
        return False

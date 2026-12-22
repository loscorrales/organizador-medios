"""Cambiar de gestor de torrents sin dejar de compartir.

De uno en uno: se comprueban los archivos con las huellas del .torrent, se pausa en el viejo, se añade en el nuevo
y solo se sigue cuando ya comparte allí. Si no lo reconoce, se quita del nuevo y el viejo continúa. Nunca comparte en
los dos a la vez, que muchos trackers no lo permiten, y no se mueve ni se borra ningún archivo. En el viejo quedan en
pausa hasta que decidas: se puede volver atrás."""
from __future__ import annotations

import json
import logging
import os
import time

from . import operaciones, resembrar
from .gestores import GESTORES, deducir_rutas
from .red import ErrorFuente

log = logging.getLogger("mudanza")
AJUSTES = ("gestor", "gestor_url", "gestor_usuario", "gestor_contrasena", "gestor_rutas", "gestor_sin_verificar")
SEGUIDOS = 3                          # fallos seguidos con los que se para


class Mudanza:
    PAUSA = 2.0
    LIMITE = 6 * 3600

    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "mudanza.json")
        try:
            with open(self.ruta, encoding="utf-8") as f:
                self.d = dict(json.load(f))
        except (OSError, ValueError, TypeError):
            self.d = {}
        self._nuevo = self._viejo = None

    def _guardar(self) -> None:
        with open(os.open(self.ruta + ".tmp", os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:   # lleva una contraseña
            json.dump(self.d, f, ensure_ascii=False)
        os.replace(self.ruta + ".tmp", self.ruta)

    @property
    def activa(self) -> bool:
        """A medias: hay torrents en pausa a propósito, así que no se vigilan ni se ordena nada."""
        return self.d.get("fase") == "moviendo"

    # ---- los dos gestores ------------------------------------------------------
    @staticmethod
    def _abrir(a: dict):
        return GESTORES[a["gestor"]][0](a["gestor_url"], a["gestor_usuario"], a["gestor_contrasena"], a["gestor_rutas"], a["gestor_sin_verificar"])

    @property
    def nuevo(self):
        if self._nuevo is None:
            self._nuevo = self._abrir(self.d["nuevo"])
        return self._nuevo

    @property
    def viejo(self):
        """El de siempre. Cuando ya se ha cambiado, se abre con los datos de antes."""
        if self.d.get("fase") != "hecha":
            return self.motor.gestor()
        if self._viejo is None:
            a = self.d["viejo"]
            c = self.motor.config
            self._viejo = GESTORES["ds"][0](*(c.get(x) for x in ("ds_url", "ds_usuario", "ds_contrasena", "ds_dispositivo", "ds_sin_verificar"))) if a["gestor"] in ("", "ds") else self._abrir(a)
        return self._viejo

    # ---- preparar --------------------------------------------------------------
    def preparar(self, cual: str, url: str, usuario: str, contrasena: str, sin_verificar: bool, rutas: list) -> dict:
        from .motor import raices_permitidas
        if self.activa:
            raise operaciones.ErrorOperacion("Ya hay una mudanza a medias.")
        if cual == "ds" or cual not in GESTORES:
            raise operaciones.ErrorOperacion("Se puede pasar a qBittorrent, Transmission, Deluge, rTorrent o BiglyBT.")
        if not self.motor.gestor().configurado:
            raise operaciones.ErrorOperacion("Conecta antes el gestor que usas ahora.")
        g = GESTORES[cual][0](url, usuario, contrasena, [], sin_verificar)
        if g.url == self.motor.gestor().url:
            raise operaciones.ErrorOperacion("Es el mismo gestor que ya usas.")
        g.probar()
        rutas = rutas or deducir_rutas(g, list(dict.fromkeys([*self.motor.torrents._carpetas(), *raices_permitidas()])))[0]
        c = self.motor.config
        self._nuevo = self._viejo = None
        self.d = {"fase": "lista", "nuevo": {"gestor": cual, "gestor_url": g.url, "gestor_usuario": g.usuario, "gestor_contrasena": contrasena, "gestor_rutas": rutas,
                                             "gestor_sin_verificar": sin_verificar},
                  "viejo": {k: c.get(k) for k in AJUSTES}, "hechos": {}, "fallos": {}, "en_medio": None}
        self._guardar()
        return self.estado()

    def _no_puede(self, t) -> str:
        """Por qué no se puede pasar, o "" si se puede."""
        if t.tracker == "borrado":
            return "el tracker lo ha borrado"
        if not t.bajado_entero:
            return "aún se está descargando"
        if t.estado not in ("seeding", "finished", "paused"):
            return "ahora no está compartiendo"
        resp = self.motor.respaldo
        if not self.viejo.da_torrent and not os.path.isfile(resp._ruta(resp.clave(t.titulo, t.tamano))):
            return f"{self.viejo.servicio} no da su .torrent y no hay copia"
        return ""

    def _torrent(self, t) -> bytes:
        resp = self.motor.respaldo
        copia = resp._ruta(resp.clave(t.titulo, t.tamano))
        if os.path.isfile(copia):
            with open(copia, "rb") as f:
                return f.read()
        return self.viejo.fuente(t.id)

    # ---- pasar -------------------------------------------------------------------
    def lanzar(self, rapido: bool = True) -> int:
        if self.d.get("fase") not in ("lista", "moviendo"):
            raise operaciones.ErrorOperacion("Conecta primero el gestor nuevo.")
        n = sum(1 for t in self.motor.gestor().torrents(fresco=True) if t.id not in self.d["hechos"] and not self._no_puede(t))
        if not n and not self.d["hechos"]:
            raise operaciones.ErrorOperacion("No hay ningún torrent que se pueda pasar.")
        antes = self.d["fase"]
        self.d.update(rapido=bool(rapido), fase="moviendo", fallos={})      # antes de empezar: desde ya no se vigila nada
        try:
            self.motor.repetidos.lanzar("mudando", self._todos)
        except operaciones.ErrorOperacion:
            self.d["fase"] = antes
            raise
        self._guardar()
        return n

    def _todos(self) -> None:
        rep, seguidos, parado = self.motor.repetidos, 0, ""
        rep.resultado = None
        self.recuperar()
        lista = sorted((t for t in self.viejo.torrents(fresco=True) if t.id not in self.d["hechos"]), key=lambda t: t.tamano)
        for i, t in enumerate(lista, 1):          # el más pequeño, primero: si algo va mal, se sabe enseguida
            if rep.parado:
                parado = "Parado. Lo que falta sigue compartiendo en el de siempre."
                break
            rep.progreso = f"{i} de {len(lista)} · {t.titulo}"
            if motivo := self._no_puede(t):
                self.d["fallos"][t.titulo] = motivo
                continue
            try:
                self._uno(t)
                seguidos = 0
            except (OSError, ErrorFuente, resembrar.TorrentNoValido, operaciones.ErrorOperacion) as e:
                self.d["fallos"][t.titulo] = str(getattr(e, "strerror", None) or e)
                log.warning("Mudanza: «%s»: %s", t.titulo, self.d["fallos"][t.titulo])
                seguidos += 1
                if self.d.get("en_medio"):
                    parado = f"«{t.titulo}» se ha quedado a medias: no contesta uno de los dos gestores. Pulsa «Seguir» cuando contesten."
                    break
                if seguidos >= SEGUIDOS or not self.d["hechos"]:
                    parado = "Me paro aquí: el gestor nuevo no los reconoce. Lo que falta sigue compartiendo en el de siempre."
                    break
            finally:
                self._guardar()
        n, f = len(self.d["hechos"]), self.d["fallos"]
        if not parado and n and not f:
            self.cambiar()
        elif not n and not self.d.get("en_medio"):
            self.d["fase"] = "lista"                       # nada en pausa: todo como estaba
        self._guardar()
        rep.resultado = {"hechas": n, "liberado": 0, "errores": ([parado] if parado else []) + [f"{k}: {v}" for k, v in list(f.items())[:20]],
                         "texto": f"{n} compartiendo en {self.nuevo.servicio}" + (". Ya es tu gestor" if self.d["fase"] == "hecha" else "")}

    def _buscar(self, huella: str):
        """Por su huella: con cross-seed puede haber dos con el mismo nombre y tamaño."""
        return next((x for x in self.nuevo.torrents(fresco=True) if x.id.lower() == huella), None)

    def _uno(self, t) -> None:
        from .motor import raices_permitidas
        nuevo, v = self.nuevo, self.motor.torrents
        ficha = resembrar.Ficha(datos := self._torrent(t))
        huella = resembrar.huella_info(datos)
        carpeta = v.carpeta_local(t.carpeta, raices_permitidas())
        rutas = {i: os.path.join(carpeta, n) for i, (n, _, relleno) in enumerate(ficha.archivos) if not relleno} if carpeta else {}
        if not rutas or not all(v._bien(r, ficha.archivos[i][1]) for i, r in rutas.items()):
            raise operaciones.ErrorOperacion("no están todos sus archivos donde deberían")
        if any(os.path.islink(r) and not nuevo.seguiria(r, r) for r in rutas.values()):
            raise operaciones.ErrorOperacion(f"{nuevo.servicio} no vería el disco donde está. Monta en él las mismas carpetas que aquí")
        if any(ficha.es(i, r, rutas) is False for i, r in rutas.items()):
            raise operaciones.ErrorOperacion("un archivo ha cambiado y no es el del torrent")
        with self.motor._lock:                             # que ninguna tarea mueva nada justo ahora
            ya = self._buscar(huella)
            self.d["en_medio"] = {"id": t.id, "titulo": t.titulo, "huella": huella, "estaba": bool(ya)}
            self._guardar()
            self.viejo.pausar([t.id])
            try:
                if ya:
                    nuevo.reanudar([ya.id])
                elif self.d.get("rapido") and nuevo.puede_rapido:
                    nuevo.anadir(datos, carpeta, rapido=True)
                else:
                    nuevo.anadir(datos, carpeta)
                self._esperar(huella)
            except (ErrorFuente, operaciones.ErrorOperacion):
                self._atras()
                raise
            self._apuntar(t, huella)

    def _apuntar(self, t, huella: str) -> None:
        comp = self.motor.compartiendo                     # el nuevo empieza a contar de cero
        if not any(h["titulo"] == t.titulo for h in self.d["hechos"].values()):
            comp.apuntar_total(t.titulo, t.compartido + comp.previos.get(t.titulo, 0))
            comp.apuntar_subido(t.titulo, t.subido + comp.subidos.get(t.titulo, 0))
        else:                                              # dos con el mismo nombre: no se da por cumplido lo que no lo está
            comp.apuntar_menos(t.titulo, t.compartido, t.subido)
        self.d["hechos"][t.id] = {"titulo": t.titulo, "huella": huella}
        self.d["en_medio"] = None

    def _esperar(self, huella: str) -> None:
        """Hasta que comparta. Si se pone a descargar, es que no reconoce los archivos."""
        fin, mal, bien, empujado, visto = time.monotonic() + self.LIMITE, 0, 0, False, 0
        while time.monotonic() < fin:
            x = self._buscar(huella)
            visto += not x
            if visto > 15:
                raise operaciones.ErrorOperacion("no aparece en el gestor nuevo")
            if x and x.estado == "seeding":
                bien += 1
                if bien >= 2:                              # dos veces seguidas: no era un parpadeo
                    return
            elif x and x.estado in ("downloading", "error") or x and x.estado == "paused" and empujado:
                mal, bien = mal + 1, 0
                if mal >= 2:
                    raise operaciones.ErrorOperacion("el gestor nuevo no reconoce sus archivos")
            elif x and x.estado in ("finished", "paused") and not empujado:
                empujado = True
                self.nuevo.reanudar([x.id])
            time.sleep(self.PAUSA)
        raise operaciones.ErrorOperacion("tarda demasiado en comprobarse")

    def _atras(self) -> None:
        """Lo que se quedó a medias vuelve al de siempre. Si uno de los dos no contesta, `en_medio` se queda apuntado."""
        m = self.d.get("en_medio")
        if not m:
            return
        x = self._buscar(m["huella"])
        if x:
            self.nuevo.pausar([x.id])
            if not m["estaba"]:
                self.nuevo.quitar(x.id)
        self.viejo.reanudar([m["id"]])
        self.d["en_medio"] = None

    def recuperar(self) -> None:
        """Tras un reinicio a mitad de uno."""
        m = self.d.get("en_medio")
        if not m or not self.activa:
            return
        x = self._buscar(m["huella"])
        viejo = next((t for t in self.viejo.torrents(fresco=True) if t.id == m["id"]), None)
        if x and x.estado == "seeding" and viejo:
            self._apuntar(viejo, m["huella"])
        else:
            self._atras()
        self._guardar()

    # ---- acabar --------------------------------------------------------------------
    def cambiar(self) -> None:
        """Desde ahora se usa el nuevo."""
        if self.d.get("fase") != "moviendo" or self.d.get("en_medio"):
            raise operaciones.ErrorOperacion("Aún no se puede cambiar.")
        self.motor.cambiar_gestor(dict(self.d["nuevo"]))
        self.d["fase"] = "hecha"
        self._guardar()

    def deshacer(self) -> int:
        """Todo vuelve a compartir en el de antes."""
        if self.d.get("fase") not in ("moviendo", "hecha"):
            raise operaciones.ErrorOperacion("No hay nada que deshacer.")
        if self.d.get("limpio"):
            raise operaciones.ErrorOperacion("Ya los quitaste del gestor de antes.")
        n = len(self.d["hechos"])
        self.motor.repetidos.lanzar("mudando", self._deshacer)
        return n

    def _deshacer(self) -> None:
        rep, errores = self.motor.repetidos, []
        rep.resultado = None
        if self.d.get("en_medio"):
            self._atras()
        viejo, suyos = self.viejo, {t.id.lower(): t for t in self.nuevo.torrents(fresco=True)}
        total = len(self.d["hechos"])
        for i, (id_, h) in enumerate(list(self.d["hechos"].items()), 1):
            rep.progreso, suyo = f"{i} de {total} · {h['titulo']}", suyos.get(h["huella"])
            try:
                if suyo:
                    self.nuevo.pausar([suyo.id])
                viejo.reanudar([id_])
                if suyo:
                    self.nuevo.quitar(suyo.id)
                self.d["hechos"].pop(id_)
                self.motor.compartiendo.olvidar_subido(h["titulo"])
            except ErrorFuente as e:
                errores.append(f"{h['titulo']}: {e}")
            self._guardar()
        if not errores:
            if self.d["fase"] == "hecha":
                self.motor.cambiar_gestor(dict(self.d["viejo"]))
            self.d = {}
            self._guardar()
        rep.resultado = {"hechas": 0, "liberado": 0, "errores": errores[:20], "texto": "Todo comparte otra vez en el gestor de antes" if not errores else "Faltan algunos por volver"}

    def limpiar(self) -> int:
        """Quita del viejo los que ya comparten en el nuevo. Los archivos no se tocan, y se comprueba tras cada uno."""
        if self.d.get("fase") != "hecha" or self.d.get("limpio"):
            raise operaciones.ErrorOperacion("No hay nada que quitar.")
        n = len(self.d["hechos"])
        self.motor.repetidos.lanzar("mudando", self._limpiar)
        return n

    def _limpiar(self) -> None:
        rep, hechos, error, v = self.motor.repetidos, 0, "", self.motor.torrents
        rep.resultado = None
        nuestros = {t.id.lower(): t for t in self.nuevo.torrents(fresco=True)}
        for id_, h in list(self.d["hechos"].items()):
            t, titulo = nuestros.get(h["huella"]), h["titulo"]
            if rep.parado:
                break
            if not t or t.estado != "seeding":
                error = f"«{titulo}» no está compartiendo en el nuevo: no se quita del de antes."
                continue
            rutas = [r for r, _ in v.rutas(t)]
            rep.progreso = titulo
            try:
                self.viejo.quitar(id_)
            except ErrorFuente as e:
                error = str(e)
                break
            time.sleep(min(1.0, self.PAUSA))
            if not all(os.path.isfile(r) for r in rutas):
                error = f"Al quitar «{titulo}», el gestor de antes ha tocado sus archivos. Me paro: revísalo."
                break
            self.d["hechos"].pop(id_)
            hechos += 1
            self._guardar()
        if not self.d["hechos"]:
            self.d = {}
        self._guardar()
        rep.resultado = {"hechas": hechos, "liberado": 0, "errores": [error] if error else [], "texto": f"{hechos} quitados del gestor de antes. Sus archivos no se han tocado"}

    def estado(self) -> dict:
        d = self.d
        if not d.get("fase"):
            return {"fase": "", "gestores": [{"id": i, "nombre": g[1], "ejemplo": g[2], "usuario": g[3], "ayuda": g[4]} for i, g in GESTORES.items() if i not in ("ds", self.motor.cual_gestor)],
                    "viejo": self.motor.nombre_gestor}
        n = GESTORES[d["nuevo"]["gestor"]]
        r = {"fase": d["fase"], "viejo": GESTORES[d["viejo"]["gestor"] or "ds"][1], "nuevo": n[1], "puede_rapido": n[0].puede_rapido, "hechos": len(d["hechos"]), "fallos": d["fallos"],
             "rutas": d["nuevo"]["gestor_rutas"], "a_medias": bool(d.get("en_medio"))}
        if d["fase"] != "hecha":
            motivos: dict[str, int] = {}
            pueden = tamano = 0
            for t in self.motor.gestor().torrents():
                if t.id in d["hechos"]:
                    continue
                if m := self._no_puede(t):
                    motivos[m] = motivos.get(m, 0) + 1
                else:
                    pueden, tamano = pueden + 1, tamano + t.tamano
            r.update(pueden=pueden, tamano=tamano, no_pueden=motivos)
        return r

    def olvidar(self) -> None:
        if self.activa and (self.d["hechos"] or self.d.get("en_medio")):
            raise operaciones.ErrorOperacion("Hay torrents en pausa en el de antes: termina o deshaz la mudanza.")
        self.d, self._nuevo, self._viejo = {}, None, None
        self._guardar()

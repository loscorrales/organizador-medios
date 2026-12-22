"""Reetiquetar a mano: eliges carpetas o archivos de la biblioteca, se identifican con las fuentes de cada tipo
(películas, series, anime, música o libros) y se renombran con tu formato: el archivo, la carpeta o las dos cosas,
en su sitio o llevándolos a otra carpeta. Nada se toca hasta que lo apruebas, y los torrents siguen compartiendo."""
from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil

from . import formatos, libros, operaciones
from .analizador import EXT_AUDIO, EXT_ISO, EXT_VIDEO, analizar, es_extra
from .comics import EXT_COMIC
from .comparar import normalizar
from .red import ErrorFuente

log = logging.getLogger("reetiquetar")

TIPOS = ("auto", "pelicula", "serie", "anime", "musica", "libro", "audiolibro", "comic")
QUE = ("archivo", "carpeta", "ambas")
MAXIMO = 5000
BASE = "/\0reetiquetar"                     # destino de mentira: solo interesa la parte del formato
TEMPORADA = re.compile(r"^(temporada|season|serie|s)[ ._-]*\d{1,3}$|^(specials?|especiales)$", re.I)


class Reetiquetar:
    def __init__(self, motor):
        self.motor = motor
        self.items: list[dict] = []
        self.opciones: dict = {}
        self.mirado = False
        self.ultimo: list[int] = []

    # ---- elegir --------------------------------------------------------------
    def _comprobar(self, rutas, tipo: str, que: str, destino: str) -> list[str]:
        from .motor import dentro_de_raices
        if tipo not in TIPOS or que not in QUE:
            raise operaciones.ErrorOperacion("Opción no válida.")
        limpias = []
        for r in (rutas or [])[:500]:
            r = os.path.abspath(str(r or ""))
            if not os.path.lexists(r) or os.path.islink(r) or not dentro_de_raices(os.path.realpath(r)):
                raise operaciones.ErrorOperacion(f"«{os.path.basename(r)}» no existe o está fuera de las carpetas permitidas.")
            limpias.append(r)
        if not limpias:
            raise operaciones.ErrorOperacion("Elige al menos una carpeta o un archivo.")
        if destino and (not os.path.isdir(destino) or not dentro_de_raices(os.path.realpath(destino))):
            raise operaciones.ErrorOperacion("La carpeta de destino no existe o está fuera de las permitidas.")
        return limpias

    def mirar(self, rutas, tipo: str = "auto", que: str = "ambas", destino: str = "") -> None:
        destino = os.path.abspath(destino) if destino else ""
        rutas = self._comprobar(rutas, tipo, que, destino)
        self.opciones = {"rutas": rutas, "tipo": tipo, "que": que, "destino": destino}
        self.motor.repetidos.lanzar("reetiquetando", self._mirar)

    @staticmethod
    def _vale(ruta: str, nombre: str, tipo: str) -> bool:
        ext = os.path.splitext(nombre)[1].lower()
        video, audio = ext in EXT_VIDEO or ext == EXT_ISO, ext in EXT_AUDIO
        comic = ext in EXT_COMIC
        libro = not video and not audio and not comic and bool(libros.es_libro(ruta, nombre))
        return {"pelicula": video, "serie": video, "anime": video, "musica": audio and ext != ".m4b", "audiolibro": audio, "libro": libro, "comic": comic}.get(tipo, video or audio or libro or comic)

    def _archivos(self) -> list[tuple[str, str]]:
        """[(archivo, lo que elegiste del que sale)]."""
        tipo, salida = self.opciones["tipo"], []
        for sel in self.opciones["rutas"]:
            if os.path.isfile(sel):
                if self._vale(sel, os.path.basename(sel), tipo):
                    salida.append((sel, sel))
                continue
            for raiz, dirs, archivos in os.walk(sel):
                dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "@eaDir")
                for n in sorted(archivos):
                    r = os.path.join(raiz, n)
                    if n.startswith(".") or os.path.islink(r) or not self._vale(r, n, tipo):
                        continue
                    if os.path.splitext(n)[1].lower() in EXT_VIDEO and es_extra(r, sel):
                        continue
                    salida.append((r, sel))
                    if len(salida) >= MAXIMO:
                        return salida
        return list(dict.fromkeys(salida))

    def _tarea(self) -> dict:
        tipo = self.opciones["tipo"]
        return {"id": "reetiquetar", "nombre": "Reetiquetar", "origen": "/", "modo": "mover", "solo_anime": tipo == "anime",
                **{c: BASE for c in ("destino_peliculas", "destino_series", "destino_anime", "destino_musica", "destino_libros", "destino_audiolibros", "destino_comics", "destino_iso")}}

    def _bases(self) -> set[str]:
        """Las carpetas de tus tareas: de ahí no se sube nunca."""
        return {os.path.abspath(t[c]) for t in self.motor.config.tareas() for c in t if c.startswith("destino_") and t.get(c)}

    @staticmethod
    def _medios_en(carpeta: str) -> int:
        try:
            return sum(1 for e in os.scandir(carpeta) if e.is_file(follow_symlinks=False)
                       and os.path.splitext(e.name)[1].lower() in EXT_VIDEO | EXT_AUDIO | {EXT_ISO})
        except OSError:
            return 0

    def _ancla(self, ruta: str, sel: str) -> tuple[str, int]:
        """Dónde empieza lo suyo: (carpeta que se queda, cuántas carpetas por debajo son de este título).

        Sube por su carpeta propia (la que se llama como él o solo lo tiene a él) y por la de la temporada, pero nunca
        por encima de lo que elegiste ni de las carpetas de tus tareas."""
        from .motor import dentro_de_raices
        tope = os.path.dirname(sel) if os.path.isdir(sel) else None
        bases, titulo = self._bases(), normalizar(analizar(os.path.basename(ruta)).titulo or "")
        ancla, cuantas, de_temporada = os.path.dirname(ruta), 0, False
        for _ in range(3):
            if ancla in bases or ancla == tope or not dentro_de_raices(os.path.dirname(ancla)) or (tope and not ancla.startswith(tope + os.sep)):
                break
            nombre = os.path.basename(ancla)
            if TEMPORADA.match(nombre) and not de_temporada:
                ancla, cuantas, de_temporada = os.path.dirname(ancla), cuantas + 1, True
                continue
            suyo = analizar(nombre)
            # Es la carpeta de este título si se llama como él, si solo lo tiene a él y lleva año, o si tiene sus temporadas.
            if (titulo and normalizar(suyo.titulo or "") == titulo) or (self._medios_en(ancla) == 1 and suyo.anio) or de_temporada:
                ancla, cuantas = os.path.dirname(ancla), cuantas + 1
            break
        return ancla, cuantas

    def _nueva(self, ruta: str, ancla: str, partes: list[str]) -> str:
        que, destino = self.opciones["que"], self.opciones["destino"]
        carpetas, archivo = partes[:-1], partes[-1]
        base = destino or ancla
        if que == "archivo":
            return os.path.join(destino or os.path.dirname(ruta), archivo)
        if que == "carpeta":
            return os.path.join(base, *carpetas, os.path.basename(ruta))
        return os.path.join(base, *carpetas, archivo)

    def _uno(self, ruta: str, sel: str, forzar: dict | None = None) -> dict:
        tipo = self.opciones["tipo"]
        if not forzar and tipo in ("pelicula", "serie", "anime"):
            forzar = {"tipo": "serie" if tipo == "anime" else tipo}
        try:
            tamano = os.path.getsize(ruta)
            if tipo in ("audiolibro", "musica") and ruta.lower().endswith(tuple(EXT_AUDIO)):
                item = self.motor.preparar_audio(self._tarea(), ruta, tamano, forzar, tipo)
            else:
                item = self.motor.preparar(self._tarea(), ruta, tamano, forzar)
        except Exception as e:  # noqa: BLE001 — uno que falla no para los demás
            log.info("%s: %s", ruta, e)
            item = {"origen": ruta, "nombre": os.path.basename(ruta), "estado": "error", "motivo": str(getattr(e, "strerror", None) or e), "analisis": {"tipo": "pelicula", "titulo": ""}}
        destino_falso = item.pop("destino", None) or ""
        item.update(id=hashlib.sha1(ruta.encode("utf-8", "surrogateescape")).hexdigest()[:12], sel=sel, nueva="")
        if item.get("estado") == "existe":                     # con el destino de mentira no puede pasar, pero por si acaso
            item["estado"] = "listo"
        partes = None
        if destino_falso.startswith(BASE + os.sep):
            partes = os.path.relpath(destino_falso, BASE).split(os.sep)
        if not partes:
            if item.get("estado") in ("listo", "revisar", None):
                item.update(estado="error", motivo=item.get("motivo") or "No se ha podido identificar.")
            return item
        ancla, _ = self._ancla(ruta, sel)
        item.update(ancla=ancla, nueva=self._nueva(ruta, ancla, partes))
        return item

    def _repasar(self) -> None:
        """Lo que ya se llama así, lo que chocaría con otro y lo que ya existe."""
        vistos: dict[str, str] = {}
        for i in self.items:
            if not i.get("nueva"):
                continue
            if os.path.abspath(i["nueva"]) == os.path.abspath(i["origen"]):
                i.update(estado="igual", motivo="Ya se llama así.")
            elif i["nueva"] in vistos and vistos[i["nueva"]] != i["id"]:
                i.update(estado="choca", motivo="Otro de los elegidos quedaría con el mismo nombre.")
            elif os.path.lexists(i["nueva"]) and not (os.path.exists(i["nueva"]) and os.path.samefile(i["nueva"], i["origen"])):
                i.update(estado="choca", motivo="Ya hay uno con ese nombre.")
            elif i.get("estado") == "choca":
                i.update(estado="listo", motivo="")
            vistos.setdefault(i["nueva"], i["id"])

    def _mirar(self) -> None:
        rep = self.motor.repetidos
        rep.resultado, self.items, self.mirado = None, [], False
        lista = self._archivos()
        for n, (ruta, sel) in enumerate(lista, 1):
            if rep.parado:
                break
            rep.progreso = f"{n} de {len(lista)} · {os.path.basename(ruta)}"
            self.items.append(self._uno(ruta, sel))
        self._repasar()
        self.mirado = True
        cambian = sum(1 for i in self.items if i.get("estado") in ("listo", "revisar"))
        rep.resultado = {"hechas": 0, "liberado": 0, "errores": [], "texto": f"{len(self.items)} encontrados · {cambian} cambiarían" if self.items else "No hay películas, series, música ni libros en lo elegido"}

    def corregir(self, id_: str, forzar: dict) -> dict:
        i = next((x for x in self.items if x["id"] == id_), None)
        if not i:
            raise operaciones.ErrorOperacion("La lista ha cambiado. Vuelve a mirar.")
        nuevo = self._uno(i["origen"], i["sel"], forzar if isinstance(forzar, dict) else None)
        if nuevo.get("estado") == "revisar":                  # lo has elegido tú
            nuevo.update(estado="listo", motivo="")
        self.items[self.items.index(i)] = nuevo
        self._repasar()
        return self._ver(nuevo)

    # ---- ver -------------------------------------------------------------------
    def _ver(self, i: dict) -> dict:
        base = i.get("ancla") or os.path.dirname(i["origen"])
        corta = lambda r: os.path.relpath(r, base) if r and r.startswith(base + os.sep) else r  # noqa: E731
        c = i.get("coincidencia") or {}
        return {"id": i["id"], "origen": i["origen"], "nombre": i["nombre"], "estado": i.get("estado"), "motivo": i.get("motivo", ""),
                "antes": corta(i["origen"]), "ahora": corta(i.get("nueva")), "base": base, "analisis": i.get("analisis"),
                "coincidencia": c or None, "titulo": c.get("titulo") or (i.get("analisis") or {}).get("titulo") or "", "anio": c.get("anio"),
                "poster": c.get("poster") or "", "confianza": c.get("confianza")}

    def estado(self) -> dict:
        return {"mirado": self.mirado, "opciones": self.opciones, "deshacer": len(self.ultimo), "items": [self._ver(i) for i in self.items[:MAXIMO]]}

    # ---- aplicar ---------------------------------------------------------------
    def aplicar(self, ids: list[str]) -> int:
        elegidos = set(ids)
        lista = [i for i in self.items if i["id"] in elegidos and i.get("estado") in ("listo", "revisar") and i.get("nueva")]
        if not lista:
            raise operaciones.ErrorOperacion("No has elegido nada que se pueda cambiar.")
        self.motor.repetidos.lanzar("renombrando", lambda: self._aplicar(lista))
        return len(lista)

    @staticmethod
    def _existente(ruta: str) -> str:
        carpeta = os.path.dirname(ruta)
        while not os.path.isdir(carpeta):
            carpeta = os.path.dirname(carpeta)
        return carpeta

    def _mover(self, antes: str, ahora: str, ancla: str) -> int:
        m = self.motor
        tamano = os.path.getsize(antes)
        carpeta = self._existente(ahora)
        m.mover._plan_ruta(antes, ahora, carpeta, tamano)
        m.mover._trasladar(antes, ahora, carpeta, ancla, plex=False)
        if antes in m.series.archivos:
            m.series.archivos[ahora] = m.series.archivos.pop(antes)
        return tamano

    def _restos(self, viejas: dict[str, set[str]], anclas: dict[str, str], errores: list[str]) -> None:
        """Lo que quedaba en la carpeta de antes (carátulas, .nfo…) va a la nueva, para que no se quede media carpeta."""
        for vieja, nuevas in viejas.items():
            if len(nuevas) != 1 or not os.path.isdir(vieja):
                continue
            nueva, ancla, n = next(iter(nuevas)), anclas[vieja], 0
            for raiz, dirs, archivos in os.walk(vieja):
                dirs[:] = [d for d in dirs if d != "@eaDir" and not d.startswith(".")]
                for a in archivos:
                    r = os.path.join(raiz, a)
                    destino = os.path.join(nueva, os.path.relpath(r, vieja))
                    if a.startswith(".") or os.path.islink(r) or os.path.lexists(destino) or (n := n + 1) > 500:
                        continue
                    try:
                        self._mover(r, destino, ancla)
                    except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                        errores.append(f"{a}: {e.strerror if isinstance(e, OSError) else e}")
            for raiz, dirs, archivos in os.walk(vieja, topdown=False):          # solo quedan miniaturas de Synology
                if os.path.basename(raiz) == "@eaDir":
                    continue
                restos = [e for e in os.scandir(raiz) if e.name != "@eaDir"]
                if not restos:
                    shutil.rmtree(os.path.join(raiz, "@eaDir"), ignore_errors=True)
                    try:
                        os.rmdir(raiz)
                    except OSError:
                        pass
            operaciones.borrar_vacias(os.path.dirname(vieja), ancla)

    def _aplicar(self, lista: list[dict]) -> None:
        m, rep, errores, hechas, tocadas = self.motor, self.motor.repetidos, [], set(), []
        rep.resultado, self.ultimo = None, []
        viejas: dict[str, set[str]] = {}
        anclas: dict[str, str] = {}
        for n, i in enumerate(lista, 1):
            if rep.parado:
                errores.append("Parado. Lo que quedaba no se ha tocado.")
                break
            rep.progreso = f"{n} de {len(lista)} · {i['nombre']}"
            try:
                tamano = self._mover(i["origen"], i["nueva"], i["ancla"])
            except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                errores.append(f"{i['nombre']}: {e.strerror if isinstance(e, OSError) else e}")
                continue
            self.ultimo.append(m.historial.anotar_cambio("renombrada", i["origen"], i["nueva"], tamano))
            if i.get("aprender"):
                m._aprender(i)
            hechas.add(i["id"])
            tocadas.append((i["nueva"], (i.get("analisis") or {}).get("tipo") or "pelicula"))
            if self.opciones.get("que") != "archivo" and os.path.dirname(i["origen"]) != os.path.dirname(i["nueva"]):
                viejas.setdefault(os.path.dirname(i["origen"]), set()).add(os.path.dirname(i["nueva"]))
                anclas[os.path.dirname(i["origen"])] = i["ancla"]
        self._restos(viejas, anclas, errores)
        self.items = [i for i in self.items if i["id"] not in hechas]
        m.peliculas._guardar()
        m.series._guardar()
        m.enbloque._plex(tocadas)
        n = len(hechas)
        rep.resultado = {"hechas": n, "liberado": 0, "errores": errores[:20], "texto": f"{n} reetiquetado{'' if n == 1 else 's'}. Los torrents siguen compartiendo"}

    def deshacer(self) -> int:
        """Deja como estaban todos los del último reetiquetado (lo de EnBloque sirve tal cual)."""
        from .enbloque import EnBloque
        return EnBloque.deshacer(self)

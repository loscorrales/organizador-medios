"""Historial de lo que se ha hecho (para consultarlo y poder deshacerlo)."""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time

log = logging.getLogger("historial")
ESQUEMA = """
CREATE TABLE IF NOT EXISTS operaciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha REAL NOT NULL,
    tarea_id TEXT,
    tarea TEXT,
    origen TEXT NOT NULL,
    destino TEXT,
    modo TEXT,
    tipo TEXT,
    titulo TEXT,
    tamano INTEGER,
    estado TEXT NOT NULL,          -- hecho | deshecho | error | reparado
    mensaje TEXT,
    extras TEXT,                   -- JSON: subtítulos, carpeta base…
    deshecho_en REAL
);
CREATE INDEX IF NOT EXISTS idx_op_origen ON operaciones(origen, tamano);
CREATE TABLE IF NOT EXISTS ejecuciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tarea_id TEXT NOT NULL,
    inicio REAL NOT NULL,
    fin REAL,
    disparo TEXT,                  -- programada | manual
    resumen TEXT
);
CREATE TABLE IF NOT EXISTS cambios (   -- lo que se mueve o renombra desde Archivos
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha REAL NOT NULL,
    tipo TEXT NOT NULL,            -- movida | renombrada
    antes TEXT NOT NULL,
    ahora TEXT NOT NULL,
    tamano INTEGER,
    deshecho_en REAL
);
CREATE INDEX IF NOT EXISTS idx_ej_tarea ON ejecuciones(tarea_id, inicio);
"""


class Historial:
    def __init__(self, ruta: str):
        os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
        self._lock = threading.Lock()
        try:
            self._abrir(ruta)
        except sqlite3.DatabaseError:
            # Un corte de luz puede estropearlo: se aparta y se empieza otro, en vez de no arrancar.
            apartado = f"{ruta}.estropeado-{int(time.time())}"
            os.replace(ruta, apartado)
            log.error("El historial estaba estropeado; se ha apartado en %s.", apartado)
            self._abrir(ruta)

    def _abrir(self, ruta: str) -> None:
        self._con = sqlite3.connect(ruta, check_same_thread=False, timeout=15)
        self._con.row_factory = sqlite3.Row
        if self._con.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            self._con.close()
            raise sqlite3.DatabaseError("estropeado")
        self._con.execute("PRAGMA journal_mode=WAL")
        self._con.execute("PRAGMA synchronous=FULL")
        self._con.executescript(ESQUEMA)
        self._con.commit()

    def _filas(self, sql: str, params=()) -> list[dict]:
        with self._lock:
            filas = [dict(f) for f in self._con.execute(sql, params).fetchall()]
        for f in filas:
            if f.get("extras"):
                f["extras"] = json.loads(f["extras"])
            if f.get("resumen"):
                f["resumen"] = json.loads(f["resumen"])
        return filas

    def _ejecutar(self, sql: str, params=()) -> int:
        with self._lock:
            cur = self._con.execute(sql, params)
            self._con.commit()
            return cur.lastrowid

    def registrar(self, *, tarea: dict | None, origen: str, destino: str | None, modo: str | None,
                  tipo: str | None, titulo: str | None, tamano: int | None, estado: str,
                  mensaje: str = "", extras: dict | None = None) -> int:
        return self._ejecutar(
            "INSERT INTO operaciones (fecha, tarea_id, tarea, origen, destino, modo, tipo, titulo, tamano,"
            " estado, mensaje, extras) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (time.time(), tarea and tarea.get("id"), tarea and tarea.get("nombre"), origen, destino, modo,
             tipo, titulo, tamano, estado, mensaje, json.dumps(extras or {}, ensure_ascii=False)))

    def ya_procesado(self, origen: str, tamano: int) -> bool:
        """Evita repetir un archivo que sigue en Descargas (enlace duro, copia…)."""
        with self._lock:
            fila = self._con.execute(
                "SELECT 1 FROM operaciones WHERE origen=? AND tamano=? AND estado IN ('hecho','reparado') LIMIT 1",
                (origen, tamano)).fetchone()
        return fila is not None

    def origenes(self) -> dict:
        """Lo ordenado que debería seguir en Descargas: (nombre, tamaño) → rutas y ("destinos", ruta) → archivos."""
        salida: dict = {}
        for op in self._filas("SELECT origen, destino, tamano FROM operaciones WHERE estado IN ('hecho','reparado')"
                              " ORDER BY id DESC"):
            salida.setdefault((os.path.basename(op["origen"]), op["tamano"]), []).append(op["origen"])
            salida.setdefault(("destinos", op["origen"]), []).append(op["destino"])
        return salida

    def intacto(self, origen: str, destino: str, tamano: int) -> bool:
        """¿Lo puso ahí esta aplicación y no se ha tocado desde entonces? Entonces no hace falta volver a leerlo."""
        fila = self._filas("SELECT fecha FROM operaciones WHERE origen=? AND destino=? AND tamano=? AND estado IN ('hecho','reparado') ORDER BY id DESC LIMIT 1",
                           (origen, destino, tamano))
        try:
            st = os.stat(destino)
        except OSError:
            return False
        return bool(fila) and st.st_size == tamano and st.st_mtime <= fila[0]["fecha"]

    def limpiar(self, dias: int = 60) -> None:
        """Las ejecuciones sin novedades se acumulan: se guardan las recientes y la última de cada tarea."""
        self._ejecutar("DELETE FROM ejecuciones WHERE inicio < ? AND id NOT IN"
                       " (SELECT MAX(id) FROM ejecuciones GROUP BY tarea_id, disparo)", (time.time() - dias * 86400,))

    def buscar(self, texto: str, cuantos: int = 15) -> list[dict]:
        patron = "%" + texto.replace("%", "").replace("_", "") + "%"
        return self._filas("SELECT * FROM operaciones WHERE (titulo LIKE ? OR destino LIKE ?) ORDER BY id DESC LIMIT ?", (patron, patron, cuantos))

    def con_enlace(self) -> list[dict]:
        """Lo que se movió dejando un acceso directo en Descargas."""
        return self._filas("SELECT * FROM operaciones WHERE estado IN ('hecho','reparado') AND modo='mover_y_enlazar'")

    def enlace_reparado(self, origen: str, destino: str, modo: str, tamano: int) -> None:
        """Actualiza el movimiento original; si era de otro programa (FileBot), lo apunta
        para no volver a ordenar ese archivo."""
        for op in self._filas("SELECT * FROM operaciones WHERE origen=? AND estado IN ('hecho','reparado')"
                              " ORDER BY id DESC LIMIT 1", (origen,)):
            self._ejecutar("UPDATE operaciones SET modo=?, destino=? WHERE id=?", (modo, destino, op["id"]))
            return
        for op in self.con_enlace():
            subs = (op.get("extras") or {}).get("subtitulos", [])
            if any(s[0] == origen for s in subs):
                op["extras"]["subtitulos"] = [[s[0], s[1], modo] if s[0] == origen else s for s in subs]
                self.guardar_extras(op["id"], op["extras"])
                return
        self.registrar(tarea=None, origen=origen, destino=destino, modo=modo, tipo=None,
                       titulo=os.path.splitext(os.path.basename(destino))[0], tamano=tamano, estado="reparado",
                       mensaje="Enlace de Descargas reparado.")

    def anotar_cambio(self, tipo: str, antes: str, ahora: str, tamano: int) -> int:
        return self._ejecutar("INSERT INTO cambios (fecha, tipo, antes, ahora, tamano) VALUES (?,?,?,?,?)", (time.time(), tipo, antes, ahora, tamano))

    def entre(self, desde: float, hasta: float) -> list[dict]:
        return self._filas("SELECT tipo, COUNT(*) AS cuantos, COALESCE(SUM(tamano), 0) AS tamano FROM operaciones WHERE estado = 'hecho' AND fecha >= ? AND fecha < ? "
                           "GROUP BY tipo ORDER BY tamano DESC", (desde, hasta))

    def titulos_entre(self, desde: float, hasta: float) -> list[str]:
        return [x["titulo"] for x in self._filas("SELECT titulo, MAX(id) AS n FROM operaciones WHERE estado = 'hecho' AND titulo IS NOT NULL AND fecha >= ? AND fecha < ? "
                                                 "GROUP BY titulo ORDER BY n DESC LIMIT 60", (desde, hasta))]

    def meses(self) -> list[str]:
        return [x["mes"] for x in self._filas("SELECT DISTINCT strftime('%Y-%m', fecha, 'unixepoch', 'localtime') AS mes FROM operaciones WHERE estado = 'hecho'", ())]

    def cambios(self, limite: int = 100) -> list[dict]:
        return self._filas("SELECT * FROM cambios ORDER BY id DESC LIMIT ?", (limite,))

    def por_dias(self, papelera: list[dict], limite: int = 300) -> list[dict]:
        """Lo que entró, se movió y se quitó, día a día: [{dia, entran, cambian, salen, errores}]."""
        dias: dict[str, dict] = {}

        def poner(fecha: float, donde: str, texto: str) -> None:
            d = dias.setdefault(time.strftime("%Y-%m-%d", time.localtime(fecha)), {"entran": [], "cambian": [], "salen": [], "errores": []})
            if texto and texto not in d[donde]:
                d[donde].append(texto)
        ops = self._filas("SELECT fecha, titulo, origen, estado FROM operaciones WHERE estado IN ('hecho','error') ORDER BY id DESC LIMIT ?", (limite,))
        for o in ops:
            poner(o["fecha"], "entran" if o["estado"] == "hecho" else "errores", o["titulo"] or os.path.basename(o["origen"]))
        for c in self._filas("SELECT fecha, tipo, ahora FROM cambios WHERE deshecho_en IS NULL ORDER BY id DESC LIMIT ?", (limite,)):
            poner(c["fecha"], "cambian", f"{os.path.splitext(os.path.basename(c['ahora']))[0]} ({c['tipo']})")
        for x in papelera:
            poner(x["fecha"], "salen", x["nombre"])
        return [{"dia": d, **v} for d, v in sorted(dias.items(), reverse=True)][:60]

    def cambio(self, id_: int) -> dict | None:
        return next(iter(self._filas("SELECT * FROM cambios WHERE id=?", (id_,))), None)

    def cambio_deshecho(self, id_: int) -> None:
        self._ejecutar("UPDATE cambios SET deshecho_en=? WHERE id=?", (time.time(), id_))

    def descargado_como(self) -> dict[str, str]:
        """{archivo de la biblioteca: ruta que tenía en Descargas}."""
        return {op["destino"]: op["origen"] for op in self._filas(
            "SELECT origen, destino FROM operaciones WHERE estado IN ('hecho','reparado') AND destino IS NOT NULL ORDER BY id")}

    def copiar_a(self, ruta: str) -> None:
        copia = sqlite3.connect(ruta)
        try:
            with self._lock:
                self._con.backup(copia)
        finally:
            copia.close()

    def restaurar_de(self, ruta: str) -> None:
        """Sustituye todo el contenido, solo si la copia está sana."""
        copia = sqlite3.connect(ruta)
        try:
            if copia.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("estropeado")
            copia.execute("SELECT id, origen, destino, estado, extras FROM operaciones LIMIT 1")
            copia.execute("SELECT id, tarea_id, inicio FROM ejecuciones LIMIT 1")
            with self._lock:
                copia.backup(self._con)
                self._con.executescript(ESQUEMA)
                self._con.commit()
        finally:
            copia.close()

    def cambiar_origen(self, antes: str, ahora: str) -> None:
        """El archivo de Descargas ha cambiado de carpeta: sigue contando como ya ordenado."""
        self._ejecutar("UPDATE operaciones SET origen=? WHERE origen=?", (ahora, antes))
        for op in self._filas("SELECT * FROM operaciones WHERE extras LIKE '%subtitulos%' AND estado IN ('hecho','reparado')"):
            subs = (op.get("extras") or {}).get("subtitulos") or []
            if any(s[0] == antes for s in subs):
                op["extras"]["subtitulos"] = [[ahora, *s[1:]] if s[0] == antes else s for s in subs]
                self.guardar_extras(op["id"], op["extras"])

    def cambiar_destino(self, antes: str, ahora: str) -> None:
        self._ejecutar("UPDATE operaciones SET destino=? WHERE destino=?", (ahora, antes))

    def operacion(self, id_: int) -> dict | None:
        filas = self._filas("SELECT * FROM operaciones WHERE id=?", (id_,))
        return filas[0] if filas else None

    def guardar_extras(self, id_: int, extras: dict) -> None:
        self._ejecutar("UPDATE operaciones SET extras=? WHERE id=?", (json.dumps(extras, ensure_ascii=False), id_))

    def marcar_deshecho(self, id_: int) -> None:
        self._ejecutar("UPDATE operaciones SET estado='deshecho', deshecho_en=? WHERE id=?", (time.time(), id_))

    def lista(self, limite: int = 200, desde_id: int | None = None, texto: str = "") -> list[dict]:
        sql, params = "SELECT * FROM operaciones WHERE 1=1", []
        if desde_id:
            sql += " AND id < ?"
            params.append(desde_id)
        if texto:
            sql += " AND (titulo LIKE ? OR origen LIKE ? OR destino LIKE ?)"
            params += [f"%{texto}%"] * 3
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limite)
        return self._filas(sql, params)

    # ---- Ejecuciones de tareas ---------------------------------------
    def empezar_ejecucion(self, tarea_id: str, disparo: str) -> int:
        return self._ejecutar("INSERT INTO ejecuciones (tarea_id, inicio, disparo) VALUES (?,?,?)",
                              (tarea_id, time.time(), disparo))

    def terminar_ejecucion(self, id_: int, resumen: dict) -> None:
        self._ejecutar("UPDATE ejecuciones SET fin=?, resumen=? WHERE id=?",
                       (time.time(), json.dumps(resumen, ensure_ascii=False), id_))

    def ultima_ejecucion(self, tarea_id: str) -> dict | None:
        filas = self._filas("SELECT * FROM ejecuciones WHERE tarea_id=? ORDER BY inicio DESC LIMIT 1", (tarea_id,))
        return filas[0] if filas else None

    def ultima_programada(self, tarea_id: str) -> float | None:
        with self._lock:
            fila = self._con.execute(
                "SELECT MAX(inicio) FROM ejecuciones WHERE tarea_id=? AND disparo='programada'",
                (tarea_id,)).fetchone()
        return fila[0] if fila else None

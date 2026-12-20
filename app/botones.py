"""Elegir desde Telegram qué película o serie es lo que no se identifica bien.

Solo se escucha al chat configurado. Telegram no deja que dos programas escuchen
al mismo bot: si otro lo está usando, esto se apaga solo para no estorbarle.
"""
from __future__ import annotations

import html
import json
import logging
import os
import threading
import time
import uuid

from . import avisos
from .analizador import analizar
from .novedades import TIPOS
from .red import ErrorFuente

log = logging.getLogger("botones")
CADUCA = 30 * 86400
OPCIONES = 4
DIBUJO = {"ya": "🔔", "manana": "☀️", "preguntar": "❓", "no": "🔕"}
MENU = "¿Qué quieres que te avise? Toca para cambiar:\n🔔 al momento · ☀️ por la mañana, todo junto · ❓ preguntarme · 🔕 nunca"
POR_TANDA = 5


class Botones(threading.Thread):
    ESPERA = 50                       # segundos que Telegram retiene cada consulta

    def __init__(self, motor):
        super().__init__(name="telegram", daemon=True)
        self.motor, self.config = motor, motor.config
        self.ruta = os.path.join(motor.config.carpeta, "dudas.json")
        self._lock, self._siguiente, self._alto = threading.Lock(), 0, threading.Event()
        try:
            with open(self.ruta, encoding="utf-8") as f:
                self.dudas = dict(json.load(f))
        except (OSError, ValueError, TypeError):
            self.dudas = {}

    _ocupado = False

    @property
    def escucha(self) -> bool:
        """Se escucha al bot de novedades si algo te pregunta por él, o si quieres cambiar los avisos con /avisos."""
        n = self.motor.novedades
        if self._ocupado or self.config.get("modo_lite") or not n.puede:
            return False
        return bool(self.config.get("telegram_botones")) or any(n.modo(t) == "preguntar" and n.canal(t) == "novedades" for t in TIPOS)

    activo = escucha

    def _guardar(self) -> None:
        limite = time.time() - CADUCA
        self.dudas = {k: d for k, d in self.dudas.items() if d["fecha"] > limite}
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.dudas, f, ensure_ascii=False)
        os.replace(self.ruta + ".tmp", self.ruta)

    # ---- preguntar -------------------------------------------------------
    def preguntar(self, tarea: dict, items: list[dict]) -> int:
        """Un mensaje con botones por cada archivo dudoso del que no se haya preguntado ya, por el bot que hayas elegido."""
        if not self.motor.novedades.pregunta("dudas"):
            return 0
        with self._lock:
            ya = {d["origen"] for d in self.dudas.values()}
        enviados = 0
        for item in items:
            tipo = (item.get("analisis") or {}).get("tipo")
            if enviados >= POR_TANDA or item["origen"] in ya or tipo not in ("pelicula", "serie"):
                continue
            opciones = self._opciones(item, tipo)
            id_ = uuid.uuid4().hex[:10]
            botones = [(f"{o['titulo']} ({o['anio'] or '?'})", {"accion": "duda", "duda": id_, "cual": str(i)}) for i, o in enumerate(opciones)]
            botones.append(("Ninguna: lo miro en la web", {"accion": "duda", "duda": id_, "cual": "no"}))
            texto = f"❓ <b>¿Qué es esto?</b>\n<code>{html.escape(item['nombre'])}</code>\n{html.escape(item.get('motivo') or '')}"
            if not opciones:
                texto += "\nNo encuentro nada parecido. Búscalo en la web."
            with self._lock:
                self.dudas[id_] = {"tarea": tarea["id"], "origen": item["origen"], "tipo": tipo, "opciones": opciones, "fecha": time.time()}
                self._guardar()
            self.motor.novedades.enviar(texto, tipo="dudas", botones=botones)
            enviados += 1
        return enviados

    def _opciones(self, item: dict, tipo: str) -> list[dict]:
        salida, c = [], item.get("coincidencia") or {}
        if c.get("id") and c.get("fuente") == "tmdb":
            salida.append({"id": c["id"], "titulo": c["titulo"], "anio": c["anio"]})
        tmdb = self.motor.tmdb()
        if tmdb.configurado:
            try:
                titulo = analizar(item["nombre"]).titulo or item["analisis"].get("titulo") or ""
                salida += [{"id": r["id"], "titulo": r["titulo"], "anio": r["anio"]} for r in tmdb.buscar(tipo, titulo)] if titulo else []
            except ErrorFuente as e:
                log.info("%s", e)
        return list({o["id"]: o for o in salida}.values())[:OPCIONES]

    # ---- escuchar --------------------------------------------------------
    def parar(self) -> None:
        self._alto.set()

    def run(self) -> None:
        ocupado = 0
        while not self._alto.is_set():
            if not self.escucha:
                self._alto.wait(20)
                continue
            try:
                self.escuchar()
                ocupado = 0
            except avisos.ErrorAviso as e:
                if getattr(e, "codigo", None) == 409:
                    ocupado += 1                       # al reiniciar puede quedar un momento la conexión anterior
                    if ocupado < 3:
                        self._alto.wait(15)
                        continue
                    ocupado, self._ocupado = 0, True
                    log.warning("Los botones de Telegram se han apagado: otro programa usa ese mismo bot. Para el otro o crea uno solo para el organizador.")
                    self.motor.novedades.enviar("⚠️ He apagado los botones: otro programa está usando este mismo bot. Las preguntas llegarán como avisos "
                                                "normales hasta que reinicies el organizador. Usa un bot solo para el organizador, o elige el bot de descargas.",
                                                canal="novedades")
                else:
                    self._alto.wait(30)
            except Exception:  # noqa: BLE001 - este hilo no debe morir
                log.exception("Botones de Telegram")
                self._alto.wait(60)

    def escuchar(self) -> None:
        lista = avisos._llamar(self.config.get("telegram_token"), "getUpdates", {
            "offset": self._siguiente, "timeout": self.ESPERA, "allowed_updates": '["callback_query", "message"]'}, espera=self.ESPERA + 15)
        for u in lista or []:
            self._siguiente = max(self._siguiente, int(u.get("update_id") or 0) + 1)
            if u.get("callback_query"):
                self.responder(u["callback_query"])
            elif str((u.get("message") or {}).get("text") or "").split("@")[0].strip().lower() in ("/avisos", "avisos"):
                self.menu_avisos(str(((u["message"].get("chat")) or {}).get("id") or ""))

    def _teclado(self) -> str:
        n = self.motor.novedades
        return json.dumps({"inline_keyboard": [[{"text": f"{DIBUJO[n.modo(t)]} {TIPOS[t][0]}" + (" · bot de descargas" if n.canal(t) == "descargas" else ""),
                                                  "callback_data": f"av:{t}"}] for t in TIPOS]})

    def menu_avisos(self, chat: str) -> None:
        if chat == str(self.config.get("telegram_chat")):
            avisos._llamar(self.config.get("telegram_token"), "sendMessage", {"chat_id": chat, "text": MENU, "reply_markup": self._teclado()})

    def _cambiar_aviso(self, c: dict, chat: str, tipo: str) -> None:
        token, n = self.config.get("telegram_token"), self.motor.novedades
        if tipo in TIPOS:
            n.siguiente(tipo)
        avisos._llamar(token, "answerCallbackQuery", {"callback_query_id": c.get("id") or "", "text": {"ya": "Al momento", "manana": "Por la mañana", "preguntar": "Preguntarme", "no": "Nunca"}[n.modo(tipo)] if tipo in TIPOS else ""})
        avisos._llamar(token, "editMessageText", {"chat_id": chat, "message_id": (c.get("message") or {}).get("message_id") or 0, "text": MENU, "reply_markup": self._teclado()})

    def responder(self, c: dict) -> None:
        token, mensaje = self.config.get("telegram_token"), c.get("message") or {}
        chat = str((mensaje.get("chat") or {}).get("id") or "")
        if chat != str(self.config.get("telegram_chat")):
            return                              # no es tu chat: ni se contesta
        id_, _, cual = str(c.get("data") or "").partition(":")
        if id_ == "av":
            return self._cambiar_aviso(c, chat, cual)
        duda = None
        if id_ == "bt":                                          # cualquier botón de un aviso
            texto, final = self.motor.novedades.pulsar(cual)
        else:                                                    # mensajes de antes de la 2.29
            texto, final, duda = *self.decidir({"duda": id_, "cual": cual}, marcar=False), self.dudas.get(id_)
        try:
            avisos._llamar(token, "answerCallbackQuery", {"callback_query_id": c.get("id") or "", "text": texto[:190]})
            if final and id_ == "bt":                           # quita los botones y contesta debajo: vale también con carátula
                avisos._llamar(token, "editMessageReplyMarkup", {"chat_id": chat, "message_id": mensaje.get("message_id") or 0, "reply_markup": '{"inline_keyboard": []}'})
                avisos._llamar(token, "sendMessage", {"chat_id": chat, "text": texto, "reply_to_message_id": mensaje.get("message_id") or 0})
            elif final:
                avisos._llamar(token, "editMessageText", {"chat_id": chat, "message_id": mensaje.get("message_id") or 0, "text": texto})
        except avisos.ErrorAviso as e:
            log.info("Telegram: %s", e)
        if final and duda:
            with self._lock:
                duda["hecha"] = True
                self._guardar()

    def decidir(self, a: dict, marcar: bool = True) -> tuple[str, bool]:
        """El botón de una duda: ordenar como la opción elegida, o dejarlo para la web."""
        with self._lock:
            duda = self.dudas.get(str(a.get("duda")))
        if not duda or duda.get("hecha"):
            return "Eso ya está resuelto o ha caducado.", True
        if a.get("cual") == "no":
            texto, final = "De acuerdo. Queda en «Ver qué haría» para que lo revises en la web.", True
        else:
            texto, final = self._aplicar(duda, str(a.get("cual")))
        if final and marcar:
            with self._lock:
                duda["hecha"] = True
                self._guardar()
        return texto, final

    def _aplicar(self, duda: dict, cual: str) -> tuple[str, bool]:
        """(qué decir, si ya está resuelto)."""
        from .motor import ErrorTarea, dentro
        tarea, origen = self.config.tarea(duda["tarea"]), duda["origen"]
        if not cual.isdigit() or int(cual) >= len(duda["opciones"]):
            return "Esa opción no existe.", False
        if not tarea or not dentro(origen, tarea["origen"]) or not os.path.isfile(origen):
            return "Ese archivo ya no está en Descargas.", True
        o = duda["opciones"][int(cual)]
        item = self.motor.preparar(tarea, origen, os.path.getsize(origen), forzar={"tipo": duda["tipo"], "id": o["id"], "fuente": "tmdb"})
        nombre = f"{o['titulo']} ({o['anio'] or '?'})"
        if item["estado"] == "existe":
            return f"{nombre}: ya la tienes en la biblioteca.", True
        if item["estado"] != "listo":
            return f"No se puede ordenar todavía: {item['motivo']}", False
        try:
            r = self.motor.aplicar(tarea, [item], "telegram")
        except ErrorTarea:
            return "Hay una tarea en marcha. Vuelve a pulsar en un momento.", False
        if r["hechos"]:
            return f"✅ Ordenado como {nombre}.", True
        return f"No se pudo ordenar: {'; '.join(r['errores_detalle'])[:150]}", False

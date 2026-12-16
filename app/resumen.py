"""Resumen semanal por Telegram: lo nuevo, lo que falla, el espacio y la papelera."""
from __future__ import annotations

import html
import json
import logging
import os
import time

log = logging.getLogger("resumen")
DIA, HORA = 0, 9                      # lunes a las 9
SEMANA = 7 * 86400


class ResumenSemanal:
    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "resumen.json")
        try:
            with open(self.ruta, encoding="utf-8") as f:
                datos = json.load(f)
            self.enviado, self.vaciado = float(datos["enviado"]), int(datos["vaciado"])
        except (OSError, ValueError, KeyError, TypeError):
            self.enviado, self.vaciado = 0.0, 0

    def _guardar(self) -> None:
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"enviado": self.enviado, "vaciado": self.vaciado}, f)
        os.replace(self.ruta + ".tmp", self.ruta)

    def apuntar_vaciado(self, n: int) -> None:
        self.vaciado += n
        self._guardar()

    def revisar(self, ahora: float) -> bool:
        t = time.localtime(ahora)
        if not self.motor.config.get("aviso_semanal", True) or not self.motor.novedades.puede or t.tm_wday != DIA or t.tm_hour != HORA \
                or ahora - self.enviado < SEMANA / 2:
            return False
        self.enviado = ahora                  # aunque falle el envío: mejor uno de menos que repetirlo toda la mañana
        texto = self.texto(ahora)
        self.vaciado = 0
        self._guardar()
        self.motor.novedades.enviar(texto)
        return True

    def texto(self, ahora: float) -> str:
        gb = lambda n: f"{n / 1024 ** 3:.0f} GB"  # noqa: E731
        e, partes = html.escape, ["📊 <b>Tu semana</b>"]
        ops = [o for o in self.motor.historial.lista(2000) if o["fecha"] > ahora - SEMANA]
        hechos = list(dict.fromkeys(o["titulo"] for o in ops if o["estado"] == "hecho" and o["titulo"]))
        errores = [o for o in ops if o["estado"] == "error"]
        partes.append(f"\n🎬 <b>Nuevo: {len(hechos)}</b>" + ("\n" + "\n".join(f"· {e(t)}" for t in hechos[:12]) if hechos else "")
                      + (f"\ny {len(hechos) - 12} más" if len(hechos) > 12 else ""))
        t = self.motor.torrents.estado or {}
        if "compartiendo" in t:
            partes.append(f"\n🌱 <b>Torrents:</b> {t['compartiendo']} compartiendo" + (f", {t['sin_archivo']} sin vincular" if t["sin_archivo"] else ""))
        fallos = [f"{len(errores)} archivos no se pudieron ordenar"] if errores else []
        fallos += [str(t["error"])] if t.get("error") else []
        fallos += [f"Compartiendo está parado: {self.motor.compartiendo.error}"] if self.motor.compartiendo.error else []
        if fallos:
            partes.append("\n⚠️ <b>Por revisar</b>\n" + "\n".join(f"· {e(f)}" for f in fallos))
        discos = self.motor.espacio.discos()
        if discos:
            partes.append("\n💾 <b>Espacio libre</b>\n" + "\n".join(f"· {e(d['nombre'])}: {gb(d['libre'])} ({d['libre'] * 100 / d['total']:.0f} %)" for d in discos))
        papelera = self.motor.papelera.lista()
        if papelera or self.vaciado:
            pronto = sum(c["tamano"] for c in papelera if c["queda"] < SEMANA)
            partes.append("\n🗑 <b>Papelera</b>" + (f"\n· Vaciados {gb(self.vaciado)}" if self.vaciado else "")
                          + (f"\n· Esta semana se borrarán {gb(pronto)}" if pronto else ""))
        return "\n".join(partes)

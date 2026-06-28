"""Notificaciones: Telegram + consola, con anti-spam (dedupe)."""
from __future__ import annotations

import json
import logging
from pathlib import Path

import requests

log = logging.getLogger("notifier")

ESTADO_FILE = Path("estado.json")


class Notificador:
    def __init__(self, bot_token: str, chat_id: str, habilitado: bool):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.habilitado = habilitado
        self._ya_notificado = self._cargar_estado()

    # ----- Telegram -----------------------------------------------------
    def enviar_telegram(self, mensaje: str) -> bool:
        if not self.habilitado:
            return False
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        try:
            r = requests.post(
                url,
                data={"chat_id": self.chat_id, "text": mensaje, "parse_mode": "HTML"},
                timeout=20,
            )
            if r.status_code == 200:
                return True
            log.error("Telegram respondió %s: %s", r.status_code, r.text[:300])
        except requests.RequestException as e:
            log.error("No se pudo enviar a Telegram: %s", e)
        return False

    # ----- API principal ------------------------------------------------
    def avisar_disponibilidad(self, slots: list[dict]) -> None:
        """Notifica slots NUEVOS (no avisados antes). Cada slot:
        {centro, jornada, fecha, hora}.
        """
        nuevos = [s for s in slots if self._clave(s) not in self._ya_notificado]
        if not nuevos:
            log.info("Hay %d cupo(s) pero ya fueron notificados antes.", len(slots))
            return

        lineas = ["🩺 <b>¡Cupo de cita disponible!</b>", ""]
        for s in nuevos:
            lineas.append(
                f"• <b>{s['centro']}</b> — {s['fecha']} {s.get('hora', '')} "
                f"({s.get('jornada', '')})".strip()
            )
        lineas.append("")
        lineas.append("Entra al portal y agéndala cuanto antes 👇")
        lineas.append("https://www.saludcolsubsidio.com/")
        mensaje = "\n".join(lineas)

        print("\n" + "=" * 60)
        print("¡DISPONIBILIDAD ENCONTRADA!")
        for s in nuevos:
            print(f"  - {s['centro']} | {s['fecha']} {s.get('hora','')} ({s.get('jornada','')})")
        print("=" * 60 + "\n")

        if self.enviar_telegram(mensaje):
            log.info("Notificación enviada a Telegram (%d cupo[s] nuevo[s]).", len(nuevos))

        for s in nuevos:
            self._ya_notificado.add(self._clave(s))
        self._guardar_estado()

    def info(self, mensaje: str) -> None:
        """Mensaje informativo opcional (p. ej. errores) por Telegram."""
        self.enviar_telegram(mensaje)

    # ----- Estado / dedupe ----------------------------------------------
    @staticmethod
    def _clave(slot: dict) -> str:
        return f"{slot.get('centro')}|{slot.get('fecha')}|{slot.get('hora')}"

    def _cargar_estado(self) -> set[str]:
        if ESTADO_FILE.exists():
            try:
                return set(json.loads(ESTADO_FILE.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                return set()
        return set()

    def _guardar_estado(self) -> None:
        try:
            ESTADO_FILE.write_text(
                json.dumps(sorted(self._ya_notificado), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError as e:
            log.warning("No se pudo guardar el estado: %s", e)

"""
Punto de entrada de la automatización de cita médica.

Uso:
  python -m src.main                # corre en bucle según intervalo_minutos
  python -m src.main --una-vez      # revisa una sola vez y termina
  python -m src.main --explorar     # una vez, con navegador visible y capturas en debug/
  python -m src.main --test-telegram  # envía un mensaje de prueba a Telegram
"""
from __future__ import annotations

import argparse
import logging
import signal
import sys
import time

from .config import cargar_config
from .notifier import Notificador
from .scraper import Scraper

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("main")

_detener = False


def _signal_handler(signum, frame):  # noqa: ARG001
    global _detener
    _detener = True
    log.info("Señal recibida, terminando tras el ciclo actual...")


def revisar_una_vez(cfg, notificador, explorar=False) -> int:
    scraper = Scraper(cfg, explorar=explorar)
    slots = scraper.revisar()
    if slots:
        # Orden de prioridad: por el orden de centros_preferidos, luego fecha/hora.
        prioridad = {normaliza(c): i for i, c in enumerate(cfg.centros_preferidos)}
        slots.sort(key=lambda s: (
            prioridad.get(normaliza_centro(s["centro"], cfg), 99),
            s.get("fecha", ""),
            s.get("hora", ""),
        ))
        notificador.avisar_disponibilidad(slots)
    else:
        log.info("Sin cupos que cumplan los criterios en esta revisión.")
    return len(slots)


def normaliza(txt: str) -> str:
    from .util import normalizar
    return normalizar(txt)


def normaliza_centro(centro: str, cfg) -> str:
    """Mapea el nombre de centro encontrado al preferido que lo contiene."""
    from .util import contiene, normalizar
    for pref in cfg.centros_preferidos:
        if contiene(centro, pref) or contiene(pref, centro):
            return normalizar(pref)
    return normalizar(centro)


def main() -> None:
    parser = argparse.ArgumentParser(description="Automatización de cita médica Saludcolsubsidio")
    parser.add_argument("--config", default="config.yaml", help="Ruta al config.yaml")
    parser.add_argument("--una-vez", action="store_true", help="Revisar una sola vez y salir")
    parser.add_argument("--explorar", action="store_true",
                        help="Una revisión con navegador visible y capturas en debug/")
    parser.add_argument("--test-telegram", action="store_true",
                        help="Enviar un mensaje de prueba a Telegram y salir")
    args = parser.parse_args()

    cfg = cargar_config(args.config)
    if args.explorar:
        cfg.mostrar_navegador = True
    notificador = Notificador(cfg.telegram_bot_token, cfg.telegram_chat_id,
                              cfg.telegram_habilitado)

    if args.test_telegram:
        ok = notificador.enviar_telegram("✅ Prueba de notificación: la automatización está lista.")
        print("Mensaje enviado correctamente." if ok else "Falló el envío. Revisa token/chat_id.")
        sys.exit(0 if ok else 1)

    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    if args.una_vez or args.explorar:
        revisar_una_vez(cfg, notificador, explorar=args.explorar)
        return

    log.info("Iniciando bucle: reviso cada %d min. (Ctrl+C para detener)", cfg.intervalo_minutos)
    while not _detener:
        inicio = time.time()
        try:
            revisar_una_vez(cfg, notificador)
        except Exception as e:  # noqa: BLE001
            log.exception("Error en el ciclo de revisión: %s", e)
        if _detener:
            break
        espera = max(60, cfg.intervalo_minutos * 60 - (time.time() - inicio))
        log.info("Próxima revisión en %d min.", round(espera / 60))
        # Dormir en tramos cortos para reaccionar rápido a Ctrl+C.
        fin = time.time() + espera
        while time.time() < fin and not _detener:
            time.sleep(min(5, fin - time.time()))
    log.info("Detenido.")


if __name__ == "__main__":
    main()

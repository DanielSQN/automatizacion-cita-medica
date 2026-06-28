"""
Automatización del flujo de agendamiento en saludcolsubsidio.com con Playwright.

IMPORTANTE — selectores:
  El portal está detrás de login, por lo que los selectores de los pasos 7-10
  (centro médico, jornada, calendario y horas) están escritos por HEURÍSTICA:
  se buscan elementos por el TEXTO VISIBLE descrito por el usuario y por patrones
  genéricos (días no deshabilitados, textos con formato HH:MM).

  La primera vez, corre el programa con  --explorar  para que guarde capturas y
  el HTML de cada paso en la carpeta debug/. Con eso podrás ajustar los selectores
  marcados con  # >>> AJUSTAR  si algo no coincide con el portal real.
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime
from pathlib import Path

from playwright.sync_api import Page, TimeoutError as PWTimeout, sync_playwright

from . import config as cfgmod
from .config import Config
from .util import (
    contiene,
    fecha_en_rango,
    hora_en_rango,
    normalizar,
    parse_fecha,
    parse_hora,
)

log = logging.getLogger("scraper")

DEBUG_DIR = Path("debug")
HORA_RE = re.compile(r"\b([0-2]?\d):([0-5]\d)\b")


class Scraper:
    def __init__(self, cfg: Config, explorar: bool = False):
        self.cfg = cfg
        self.explorar = explorar

    # ------------------------------------------------------------------ #
    # Punto de entrada
    # ------------------------------------------------------------------ #
    def revisar(self) -> list[dict]:
        """Ejecuta el flujo completo y devuelve la lista de cupos encontrados."""
        slots: list[dict] = []
        with sync_playwright() as p:
            navegador = p.chromium.launch(headless=not self.cfg.mostrar_navegador)
            contexto = navegador.new_context(
                viewport={"width": 1366, "height": 900},
                locale="es-CO",
            )
            page = contexto.new_page()
            page.set_default_timeout(self.cfg.timeout_ms)
            try:
                self._login(page)
                self._ir_a_orden_radiologia(page)
                slots = self._revisar_centros(page)
            except PWTimeout as e:
                self._dump(page, "timeout_error")
                log.error("Timeout esperando un elemento: %s", e)
            except Exception as e:  # noqa: BLE001
                self._dump(page, "error_inesperado")
                log.exception("Error durante la revisión: %s", e)
            finally:
                if self.explorar:
                    log.info("Modo explorar: navegador abierto 30s para inspección...")
                    page.wait_for_timeout(30_000)
                contexto.close()
                navegador.close()
        return slots

    # ------------------------------------------------------------------ #
    # Pasos del flujo
    # ------------------------------------------------------------------ #
    def _login(self, page: Page) -> None:
        log.info("Abriendo el portal...")
        page.goto(self.cfg.url, wait_until="domcontentloaded")
        self._dump(page, "01_home")

        # Abrir el formulario de login.
        self._click_texto(page, cfgmod.texto(self.cfg, "iniciar_sesion", "Iniciar sesión"),
                           obligatorio=False)
        page.wait_for_timeout(1500)
        self._dump(page, "02_login_form")

        # >>> AJUSTAR: nombres/atributos de los campos de usuario y contraseña.
        usuario = self._primer_visible(page, [
            "input[type='email']",
            "input[name*='user' i]",
            "input[name*='usuario' i]",
            "input[name*='document' i]",
            "input[id*='user' i]",
        ])
        password = self._primer_visible(page, [
            "input[type='password']",
            "input[name*='pass' i]",
            "input[id*='pass' i]",
        ])
        if not usuario or not password:
            self._dump(page, "02b_login_no_campos")
            raise RuntimeError(
                "No encontré los campos de usuario/contraseña. "
                "Revisa las capturas en debug/ y ajusta los selectores en _login()."
            )

        usuario.fill(self.cfg.usuario)
        password.fill(self.cfg.password)
        self._dump(page, "03_login_relleno")

        # Enviar el formulario (botón submit o Enter).
        boton = self._primer_visible(page, [
            "button[type='submit']",
            "input[type='submit']",
        ])
        if boton:
            boton.click()
        else:
            password.press("Enter")

        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(2000)
        self._dump(page, "04_post_login")
        log.info("Login enviado.")

    def _ir_a_orden_radiologia(self, page: Page) -> None:
        # Afiliados a Famisanar
        self._click_texto(page, cfgmod.texto(self.cfg, "afiliados_famisanar",
                                              "Afiliados a Famisanar"))
        page.wait_for_load_state("networkidle")
        self._dump(page, "05_afiliados_famisanar")

        # Órdenes pendientes
        self._click_texto(page, cfgmod.texto(self.cfg, "ordenes_pendientes",
                                             "Órdenes pendientes"))
        page.wait_for_load_state("networkidle")
        self._dump(page, "06_ordenes_pendientes")

        # Localizar la fila "orden médica - radiología" y su botón Agendar.
        etiqueta = cfgmod.texto(self.cfg, "orden_radiologia", "orden médica - radiología")
        boton_agendar = cfgmod.texto(self.cfg, "boton_agendar", "Agendar")
        if not self._agendar_orden(page, etiqueta, boton_agendar):
            self._dump(page, "06b_sin_orden")
            raise RuntimeError(
                f"No encontré la orden '{etiqueta}' con un botón '{boton_agendar}'. "
                "Revisa debug/ y ajusta el texto en config.yaml (textos.orden_radiologia)."
            )
        page.wait_for_load_state("networkidle")
        self._dump(page, "07_agendamiento")

    def _revisar_centros(self, page: Page) -> list[dict]:
        """Recorre los centros preferidos en orden y junta los cupos que cumplen."""
        encontrados: list[dict] = []
        for centro in self.cfg.centros_preferidos:
            log.info("Revisando centro: %s", centro)
            try:
                if not self._seleccionar_centro(page, centro):
                    log.info("  Centro '%s' no aparece en la lista, lo salto.", centro)
                    continue
                for jornada in self.cfg.jornadas:
                    self._seleccionar_jornada(page, jornada)
                    cupos = self._leer_calendario(page, centro, jornada)
                    encontrados.extend(cupos)
            except PWTimeout:
                self._dump(page, f"centro_{normalizar(centro)}_timeout")
                log.warning("  Timeout revisando '%s', continúo con el siguiente.", centro)
            # Si ya hay cupo en el centro más cercano, no seguimos buscando más lejos.
            if encontrados:
                log.info("  Cupo encontrado en '%s'; no reviso centros más lejanos.", centro)
                break
        return encontrados

    # ------------------------------------------------------------------ #
    # Selección de centro / jornada / lectura del calendario
    # >>> AJUSTAR estos métodos contra el DOM real usando las capturas de debug/
    # ------------------------------------------------------------------ #
    def _seleccionar_centro(self, page: Page, centro: str) -> bool:
        """Intenta seleccionar el centro médico por su nombre (parcial, sin acentos)."""
        # Caso A: es un <select> nativo.
        for sel in page.locator("select").all():
            try:
                for opt in sel.locator("option").all():
                    if contiene(opt.inner_text(), centro):
                        sel.select_option(label=opt.inner_text().strip())
                        page.wait_for_timeout(1000)
                        return True
            except PWTimeout:
                continue

        # Caso B: es una lista de tarjetas/botones con el nombre del centro.
        candidato = page.get_by_text(re.compile(re.escape(centro), re.I)).first
        if candidato.count() > 0 and candidato.is_visible():
            candidato.click()
            page.wait_for_timeout(1000)
            return True
        return False

    def _seleccionar_jornada(self, page: Page, jornada: str) -> None:
        """Selecciona la jornada am/pm si existe el control."""
        jornada = jornada.lower()
        # Busca un control cuyo texto contenga 'am'/'pm' o 'mañana'/'tarde'.
        sinonimos = {"am": ["am", "mañana", "manana"], "pm": ["pm", "tarde"]}
        for palabra in sinonimos.get(jornada, [jornada]):
            ctrl = page.get_by_text(re.compile(rf"\b{re.escape(palabra)}\b", re.I)).first
            if ctrl.count() > 0 and ctrl.is_visible():
                ctrl.click()
                page.wait_for_timeout(800)
                return
        log.debug("No encontré control de jornada '%s' (puede no existir).", jornada)

    def _leer_calendario(self, page: Page, centro: str, jornada: str) -> list[dict]:
        """Detecta días con disponibilidad y, para cada uno, lee las horas exactas."""
        cupos: list[dict] = []
        desde_f = parse_fecha(self.cfg.fecha_desde)
        hasta_f = parse_fecha(self.cfg.fecha_hasta)
        desde_h = parse_hora(self.cfg.hora_desde)
        hasta_h = parse_hora(self.cfg.hora_hasta)

        dias = self._dias_disponibles(page)
        if not dias:
            self._dump(page, f"cal_{normalizar(centro)}_{jornada}_sin_dias")
        for dia_loc, fecha in dias:
            if fecha and not fecha_en_rango(fecha, desde_f, hasta_f):
                continue
            try:
                dia_loc.click()
                page.wait_for_timeout(1200)
            except PWTimeout:
                continue
            for hora in self._horas_disponibles(page):
                if hasta_h or desde_h:
                    try:
                        ht = datetime.strptime(hora, "%H:%M").time()
                    except ValueError:
                        ht = None
                    if ht and not hora_en_rango(ht, desde_h, hasta_h):
                        continue
                cupos.append({
                    "centro": centro,
                    "jornada": jornada,
                    "fecha": fecha.isoformat() if fecha else "(día seleccionado)",
                    "hora": hora,
                })
            # Si el día no expone horas pero está disponible, repórtalo igual.
            if not self._horas_disponibles(page) and fecha:
                cupos.append({
                    "centro": centro,
                    "jornada": jornada,
                    "fecha": fecha.isoformat(),
                    "hora": "",
                })
        return cupos

    def _dias_disponibles(self, page: Page) -> list[tuple]:
        """
        Devuelve [(locator_dia, date|None), ...] de los días seleccionables.
        Heurística: celdas de calendario clickeables que NO tengan clase/atributo
        de deshabilitado. >>> AJUSTAR según el componente de calendario real.
        """
        resultado: list[tuple] = []
        # Selectores típicos de librerías de calendario (mat-calendar, react-datepicker, etc.)
        candidatos = page.locator(
            "td[role='gridcell'] button:not([disabled]), "
            "button[class*='day' i]:not([disabled]):not([aria-disabled='true']), "
            "[class*='available' i][class*='day' i]"
        )
        n = candidatos.count()
        for i in range(n):
            loc = candidatos.nth(i)
            try:
                if not loc.is_visible() or not loc.is_enabled():
                    continue
            except PWTimeout:
                continue
            resultado.append((loc, self._fecha_de_elemento(loc)))
        return resultado

    def _horas_disponibles(self, page: Page) -> list[str]:
        """
        Devuelve las horas exactas (HH:MM) seleccionables tras elegir un día.
        Heurística: botones/opciones habilitados cuyo texto tenga formato HH:MM.
        >>> AJUSTAR según el portal real.
        """
        horas: set[str] = set()
        candidatos = page.locator(
            "button:not([disabled]), [role='option']:not([aria-disabled='true']), "
            "li[class*='hora' i], [class*='slot' i]:not([class*='disabled' i])"
        )
        for i in range(min(candidatos.count(), 200)):
            loc = candidatos.nth(i)
            try:
                if not loc.is_visible():
                    continue
                txt = (loc.inner_text() or "").strip()
            except PWTimeout:
                continue
            m = HORA_RE.search(txt)
            if m and len(txt) <= 20:  # evita capturar párrafos largos con una hora dentro
                horas.add(f"{int(m.group(1)):02d}:{m.group(2)}")
        return sorted(horas)

    @staticmethod
    def _fecha_de_elemento(loc) -> date | None:
        """Intenta deducir la fecha de un día del calendario por sus atributos."""
        for attr in ("data-date", "aria-label", "data-day", "title"):
            try:
                val = loc.get_attribute(attr)
            except PWTimeout:
                val = None
            if not val:
                continue
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
                try:
                    return datetime.strptime(val.strip()[:10], fmt).date()
                except ValueError:
                    continue
            m = re.search(r"(\d{4})-(\d{2})-(\d{2})", val)
            if m:
                try:
                    return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                except ValueError:
                    pass
        return None

    # ------------------------------------------------------------------ #
    # Helpers genéricos
    # ------------------------------------------------------------------ #
    def _agendar_orden(self, page: Page, etiqueta: str, texto_boton: str) -> bool:
        """Busca la fila/tarjeta de la orden y hace click en su botón Agendar."""
        # 1) Botón Agendar directo si solo hay uno y la orden es la radiología.
        fila = page.locator(
            f"xpath=//*[contains(translate(., 'ÁÉÍÓÚ', 'áéíóú'), "
            f"'{etiqueta.lower()}')]"
        )
        if fila.count() > 0:
            # Sube al contenedor y busca el botón Agendar dentro.
            contenedor = fila.first.locator(
                "xpath=ancestor-or-self::*[.//button or .//a][1]"
            )
            boton = contenedor.get_by_text(
                re.compile(re.escape(texto_boton), re.I)
            ).first
            if boton.count() > 0 and boton.is_visible():
                boton.click()
                return True
        # 2) Fallback: cualquier botón Agendar visible.
        self._click_texto(page, texto_boton, obligatorio=False)
        return True

    def _click_texto(self, page: Page, txt: str, obligatorio: bool = True) -> None:
        """Hace click en un enlace o botón que contenga `txt` (rol o texto)."""
        patron = re.compile(re.escape(txt), re.I)
        for getter in (
            lambda: page.get_by_role("link", name=patron),
            lambda: page.get_by_role("button", name=patron),
            lambda: page.get_by_text(patron),
        ):
            loc = getter().first
            try:
                if loc.count() > 0 and loc.is_visible():
                    loc.click()
                    return
            except PWTimeout:
                continue
        if obligatorio:
            self._dump(page, f"no_click_{normalizar(txt)[:20]}")
            raise RuntimeError(f"No encontré dónde hacer click para: '{txt}'")
        log.debug("No se encontró (opcional) el elemento: '%s'", txt)

    def _primer_visible(self, page: Page, selectores: list[str]):
        for sel in selectores:
            loc = page.locator(sel).first
            try:
                if loc.count() > 0 and loc.is_visible():
                    return loc
            except PWTimeout:
                continue
        return None

    def _dump(self, page: Page, nombre: str) -> None:
        """Guarda captura + HTML del estado actual (solo en modo explorar)."""
        if not self.explorar:
            return
        DEBUG_DIR.mkdir(exist_ok=True)
        ts = datetime.now().strftime("%H%M%S")
        base = DEBUG_DIR / f"{ts}_{nombre}"
        try:
            page.screenshot(path=f"{base}.png", full_page=True)
            (Path(f"{base}.html")).write_text(page.content(), encoding="utf-8")
            log.info("  [debug] %s.png / .html guardado", base.name)
        except Exception as e:  # noqa: BLE001
            log.debug("No se pudo guardar debug '%s': %s", nombre, e)

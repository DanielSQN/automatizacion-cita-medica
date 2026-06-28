"""Carga y validación del archivo de configuración config.yaml."""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Config:
    url: str
    usuario: str
    password: str
    centros_preferidos: list[str]
    jornadas: list[str]
    fecha_desde: str | None
    fecha_hasta: str | None
    hora_desde: str | None
    hora_hasta: str | None
    intervalo_minutos: int
    telegram_habilitado: bool
    telegram_bot_token: str
    telegram_chat_id: str
    agendar_automaticamente: bool
    mostrar_navegador: bool
    timeout_segundos: int
    textos: dict = field(default_factory=dict)

    @property
    def timeout_ms(self) -> int:
        return self.timeout_segundos * 1000


def cargar_config(ruta: str = "config.yaml") -> Config:
    archivo = Path(ruta)
    if not archivo.exists():
        sys.exit(
            f"No se encontró '{ruta}'.\n"
            "Copia la plantilla y rellénala:  cp config.example.yaml config.yaml"
        )

    with archivo.open(encoding="utf-8") as f:
        datos = yaml.safe_load(f) or {}

    portal = datos.get("portal", {})
    fechas = datos.get("fechas", {}) or {}
    horas = datos.get("horas", {}) or {}
    telegram = datos.get("telegram", {}) or {}

    cfg = Config(
        url=portal.get("url", "https://www.saludcolsubsidio.com/"),
        usuario=portal.get("usuario", ""),
        password=portal.get("password", ""),
        centros_preferidos=[str(c) for c in (datos.get("centros_preferidos") or [])],
        jornadas=[str(j).lower() for j in (datos.get("jornadas") or ["am", "pm"])],
        fecha_desde=fechas.get("desde") or None,
        fecha_hasta=fechas.get("hasta") or None,
        hora_desde=horas.get("desde") or None,
        hora_hasta=horas.get("hasta") or None,
        intervalo_minutos=int(datos.get("intervalo_minutos", 15)),
        telegram_habilitado=bool(telegram.get("habilitado", False)),
        telegram_bot_token=str(telegram.get("bot_token", "")),
        telegram_chat_id=str(telegram.get("chat_id", "")),
        agendar_automaticamente=bool(datos.get("agendar_automaticamente", False)),
        mostrar_navegador=bool(datos.get("mostrar_navegador", False)),
        timeout_segundos=int(datos.get("timeout_segundos", 30)),
        textos=datos.get("textos", {}) or {},
    )

    _validar(cfg)
    return cfg


def _validar(cfg: Config) -> None:
    errores = []
    if not cfg.usuario or cfg.usuario.startswith("TU_"):
        errores.append("Falta configurar 'portal.usuario'.")
    if not cfg.password or cfg.password.startswith("TU_"):
        errores.append("Falta configurar 'portal.password'.")
    if not cfg.centros_preferidos:
        errores.append("Debes listar al menos un centro en 'centros_preferidos'.")
    if cfg.telegram_habilitado:
        if not cfg.telegram_bot_token or "TU_TOKEN" in cfg.telegram_bot_token:
            errores.append("Telegram está habilitado pero falta 'telegram.bot_token'.")
        if not cfg.telegram_chat_id or cfg.telegram_chat_id.startswith("TU_"):
            errores.append("Telegram está habilitado pero falta 'telegram.chat_id'.")
    if errores:
        sys.exit("Errores en config.yaml:\n - " + "\n - ".join(errores))


def texto(cfg: Config, clave: str, por_defecto: str) -> str:
    """Devuelve el texto de interfaz configurado o un valor por defecto."""
    return str(cfg.textos.get(clave, por_defecto))

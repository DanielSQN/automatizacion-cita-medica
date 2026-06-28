"""Utilidades compartidas: normalización de texto y comparaciones tolerantes."""
from __future__ import annotations

import unicodedata
from datetime import date, datetime, time


def normalizar(texto: str) -> str:
    """Pasa a minúsculas y quita acentos/tildes para comparar de forma tolerante."""
    if texto is None:
        return ""
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return texto.lower().strip()


def contiene(texto: str, fragmento: str) -> bool:
    """True si `fragmento` aparece dentro de `texto`, ignorando mayúsculas y acentos."""
    return normalizar(fragmento) in normalizar(texto)


def parse_fecha(valor: str | None) -> date | None:
    """Convierte 'YYYY-MM-DD' a date. Devuelve None si está vacío."""
    if not valor:
        return None
    return datetime.strptime(str(valor).strip(), "%Y-%m-%d").date()


def parse_hora(valor: str | None) -> time | None:
    """Convierte 'HH:MM' a time. Devuelve None si está vacío."""
    if not valor:
        return None
    return datetime.strptime(str(valor).strip(), "%H:%M").time()


def hora_en_rango(hora: time, desde: time | None, hasta: time | None) -> bool:
    if desde and hora < desde:
        return False
    if hasta and hora > hasta:
        return False
    return True


def fecha_en_rango(fecha: date, desde: date | None, hasta: date | None) -> bool:
    if desde and fecha < desde:
        return False
    if hasta and fecha > hasta:
        return False
    return True

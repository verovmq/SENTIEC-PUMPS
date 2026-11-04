"""Guardar y abrir proyectos (.json) sin depender de la interfaz.

Un proyecto es un dict JSON con `"formato"` y `"version"`. La imagen va dentro,
ya enderezada, como PNG en base64: así el archivo se abre en cualquier equipo y
no hay que repetir el enderezado. Todo se guarda en las unidades originales del
gráfico (regla 4 de CLAUDE.md).

Aquí están las conversiones de los modelos de `core.modelos` y la lectura y
escritura del archivo; el contenido completo de una sesión (paneles, curvas,
filas de las calculadoras) lo arma `bombas.ui.sesion.Sesion.a_dict`.
"""

from __future__ import annotations

import base64
import json
import os
import tempfile
from dataclasses import fields
from enum import Enum
from pathlib import Path

import cv2
import numpy as np

from bombas.core.modelos import (
    CurvaAjustada,
    CurvaDigitalizada,
    Eje,
    Escala,
    Magnitud,
    Orientacion,
    PuntoEficiencia,
    Rama,
)

FORMATO = "bombas-proyecto"
VERSION = 1

# Campos enumerados de cada modelo: se guardan por su valor y se reconstruyen con su clase.
_ENUMS = {"magnitud": Magnitud, "rama": Rama, "orientacion": Orientacion, "escala": Escala}
_ARRAYS = {"x", "y", "coeficientes"}


def _a_json(valor):
    if isinstance(valor, Enum):
        return valor.value
    if isinstance(valor, np.ndarray):
        return valor.tolist()
    if isinstance(valor, np.generic):
        return valor.item()
    return valor


def modelo_a_dict(objeto) -> dict:
    """Eje, CurvaDigitalizada, CurvaAjustada o PuntoEficiencia → dict apto para JSON."""
    return {f.name: _a_json(getattr(objeto, f.name)) for f in fields(objeto)}


def modelo_desde_dict(clase, datos: dict):
    """Inverso de `modelo_a_dict`. Ignora claves desconocidas (archivos de versiones futuras)."""
    nombres = {f.name for f in fields(clase)}
    valores = {}
    for clave, valor in datos.items():
        if clave not in nombres:
            continue
        if clave in _ENUMS and valor is not None:
            valor = _ENUMS[clave](valor)
        elif clave in _ARRAYS:
            valor = np.asarray(valor, dtype=float)
        valores[clave] = valor
    return clase(**valores)


def eje_desde_dict(d: dict) -> Eje:
    return modelo_desde_dict(Eje, d)


def digitalizada_desde_dict(d: dict) -> CurvaDigitalizada:
    return modelo_desde_dict(CurvaDigitalizada, d)


def ajustada_desde_dict(d: dict) -> CurvaAjustada:
    return modelo_desde_dict(CurvaAjustada, d)


def punto_desde_dict(d: dict) -> PuntoEficiencia:
    return modelo_desde_dict(PuntoEficiencia, d)


def imagen_a_texto(imagen: np.ndarray) -> str:
    """Imagen RGB → PNG en base64 (sin pérdida)."""
    ok, png = cv2.imencode(".png", cv2.cvtColor(imagen, cv2.COLOR_RGB2BGR))
    if not ok:
        raise ValueError("No se pudo codificar la imagen del proyecto.")
    return base64.b64encode(png.tobytes()).decode("ascii")


def imagen_desde_texto(texto: str) -> np.ndarray:
    bgr = cv2.imdecode(np.frombuffer(base64.b64decode(texto), np.uint8), cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError("La imagen del proyecto está dañada.")
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def a_bytes(proyecto: dict) -> bytes:
    return json.dumps({"formato": FORMATO, "version": VERSION, **proyecto}, ensure_ascii=False).encode("utf-8")


def desde_bytes(datos: bytes) -> dict:
    """Lee y valida un proyecto. Lanza ValueError con un mensaje para el usuario si no es válido."""
    try:
        proyecto = json.loads(datos.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ValueError("El archivo no es un proyecto válido (no es un JSON legible).") from e
    if not isinstance(proyecto, dict) or proyecto.get("formato") != FORMATO:
        raise ValueError("El archivo no es un proyecto de este programa.")
    if proyecto.get("version") != VERSION:
        raise ValueError(
            f"El proyecto es de la versión {proyecto.get('version')} del formato y este programa lee la {VERSION}."
        )
    return proyecto


def escribir(ruta: str | Path, datos: bytes) -> None:
    """Escritura atómica: si se corta a medias, el archivo anterior queda intacto."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporal = tempfile.mkstemp(dir=ruta.parent, prefix=ruta.name, suffix=".tmp")
    try:
        with os.fdopen(descriptor, "wb") as f:
            f.write(datos)
        os.replace(temporal, ruta)
    except BaseException:
        Path(temporal).unlink(missing_ok=True)
        raise

"""Aplicación local: una página con cuatro pestañas que siguen el flujo de trabajo.

1. Cargar: PDF o imagen.
2. Calibrar: paneles (recuadro de trazado), umbral de oscuridad con vista previa
   en vivo y ejes con sus unidades originales.
3. Digitalizar: curvas con clics (semillas), curvas de igual rendimiento y
   punto de máximo rendimiento.
4. Gráficas y calculadoras: las tres gráficas únicas de la sesión y los cuadros 1–3.

Cada pestaña del navegador es una sesión independiente con su propio estado.

Guardado automático: tras cada cambio (con ~1 s de margen para agrupar cambios
seguidos) la sesión se escribe en `autoguardado.json` (carpeta de datos del
usuario, ver `carpeta_datos`). Al abrir o recargar la página se recupera. Si hay
varias pestañas abiertas, el archivo guarda la última que cambió.
"""

from __future__ import annotations

import inspect
import os
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime
from functools import wraps
from pathlib import Path

from nicegui import run, ui

from bombas.core import persistencia
from bombas.ui.sesion import Sesion

TITULO = "Digitalizador de curvas de bombas"
INTERVALO_AUTOGUARDADO = 1.0  # s


def carpeta_datos() -> Path:
    """Carpeta del autoguardado: %LOCALAPPDATA%\bombas (o la variable BOMBAS_DATOS, p. ej. en los tests)."""
    if os.environ.get("BOMBAS_DATOS"):
        return Path(os.environ["BOMBAS_DATOS"])
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "bombas"


def ruta_autoguardado() -> Path:
    return carpeta_datos() / "autoguardado.json"

# Botones con su texto tal cual (Quasar los pone en mayúsculas): así coinciden con la guía.
ui.button.default_props("no-caps")


class Contexto:
    """Estado compartido por las pestañas de una sesión y avisos de cambios entre ellas.

    Eventos: "imagen" (se cargó o enderezó), "paneles" (panel nuevo, activo o ejes),
    "umbral" (cambió el umbral del panel activo), "curvas" (curvas o puntos de máximo).
    """

    def __init__(self):
        self.sesion = Sesion()
        self.panel_activo: int | None = None
        self.cambios = False  # hay cambios sin autoguardar
        self._oyentes: dict[str, list[Callable[[], None]]] = defaultdict(list)

    def al(self, evento: str, funcion: Callable[[], None]) -> None:
        self._oyentes[evento].append(funcion)

    def emitir(self, evento: str) -> None:
        self.cambios = True
        for funcion in list(self._oyentes[evento]):
            funcion()

    def refrescar_todo(self) -> None:
        """Tras restaurar un proyecto: todas las pestañas se redibujan con el estado nuevo."""
        self.panel_activo = 0 if self.sesion.paneles else None
        for evento in ("imagen", "paneles", "curvas", "proyecto"):
            self.emitir(evento)

    async def autoguardar(self) -> None:
        if not self.cambios or self.sesion.imagen is None:
            return
        self.cambios = False
        try:
            datos = await run.io_bound(self.sesion.a_bytes)
            await run.io_bound(persistencia.escribir, ruta_autoguardado(), datos)
        except Exception as e:  # noqa: BLE001 — un fallo del disco no debe romper la página
            self.cambios = True
            ui.notify(f"No se pudo guardar automáticamente: {e}", type="warning")


def recuperar_autoguardado(ctx: Contexto) -> str | None:
    """Restaura el último trabajo, si existe. Devuelve el aviso para el usuario (o None)."""
    ruta = ruta_autoguardado()
    if not ruta.exists():
        return None
    try:
        ctx.sesion.restaurar_bytes(ruta.read_bytes())
    except (OSError, ValueError) as e:
        return f"No se pudo recuperar el trabajo guardado automáticamente: {e}"
    fecha = datetime.fromtimestamp(ruta.stat().st_mtime).strftime("%d/%m/%Y %H:%M")
    nombre = ctx.sesion.nombre_archivo or "sin nombre"
    return f"Se recuperó el trabajo guardado automáticamente ({nombre}, {fecha})."


def proteger(funcion):
    """Muestra los errores de validación como aviso en vez de romper la página."""
    if inspect.iscoroutinefunction(funcion):

        @wraps(funcion)
        async def envoltura_asincrona(*args, **kwargs):
            try:
                return await funcion(*args, **kwargs)
            except ValueError as e:
                ui.notify(str(e), type="warning", multi_line=True)

        return envoltura_asincrona

    @wraps(funcion)
    def envoltura(*args, **kwargs):
        try:
            return funcion(*args, **kwargs)
        except ValueError as e:
            ui.notify(str(e), type="warning", multi_line=True)

    return envoltura


@ui.page("/")
def pagina() -> None:
    from bombas.ui import calculadoras, paso_calibracion, paso_carga, paso_extraccion

    ctx = Contexto()
    aviso_recuperado = recuperar_autoguardado(ctx)
    ui.query("body").style("background: white; color: black")
    with ui.header().classes("bg-white text-black border-b"):
        ui.label(TITULO).classes("text-lg font-medium")
    with ui.tabs().classes("w-full") as pestanas:
        t_carga = ui.tab("1. Cargar")
        t_calibrar = ui.tab("2. Calibrar")
        t_digitalizar = ui.tab("3. Digitalizar")
        t_graficas = ui.tab("4. Gráficas y calculadoras")
    with ui.tab_panels(pestanas, value=t_carga).classes("w-full"):
        with ui.tab_panel(t_carga):
            paso_carga.crear(ctx)
        with ui.tab_panel(t_calibrar):
            paso_calibracion.crear(ctx)
        with ui.tab_panel(t_digitalizar):
            paso_extraccion.crear(ctx)
        with ui.tab_panel(t_graficas):
            calculadoras.crear(ctx)

    if aviso_recuperado:
        ctx.refrescar_todo()
        ctx.cambios = False  # lo recuperado ya está guardado
        ui.notify(aviso_recuperado, type="positive" if aviso_recuperado.startswith("Se recuperó") else "warning",
                  multi_line=True, timeout=8000)
    ui.timer(INTERVALO_AUTOGUARDADO, ctx.autoguardar)


def main() -> None:
    # Solo accesible desde este equipo (por defecto NiceGUI escucha en toda la red local).
    # reconnect_timeout: si la conexión con el navegador se corta (equipo ocupado, suspensión),
    # NiceGUI espera este tiempo antes de dar la sesión por perdida y recargar la página
    # (lo que borra el trabajo). Por defecto son 3 s; se amplía a 30 s.
    ui.run(title=TITULO, language="es", host="127.0.0.1", port=8080, reload=False, show=True, reconnect_timeout=30)

"""Pestaña 1: cargar un PDF o una imagen, y guardar, abrir o exportar el proyecto."""

from __future__ import annotations

from pathlib import Path

from nicegui import run, ui

from bombas.ui import guia
from bombas.ui.lienzo import data_url
from bombas.ui.sesion import Sesion

DPI_OPCIONES = [150, 200, 300, 400]


def _nombre_base(ctx) -> str:
    return Path(ctx.sesion.nombre_archivo).stem or "bomba"


def crear(ctx) -> None:
    from bombas.ui.app import proteger, ruta_autoguardado

    archivo = {"datos": None, "nombre": ""}

    guia.mostrar(guia.CARGAR, "Guía paso a paso: cargar el archivo", "guia-cargar")
    ui.label("Carga el PDF o la imagen con las curvas del fabricante.").classes("text-gray-700")
    with ui.row().classes("items-end gap-4"):
        subida = ui.upload(label="PDF o imagen", auto_upload=True, max_files=1).mark("subir-archivo")
        subida.props('accept=".pdf,.png,.jpg,.jpeg,.bmp,.tif,.tiff"')
        pagina = ui.number("Página (PDF)", value=1, min=1, precision=0).classes("w-32")
        dpi = ui.select(DPI_OPCIONES, value=300, label="Resolución PDF (DPI)").classes("w-48")
        boton = ui.button("Volver a cargar con esta página/DPI", on_click=lambda: cargar())
        boton.props("outline").bind_enabled_from(archivo, "nombre", backward=bool)
    info = ui.label().classes("text-gray-700")
    vista = ui.image().classes("max-w-4xl border")

    with ui.card().classes("w-full max-w-4xl"):
        ui.label("Proyecto").classes("font-medium")
        ui.label(
            "El trabajo se guarda solo tras cada cambio y se recupera si la página se recarga o cierras "
            "la aplicación. Para tener un archivo de cada bomba, usa «Guardar proyecto»."
        ).classes("text-sm text-gray-600")
        with ui.row().classes("items-center gap-2"):
            ui.button("Guardar proyecto", icon="save", on_click=lambda: guardar()).props("outline").mark("guardar-proyecto")
            abrir = ui.upload(label="Abrir proyecto", auto_upload=True, max_files=1).props(
                'accept=".json" flat bordered'
            ).classes("w-64").mark("abrir-proyecto")
            ui.button("Exportar a Excel", icon="table_view", on_click=lambda: exportar()).props("outline").mark(
                "exportar-excel"
            )
            ui.button("Empezar de cero", icon="restart_alt", on_click=lambda: confirmar.open()).props(
                "flat color=negative"
            ).mark("empezar-de-cero")

    with ui.dialog() as confirmar, ui.card():
        ui.label("¿Empezar de cero? Se borra todo el trabajo actual (imagen, paneles, curvas y calculadoras).")
        ui.label("Si lo quieres conservar, pulsa antes «Guardar proyecto».").classes("text-sm text-gray-600")
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancelar", on_click=confirmar.close).props("flat")
            ui.button("Empezar de cero", on_click=lambda: empezar_de_cero()).props("color=negative").mark(
                "confirmar-empezar-de-cero"
            )

    @proteger
    async def guardar() -> None:
        if ctx.sesion.imagen is None:
            raise ValueError("Carga primero un PDF o una imagen.")
        datos = await run.io_bound(ctx.sesion.a_bytes)
        ui.download.content(datos, f"{_nombre_base(ctx)}.bomba.json", "application/json")

    @proteger
    async def exportar() -> None:
        datos = await run.io_bound(ctx.sesion.excel)
        ui.download.content(
            datos, f"{_nombre_base(ctx)}.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    @proteger
    async def al_abrir(e) -> None:
        try:
            ctx.sesion.restaurar_bytes(await e.file.read())
        finally:
            abrir.reset()
        ctx.refrescar_todo()
        ui.notify(f"Proyecto abierto: {ctx.sesion.nombre_archivo}.", type="positive")

    def empezar_de_cero() -> None:
        confirmar.close()
        ruta_autoguardado().unlink(missing_ok=True)
        ctx.sesion.vaciar()
        archivo.update(datos=None, nombre="")
        ctx.refrescar_todo()
        ctx.cambios = False
        ui.notify("Trabajo borrado. Carga un PDF o una imagen.", type="info")

    def mostrar_imagen() -> None:
        imagen = ctx.sesion.imagen
        if imagen is None:
            info.text = ""
            vista.set_source("")
            return
        alto, ancho = imagen.shape[:2]
        info.text = f"{ctx.sesion.nombre_archivo} · {ancho} × {alto} px. Sigue en «2. Calibrar»."
        vista.set_source(data_url(imagen))

    @proteger
    def cargar() -> None:
        if archivo["datos"] is None:
            return
        n = Sesion.paginas(archivo["datos"], archivo["nombre"])
        pagina.max = n
        p = min(max(1, int(pagina.value or 1)), n)
        ctx.sesion.cargar(archivo["datos"], archivo["nombre"], p - 1, int(dpi.value))
        ctx.panel_activo = None
        alto, ancho = ctx.sesion.imagen.shape[:2]
        paginas = f" · página {p} de {n}" if n > 1 else ""
        info.text = f"{archivo['nombre']}{paginas} · {ancho} × {alto} px. Sigue en «2. Calibrar»."
        vista.set_source(data_url(ctx.sesion.imagen))
        ctx.emitir("imagen")

    async def al_subir(e) -> None:
        archivo["datos"] = await e.file.read()
        archivo["nombre"] = e.file.name
        pagina.value = 1
        cargar()
        subida.reset()

    subida.on_upload(al_subir)
    abrir.on_upload(al_abrir)
    ctx.al("proyecto", mostrar_imagen)
    mostrar_imagen()

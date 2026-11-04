"""Exportar la bomba digitalizada a Excel (.xlsx) con openpyxl.

Hojas:
- Resumen: archivo de origen, fecha y unidades.
- Polinomios: una fila por curva con sus coeficientes a0…a4 (y = a0 + a1·x + …),
  la fórmula en texto, R², RMSE y el rango válido.
- Puntos: los puntos digitalizados de cada curva (dos columnas por curva).
- Calculadoras: las filas de los cuadros 1–3 con sus resultados y avisos.

Todo en las unidades originales del gráfico (regla 4 de CLAUDE.md). Fuera del
rango válido el polinomio es una extrapolación: no es un dato fiable.
"""

from __future__ import annotations

import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font

from bombas.core.ajuste import GRADO_MAXIMO
from bombas.core.calculadoras import (
    Estado,
    ResultadoAltura,
    ResultadoCaudal,
    calcular_altura,
    calcular_caudal,
    evaluar_punto,
)
from bombas.core.modelos import Bomba, CurvaAjustada, CurvaDigitalizada, Magnitud

CUADRO_ALTURA, CUADRO_CAUDAL, CUADRO_PUNTO = 1, 2, 3  # los mismos números que graficas.estilos
NOMBRES_CUADRO = {
    CUADRO_ALTURA: "1 · Altura (Q → H)",
    CUADRO_CAUDAL: "2 · Caudal (H → Q)",
    CUADRO_PUNTO: "3 · Punto de operación (Q, H)",
}
SUPERINDICES = {2: "²", 3: "³", 4: "⁴"}
NEGRITA = Font(bold=True)


def formula(curva: CurvaAjustada) -> str:
    """Polinomio en texto, p. ej. «H = 230.1 − 0.0021·Q − 1.2e-06·Q²»."""
    x, y = ("H", "Q") if curva.funcion_de == "y" else ("Q", "η" if curva.magnitud == Magnitud.EFICIENCIA else curva.magnitud.value)
    terminos = []
    for k, a in enumerate(curva.coeficientes[::-1]):  # de a0 a an
        potencia = "" if k == 0 else f"·{x}" + SUPERINDICES.get(k, "")
        signo = "−" if a < 0 else "+"
        terminos.append((signo, f"{abs(a):.10g}{potencia}"))
    texto = ("−" if terminos[0][0] == "−" else "") + terminos[0][1]
    texto += "".join(f" {s} {t}" for s, t in terminos[1:])
    return f"{y} = {texto}"


def _unidades(bomba: Bomba) -> dict[str, str]:
    """Unidad de cada variable según las curvas (las del gráfico original)."""
    u = {}
    for c in bomba.curvas:
        if c.es_iso_eficiencia:
            u.setdefault("Q", c.unidad_x)
            u.setdefault("H", c.unidad_y)
            continue
        u.setdefault("Q", c.unidad_x)
        u.setdefault({Magnitud.ALTURA: "H", Magnitud.EFICIENCIA: "η", Magnitud.NPSH: "NPSH", Magnitud.POTENCIA: "P"}[c.magnitud], c.unidad_y)
    if bomba.iso_eficiencia():
        u.setdefault("η", "%")
    return u


def _encabezado(hoja, columnas: list[str]) -> None:
    hoja.append(columnas)
    for celda in hoja[hoja.max_row]:
        celda.font = NEGRITA


def _hoja_resumen(libro: Workbook, bomba: Bomba, nombre: str) -> None:
    hoja = libro.active
    hoja.title = "Resumen"
    hoja.append(["Digitalización de curvas de bomba"])
    hoja["A1"].font = NEGRITA
    hoja.append(["Archivo de origen", nombre])
    hoja.append(["Exportado", datetime.now().strftime("%Y-%m-%d %H:%M")])
    hoja.append(["Curvas", len(bomba.curvas)])
    diametros = bomba.diametros()
    if diametros:
        hoja.append(["Diámetros del impulsor", ", ".join(f"{d:g}" for d in diametros), bomba.unidad_diametro()])
    hoja.append([])
    _encabezado(hoja, ["Variable", "Unidad (la del gráfico, sin convertir)"])
    for variable, unidad in _unidades(bomba).items():
        hoja.append([variable, unidad])
    hoja.append([])
    hoja.append(["Los polinomios solo son fiables dentro de su rango válido; fuera de él son extrapolación."])
    hoja.column_dimensions["A"].width = 28
    hoja.column_dimensions["B"].width = 40


def _hoja_polinomios(libro: Workbook, bomba: Bomba) -> None:
    hoja = libro.create_sheet("Polinomios")
    coeficientes = [f"a{k}" for k in range(GRADO_MAXIMO + 1)]
    _encabezado(
        hoja,
        ["Curva", "Magnitud", "Diámetro", "Unidad diámetro", "η de la curva (%)", "Rama", "Función de",
         "Grado", *coeficientes, "Fórmula", "R²", "RMSE", "Desde", "Hasta", "Unidad x", "Unidad y"],
    )
    for c in bomba.curvas:
        a = list(c.coeficientes[::-1]) + [None] * (GRADO_MAXIMO + 1 - len(c.coeficientes))
        variable = "H" if c.funcion_de == "y" else "Q"
        hoja.append([
            c.etiqueta, c.magnitud.value, c.diametro, c.unidad_diametro if c.diametro is not None else None,
            c.nivel, c.rama.value if c.rama else None, variable, c.grado, *[None if v is None else float(v) for v in a],
            formula(c), c.r2, c.rmse, c.x_min, c.x_max, c.unidad_x, c.unidad_y,
        ])
    hoja.append([])
    hoja.append(["y = a0 + a1·x + a2·x² + …  (x es Q, o H en las curvas de igual rendimiento). «Desde»/«Hasta»: rango válido de x."])
    hoja.column_dimensions["A"].width = 24
    hoja.column_dimensions[hoja.cell(1, 9 + GRADO_MAXIMO + 1).column_letter].width = 60


def _hoja_puntos(libro: Workbook, curvas: list[tuple[CurvaDigitalizada, CurvaAjustada]]) -> None:
    hoja = libro.create_sheet("Puntos")
    for i, (d, a) in enumerate(curvas):
        col = 2 * i + 1
        hoja.cell(1, col, a.etiqueta).font = NEGRITA
        nombre_y = "H" if a.es_iso_eficiencia else a.magnitud.value  # las iso son puntos (Q, H)
        hoja.cell(2, col, f"Q ({a.unidad_x})").font = NEGRITA
        hoja.cell(2, col + 1, f"{nombre_y} ({a.unidad_y})").font = NEGRITA
        for fila, (x, y) in enumerate(zip(d.x, d.y), start=3):
            hoja.cell(fila, col, float(x))
            hoja.cell(fila, col + 1, float(y))


def _valores_estado(e: Estado) -> list:
    return [e.q, e.h.valor, e.eta.valor, e.npsh.valor, e.potencia.valor]


def _avisos(lista: list[str], e: Estado | None = None) -> str:
    avisos = list(lista)
    if e is not None and e.eta.cota_minima and e.eta.valor is not None:
        avisos.insert(0, f"η ≥ {e.eta.valor:.4g} % (dentro del lazo más interno)")
    return " · ".join(dict.fromkeys(avisos))


def _hoja_calculadoras(libro: Workbook, bomba: Bomba, filas: list[dict]) -> None:
    hoja = libro.create_sheet("Calculadoras")
    u = _unidades(bomba)
    con_u = lambda n: f"{n} ({u[n]})" if u.get(n) else n  # noqa: E731
    _encabezado(
        hoja,
        ["Cuadro", "Fila", "Diámetro", "Opción", con_u("Q"), con_u("H"), con_u("η"), con_u("NPSH"), con_u("P"),
         "Posición respecto a la curva", f"H − H curva ({u.get('H', '')})".replace(" ()", ""), f"H curva ({u['H']})" if u.get("H") else "H curva", "Avisos"],
    )
    hay_diametros = bool(bomba.diametros())
    for f in filas:
        cuadro, n, d = f["cuadro"], f["fila"] + 1, f.get("diametro")
        q, h = f.get("q"), f.get("h")
        faltan = (cuadro in (CUADRO_ALTURA, CUADRO_PUNTO) and q is None) or (cuadro in (CUADRO_CAUDAL, CUADRO_PUNTO) and h is None)
        if faltan or (hay_diametros and d is None):
            continue  # fila sin completar
        base = [NOMBRES_CUADRO[cuadro], n, d]
        try:
            if cuadro == CUADRO_ALTURA:
                r: ResultadoAltura = calcular_altura(bomba, q, d)
                hoja.append([*base, None, *_valores_estado(r.estado), None, None, None, _avisos(r.estado.avisos, r.estado)])
            elif cuadro == CUADRO_CAUDAL:
                rc: ResultadoCaudal = calcular_caudal(bomba, h, d)
                if not rc.opciones:
                    hoja.append([*base, None, None, h, None, None, None, None, None, None, _avisos(rc.avisos)])
                for i, e in enumerate(rc.opciones, start=1):
                    opcion = i if len(rc.opciones) > 1 else None
                    hoja.append([*base, opcion, *_valores_estado(e), None, None, None, _avisos(rc.avisos + e.avisos, e)])
            else:
                rp = evaluar_punto(bomba, q, h, d)
                hoja.append([*base, None, q, h, rp.eta.valor, rp.npsh.valor, rp.potencia.valor, rp.posicion,
                             rp.diferencia, rp.h_bomba.valor, _avisos(rp.avisos)])
        except ValueError as e:
            hoja.append([*base, None, q, h, None, None, None, None, None, None, str(e)])
    hoja.column_dimensions["A"].width = 30
    hoja.column_dimensions["M"].width = 80


def libro_excel(
    bomba: Bomba,
    curvas: list[tuple[CurvaDigitalizada, CurvaAjustada]],
    filas: list[dict] | None = None,
    nombre: str = "",
) -> bytes:
    """Libro .xlsx en memoria. `filas`: [{"cuadro", "fila", "q", "h", "diametro"}] de las calculadoras."""
    libro = Workbook()
    _hoja_resumen(libro, bomba, nombre)
    _hoja_polinomios(libro, bomba)
    _hoja_puntos(libro, curvas)
    _hoja_calculadoras(libro, bomba, filas or [])
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()

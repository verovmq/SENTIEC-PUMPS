"""Guardar y abrir proyectos: el proyecto reabierto da exactamente los mismos resultados."""

import json
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from openpyxl import load_workbook

from bombas.core import persistencia
from bombas.core.exportar import formula
from bombas.core.modelos import Magnitud, Rama
from bombas.graficas.estilos import CUADRO_ALTURA, CUADRO_CAUDAL, CUADRO_PUNTO
from bombas.graficas.figuras import TIPOS
from bombas.ui.sesion import Sesion
from test_er3407 import ISO_XLS, polinomio, semilla

DATOS = Path(__file__).parent / "datos"


@pytest.fixture
def bomba1():
    """curvaBOMBA1: dos paneles, curva de 738 mm corregida a mano, potencia y filas de las calculadoras."""
    s = Sesion()
    s.cargar((DATOS / "curvaBOMBA1.png").read_bytes(), "curvaBOMBA1.png")
    p = s.agregar_panel((115, 239), (707, 758))
    s.fijar_umbral(p, 140)
    s.calibrar_eje(p, "Q", "m³/h", (115, 770), 0, (707, 770), 3500)
    s.calibrar_eje(p, "H", "m", (100, 758), 0, (100, 239), 250)
    s.digitalizar_curva(p, [(120, 334.5), (577, 452)], Magnitud.ALTURA, diametro=738)
    s.quitar_puntos_curva(0, (500, 300), (600, 500))
    arriba = s.agregar_panel((115, 31), (707, 217))
    s.calibrar_eje(arriba, "Q", "m³/h", (115, 0), 0, (707, 0), 3500)
    s.calibrar_eje(arriba, "P", "kW", (0, 217), 0, (0, 31.5), 1500)
    s.digitalizar_curva(arriba, [(118, 161.5), (578, 56.5)], Magnitud.POTENCIA)
    s.anotar_fila(CUADRO_ALTURA, 0, q=1500, diametro=738)
    s.anotar_fila(CUADRO_CAUDAL, 2, h=190, diametro=738)
    s.anotar_fila(CUADRO_PUNTO, 0, q=1500, h=200, diametro=738)
    return s


def reabrir(s: Sesion) -> Sesion:
    nueva = Sesion()
    nueva.restaurar_bytes(s.a_bytes())
    return nueva


def test_ida_y_vuelta_conserva_todo(bomba1):
    r = reabrir(bomba1)
    assert r.nombre_archivo == "curvaBOMBA1.png"
    assert np.array_equal(r.imagen, bomba1.imagen)  # PNG sin pérdida
    assert [(p.nombre, p.recuadro, p.umbral) for p in r.paneles] == [
        (p.nombre, p.recuadro, p.umbral) for p in bomba1.paneles
    ]
    assert r.paneles[0].ejes == bomba1.paneles[0].ejes and r.paneles[1].ejes["P"].unidad == "kW"
    for a, b in zip(r.curvas, bomba1.curvas):
        assert a.ajustada.etiqueta == b.ajustada.etiqueta and a.panel == b.panel
        assert np.allclose(a.ajustada.coeficientes, b.ajustada.coeficientes)
        assert (a.ajustada.x_min, a.ajustada.x_max, a.ajustada.unidad_x, a.ajustada.unidad_y) == (
            b.ajustada.x_min, b.ajustada.x_max, b.ajustada.unidad_x, b.ajustada.unidad_y
        )
        assert np.allclose(a.digitalizada.x, b.digitalizada.x) and np.allclose(a.trazado, b.trazado)
    assert r.curvas[0].editada and not r.curvas[1].editada
    assert r.filas == bomba1.filas
    # Las calculadoras dan lo mismo y el siguiente panel no repite nombre.
    assert r.calcular(CUADRO_ALTURA, 0, q=1500, diametro=738).estado.h.valor == pytest.approx(
        bomba1.calcular(CUADRO_ALTURA, 0, q=1500, diametro=738).estado.h.valor
    )
    assert r.paneles[r.agregar_panel((10, 10), (100, 100))].nombre == "Panel 3"


def test_restaurar_usa_las_mismas_graficas(bomba1):
    figuras = [bomba1.gestor.figura(t) for t in TIPOS]
    bomba1.restaurar_bytes(reabrir(bomba1).a_bytes())
    assert [bomba1.gestor.figura(t) for t in TIPOS] == figuras


def test_er3407_iso_punto_maximo_y_diametro_en_pulgadas():
    s = Sesion()
    s.cargar((DATOS / "er3407.png").read_bytes(), "er3407.png")
    p = s.agregar_panel((65, 15), (895, 504))
    s.fijar_umbral(p, 150)
    s.calibrar_eje(p, "Q", "m³/h", (168.5, 0), 200, (687.5, 0), 1200)
    s.calibrar_eje(p, "H", "m", (0, 297.5), 50, (0, 38.5), 300)
    s.digitalizar_curva(p, [(67.3, 66.2), (635.1, 195.7)], Magnitud.ALTURA, diametro=25, unidad_diametro="in")
    for rama, grado in ((Rama.IZQUIERDA, 3), (Rama.DERECHA, 2)):
        coef, h0, h1 = ISO_XLS[(80, rama)]
        margen = 0.06 * (h1 - h0)
        semillas = [semilla(np.polyval(polinomio(coef), h), h) for h in (h0 + margen, h1 - margen)]
        s.digitalizar_curva(p, semillas, Magnitud.EFICIENCIA, nivel=80, rama=rama, grado=grado)
    bep = s.agregar_punto_eficiencia(p, (490.5, 121.4), 81, 25, "in")

    r = reabrir(s)
    assert [c.ajustada.etiqueta for c in r.curvas] == ["H – 25 in", "η 80 % (izquierda)", "η 80 % (derecha)"]
    assert r.curvas[1].ajustada.rama == Rama.IZQUIERDA and r.curvas[1].ajustada.funcion_de == "y"
    assert r.puntos_eficiencia == [bep]
    assert r.calcular(CUADRO_PUNTO, 0, q=bep.q, h=bep.h, diametro=25).eta.valor == pytest.approx(81)


def test_archivo_es_json_con_formato_y_version(bomba1):
    d = json.loads(bomba1.a_bytes())
    assert (d["formato"], d["version"]) == (persistencia.FORMATO, persistencia.VERSION)
    assert d["curvas"][0]["ajustada"]["magnitud"] == "H"


@pytest.mark.parametrize(
    "datos, mensaje",
    [
        (b"esto no es json", "no es un JSON"),
        (b'{"a": 1}', "no es un proyecto"),
        (json.dumps({"formato": persistencia.FORMATO, "version": 99}).encode(), "versión 99"),
        (json.dumps({"formato": persistencia.FORMATO, "version": 1, "paneles": []}).encode(), "incompleto"),
    ],
)
def test_proyecto_no_valido_no_cambia_nada(bomba1, datos, mensaje):
    curvas = list(bomba1.curvas)
    with pytest.raises(ValueError, match=mensaje):
        bomba1.restaurar_bytes(datos)
    assert bomba1.curvas == curvas


def test_vaciar(bomba1):
    bomba1.vaciar()
    assert bomba1.imagen is None and not bomba1.paneles and not bomba1.curvas and not bomba1.filas


def test_escritura_atomica(tmp_path):
    ruta = tmp_path / "sub" / "p.json"
    persistencia.escribir(ruta, b"uno")
    persistencia.escribir(ruta, b"dos")
    assert ruta.read_bytes() == b"dos" and list(ruta.parent.iterdir()) == [ruta]


# --- Excel -------------------------------------------------------------------------------


def test_excel_polinomios_puntos_y_calculadoras(bomba1):
    libro = load_workbook(BytesIO(bomba1.excel()))
    assert libro.sheetnames == ["Resumen", "Polinomios", "Puntos", "Calculadoras"]

    pol = list(libro["Polinomios"].iter_rows(values_only=True))
    cab = pol[0]
    h738 = dict(zip(cab, pol[1]))
    a = bomba1.curvas[0].ajustada
    assert h738["Curva"] == "H – 738 mm" and h738["Diámetro"] == 738 and h738["Unidad diámetro"] == "mm"
    assert [h738[f"a{k}"] for k in range(4)] == pytest.approx(list(a.coeficientes[::-1]))
    assert h738["a4"] is None and h738["Unidad x"] == "m³/h" and h738["Unidad y"] == "m"
    assert (h738["Desde"], h738["Hasta"]) == pytest.approx((a.x_min, a.x_max))
    assert dict(zip(cab, pol[2]))["Unidad y"] == "kW"

    puntos = libro["Puntos"]
    assert (puntos["A1"].value, puntos["A2"].value, puntos["B2"].value) == ("H – 738 mm", "Q (m³/h)", "H (m)")
    assert puntos["A3"].value == pytest.approx(bomba1.curvas[0].digitalizada.x[0])

    calc = list(libro["Calculadoras"].iter_rows(values_only=True))
    cab = calc[0]
    filas = [dict(zip(cab, f)) for f in calc[1:]]
    assert [f["Cuadro"][0] for f in filas] == ["1", "2", "3"]
    assert filas[1]["Fila"] == 3  # la fila guardada con índice 2
    h1500 = bomba1.calcular(CUADRO_ALTURA, 0, q=1500, diametro=738).estado.h.valor
    assert filas[0]["H (m)"] == pytest.approx(h1500) and filas[0]["P (kW)"] is not None
    assert filas[2]["Posición respecto a la curva"] in ("por encima", "por debajo", "sobre la curva")


def test_excel_sin_curvas_avisa():
    with pytest.raises(ValueError, match="No hay curvas"):
        Sesion().excel()


def test_formula_en_texto(bomba1):
    texto = formula(bomba1.curvas[0].ajustada)
    assert texto.startswith("H = ") and "·Q³" in texto

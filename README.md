# Digitalizador de curvas de bombas centrífugas (v1)

Aplicación local para digitalizar las curvas del fabricante de una bomba centrífuga. Admite un PDF o una imagen.

- Deduce los polinomios de cada curva: altura H, eficiencia η, NPSH y potencia, etiquetadas por diámetro del impulsor.
- Los usa en tres calculadoras de operación.

Usa solo visión por computador clásica (OpenCV, scikit-image) y ajuste por mínimos cuadrados (`numpy.polyfit`), **sin IA**. Las reglas del proyecto están en [CLAUDE.md](CLAUDE.md).

## Instalación (una vez)

Requisitos: Windows y Python 3.11 o superior.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

## Abrir la aplicación

- Haz **doble clic en `abrir_bombas.bat`**, o
- en una terminal, dentro de esta carpeta, ejecuta `.venv\Scripts\python.exe -m bombas`.

El navegador se abre en <http://127.0.0.1:8080>. La aplicación solo es accesible desde este equipo.

Para cerrarla, pulsa `Ctrl + C` en la terminal o cierra la ventana negra. Cerrar solo la pestaña del navegador no detiene el programa.

## Flujo de trabajo

Cada pestaña tiene una guía paso a paso con imágenes de ejemplo; se puede cerrar y volver a abrir.

1. **Cargar**: elige un PDF (página y DPI) o una imagen. Desde aquí se guarda, abre y exporta el proyecto.
2. **Calibrar**:
   - si el escaneo está torcido, endereza la imagen;
   - define los paneles (zona de trazado de cada gráfico);
   - ajusta el umbral de oscuridad, con vista previa en vivo de la máscara;
   - calibra cada eje con dos clics, en la unidad del gráfico.
3. **Digitalizar**:
   - haz dos o más clics sobre cada curva y elige magnitud, diámetro y unidad del diámetro, y grado del polinomio;
   - revisa el R² y los avisos ⚠, y corrige los puntos a mano si hace falta;
   - registra las curvas de igual rendimiento y el punto de máximo rendimiento.
4. **Gráficas y calculadoras**:
   - una sola gráfica de cada tipo: (a) H + η, (b) NPSH y (c) potencia;
   - Cuadro 1 (morado): Q → H;
   - Cuadro 2 (azul): H → Q, con las dos soluciones si las hay;
   - Cuadro 3 (naranja): punto de operación (Q, H).

## Guardar el trabajo

- **Guardado automático**: cada cambio se escribe en `%LOCALAPPDATA%\bombas\autoguardado.json` y se recupera al recargar la página o al volver a abrir la aplicación.
  - Solo se conserva el último trabajo.
  - Con varias pestañas abiertas, se guarda la última que cambió.
  - La variable de entorno `BOMBAS_DATOS` cambia la carpeta (los tests la usan).
- **«Guardar proyecto» / «Abrir proyecto»**: archivo `.bomba.json`, uno por bomba. Lleva dentro:
  - la imagen ya enderezada, en PNG sin pérdida;
  - los paneles, umbrales y ejes;
  - las curvas, con sus puntos, coeficientes y avisos;
  - los puntos de máximo rendimiento y las filas de las calculadoras.

  No se guarda el historial de «Deshacer» de la corrección manual.
- **«Exportar a Excel»**: un `.xlsx` con cuatro hojas:
  - **Resumen**;
  - **Polinomios**: coeficientes a0…a4 con y = a0 + a1·x + …, fórmula, R², RMSE y rango válido;
  - **Puntos**: los puntos digitalizados;
  - **Calculadoras**: las filas con sus resultados y avisos.

## Supuestos y límites del método

- **Unidades**: se respetan siempre las del gráfico original (m, ft, m³/h, L/s, GPM, kW, HP, C.V., mm, in…). Nada se convierte.
- **Rango válido**: cada polinomio solo es fiable dentro del rango de Q (o de H, en las curvas de igual rendimiento) que se digitalizó.
  - Fuera de él, las calculadoras evalúan igual pero avisan de **extrapolación**.
  - La inversión H → Q solo busca caudales dentro del rango.
- **Geometría**: los ejes deben ser ortogonales. Se corrige una rotación pequeña («Enderezar imagen»), no la perspectiva.
- **Precisión**: depende de la resolución. Se recomiendan 300 DPI o más para los PDF; el ajuste se mide con R² y RMSE.
- **Cruces entre curvas**: si dos curvas se cruzan con pendiente parecida, el seguimiento puede ir por la otra. El aviso ⚠ lo indica; se resuelve con un clic más tras el cruce o con la corrección manual.
- **Curvas de igual rendimiento**: η entre dos curvas se interpola a la altura H.
  - Dentro del lazo más interno solo se puede afirmar «η ≥ nivel», salvo que se registre el punto de máximo rendimiento.
  - Fuera de la zona cubierta no hay valor.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest
```

Los tests cubren la lógica numérica (calibración, extracción, ajuste, calculadoras, persistencia y exportación) y la interfaz, con el simulador de usuario de NiceGUI.

## Usar este código desde otra aplicación (v2)

El núcleo no depende de la interfaz, así que otra aplicación puede instalarlo como librería sin copiarlo:

```powershell
# en desarrollo, con las dos carpetas una al lado de la otra
pip install -e ..\BOMBAS
# o fijado a una versión publicada
pip install "bombas @ git+https://github.com/verovmq/SENTIEC-PUMPS@v1.0.0"
```

Qué ofrece cada parte:

- `bombas.core`: modelos, carga, calibración, preprocesado, extracción, ajuste, calculadoras, persistencia y exportación.
- `bombas.graficas`: las tres figuras Plotly y sus estilos.
- `bombas.ui.sesion.Sesion`: todo el flujo de trabajo sin interfaz. Incluye `a_bytes()`/`restaurar_bytes()` para el proyecto y `excel()` para la exportación.
- `bombas.ui`: las pestañas NiceGUI de esta versión. Cada `paso_*.crear(ctx)` dibuja una pestaña completa, así que se pueden reutilizar como una sección.

La v1 se mantiene estable y la v2 actualiza la dependencia cuando quiere recibir arreglos.

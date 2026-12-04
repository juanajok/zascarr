# BL-CONV1 — «Convertir a CBZ» desde la ficha de la serie vuelve a funcionar

Historia: #1403. Estado: **aprobada por el PO el 2026-12-04** (D1–D2).

## 1. Problema

M5 de BL-LEC6 en la Pi (2026-12-04): «Convertir a CBZ» en AIDP 18 acaba en «No se ha podido continuar: No se pudo
completar la conversión.» La tarea queda en error con `TypeError` en menos de 1 ms. No se toca ningún archivo ni
ninguna fila.

## 2. Causa (verificada en `origin/main`)

`web/series.py` ejecuta las conversiones de la ficha en segundo plano (#991) con tres funciones: `_fondo_confirmar`,
`_fondo_deshacer` y `_fondo_lote`. Las tres crean `ConversionDeArchivo(sesion)` y el servicio exige `secret`, sin
valor por defecto: `TypeError` antes de hacer nada. Afecta a convertir un archivo, deshacer y convertir la serie
entera. El resto de llamadores (`_servicio_conversion` de la ficha y de Duplicados, el importador, `main`, la línea
de comandos) sí pasan la clave.

Por qué no lo vio la suite: las pruebas sustituyen `ConversionDeArchivo` entera por un doble que admite cualquier
argumento (`tests/test_tareas_c3.py`, `tests/test_web_conversion.py`), así que el constructor real nunca se ejecutó
en este camino.

Comprobado aparte (no es la causa): en local, con la imagen de BL-LEC7, AIDP 18 se convierte entero (158 páginas,
11,6 s; 149 por `unar` y 9 por `bsdtar`, todas verificadas).

## 3. Contrato

### 3.1 Arreglo

Las tres funciones de segundo plano crean el servicio **igual que la ficha**: sobre su propia sesión y con
`secret=get_settings().secret_key`. Una sola función construye el servicio para la ficha y para el segundo plano, de
modo que no puedan volver a divergir. No cambian tokens, cerrojos, comprobaciones, textos, rutas ni datos.

### 3.2 Registro del fallo (D2)

Si una de las tres funciones captura una excepción, además de lo que ya hace (guardar el error para la pantalla y
marcar la tarea) escribe **una** línea:

- evento `conversion.fondo_error`, nivel `error`;
- campos: `operacion` (`convertir`, `deshacer` o `lote`) y `tipo` (nombre de la clase de la excepción);
- **sin** mensaje de la excepción, traza, rutas, nombres de archivo ni token (CLAUDE.md §5.4).

Los textos que ve el coleccionista no cambian.

## 4. Decisiones que se piden al PO

1. **D1. Arreglar las tres operaciones a la vez** (convertir, deshacer y lote) en esta historia, con la
   construcción del servicio en un solo sitio.
2. **D2. Registrar el tipo de error** (§3.2). Hoy el fallo no deja ninguna huella en el registro: para
   diagnosticarlo hubo que leer `/api/tareas`, que vive solo en memoria.

## 5. Fuera de alcance

Cambiar el mensaje genérico de la pantalla, reintentos, el tope de 150 MB por CBR (AIDP 19–21 lo superan y la vista
previa ya lo dice) y cualquier cambio en `services/conversion.py`.

## 6. Pruebas

### 6.1 Automáticas (una por criterio)

| # | Criterio | Prueba |
|---|---|---|
| 1 | Convertir en segundo plano usa el constructor real, con la clave de firma | `test_fondo_confirmar_construye_el_servicio_con_la_clave` |
| 2 | Deshacer, igual | `test_fondo_deshacer_construye_el_servicio_con_la_clave` |
| 3 | Convertir la serie, igual | `test_fondo_lote_construye_el_servicio_con_la_clave` |
| 4 | De punta a punta con Postgres real: vista previa de la ficha, conversión por `_fondo_confirmar` y deshacer por `_fondo_deshacer`, sin doble del servicio | `test_pg_convertir_y_deshacer_en_segundo_plano` |
| 5 | De punta a punta con Postgres real: `_fondo_lote` convierte la tanda | `test_pg_lote_en_segundo_plano` |
| 6 | Un fallo en cualquiera de las tres deja `conversion.fondo_error` con `operacion` y `tipo`, sin el mensaje de la excepción | `test_fondo_error_se_registra_sin_datos` (parametrizada) |

Las pruebas 1–3 y 6 sustituyen **métodos** de `ConversionDeArchivo`, nunca la clase: el constructor real se ejecuta.
Las 4 y 5 usan un `.cbr` que en realidad es un ZIP (método `renombrar_zip`), sin depender de `unar`.

### 6.2 Manual

- **M5** (de BL-LEC6), en la Pi tras desplegar: convertir AIDP 18 desde la ficha; comprobar en solo lectura el
  `.cbz` (158 páginas), el original apartado en `.zascarr/originales` y la fila. **Escribe en la biblioteca:** solo
  con copia de seguridad vigente y lanzado por el PO.

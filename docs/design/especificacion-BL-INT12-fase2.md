# BL-INT12, fase 2 — Lista de series que faltan

> **Estado:** **aprobada por el PO el 2026-12-24**, con D-1 a D-4 según las recomendaciones. Fusionada (PR #1610),
> desplegada en la Pi y **aceptada por el PO** ese día tras probarla allí. La lista se calcula en 0,57 s (mediana de 5, sin contar el pintado de la página).
> **Antes:** [benchmark](benchmark-BL-INT12-altas-por-carpeta.md) (orden de fases, D-2) y [fase 1](especificacion-BL-INT12.md), ya en `main`.
> Contrastada con `bfcf79be`. Los nombres son inventados.

## 1. Historia

*Como coleccionista con cientos de pendientes, quiero ver qué series me faltan, empezando por las que tienen más archivos, para resolver muchos con cada serie
que confirmo.*

**Hoy** se ven carpetas o archivos, no títulos. Para saber qué series faltan hay que abrir las carpetas una a una, y los archivos sueltos de un mismo título no
aparecen juntos en ningún sitio.

## 2. Qué se reutiliza

| Pieza que ya existe | Para qué |
|---|---|
| `RevisionCarpetas._leer` y `dividir_ruta` | Los pendientes, su título y su carpeta |
| `SeriesMatcher.find_series` | Saber si ya hay una serie con ese título. **No se escribe otra comparación** |
| Asistente «Elegir la serie de una carpeta», con su parámetro `consulta` | Buscar, crear a mano o elegir una serie propia |
| Botón «Marcar los N archivos de «T»» (fase 1) | Marcar solo los del título, también en una carpeta mezclada |
| `ContextoCarpetas` (BL-FILT1) | Volver a la lista desde el asistente |

De Sonarr se **adapta** la lista con recuento y estado por fila; de Kapowarr, agrupar por título. No se copia código. Sigue **descartado** preseleccionar un
resultado, y **aplazada** la cola de búsquedas.

## 3. Ensayo previo

En local, con los nombres guardados el 2026-12-21 y un catálogo **reconstruido** a partir de los archivos ya vinculados. Incluye todo lo que no tenía vínculo
(1.414 archivos), no solo lo que hoy está «Por revisar»: sirve para decidir la forma de la lista, no para saber cuántas series faltan de verdad.

| Comprobación | Resultado | Consecuencia |
|---|---|---|
| Títulos con 3 archivos o más | 122, con 1.026 archivos | R3 |
| Títulos con 1 o 2 | 350, con 388 archivos | Solo se cuentan |
| De los 122, títulos con archivos **sueltos** | 57 | Los sueltos tienen que entrar (R2) |
| De los 122, títulos en **varias carpetas** | 28 | No basta con quitar el título al crear la serie (R6) |
| De los 122, con serie exacta, parecida o ninguna | 23, 4 y 95 | R4 a R6 |
| Pendientes de la carpeta mayor | 61 | Cabe en una página del asistente (100) |
| Tiempo en un portátil | 0,14 s en agrupar y 0,53 s en comparar | R10 |

## 4. Contrato

**Pantalla** `GET /ui/pendientes/series-que-faltan`, de solo lectura. Se llega desde «Más formas de revisar» en «Por revisar» y desde «Pendientes por carpeta».

| Id | Regla |
|---|---|
| **R1** | Entran los pendientes de «Por revisar» (`_condiciones_pendientes`), con o sin carpeta de serie. Los que ya tienen una serie sugerida no entran |
| **R2** | Se agrupan por el título que dice el nombre del archivo, comparado con `normalize_title`. Si el nombre no dice ninguno o solo trae cifras, se usa el de la carpeta. Si tampoco lo hay, el archivo solo se cuenta al pie |
| **R3** | Una fila por título con **3 archivos o más**, sumando todas sus carpetas. De más a menos archivos y, a igualdad, por título. Se enseña la forma más repetida del título |
| **R4** | **Falta:** `find_series` no devuelve ninguna serie con parecido 0,60 (`FUZZY_THRESHOLD`) o más |
| **R5** | **Parecida:** devuelve alguna entre 0,60 y 1. La fila sigue en la lista y dice «Tienes una parecida: «S» (año).» |
| **R6** | **Ya la tienes:** hay una con el mismo título. Pasa a un bloque plegado, «Títulos que ya tienes (N)». Así, tras crear la serie desde una carpeta, las demás carpetas del título no se pierden |
| **R7** | Cada fila dice cuántos archivos tiene y en qué carpetas: «12 de los 30 pendientes de «Comics/Varios»». Con más de 5 carpetas, el resto va plegado |
| **R8** | Cada carpeta tiene un enlace, «Elegir la serie», que abre el asistente de esa carpeta con el título escrito. **No lanza ninguna búsqueda** |
| **R9** | En «Títulos que ya tienes», si hay una sola serie, el enlace es «Preparar los archivos para «S» (año)», y al lado «Es otra serie» abre el asistente. Si hay varias, solo «Elegir la serie»: mismo título no significa misma edición |
| **R10** | Se comparan como máximo los **200** títulos con más archivos. Si hay más, se dice. Páginas de 50 |
| **R11** | Al pie: «Otros N títulos, con 1 o 2 archivos, siguen en «Por revisar».» Y, si los hay, «De N archivos no se pudo leer el título.» |
| **R12** | Si falla la lectura, 503 con «Reintentar» y sin recuentos a medias, como las otras listas |

**En el asistente**, solo cuando se llega desde esta lista (`origen=faltan`):

| Id | Regla |
|---|---|
| **R13** | El título de la fila aparece escrito en «Buscar en las fuentes», en «Buscar en mi biblioteca» y en el formulario a mano. Hoy, en una carpeta mezclada, se propone el nombre de la carpeta |
| **R14** | Los enlaces de vuelta llevan a «Series que faltan». `origen` admite solo ese valor; cualquier otro se ignora. Nunca es una dirección |
| **R15** | Sin `origen`, el asistente no cambia en nada |

**No cambia:** la propuesta automática, «Marcar todos», el matcher, el importador ni la API. No hay tablas ni columnas nuevas. Abrir la lista no consulta fuentes,
no mira el disco y no escribe. Crear una serie y vincular sus archivos siguen siendo dos confirmaciones.

## 5. Textos

| Dónde | Texto |
|---|---|
| Título | Series que faltan |
| Entrada | Títulos de tus archivos pendientes que no encontramos entre tus series. |
| Desplegable «¿De dónde salen estos datos?» | El título se lee del nombre de los archivos y puede estar mal escrito. Que no lo encontremos no prueba que no tengas la serie: puede llamarse de otra forma |
| Nada que enseñar | No faltan series con 3 archivos o más |
| Sin pendientes | Nada pendiente |
| Tope de R10 | Se han mirado los 200 títulos con más archivos. Al resolverlos aparecerán los demás |

Ningún botón es el principal, porque «Elegir la serie» se repite en cada fila. En el glosario de `CLAUDE.md` se añade **serie que falta**: título de los
pendientes sin serie en la biblioteca. No es una serie incompleta; esa «tiene números que faltan».

## 6. Límites

- **El título puede estar mal leído.** Un mismo título escrito de dos formas sale en dos filas. No se unen solas.
- **Carpeta mezclada y serie con otro nombre en la fuente:** el botón de la fase 1 no se ofrece y hay que marcar a mano. Es lo que quedaría para la fase 3.
- **Alias aprendidos:** `find_series` no mira los nombres que ZascArr aprendió de una asignación a mano. Un título así puede salir como que falta; no se vincula nada.
- **Anuales y especiales** se agrupan por su título, sin trato propio.

## 7. Pruebas

| Id | Prueba | Cubre |
|---|---|---|
| P1 | `test_agrupa_por_titulo_y_ordena_por_archivos` | R1, R3 |
| P2 | `test_los_sueltos_tambien_cuentan` | R1, R2 |
| P3 | `test_nombre_sin_titulo_usa_el_de_la_carpeta` | R2 |
| P4 | `test_ignorados_vinculados_y_sugeridos_no_entran` | R1 |
| P5 | `test_menos_de_tres_archivos_solo_se_cuenta` | R3, R11 |
| P6 | `test_tres_archivos_en_dos_carpetas_forman_una_fila` | R3, R7 |
| P7 | `test_parecida_avisa_y_sigue_en_la_lista` | R5 |
| P8 | `test_alias_y_volumen_cuentan_como_ya_la_tienes` | R4, R6 |
| P9 | `test_tras_crear_la_serie_quedan_las_otras_carpetas` | R6, R9 |
| P10 | `test_varias_series_con_el_titulo_no_elige_ninguna` | R9 |
| P11 | `test_mas_de_cinco_carpetas_van_plegadas` | R7 |
| P12 | `test_tope_de_titulos_y_paginas` | R10 |
| P13 | `test_abrir_no_escribe_ni_consulta_fuentes_ni_disco` | §4 |
| P14 | `test_fallo_de_lectura_sin_recuentos` | R12 |
| P15 | `test_vacios` | §5 |
| P16 | `test_el_asistente_recibe_el_titulo_de_la_fila` | R8, R13 |
| P16b | `test_titulo_enorme_no_rompe_el_enlace` | R8: la búsqueda admite 200 caracteres |
| P17 | `test_volver_lleva_a_la_lista_en_todo_el_recorrido` | R14 |
| P18 | `test_origen_no_valido_se_ignora` | R14 |
| P19 | `test_sin_origen_el_asistente_no_cambia` | R15 |
| P20 | `test_carpeta_mezclada_de_la_lista_a_vincular_un_titulo` | Recorrido entero con la fase 1 |
| P21 | `test_enlaces_desde_por_revisar_y_carpetas` | §4 |
| P22 | `test_ningun_boton_principal_y_textos` | §5 |

## 8. Cuándo está hecho

1. Las 23 pruebas en verde, tras acreditar el rojo, y `ruff` y las suites afectadas también.
2. Recorrido en el navegador con datos sintéticos: teclado, 320 px y sin errores de consola.
3. PR en borrador con el CI en verde. Si un mismo fallo resiste 5 intentos, se para y se explica. No se cambia una prueba ni esta especificación para llegar al verde.

**Para aceptarla**, con despliegue y autorización aparte: el PO resuelve una serie real desde la lista, y la pantalla tarda 3 s o menos en la Pi. Si tarda más, se
replantea R10.

## 9. Decisiones del PO

Aprobadas el 2026-12-24.

| Id | Decisión | Resolución |
|---|---|---|
| **D-1** | Mínimo de archivos por título | **3**, como en la medición. Con 1 habría unas cuatro veces más filas |
| **D-2** | Incluir los archivos sueltos | **Sí.** En el ensayo, 57 de los 122 títulos tienen alguno |
| **D-3** | Mostrar plegados los títulos que ya tienes | **Sí.** Sin él, un título en varias carpetas desaparece al resolver la primera. Roza BL-INT11, pero no identifica números: solo enlaza a lo que ya existe |
| **D-4** | Lugar en «Por revisar» | **Enlace secundario.** «Revisar por carpeta» sigue siendo el botón principal hasta que la pruebes |

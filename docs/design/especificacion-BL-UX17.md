# Especificación BL-UX17: la fila de acciones de Biblioteca (lote 14 de la revisión del 2026-12-17)

**Estado:** aprobada por el PO el 2026-12-20. Origen: queja del PO del 2026-12-20 sobre la fila de botones
de Biblioteca («especialmente horrible de cara a UI/UX»), con captura. Afecta a lo hecho en BL-UX12 (R2) y #1160.

**Benchmark (§13 de CLAUDE.md):** no aplica. Es maquetación y jerarquía de una pantalla existente; sin modelo de
datos, sin ficheros del usuario, sin seguridad ni ciclo de búsqueda. La evidencia es la captura del PO y el
sistema de diseño.

## Problema (visto en la captura, 288 series, escritorio)

Bajo la barra de búsqueda hay una fila de cuatro botones iguales: «Actualizar la biblioteca», «Mejoras», «Sagas en
orden» y «Leer la información de mis archivos». Fallos concretos:

1. **Alturas distintas.** «Sagas en orden» lleva debajo su frase (BL-UX12) dentro de un contenedor; la fila es
   `display: flex` con `align-items` por defecto (`stretch`), de modo que los otros tres botones se estiran hasta la
   altura de «Sagas + frase» y el texto queda en el centro de cajas altas.
2. **La frase parece un aviso.** Usa `.caption`, que es el aviso amarillo con canto de panel (CLAUDE.md §6: «un
   aviso no parece un botón», y al revés: una ayuda no parece un aviso). Compite con los botones.
3. **Cuatro cosas distintas con el mismo peso.** «Actualizar la biblioteca» **hace** algo (escribe en la biblioteca,
   con estado y garantía propios). Las otras tres **llevan a otra pantalla**. Las cuatro son botones con sombra dura
   (el lenguaje reservado a acciones), al mismo nivel que «Explorar/Escaparate» y que la búsqueda. El estado de la
   actualización (garantía, «Última vez · Próxima», «Qué mira») queda colgando debajo de la fila, lejos del botón.

**Lo que no se toca (evidencia previa):** la prueba F4 de BL-UX12 mostró que la frase de «Sagas en orden» debe verse
**antes** de elegir (5 de 5 dudaban sin ella). Se mantiene la frase; cambia cómo se presenta.

## Alcance

Plantilla `_biblioteca_auxiliar.html` y el CSS de la fila (`.biblioteca-acciones`, `.biblioteca-accion-ayuda`).
Un dato nuevo en `web/menu.py` (las dos frases que faltan). **Sin** URL nuevas o cambiadas, **sin** cambios en los
contratos HTMX (`hx-post="/ui/biblioteca/actualizar"`, `hx-get` al cargar, ids `actualizar-boton`,
`actualizar-garantia`, `actualizar-lineas`, `actualizar-estado`), **sin** modelo de datos ni migración. Sigue
incluyéndose en las dos ramas de `biblioteca.html` (Explorar y Escaparate).

## R1. Una sola acción: «Actualizar la biblioteca»

- Es el único botón del grupo (`.btn.sm`, neutro, no `.primary`: el principal de la pantalla sigue siendo el
  selector de modo). Texto, `aria-describedby="actualizar-garantia"` y estados («Actualizando…», `disabled`)
  **sin cambios**.
- El bloque de estado (`#actualizar-biblioteca`) va **a la derecha del botón**, alineado arriba, y contiene, en
  este orden, «Última vez · Próxima», «Qué mira», la garantía («no mueve, no renombra ni borra nada») y los avisos
  del resultado. Cuando no cabe a la derecha (≈ 20 rem libres), baja entero debajo del botón. (Ajuste de
  implementación del 2026-12-21: la garantía viaja dentro del bloque que htmx carga; sacarla obligaría a partir su
  `<section>` etiquetada.)
- Ningún elemento de la fila cambia de altura por el contenido de otro (se acaba el estirado).

## R2. Tres destinos en una rejilla de enlaces, no de botones

Bajo el bloque de R1 hay un grupo «**Otras pantallas**» con tres destinos, en este orden:

| Destino | Enlace | Frase (debajo, texto tenue) |
|---|---|---|
| Mejoras | `/ui/mejoras` | «Mejores copias para números que ya tienes.» |
| Sagas en orden | `/ui/arcos` | «Los números de una historia que cruza series, en el orden en que ocurre.» (la de BL-UX12, sin cambios) |
| Leer la información de mis archivos | `/ui/biblioteca/comicinfo` | «Revisa los datos que ya traen tus CBZ vinculados y guarda solo los que falten.» |

- Cada destino es un enlace de texto con flecha (icono SVG de `web/iconos.py`, nunca el carácter «›»), **sin sombra dura
  ni fondo de botón**, con su frase en `.muted` (14 px mínimo, §6) bajo él. La frase **no** usa `.caption` ni
  `.aviso`.
- Rejilla `auto-fit` de columnas de ≥ 14 rem: los tres destinos tienen la misma anchura y se alinean arriba; en un
  móvil de 320 px, una columna. Altura táctil del enlace ≥ 44 px en pantallas estrechas (regla general).
- Accesibilidad: el grupo es un `<section>` etiquetado por su rótulo (`aria-labelledby`), con `<ul>` (no un `<nav>`:
  cada página tiene uno solo, el del menú, y una prueba lo exige); la frase se enlaza
  con `aria-describedby` (el nombre del enlace sigue siendo el de la pantalla), como en BL-UX12. El rótulo
  «Otras pantallas» es un encabezado de nivel 2 visible, de ≤ 3 palabras, sin mayúsculas forzadas.
- **«Mejoras» se queda aunque esté en el menú**: en móvil el menú está dentro de «Más» y es el único acceso rápido.

## R3. Las frases tienen una sola fuente

Las dos frases nuevas viven en `web/menu.py` (`FRASES_OTRAS_PANTALLAS`, claves `mejoras` y `comicinfo`), junto a
`FRASES_AGRUPACIONES`, y se exponen a la plantilla con la macro `ui.frase_agrupacion` o una hermana. Las pantallas
de destino **conservan** sus textos (subtítulo de Mejoras; `TEXTOS_COMICINFO["entrada"]`): una prueba exige que cada
frase de la tarjeta sea, literal, el comienzo del texto de su pantalla, para que no se separen.

## R4. Glosario

Se añade a §14.2 de CLAUDE.md una línea: «**Otras pantallas** es el rótulo del grupo de enlaces de Biblioteca a
Mejoras, Sagas en orden y la lectura de ComicInfo; no es un concepto de producto ni una entrada del menú».

## Pruebas (una por criterio, escritas antes que el código)

| Criterio | Prueba |
|---|---|
| R1: un único botón en el grupo de acciones; los destinos no son `.btn` | `test_ux17_un_solo_boton_y_tres_enlaces` |
| R1: botón, `aria-describedby`, ids y `hx-*` de «Actualizar» intactos | `test_ux17_actualizar_conserva_sus_contratos` |
| R1: el estado va junto al botón en una fila que se parte en estrecho; sin `align-items: stretch` heredado | `test_ux17_boton_y_estado_comparten_fila` |
| R2: rótulo, `<section>` etiquetada, `<ul>` con tres destinos y orden | `test_ux17_otras_pantallas_estructura_y_orden` |
| R2: cada frase enlazada con `aria-describedby` a un id existente; no es `.caption` ni `.aviso` | `test_ux17_frases_enlazadas_y_sin_estilo_de_aviso` |
| R2: la flecha es un SVG de `iconos.py`, no un carácter | `test_ux17_flecha_es_svg` |
| R2: la rejilla es `auto-fit` con mínimo ≥ 14 rem y los enlaces no llevan sombra dura (CSS) | `test_ux17_css_rejilla_sin_estirar` |
| R2: se incluye en Explorar **y** en Escaparate | `test_ux17_aparece_en_los_dos_modos` |
| R3: las frases salen de `menu.py` y coinciden con el comienzo del texto de su pantalla | `test_ux17_frases_no_se_separan_de_su_pantalla` |
| R4: la línea del glosario existe | `test_ux17_glosario_otras_pantallas` |
| Sin regresión: el texto 14 px mínimo y la trama/contraste (`test_web_css_contraste`) | ya existentes, deben seguir en verde |

Pruebas existentes que **cambian** (se ajustan en el commit de `test:`, con su motivo):
`tests/test_biblioteca_barra.py::test_cabecera_accion_es_boton_y_no_enlace_subrayado` (contaba 4 botones;
pasa a 1 más los enlaces), `tests/test_agrupaciones_ux12.py::test_biblioteca_sagas_con_frase` (la frase sigue,
la clase cambia) `tests/test_franja_actualizar_cuadra.py` (dos miraban la disposición anterior) y el inventario de `font-size` de
`tests/test_web_css_tokens.py` (+1 por el rótulo).

## Lo que no se toca

El comportamiento de «Actualizar la biblioteca» (rescan, estado, sondeo), las pantallas de destino, el menú, el
resto de bloques de Biblioteca (búsquedas guardadas, filtros, rejilla) y las URLs.

## Límites

- **Revisión visual real pendiente**: se verifica en el navegador (escritorio y 320 px) con capturas antes de pedir
  la fusión, pero no hay sesión con coleccionista: se acepta la simulación como en lotes anteriores y la deuda queda
  anotada.
- Añade ~35 palabras visibles bajo la búsqueda (dos frases nuevas). Cumple el presupuesto (§6: el límite de 50 es
  *antes* de la primera acción, y la primera acción de la pantalla es la búsqueda), pero es la razón por la que las
  frases son cortas.
- El texto `.caption` de «Búsquedas guardadas» en Biblioteca (otro bloque) tiene el mismo aspecto de aviso; **no** se
  toca aquí. Si el PO lo ve igual de mal, es otra historia.

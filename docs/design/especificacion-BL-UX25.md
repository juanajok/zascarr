# Especificación BL-UX25: la cabecera del móvil, en una sola línea

**Estado:** aprobada por el PO el 2026-12-24, con A1. Origen: comprobación de
[BL-UX24](especificacion-BL-UX24.md) en la Pi (2026-12-23). La cabecera creció al entrar el
[selector de tema](especificacion-tema-manual.md).

**Benchmark (§13 de CLAUDE.md):** no aplica. Solo cambia de sitio un botón que ya existe: sin modelo de datos, ficheros
ni ciclo de búsqueda y descarga. `/logout` y la autenticación no se tocan.

## Problema

En el móvil, con contraseña activa, la marca, el selector de tema y «Cerrar sesión» no caben juntos y el botón baja a una
segunda línea. Afecta a todas las pantallas con cabecera, y la cabecera acompaña al desplazarse: esa altura se pierde
siempre, no solo al entrar. Sin contraseña no hay botón y la cabecera ya ocupa una línea.

Medido en local con `main@da3b93ec` y contraseña activa. Las alternativas son prototipos en el navegador:

| Qué | Hoy | A1: «Cerrar sesión» en «Más» | A2: selector solo con icono |
|---|---|---|---|
| Alto de la cabecera a 375 px | 121 px | 70 px | 67 px |
| Alto de la cabecera a 320 px | 120 px | 70 px | 116 px: **sigue partida** |
| Dónde empieza el buscador de Deseados a 375 px | 392 px | 340 px | 338 px |
| Dónde empieza a 320 px | 415 px | 365 px | 412 px |

Hoy se parte a 320, 375 y 390 px; a 412 y 768 px cabe en una línea (70 px).

## Decisión del PO

**A. Qué sale de la cabecera del móvil**

- **A1 (recomendada).** «Cerrar sesión» pasa al final del panel «Más», tras Ajustes y separado por una línea. El selector
  de tema se queda como está. Cabe a 320 px. Coste: cerrar sesión pide un toque más. Es una acción poco frecuente en un
  móvil propio, y alejarla de la cabecera evita pulsarla sin querer.
- **A2.** El selector queda en un icono de 44 px y «Cerrar sesión» sigue arriba. Deja de verse qué tema está elegido, y a
  320 px no cabe sin recortar además el botón.
- **A3.** El selector pasa a «Más» y «Cerrar sesión» se queda. Cabría, pero contradice el contrato del selector, que pide
  un control visible en la navegación general. No se ha prototipado.

El PO eligió A1; el resto de la especificación la desarrolla.

## Contrato (A1)

- **R1.** Hasta 860 px de ancho, la cabecera contiene solo la marca y el selector de tema, en una línea desde 320 px.
- **R2.** Hasta 860 px, con autenticación activa, el panel «Más» termina con «Cerrar sesión», después de todas las
  entradas y separado por una línea. Mismo texto, mismo formulario `POST /logout`. Objetivo táctil de 48 px de alto, como las
  demás entradas del panel, y texto alineado con ellas.
- **R3.** Desde 861 px no cambia nada: «Cerrar sesión» sigue al pie de la barra lateral.
- **R4.** En cada ancho hay un solo «Cerrar sesión» visible y alcanzable con teclado o lector de pantalla; el otro va con
  `display: none`, como ya se hace con las entradas repetidas del menú.
- **R5.** Sin autenticación activa no aparece en ningún sitio.
- **R6.** Funciona sin JavaScript: «Más» es un `<details>` nativo.
- **R7.** En pantallas bajas el panel se recorre por dentro, como hoy, y al llegar con el teclado el botón queda visible,
  con su anillo de foco entero.
- **R8.** Las entradas del panel no se encogen por debajo de su texto. Hallado al verificar: a 320 × 568, «Colecciones» y
  «Listas» ya se montaban con la entrada siguiente (59 px de alto para 70 de texto), y una fila más lo empeora (48 px).

**Textos visibles:** ninguno nuevo. **Datos, rutas, ajustes, migraciones, consultas y JavaScript:** ninguno.

**Sin cambios:** el lector ya oculta la cabecera y el menú, así que allí todo sigue igual.

## Alcance

`base.html`, `_componentes.html` (la macro `menu` y una nueva, `cerrar_sesion`, para no repetir el formulario), su registro en
`componentes.py` y `web.css`. Sin `font-size` nuevos. Fuera: rediseñar el panel «Más»,
el selector de tema y el «Cerrar sesión» de todos los aparatos.

## Pruebas

| Criterio | Prueba |
|---|---|
| R1 | `test_en_movil_el_pie_de_la_barra_lateral_no_se_pinta` (CSS dentro del corte de 860 px) y medida en el navegador |
| R2 | `test_mas_termina_con_cerrar_sesion_por_post`, `test_cerrar_sesion_va_tras_todas_las_entradas` |
| R3 | `test_en_escritorio_cerrar_sesion_sigue_al_pie_de_la_barra` |
| R4 | `test_hay_dos_formularios_y_solo_uno_por_ancho` |
| R5 | `test_sin_autenticacion_no_hay_cerrar_sesion` |
| R6 | `test_cerrar_sesion_no_depende_de_javascript` (formulario sin atributos `hx-*` ni `on*`) |
| R7 | `test_el_anillo_de_foco_de_cerrar_sesion_va_por_dentro` y navegador, 320 × 568 |
| R8 | `test_las_entradas_de_mas_no_se_encogen` y navegador, 320 × 568 |

Además, en el navegador a 320, 375, 390, 412, 860, 861 y 1280 px, en claro y oscuro: alto de la cabecera, un solo botón
visible, sin desbordes y cierre de sesión real desde «Más». Siguen pasando las pruebas de navegación existentes.

**Ya visto con el prototipo:** a 320 × 720 y 375 × 812 el panel cabe entero (576 y 558 px); a 320 × 568 se recorre y el
botón enfocado queda visible.

**Medido con el código final** (contraseña activa, 82 deseos inventados):

| Ventana | Cabecera | Botón | Panel «Más» |
|---|---|---|---|
| 320 × 568 | 71 px | 48 px | se recorre; ningún texto montado |
| 320 × 720 | 70 px | 48 px | 580 px, entero |
| 375 × 812 | 70 px | 48 px | 562 px, entero |

A 390, 412 y 860 px, la cabecera mide 70 px; a 861 y 1280 px solo se ve el botón del pie, como antes. Sin desbordes.
Se envió «Cerrar sesión» con el teclado desde «Más».

**Sin comprobar aquí:** un lector de pantalla real y el texto ampliado al 200 %.

# U33 — Las tradiciones se ven por su nombre y el Escaparate no pinta enlaces vacíos

Estado: aprobada por el PO al fusionar la PR #1663 (squash `bd922268`); desplegada en la Pi el 2026-12-29 (`bd92226`).

## Problema

Dos pantallas reutilizaban la lista de tradiciones de otra pantalla:

- En el Escaparate de Biblioteca se veían diez enlaces rápidos con el texto «·» y
  `href="…&tradition="` sin valor. La lista que usaba la plantilla para los filtros no tiene los
  campos `tradition`/`total` del conteo; el bloque de accesos rápidos recibía esa lista.
- En «Ajustes → Discos de la biblioteca» se leían valores internos como `american`, `tebeo` o
  `franco_belgian` en vez de «Grapa americana», «Tebeo español» o «Franco-belga (BD)».

En ambos casos el dato correcto existía y se estaba usando bien en otra pantalla.

## Contrato

- **U33-C01.** En `/ui/biblioteca?modo=escaparate`, cada acceso rápido de tradición muestra su
  nombre público y su recuento, y enlaza con el valor de tradición correspondiente
  (`…&tradition=tebeo`). No se pinta ningún enlace rápido con texto vacío o «·» suelto.
- **U33-C02.** En «Ajustes → Discos de la biblioteca», la línea «Tradiciones:» nombra cada tradición
  con su etiqueta pública; no muestra los valores internos.
- **U33-C03.** Se mantienen las URLs de filtro, los valores persistidos y los conteos. No hay
  cambios de datos ni de modelo.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U33-C01 | `tests/test_escaparate_pg.py::test_escaparate_pinta_tradiciones_con_nombre_y_conteo`: serie con tradición `tebeo`; el acceso rápido enlaza a `tradition=tebeo`, muestra «Tebeo español» y no aparece el enlace vacío. |
| U33-C02 | `tests/test_raices_admin_pg.py::test_ajustes_muestra_las_tradiciones_con_su_nombre`: la raíz por defecto trae «Grapa americana» y no el valor `american`. |
| U33-C03 | `tests/test_escaparate_pg.py` y `tests/test_raices_admin_pg.py` existentes: mismas URLs, valores, conteos y ausencia de escrituras. |

## Fuera de alcance

- Añadir o quitar tradiciones del catálogo.
- Cambiar el reparto tradición → disco.
- Mostrar etiquetas en otros lugares que ya las usan (`_filtros_panel_campos`, ficha, etc.).

## Notas de implementación

- `web/library.py` conserva el conteo del Escaparate en una clave distinta de la lista que usa el
  panel de filtros; `_escaparate.html` lee esa clave.
- `web/ajustes.py` traduce las tradiciones de cada raíz con el mismo mapa público que ya usa
  `tradiciones_admin`; la plantilla no cambia de estructura.

# U22 — La ficha de serie no solapa la lectura ni desborda a 320 px

Estado: corregida y medida en navegador (2026-12-20); pendiente de la revisión del PO antes de fusionar.

## Problema

En la ficha de una serie con lectura en curso, la acción principal y el resumen que la sigue se
ponen uno encima del otro. Medido con Chromium en la ficha sintética de «El Faro de Ceniza»:

- A 360, 390 y 1280 px, el borde inferior del botón «Continuar el #1 (pág. 2)» está 6 px por debajo
  del inicio del resumen. La primera línea queda parcialmente tapada por el botón y su sombra.
- A 320 px, además del mismo solape, la ficha tiene **scroll horizontal**: `scrollWidth` 348 frente
  a `clientWidth` 320. Los dos chips de número (`#1` y `#3`) llegan a x=347.

Capturas: [ficha a 360 px](auditoria-ux-masiva-2026-12-19/ficha-serie-360.jpg) y
[ficha a 320 px](auditoria-ux-masiva-2026-12-19/ficha-serie-320.jpg). El resumen usa `.subtitle`,
que arrastra `margin-top: -6px`; detrás de `.series-leer` ese margen negativo se come la línea.
Los chips de la lista de números no caben a 320 px.

## Contrato

- **U22-C01.** A 320, 360, 390 y 1280 px, la caja visible de la acción de lectura (botón y sombra)
  no tapa ningún glifo del resumen siguiente. La primera línea del resumen empieza al menos 8 px
  por debajo del borde inferior del botón. Si no hay acción de lectura, no queda un hueco añadido.
- **U22-C02.** A 320 px la ficha no tiene scroll horizontal: `scrollWidth` iguala a `clientWidth`.
  La lista de números cabe mediante salto de línea o reflujo, sin recortar su texto ni su botón
  «Ver portada». A 360, 390 y 1280 px no hay regresión de las dos comprobaciones anteriores.
- **U22-C03.** No cambian los textos, los destinos ni las acciones. No se añade estado, migración ni
  escritura en disco.

## Pruebas de aceptación

Las dos pruebas de navegador fallan antes del cambio: el hueco es −6 px y el ancho desplazado es
348 px. No se añade dependencia de ejecución: se usan el patrón y el navegador de los ensayos de
UX Lab.

| Criterio | Prueba |
|---|---|
| U22-C01 | `test_ficha_serie_sin_solape`: navegador a 320, 360, 390 y 1280; mide `getBoundingClientRect()` del botón, su sombra y el resumen; falla si el hueco es menor que 8 px o si el texto no es visible entero. |
| U22-C02 | `test_ficha_serie_sin_desborde_320`: navegador a 320; comprueba `scrollWidth == clientWidth` y que los chips no superan el área de contenido; repite la comprobación sin desborde a 360, 390 y 1280. |
| U22-C03 | Regresión de `test_web_series.py`, `test_web_css_320.py` y la suite de templates: mismos textos, `href`, acciones y datos. |

## Fuera de alcance

- Otros desbordes a 320 px de la aplicación que no aparezcan en esta ficha.
- Cambiar la jerarquía de la cabecera o la etiqueta «Continuar el #n (pág. N)».
- Convertir el resumen en una tarjeta o cambiar su redacción.

## Notas de implementación

- CSS: `.series-leer + .subtitle` recupera un margen positivo (la regla de BL-UX18 en `main`
  sustituye a la inicial más específica de la rama); `.chip-previa-lista` envuelve y no supera el
  ancho del contenedor.
- Pruebas: `tests/test_web_css_320.py::test_la_accion_de_lectura_de_la_ficha_no_se_solapa_con_el_resumen`
  y `::test_los_chips_de_numero_de_la_ficha_pueden_envolver_a_320`.
- Medido en Chrome headless el 2026-12-20 a 320, 360, 390 y 1280 px: el hueco CTA–resumen es 8 px, no hay desborde horizontal (`scrollWidth == clientWidth`) y los `.chip-previa-lista` no se salen en ningún ancho.

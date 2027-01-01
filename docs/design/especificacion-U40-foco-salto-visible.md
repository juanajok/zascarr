# U40 — El destino de «Saltar al contenido» muestra el foco

Estado: aprobada por el PO al fusionar la PR #1663 (squash `bd922268`); desplegada en la Pi el 2026-12-29 (`bd92226`).

## Problema

El enlace «Saltar al contenido» mueve el foco a `<main id="main" tabindex="-1">`, pero el
destino no pinta contorno al recibir el foco: la persona que usa teclado aterriza sin ver
dónde está y tiene que tabular a ciegas. El anillo global de `:focus-visible` no basta para
el foco programático de un contenedor sin estilos propios.

## Contrato

- **U40-C01.** Al recibir foco `#main`, se ve un contorno de al menos 2 px, sólido, con el
  color de foco del sistema de diseño (`--cyan-t`), también cuando el foco llega desde el
  enlace de salto.
- **U40-C02.** El contorno no tapa ni desplaza el contenido y no se aplica a `main` cuando no
  tiene foco. No se añade JavaScript ni se cambia el enlace de salto.
- **U40-C03.** La regla no sustituye el anillo global de `:focus-visible`; los demás focos
  conservan su comportamiento.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U40-C01/U40-C03 | `tests/test_web_nombre_y_foco.py::TestFocoVisible::test_el_destino_del_salto_tiene_foco_visible`: existe `#main:focus` con `outline` sólido y al menos 2 px, y el anillo global sigue presente. |
| U40-C02 | La regla se limita al selector `#main:focus`; no se tocan el enlace `.skip` ni el HTML del `main`. |

## Fuera de alcance

- Mover el foco automáticamente después de una navegación completa (requiere una decisión
  global de navegación y, si hace falta, ADR).
- Cambiar la posición o el diseño del enlace de salto.

## Notas de implementación

- Regla CSS `#main:focus` junto a las reglas de foco específicas de la Biblioteca.
- El resto del anillo (grosor, contraste, offset) sigue el patrón de `#rejilla:focus`.

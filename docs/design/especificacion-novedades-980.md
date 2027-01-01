# Novedades: lo tuyo antes y menos ruido (#980)

> **Fecha:** 2027-01-01. Propuestas aprobadas por el PO el 2026-11-17 (P-1 a P-5, P-9, P-10 y P-11).
> El informe original (`encargos/revision-ux-novedades-2026-11-17.md`) no está en el repositorio: los criterios
> salen del texto de la issue #980. Fuera de esta entrega: P-8 y P-12 a P-14 (otra PR).

## Criterios

| ID | Criterio |
|---|---|
| NV-1 (P-1) | Con Comic Vine apagado y otra fuente respondiendo, un aviso `info` dice que faltan las novedades de EE. UU. y enlaza a Ajustes. `Semana.fuentes_apagadas` lo transporta y sobrevive a los filtros. Encendido pero sin clave sigue siendo una fuente fallida. Nunca salen los dos avisos por la misma fuente. |
| NV-2 (P-2, P-11) | Cabecera de semana en una fila: «←», «16–22 nov» y «→», con botones de 44 px o más y nombre accesible. El contador va justo debajo. Fecha y editorial, plegadas en un `<details>`, que se abre solo si hay un filtro de editorial activo. |
| NV-3 (P-2) | En 375×812, la primera tarjeta empieza por debajo de 450 px como mucho, sin avisos y con novedades propias. |
| NV-4 (P-3) | «Anunciado» o «Publicado» sale una vez, junto al título del día, y no en cada tarjeta. |
| NV-5 (P-4) | Dentro de cada día van primero las series que sigues (`interes`), después las demás de tu biblioteca y después el resto. El orden de la API no cambia; sus elementos ganan el campo `venta`. |
| NV-6 (P-5) | Las tarjetas de series que no tienes enlazan a «Buscar en Descubrir» con el título. Es un enlace: no descarga nada ni pasa por la puerta legal. Las tuyas no lo llevan. |
| NV-7 (P-10) | El pie explica que Comic Vine da la fecha de **portada** y que Norma y Panini dan la de **venta**. Si Comic Vine trae `store_date`, la tarjeta dice «A la venta el 12 de noviembre». Un `store_date` ausente o inválido no pinta nada. |
| NV-8 (P-9) | La entrada es una frase de 17 palabras o menos y desaparece la leyenda de «Anunciado/Publicado». |

## Riesgos y límites

- `store_date` no se ha visto con datos reales de Comic Vine: NV-7 se prueba con datos sintéticos.
- «Descubrir» busca por el título que da la fuente. Norma y Panini lo dan con el número dentro («Biblioteca Conan 24»).
- Sin migraciones, sin peticiones nuevas a las fuentes y sin JavaScript.

## Pruebas

`tests/test_novedades_980.py`, una o más por criterio. NV-3 se mide en un navegador real a 375×812.

## Segunda entrega: P-8 y P-12 a P-14

| ID | Criterio |
|---|---|
| NV-9 (P-8) | Los títulos de los tres estados vacíos van en minúsculas de frase (`titulo-frase`); los textos de BL-UX16 no cambian. |
| NV-10 (P-8) | Una semana vacía ofrece «Ver la semana siguiente», conservando el alcance. |
| NV-11 (P-8) | Si no llega nada y ha fallado alguna editorial (con Comic Vine apagado o sin clave) o Comic Vine, es un error que las nombra y ofrece «Volver a intentarlo», también con Comic Vine apagado. Antes decía que las editoriales «no devolvieron novedades». |
| NV-12 (P-8) | Si falla una fuente y no hay nada que enseñar, el aviso dice que puede faltar algo, no que «el resto de la semana sí se muestra». |
| NV-13 (P-12) | En la página, los enlaces sueltos y los de las tarjetas miden 24 px de alto o más. |

«Editorial sin dato» (P-13) ya no se pinta desde BL-UX16. De P-14 («detalles») la issue no dice cuáles son y el informe no está
disponible: no se inventan.

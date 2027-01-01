# Especificación BL-UX24: Deseados, la acción primero (H6)

**Estado:** aprobada por el PO el 2026-12-23, con A1 (texto legal incluido), B1 y C1. Origen: hallazgo H6 de la
[revisión UX](revision-ux-coleccionista-2026-12-17.md), lote 16, decisión D10 (aceptada el 2026-12-17): «una línea con
enlace; el texto completo queda en "Aviso legal"». D10 exige además el **visto bueno del texto** (decisión A).

**Benchmark (§13 de CLAUDE.md):** no aplica. Solo cambia cómo se presenta lo que ya hay: sin modelo de datos, ficheros,
seguridad ni ciclo de búsqueda y descarga ([BL-CICLO1](especificacion-BL-CICLO1.md) no se toca).

## Problema

Medido en local con 82 deseos inventados y el código de `main@bc72a1c1`, a 375 × 812, con el aviso ya aceptado:

| Qué | Hoy | Con el prototipo de R1 y R2 | Código final |
|---|---|---|---|
| Aviso de uso responsable | 173 px | 43 px (dos renglones) | 43 px |
| Dónde empieza el buscador | 467 px | 342 px | 342 px |
| Fila «sin resultados», la más repetida en la demo | 266 px | 168 px | 168 px |
| Alto de la página | 23 845 px | 15 723 px (un tercio menos) | 15 860 px (suma la frase de R3) |

Cada fila dice lo mismo varias veces: «Por buscar», «No se encontró nada en las fuentes activas», «Última búsqueda: sin
resultados» y un consejo. Y «Marcar hasta 8» no explica por qué 8.

## Alcance

`_legal_disclaimer.html`, `wishlist.html`, `_estado_wishlist.html`, `web/wishlist.py` (dos datos para la plantilla) y
`web.css`. **Sin** ruta, parámetro, ajuste, migración, consulta ni JavaScript nuevos.

**No cambia nada de la protección legal:** ni `LEGAL.md` ni `legal_version` (nadie tiene que volver a aceptar), ni
`require_legal_acknowledgment`, ni la lista de acciones protegidas, ni el asistente de aceptación, ni el aviso de Ajustes.

## Decisiones para el PO (la recomendación va primero)

- **A. Texto del aviso cuando ya lo has aceptado.** Hoy: «**Uso responsable.** Añadir una serie aquí puede disparar
  búsquedas y descargas a través de las integraciones que actives. Eres responsable de verificar que tienes derecho a
  acceder al contenido que solicites. Aviso legal.»
  - **A1 (recomendada):** «Eres responsable de tener derecho a lo que pidas aquí. [Aviso legal](/legal).» Conserva la
    responsabilidad. Lo que omite, que añadir una serie busca y descarga, ya lo dice la frase de entrada, justo encima.
  - A2: «Añadir una serie puede buscarla y descargarla. Eres responsable de tener derecho a ese contenido.
    [Aviso legal](/legal).» Más completa, pero repite la frase de entrada y ocupa más.
- **B. «Quitar» en cada fila.**
  - **B1 (recomendada): se queda a la vista**, junto a «Buscar ahora». Comparten renglón: esconderlo no acorta la fila
    y añade una pulsación.
  - B2: pasa dentro del desplegable de R2.
- **C. Qué filas muestran la explicación abierta.**
  - **C1 (recomendada): solo las que te piden algo** («Sin configurar», «Ha fallado», «Necesita que elijas»). «Sin
    resultados» y «En espera» van plegadas: no hay nada urgente que hacer.
  - C2: todas plegadas. Más corta, pero oculta lo que tienes que arreglar.

## R1. El aviso, según lo hayas aceptado

- **Aceptada la versión vigente:** el texto de A en `<p class="legal-notice">`, en el mismo sitio (antes del buscador),
  sin caja, icono ni `role`. Siempre visible, nunca plegado: respeta la decisión de U17 (2026-10-15).
- **Sin aceptar, o si cambia `LEGAL.md`:** como hoy, palabra por palabra: «Aviso legal pendiente» con su enlace y el
  texto completo de «Uso responsable». Usa `aviso_legal_pendiente`, que la ruta ya calcula por versión.

## R2. Una línea de estado por fila

- Con una causa reconocida y el deseo «por buscar» o «sin resultados» (`WANTED`, `FAILED`), la fila muestra **una sola
  etiqueta: la de la causa**. No se pinta además la del estado.
- Esa etiqueta es el `<summary>` de un `<details>` nativo, con su flecha visible. Dentro van, enteros y sin cambiar
  palabra, el motivo, el consejo y su enlace. Abierto o cerrado, según C.
- Para lectores de pantalla, el `<summary>` añade: « — detalles de {serie}».
- Sin causa reconocida, o en los demás estados («Buscando…», «Descargando…», «Descargado»…), la fila queda como hoy.
- «Reintentar», «Buscar ahora», «Ya lo tengo» y «Quitar» conservan texto, orden, confirmación y contrato htmx. El
  `<summary>` mide al menos 44 px de alto en pantalla estrecha o táctil.

## R3. Por qué hasta 8

Con más deseos por buscar que el tope, bajo «Marcar hasta 8» se lee: «Se buscan uno tras otro y cada uno puede tardar
hasta 2 minutos; por eso, 8 como máximo por tanda.» La cifra sale de `MAX_LOTE`, no se escribe a mano, y el botón la
enlaza con `aria-describedby`. Con 8 o menos, no aparece. El tope y el recuento no cambian.

## Pruebas (una por criterio, escritas antes que el código)

En `tests/test_deseados_ux24.py`.

| Criterio | Prueba |
|---|---|
| R1: aceptado, texto exacto de A con su enlace, visible y sin caja | `test_ux24_aceptado_una_frase_con_enlace` |
| R1: sin aceptar, los dos avisos actuales completos | `test_ux24_sin_aceptar_el_aviso_no_cambia` |
| R1: aceptada una versión anterior, vuelve el aviso completo (Postgres, en `test_deseados_ux24_pg.py`) | `test_ux24_si_cambia_la_version_vuelve_el_aviso` |
| R2: una sola etiqueta con causa, en `WANTED` y en `FAILED` | `test_ux24_una_sola_etiqueta_por_fila` |
| R2: motivo, consejo y enlace siguen enteros dentro | `test_ux24_el_detalle_no_pierde_nada` |
| R2/C: abiertas las que piden algo, plegadas las demás | `test_ux24_abierto_solo_si_pide_algo` |
| R2: sin causa o en descarga, como hoy | `test_ux24_los_demas_estados_no_cambian` |
| R2: nombre accesible con la serie | `test_ux24_el_desplegable_nombra_la_serie` |
| R2/B: acciones, confirmaciones y atributos htmx intactos | `test_ux24_las_acciones_no_cambian` |
| R3: sale con 9, no con 8, y usa `MAX_LOTE` | `test_ux24_explica_el_tope_solo_si_hace_falta` |

Siguen en verde sin tocarse las de la protección legal (`TestLaAceptacionProtegeLoMismo`) y las de la tanda. A
`test_es_una_frase_visible_con_enlace_a_aviso_legal` se le añade la variante nueva.

En navegador, en la PR: 375, 320 y 1 280 px, en los dos temas, sin desborde, con objetivos de 44 px en móvil y con
teclado. Se repite la tabla de medidas con el código final.

## Límites

- D10 dice «una línea». A 375 px, A1 ocupa **dos renglones**; en escritorio, uno.
- El prototipo se hizo modificando la página en el navegador. La tabla incluye
  también las del código final.
- Si faltara configurar la búsqueda, todas las filas tendrían la misma explicación abierta (con C1). Agruparla en un solo
  aviso sería otra historia.
- La lista sigue siendo larga con 82 deseos: aquí no se pagina, agrupa ni filtra.
- No se ha vuelto a mirar la Pi. Allí se comprueba tras el despliegue, solo lectura.

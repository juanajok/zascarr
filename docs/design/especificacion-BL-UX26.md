# Especificación BL-UX26: Descubrir, el campo de búsqueda primero (H9)

**Estado:** aprobada por el PO el 2026-12-24, con A1 y B1. Origen: hallazgo H9 de la
[revisión UX](revision-ux-coleccionista-2026-12-17.md).

**Benchmark (§13 de CLAUDE.md):** no aplica. Se reordena una pantalla y se corrige un aviso falso: sin modelo de datos,
ficheros, seguridad ni ciclo de búsqueda y descarga.

## Problema

Medido en local con `main@77b1ba56`, a 375 × 812, con dos fuentes activas simuladas:

| Qué | Hoy | Prototipo |
|---|---|---|
| Frase de entrada | 29 palabras, 99 px (el presupuesto es de 20) | 8 palabras, 25 px |
| Dónde empieza el campo de búsqueda | 383 px, tras dos desplegables | 201 px |
| Ancho del campo | 211 px de 351 | 351 px |

Al medir ha aparecido un **fallo** en la búsqueda por identificador (`/ui/descubrir/identificador`):

1. Aunque haya fuentes activas, la página dice siempre «No hay ninguna fuente activa: enciéndelas en Ajustes» y abre el
   alta a mano. El router pasa `buscando_en: None` en lugar de las fuentes que se consultan.
2. Si el identificador no vale o la fuente falla, el motivo sale dos veces seguidas.
3. Lo que se escribió queda dentro del desplegable cerrado: para corregirlo hay que volver a abrirlo.
4. Si la serie ya está en la biblioteca, falta la región donde se pintan los resultados y una búsqueda por título desde
   esa misma página no tiene dónde mostrarse (leído en el código, sin reproducir).

## Decisiones del PO (A1 y B1)

**A. Frase de entrada**

- **A1 (recomendada).** «Busca una serie y añádela a tu biblioteca.» Dice qué se hace aquí. Las fuentes ya se nombran al
  buscar («Buscando en Comic Vine y GCD…») y, si no hay ninguna, sale el aviso con el enlace a Ajustes.
- **A2.** «Busca una serie en las fuentes que tengas encendidas y añádela a tu biblioteca.» 14 palabras: cumple el
  presupuesto, pero sigue explicando el cómo.

**B. El fallo del identificador**

- **B1 (recomendada).** Se corrige aquí: es la misma plantilla y uno de los desplegables que se mueven.
- **B2.** Se deja para otra historia. Mientras tanto la pantalla sigue dando un aviso falso.

## Contrato

- **R1.** Orden de la pantalla: título, frase de entrada, campo de búsqueda, aviso o progreso, resultados, y después los
  desplegables: identificador, alta a mano, estado de las fuentes, y fuentes y licencias. Los textos de los desplegables no
  cambian; el de licencias se conserva íntegro.
- **R2.** La frase de entrada es la de la decisión A.
- **R3.** Hasta 860 px, el campo ocupa todo el ancho. En escritorio no cambia.
- **R4.** Sin fuentes activas, todo sigue como hoy: aviso con enlace a Ajustes y alta a mano abierta.
- **R5 (B1).** Tras buscar por identificador, «No hay ninguna fuente activa» sale solo si es verdad, y el alta a mano se
  abre solo en ese caso.
- **R6 (B1).** El motivo de un identificador no válido, sin resultado o con error se dice una vez. También «Esa serie ya
  está en tu biblioteca», que hoy sale dos veces (hallado al escribir las pruebas).
- **R7 (B1).** Tras buscar por identificador, su desplegable queda abierto con lo escrito, salvo que se haya encontrado la
  serie.
- **R8 (B1).** La región de resultados existe siempre, también cuando la serie ya está en la biblioteca.

**Sin cambios:** rutas, parámetros, qué fuentes se consultan y cuándo, la firma de resultados, el alta en dos pasos, el
asistente de carpetas, ajustes, migraciones y JavaScript.

**Contacto con otra historia:** [BL-QUIERO1](especificacion-BL-QUIERO1.md), aprobada y sin código, cambia los botones de
cada resultado y la respuesta de la búsqueda. Aquí no se toca `_resultados_descubrir.html`; la que llegue después
integra `main`.

## Alcance

`descubrir.html`, `_contexto_identificador` en `web/discovery.py` y `web.css`. Sin `font-size` nuevos.

## Pruebas

| Criterio | Prueba |
|---|---|
| R1 | `test_el_campo_va_antes_que_los_desplegables`, `test_las_licencias_se_conservan_y_van_al_final` |
| R2 | `test_la_frase_de_entrada_cabe_en_el_presupuesto` |
| R3 | `test_en_movil_el_campo_ocupa_el_ancho` y navegador |
| R4 | `test_sin_fuentes_sigue_el_aviso_y_el_alta_a_mano_abierta` |
| R5 | `test_por_identificador_no_se_dice_que_no_hay_fuentes_si_las_hay` (regresión) |
| R6 | `test_el_motivo_del_identificador_se_dice_una_vez` (no válido, sin resultado y error) |
| R7 | `test_el_identificador_escrito_queda_a_la_vista_si_hay_que_corregirlo` |
| R8 | `test_con_la_serie_ya_en_la_biblioteca_se_puede_buscar_otra` |

En el navegador, a 320, 375 y 1280 px, en claro y oscuro: orden visual y de tabulación, sin desbordes, con y sin
fuentes. Siguen pasando las pruebas de Descubrir, del asistente y del aviso legal.

**Comprobado con el código final:** a 375 px el campo empieza en 201 px y mide 351; a 320 px, 201 y 296. Sin desbordes, y el
tabulador sigue el orden de R1. Un identificador no válido da un solo aviso, con lo escrito a la vista y el alta a mano
plegada. Fuentes y resolución del identificador, simuladas.

**Sin comprobar aquí:** un lector de pantalla real y búsquedas contra las fuentes de verdad.

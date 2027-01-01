# Especificación BL-UX9: «Continuar leyendo» sin tebeos terminados

**Estado:** aprobada por el PO el 2026-12-11, con D1 (sin marcar como leído) y D2 (Inicio usa la lista del Escaparate) como se recomendaban. Código de referencia: `main` en `486bdfe8`.

**Benchmark (§13 de CLAUDE.md):** ya hecho en
[BL-LEC fin de lector](benchmark-BL-LEC-fin-lector-2026-11-21.md) y
[mercado de lectores](benchmark-BL-LEC-mercado-lectores-2026.md): lo habitual es dar por leído un número al
llegar a la última página. El PO decidió **no marcarlo solo** (D-LEC-2). Esta historia respeta esa decisión.

## Problema

Comprobado en la instalación real el 2026-12-11: «Continuar leyendo» ofrece tebeos terminados. En el
Escaparate salen «32 de 32» y «45 de 45»; en Inicio, «33 de 33 páginas · Continuar (pág. 33)», y la ficha de
esa serie ofrece «Continuar el #2 (pág. 33)». Quien termina un número y no pulsa «Marcar como leído» no
llega a ver el siguiente.

## R1. Qué es «terminado para seguir»

Un número está **terminado para seguir** si está marcado «Leído», o si está «En lectura» y la página
guardada es la última: `current_page >= Issue.page_count`, **solo cuando ese total lo puso el lector**
(`metadata.page_count_origen == "lector"`).

- Un total de una fuente o de ComicInfo no cuenta: puede no coincidir con el archivo, y un total menor que
  el real escondería un tebeo a medias. En ese caso todo queda como hoy.
- Es una sola función pura, usada por las tres superficies de R2.

## R2. Dónde se aplica

| Superficie | Con un número terminado para seguir |
|---|---|
| Escaparate, «Continuar leyendo» | Se trata como leído: sale el siguiente número que tengas de la serie; si no hay, la serie no sale |
| Inicio, «Continuar leyendo» | Muestra la primera tarjeta de la misma lista que el Escaparate (D2) |
| Ficha de serie, botón de lectura | Pasa a «Leer» el siguiente sin terminar; si no queda ninguno, «Releer» |

El número siguiente sin empezar se ofrece como «Leer», no como «Continuar» (textos que ya existen).

## R3. Lo que no cambia

- No se escribe nada: el estado sigue «En lectura» hasta que se pulse «Marcar como leído» (D-LEC-2).
- Contadores de leídos, porcentajes, listas de lectura, filtros de la Biblioteca y «siguiente número» del
  lector siguen usando el estado guardado.
- La ficha del número y el lector abren como hoy; abrir un tebeo terminado reanuda en la última página.

## Límites conocidos

- Un número con varios archivos, o con un total que vino de fuera, no se detecta.
- Quien deje el tebeo en la penúltima página (por ejemplo, antes de una contraportada con publicidad) lo
  seguirá viendo.

**Antes de programar** (solo lectura en la instalación real): contar cuántos números «En lectura» están en
su última página y cuántos de ellos cumplen R1. Si R1 cubre pocos, se revisa la regla antes de seguir.

## Datos que toca

Solo lectura de `reading_progress` e `issues`. Sin migración, sin JS y sin consultas por número.

## Pruebas

| Regla | Prueba |
|---|---|
| R1 | `test_terminado_si_leido` · `test_terminado_en_ultima_pagina_con_total_del_lector` · `test_total_externo_no_cuenta` · `test_sin_total_no_cuenta` · `test_penultima_pagina_no_cuenta` |
| R2 | `test_escaparate_ofrece_el_siguiente` · `test_escaparate_omite_serie_sin_siguiente` · `test_inicio_usa_la_misma_regla` · `test_ficha_serie_ofrece_leer_el_siguiente` · `test_ficha_serie_releer_si_no_queda` |
| R3 | `test_no_escribe_estado` |

## Decisiones del PO

- **D1.** ¿Dejar de ofrecer un tebeo en su última página, sin marcarlo como leído? Recomendado: sí. La otra
  opción es marcarlo solo, que revoca D-LEC-2 y cambia también contadores y porcentajes.
- **D2.** Inicio ordena hoy por cuándo empezaste a leer; el Escaparate, por la última lectura. Recomendado:
  que Inicio use la lista del Escaparate, y así las dos pantallas coinciden.

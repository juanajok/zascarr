# Especificación BL-FORO1: el foro se busca por serie y el número se filtra después

**Estado:** aprobada por el PO el 2026-12-26, con D1 y D2 como se recomendaban. Referencia: `main` en `11cd6e45`.
Nivel de benchmark propuesto: 1 (arreglo de una búsqueda que ya existe, sin modelo de datos).

## Historia

Como coleccionista, quiero que ZascArr encuentre en el foro los números que me faltan cuando el foro los tiene, para no
tener que buscarlos yo.

## Problema

Medido en la Pi el 2026-12-26, sin enviar nada:

| Consulta al foro | Resultado |
|---|---|
| «Absolute Batman» | 19 archivos, entre ellos los números 01 a 17 |
| «Absolute Batman 17», «… 5», «… 05» | ninguno |

- El foro se busca **por título de tema** (`search_in=titles`, `forum_scraper.py`). Los temas vistos no llevan el número:
  «Absolute Batman (2025-2026)», «Green Lantern - All In (Vol 7 USA)». El número está en el nombre de cada enlace.
- `Orchestrator._build_query` pide «{serie} {número}» y manda lo mismo a Prowlarr y al foro.
- Había 76 deseos sin encontrar, de 11 series; 75 piden un número y ninguno tiene una búsqueda escrita a mano.

No se ha contado cuántos de los 76 aparecerían con el arreglo.

## R1. Qué se le pide al foro

1. Si el deseo pide un **número** de una serie conocida y no tiene búsqueda escrita a mano, al foro se le pide **solo
   el título de la serie**. Vale también para los deseos de una saga (solo `issue_id`).
2. En cualquier otro caso (búsqueda a mano, serie entera, obra única, número que no es una grapa) la consulta no cambia.
3. Prowlarr y el blog **no cambian**.
4. Vale igual en el ciclo y en «Buscar ahora».

## R2. Qué se acepta de lo que vuelve

Los filtros de hoy, sin tocarlos: nombre de la serie o un alias confirmado, y **número exacto**
(`_candidato_es_del_numero`). Lo que sea de otro número o de otra serie se descarta.

## R3. Una búsqueda por serie y ciclo

1. En un mismo ciclo, los deseos de una serie **comparten** el resultado del foro, también si está vacío. Con los datos
   de hoy son como mucho 11 búsquedas para 76 deseos, en lugar de una por deseo.
2. Lo compartido vive en memoria y dura lo que el ciclo. No se guarda en la base de datos.
3. Una espera pedida por el foro no se comparte ni se guarda: se trata como hoy.

## R4. Qué se envía solo

Con la regla de hoy (`es_seguro`), «Absolute Batman 17 [HenryKabuto CRG].cbr» se **enviaría sin preguntar**
(comprobado en la Pi). Hasta ahora no ocurría porque el foro no devolvía nada.

Según D1, lo que salga de una búsqueda **por serie** no se envía solo: el deseo queda en «Necesita que elijas» y se
elige desde «Buscar ahora». Lo de Prowlarr sigue como hoy.

## Decisiones para el PO

- **D1. ¿Se envía solo lo encontrado por serie?**
  - *Recomendación: no, todavía.* Un tema puede reunir colecciones enteras, ediciones en español y numeraciones de
    otra época. Si el nombre del archivo no declara el volumen, un «Green Lantern 45» de otra colección pasaría la
    regla. Primero se mide qué encuentra con tus series y después se decide.
  - Alternativa: enviar con la regla de hoy. Te ahorra pulsar, pero tras desplegar pueden empezar varias descargas,
    algunas quizá de la edición equivocada.
- **D2. ¿Se comparte la búsqueda entre los deseos de una serie (R3)?** *Recomendación: sí.* Sin ello, cada deseo
  abriría los mismos temas del foro una y otra vez.

## Benchmark (§13)

Leído el código, sin ejecutarlo. Mylar3 y Sonarr **no** se han mirado para esta ficha.

| Idea | Referencia | Resultado |
|---|---|---|
| Con varios números pendientes, buscar primero por la serie y repartir los resultados | Kapowarr `5bbc2f59`, `search_action_planner.py` (fase de volumen antes de la de número) | **Adaptar**: solo para el foro |
| Buscar después número a número lo que no salió | La misma | **Descartar** aquí: en el foro, la consulta con número no encuentra nada |

## Contrato

- Código: `services/orchestrator.py`. El scraper del foro no cambia.
- **Sin** migración, dependencias, rutas, ajustes ni textos nuevos.
- Red: como mucho una búsqueda y 10 temas por serie y ciclo, con los ritmos de cortesía de hoy.
- Seguridad: no cambian el origen permitido, las credenciales ni lo que se registra.

## Pruebas

En `tests/test_foro_consulta_por_serie.py`, primero en rojo. Foro simulado.

| Regla | Prueba |
|---|---|
| R1.1 | `test_un_numero_se_pide_al_foro_solo_por_la_serie` · `test_un_deseo_de_saga_tambien` |
| R1.2 | `test_la_busqueda_escrita_a_mano_no_cambia` · `test_sin_numero_de_grapa_no_cambia` |
| R1.3 | `test_prowlarr_sigue_recibiendo_el_numero` |
| R1.4 | `test_buscar_ahora_usa_la_misma_consulta` |
| R2 | `test_de_la_serie_solo_queda_el_numero_pedido` |
| R3.1 | `test_dos_deseos_de_una_serie_buscan_una_vez` · `test_un_resultado_vacio_tambien_se_comparte` |
| R3.3 | `test_una_espera_del_foro_no_se_comparte` |
| R4 | `test_lo_encontrado_por_serie_no_se_envia_solo` · `test_lo_de_prowlarr_se_sigue_enviando` |

## Fuera

- **El tope de 10 temas.** «Green Lantern» devolvió 10, así que puede haber más que no se abren. Se mide tras desplegar.
- **«Annual» frente a «Anual».** «Batman Anual 1» no casa con «Batman Annual». Hoy solo lo arregla un alias.
- Indexadores desactivados en Prowlarr (10 de 24 el 2026-12-26) y categorías de búsqueda.
- El seguimiento de series, que mira el foro por otro camino.

## Límites conocidos

- El foro tiene sobre todo ediciones en español: muchos números americanos seguirán sin aparecer.
- Un fallo al buscar y «no hay nada» devuelven lo mismo (`use_ipb_search`); compartido, afecta a toda la serie hasta
  el ciclo siguiente.
- La causa (títulos de tema sin número) se deduce de `search_in=titles` y de los temas vistos de dos series.

## Comprobación tras desplegar

En la Pi: «Buscar ahora» en *Absolute Batman* 17 enseña el archivo del foro; tras un ciclo, contar cuántos deseos
quedan en «Necesita que elijas», y revisar a mano si los candidatos son de la edición correcta.

# Especificación BL-VINC2 — Devolver un lote de vínculos erróneos a «Por revisar»

> **Estado:** aprobada por el PO el 2026-12-02 con las propuestas D1–D6, fusionada en #1366 (`8c588ab6`) y
> desplegada por el PO el mismo día y **aceptada en la Pi el 2026-12-02** con dos grupos (§8). Pedida por el PO el mismo día.
> **Base:** `main` en `8805f7e5`. **Antecedentes:** [BL-VINC1](especificacion-BL-VINC1.md) (§7: «BL-VINC2,
> corrección por lotes»), [BL-MATCH1](especificacion-BL-MATCH1.md) y la
> [segunda foto del embudo](embudo-parser-matcher-2026-11-26.md) (§6).
> **Principio:** el sistema informa, la persona decide. Nada se desvincula solo.

## 1. Problema

Un archivo vinculado a un número que no es el suyo cuenta como «tengo» en la serie equivocada y como «me
falta» en la buena. BL-VINC1 los **encuentra** y BL-MATCH1 **evita que se repitan**, pero ninguna de las dos
los corrige: el informe de vínculos dudosos no tiene acciones (D5 de BL-VINC1) y desvincular, hoy, es de
uno en uno, desde la ficha de la serie (BL-R1a: vista previa y confirmación por archivo).

Datos de la captura del 2026-12-02 (solo cifras):

| Concepto | Valor |
|---|---:|
| Archivos vinculados que la guarda de volumen frena (el matcher de hoy no los volvería a enlazar) | 99 |
| De ellos, dentro de los 128 casos conocidos de BL-VINC1 | 89 |
| Lotes (carpeta y serie) y tamaños | 5: 51, 30, 8, 7 y 3 |
| Series afectadas | 4 |
| Números que se quedarían sin ningún archivo | 59 |

Hacerlo a mano son hasta 99 desvinculaciones con 99 confirmaciones.

## 2. Alcance

- **Dentro:** en cada lote del informe de vínculos dudosos (carpeta y serie), una acción para devolver a
  «Por revisar» los archivos que el matcher de hoy ya no volvería a enlazar ahí, con una vista previa y
  **una sola confirmación**.
- **Fuera:**
  - Asignar los archivos a otra serie, o crear la serie que falta: sigue siendo la asignación de
    siempre desde «Por revisar» (con el alta de la serie, B14). Aquí solo se desvincula (D1).
  - Las **series que mezclan volúmenes** (R4b de BL-VINC1): no son un lote, son una serie con varias
    carpetas. Se resuelven cuando sus archivos entran en un lote o a mano (D4).
  - Deshacer el lote entero (D3), un comando, una API pública y cualquier ejecución automática.

## 3. Reglas

- **R1. Punto de entrada.** Cada lote del informe vigente (`informe_vigente`, que ya excluye lo que cambió
  de vínculo desde la búsqueda) con al menos un archivo elegible (R2) muestra un botón secundario
  «Devolver a Por revisar…». Sin archivos elegibles no hay botón. No es la acción principal de la
  pantalla.
- **R2. Qué archivos son elegibles.** Un archivo del lote lo es si, a la vez:
  1. sigue vinculado al mismo número que en el informe;
  2. no tiene una asignación viva (`ASIGNACION_ESTADOS_VIVOS`);
  3. el matcher de hoy **no** lo vincularía a ese mismo número: se repite «parsear + decidir» como el
     importador (`parsear_nombre` y `decidir_por_nombre`) y la decisión no es ese número (D5).

  Los no elegibles del lote no se tocan y la vista previa dice cuántos son y por qué.
- **R3. Vista previa (solo lectura).** Sin candados, sin `commit`, sin leer ni tocar ficheros. Enseña, antes
  de cualquier detalle, una frase con: cuántos archivos pasarán a «Por revisar», de qué serie y carpeta,
  cuántos números se quedan sin ningún archivo, y cuántas lecturas y deseados abiertos tienen esos
  números. La garantía va junto al botón de confirmar. El detalle (nombre y número de cada archivo, y los no
  elegibles con su motivo) va en un desplegable. Si el lote trae destino posible (R7 de BL-VINC1) se enseña
  como pista, nunca se aplica. Emite un **token firmado** con: el lote, la huella del conjunto y una
  operación nueva; caduca a los 15 min como el resto (`tokens_revision.TTL_SEGUNDOS`).
- **R4. Confirmación.** Recibe **solo el token**, no archivos, series ni números. En una sola transacción:
  1. recalcula el conjunto elegible del lote y su huella; si difiere de la firmada, **no escribe nada** y
     dice «El lote ha cambiado desde que lo revisaste» (todo o nada, D2);
  2. toma los bloqueos en el orden de BL-R1a: operación, series (`FOR SHARE`, por id), archivos
     (`FOR UPDATE`, por id), números (`FOR SHARE`, por id);
  3. aplica a cada archivo `aplicar_desvinculacion` **tal cual existe**: `issue_id` nulo, `match_status`
     `unsorted`, `review_dismissed` falso, procedencia al historial, con la misma `operacion_id` para todo el
     lote.

  Repetir la confirmación con el mismo token tras un éxito devuelve el mismo resultado sin escribir. Un
  interbloqueo detectado por Postgres es un fallo inesperado: reversión completa y `503`, como en BL-R1a.
- **R5. Lo que no hace.** No toca ficheros, rutas, nombres, tamaños ni hash; no borra filas de `files`; no
  borra ni modifica números (D1 de BL-R1a: el número se conserva siempre y vuelve a salir como «me falta»);
  no crea series; no vuelve a vincular; no toca `locked_fields`, `Volumen` ni lecturas o deseados; no usa la
  red.
- **R6. Rastro y vuelta atrás.** El comprobante duradero es la entrada de `metadata.vinculo_historial` de
  cada archivo, con la `operacion_id` del lote. Los archivos aparecen en «Por revisar» y se vinculan de
  nuevo con la asignación de siempre. No hay «deshacer el lote» (D3). Los registros de log llevan el
  identificador de la operación y recuentos, nunca rutas ni nombres.
- **R7. Sin automatismo.** Ni la actualización, ni el arranque, ni «Actualizar la biblioteca», ni el
  importador la ejecutan. Hace falta una persona que la abra, lea y confirme.
- **R8. Tope.** Una operación trata como mucho 200 archivos; un lote mayor se trata en varias confirmaciones
  y la vista previa lo dice.

## 4. Textos visibles

Español llano; sin «token», «lote» ni códigos internos (CLAUDE.md §6). Propuesta, que la revisión de UX
puede ajustar:

- Botón: «Devolver a Por revisar…».
- Frase de la vista previa: «N archivos de «carpeta» dejarán de estar vinculados a «serie» y volverán a
  Por revisar. No se mueve ni se renombra ningún archivo.»
- Efecto: «M números de la serie se quedarán sin archivo y volverán a figurar como «me faltan».»
- Aviso: «Aquí no se asigna nada: desde Por revisar eliges a qué serie va cada uno.»
- Conflicto: «El lote ha cambiado desde que lo revisaste. No se ha hecho nada: ábrelo de nuevo.»
- Resultado: «N archivos devueltos a Por revisar.»
- Singular (corrección del 2026-12-03, vista en la Pi): con un solo archivo, el desplegable dice «Ver el
  archivo» y nunca «Ver los 1 archivo»; si el tope deja fuera uno solo, «Este grupo tiene 1 archivo más. Se
  devuelve en otra tanda».

## 5. Datos que toca y errores

- **Escribe** solo `files.issue_id`, `files.review_dismissed`, `files.metadata_source` y
  `files.metadata` (`match_status`, `vinculo`, `vinculo_historial`) de los archivos elegibles. Sin migración.
- **Errores:** token ausente, mal formado o caducado → el mismo mensaje que BL-R1a; lote vacío tras
  recalcular → «No queda nada que devolver»; fallo inesperado → reversión completa y mensaje genérico.

## 6. Pruebas (una por criterio)

| # | Criterio | Prueba |
|---|---|---|
| C1 | R1 solo hay botón con archivos elegibles | `test_lote_sin_elegibles_no_ofrece_la_accion` |
| C2 | R2.1 un archivo que cambió de vínculo no es elegible | `test_archivo_que_cambio_de_vinculo_no_es_elegible` |
| C3 | R2.2 una asignación viva lo excluye | `test_asignacion_viva_excluye_el_archivo` |
| C4 | R2.3 si el matcher de hoy lo volvería a enlazar ahí, no es elegible | `test_archivo_que_el_matcher_reproduce_no_es_elegible` |
| C5 | R3 la vista previa no escribe, no bloquea y cuenta números sin archivo, lecturas y deseados | `test_vista_previa_del_lote_no_escribe` (Postgres) |
| C6 | R3 el token firma el conjunto; uno manipulado o de otro lote no vale | `test_token_del_lote_manipulado_se_rechaza` |
| C7 | R4 aplica a todos los elegibles con una sola operación e historial | `test_confirmar_lote_desvincula_todos` (Postgres) |
| C8 | R4 si el conjunto cambió desde la vista previa, no escribe nada | `test_lote_cambiado_no_escribe_nada` (Postgres) |
| C9 | R4 repetir el token tras un éxito no escribe | `test_repetir_la_confirmacion_no_reescribe` (Postgres) |
| C10 | R4 un fallo a mitad revierte todo | `test_fallo_a_mitad_del_lote_revierte` (Postgres) |
| C11 | R5 no toca ficheros, números, series, `locked_fields` ni lecturas | `test_lote_no_toca_numeros_ni_ficheros` (Postgres) |
| C12 | R6 los archivos quedan en «Por revisar» con el rastro del lote | `test_archivos_devueltos_aparecen_en_por_revisar` (Postgres) |
| C13 | R7 nada la ejecuta sola | `test_ninguna_ruta_automatica_desvincula_lotes` |
| C14 | R8 el tope de 200 | `test_lote_mayor_de_200_se_trata_por_tandas` |
| C15 | Los textos de §4, sin «token» ni «lote» en superficie | `test_textos_del_lote_en_llano` |
| C16 | La acción no aparece en las series que mezclan volúmenes | `test_series_mezcladas_no_ofrecen_la_accion` |

C1–C4 y C6–C16 deben fallar antes de implementar (no existe la acción). C5 puede nacer en verde solo en la
parte de «no escribe» si se reutiliza la vista previa de BL-R1a.

## 7. Decisiones para el PO

| # | Decisión | Propuesta | Alternativa y coste |
|---|---|---|---|
| D1 | Qué hace la acción | Solo **desvincular**: los archivos vuelven a «Por revisar» y tú eliges la serie | Desvincular y asignar a un destino verificado, como pedía BL-VINC1 §7: la asignación monta o mueve ficheros (ADR 0006) y exige crear la serie que falta; mucho más riesgo y otra historia |
| D2 | Si algo cambia a mitad | Todo o nada, con la vista previa nueva | Aplicar lo que sigue igual y omitir lo cambiado: más cómodo con 51 archivos, pero el resultado ya no es el que se firmó |
| D3 | Deshacer el lote | No: la asignación de siempre los vuelve a vincular | Un deshacer firmado con el comprobante: otro token, otro estado y otra prueba |
| D4 | Series que mezclan volúmenes | Fuera: no son un lote | Una acción por serie: elegir qué volumen se queda es una decisión que la persona no ve en el informe |
| D5 | Criterio «el matcher de hoy no lo reproduciría» | Sí (R2.3): lo único que se devuelve es lo que ZascArr ya no haría | Solo las señales del informe: incluiría vínculos que hoy el matcher sí haría, y esos pueden ser correctos |
| D6 | Dónde vive | Solo en la pantalla Duplicados | También un comando: duplica la confirmación fuera de la interfaz |

## 8. Medición y aceptación en la Pi

- **Antes de programar:** una búsqueda de vínculos dudosos nueva, de solo lectura, con los volúmenes que el
  PO ya declaró, para medir **cuántos de los 99 archivos frenados salen en un lote** y cuántos solo salen en
  una serie que mezcla volúmenes (sin botón, D4). La captura del 2026-12-02 da el conjunto frenado (§1), pero
  no se ha comprobado qué parte del informe cubre.
- **Después de desplegar:**
  1. Vista previa de cada lote (solo lectura): anotar elegibles, no elegibles y números sin archivo.
  2. Con permiso aparte del PO, una copia de seguridad reciente y **un lote cada vez**, confirmar.
  3. Comprobar: los archivos salen de la serie y aparecen en «Por revisar»; los ficheros no cambian;
     los números siguen existiendo; el informe de vínculos dudosos ya no los muestra.

**Medición previa (2026-12-02, solo lectura, autorizada por el PO).** La búsqueda de BL-VINC1 con los
volúmenes ya declarados, sin guardar el informe (`READ ONLY` y `ROLLBACK`), da 4.507 archivos revisados, 20
lotes con 164 archivos y 3 series que mezclan volúmenes. Cruzada con los 99 archivos frenados por la guarda:

| | Archivos |
|---|---:|
| Frenados que salen en algún lote | **99** |
| Frenados que solo salen en una serie que mezcla volúmenes | 0 |
| Frenados que no salen en ninguna parte | 0 |
| Elegibles por R2 (en un lote y el matcher de hoy no los reproduce) | 164 de 164 |

Tamaños de los lotes: 51, 30, 22, 12, 8, 7, 7, 6, 4, 3, 3, 2, 2 y siete de 1. **Con los datos de hoy D4 se
mantiene** (ningún frenado queda sin botón) y R2.3 (D5) no excluye ningún archivo de un lote: queda como
guarda frente a cambios futuros del matcher. Los 65 archivos de los lotes que no frena la guarda de
volumen no se han revisado uno a uno aquí; cada lote lo confirma la persona.

Cada comando se enseña antes de ejecutarlo. El paso 2 **escribe** en la base de datos y necesita un
permiso aparte del de lectura.

**Resultado (2026-12-02, tras desplegar #1366).**

| Criterio | Resultado |
|---|---|
| Pruebas C1–C16 y una con el matcher real, con el rojo acreditado en #1366 (las 17 fallaban al importar) | **PASS** (18 pruebas; 765 relacionadas con Postgres; CI en verde sobre `b6006fb7`) |
| Medición previa de alcance (§8, antes de programar) | **PASS**: los 99 frenados salen en algún grupo; 20 grupos con 164 archivos, todos elegibles |
| Despliegue en la Pi | **PASS**: el módulo del lote se importa en el contenedor de la aplicación (`MAX_ARCHIVOS_LOTE` = 200) |
| Buscar vínculos dudosos en la Pi | **PASS**: 164 archivos en 20 grupos y 3 series que mezclan volúmenes, como en la medición previa; las series mezcladas no llevan botón |
| Vista previa de cada grupo (solo lectura) | **PASS**: los 20 grupos responden 200 y ofrecen confirmar; 164 elegibles y 0 no elegibles; 61 números se quedarían sin archivo, repartidos en 6 grupos |
| Confirmar un grupo, con copia reciente comprobada y un grupo cada vez | **PASS** con dos grupos de 3 archivos: uno que no deja números sin archivo y otro frenado por la guarda de volumen que deja 3 sin archivo; el aviso es «3 archivos devueltos a Por revisar» |
| Los archivos salen del número y están en «Por revisar» | **PASS**: consulta de solo lectura sobre la base de datos; en los dos casos los 3 archivos quedan sin número y fuera de los ignorados; «Por revisar» sube de 588 a 591 y de 591 a 594 |
| El informe ya no muestra el grupo | **PASS**: tras el primer grupo, la búsqueda repetida da 19 grupos; tras el segundo no se repitió |
| Pantalla en un navegador | **PASS** funcional en el navegador integrado (botones, vista previa, confirmación y textos); **NOT RUN** el aspecto visual y el móvil |
| Los ficheros no cambian | **NOT RUN** por mí en el disco; el diseño no toca el disco y no se comprobó por la Pi |
| Los números siguen existiendo y figuran como «me faltan» | **NOT RUN**: la vista previa lo anuncia, pero no se miró la ficha de la serie |
| Grupos grandes (51 y 30 archivos) y fallo por cambios entre vista previa y confirmación | **NOT RUN** en la Pi (esto último lo cubren las pruebas con Postgres) |

**Cierre.** Se acepta con lo comprobado (2026-12-02). Quedan 18 grupos sin tocar: los confirma la persona, uno cada vez.

## 9. Fuera de alcance y límites

- Crear la serie de volumen 2 que falta (la asignación de «Por revisar» ya la da de alta).
- Lo que BL-VINC1 no detecta: un vínculo erróneo sin ninguna de sus señales no entra en un lote.
- El informe vigente es el de la última búsqueda: tras declarar volúmenes hay que repetirla. Un archivo que
  solo aparezca en una serie que mezcla volúmenes no tiene botón (D4); no se ha medido cuántos de los 99
  son así. Si fueran muchos, D4 se reabre.
- Un lote mayor de 200 archivos se trata en varias confirmaciones (R8).
- Si la persona asigna después los archivos a la misma serie y número de antes, el matcher no se lo
  impide: esa decisión es suya.

**Benchmark (CLAUDE.md §13):** no se han consultado referencias externas; es una acción por lotes sobre la
desvinculación que ya existe (BL-R1a). Si el PO quiere la ficha comparativa antes, se hace antes de programar.

## 10. Orden de los commits (SDD + TDD)

1. `spec:` este documento, aprobado.
2. `test:` C1–C16 en rojo, con el motivo de cada rojo en la PR.
3. Implementación mínima de R1–R8 hasta el verde de la suite completa (`--basetemp` en el disco raíz).
4. `refactor:` si hace falta, con todo en verde.
5. Comprobación en el navegador y aceptación en la Pi (§8).

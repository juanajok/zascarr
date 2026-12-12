# Especificación BL-INT3 — La editorial de una carpeta superior es una pista, no una prueba

> **Estado:** APROBADA por el PO (D1–D7 y las dos precisiones de la revisión de d41b8cbd). Orden SDD: `spec:` → `test:` rojo → implementación mínima → `refactor:`.
> **ID:** BL-INT3 propuesto. **Continúa:** [BL-INT1](especificacion-BL-INT1.md) (piloto) y [BL-INT2](especificacion-BL-INT2.md) (reconocer la editorial).
> **Datos:** nombres sintéticos; de la biblioteca real, solo cifras agregadas y ordinales (medición del 2026-12-12, solo lectura).

## 0. ¿Enmienda de BL-INT2 o historia nueva?

**Historia nueva (BL-INT3).** BL-INT2 es una regla de *reconocimiento* («Panini» = «Panini Comics») ya fusionada y
medida; no se reabre. Esta historia cambia otra cosa: **qué se concluye** de lo reconocido. Añade un veredicto, un texto
visible y un criterio de corroboración, y toca `evaluar`, no `_edicion`. Mezclarlas obligaría a reaprobar BL-INT2 y
oscurecería qué medición pertenece a cuál. BL-INT2 queda como está.

## 1. Problema (medido)

En la 2.ª carpeta medida, una carpeta superior lleva «(Panini)» y contiene 11 archivos que son traducción de aficionados
sin etiqueta entre corchetes en el nombre; la serie candidata es la del original y su editorial en el catálogo es otra.
Tras BL-INT2 el motor los frena como `EDICION_SIN_SERIE_PROPIA` con el texto «Esta edición (Panini) no está en tu
catálogo; la ficha que hay es la del original». El **resultado** es correcto (no se vinculan); el **motivo** es falso:
afirma como hecho una edición de Panini que solo menciona una carpeta superior.

Dos contadores, separados (no basta «0 falsos frenos»):

| Contador | 2.ª carpeta (11 archivos) | Qué mide |
|---|---|---|
| Retenciones injustificadas | **0** | archivos retenidos que sí eran vinculables |
| Motivos editoriales incorrectos | **11** | archivos retenidos por una edición que no es la real |

Son **11 archivos de un único contexto editorial observado** (una carpeta, una pista), no 11 casos independientes: no
se extrapola una tasa. El caso inverso («serie “Panini Comics” con “(Panini)”» sigue `CANDIDATA`) **sigue sin evidencia
real**: la 3.ª carpeta medida tiene una serie con esa editorial pero carece del paréntesis; solo tiene cobertura
sintética (BL-INT2 C10).

## 2. Contrato

**Criterio del PO.** La editorial de una carpeta superior se conserva como **pista** y exige **corroboración** antes de
usarse como motivo concluyente de retención.

- **R1 Origen.** El fragmento `EDICION` con origen `CARPETA_SUPERIOR` es **pista**. Con origen `NOMBRE` o `CARPETA`
  (inmediata) se trata como hasta ahora (D2 acota el alcance).
- **R2 Corroboración.** Una pista queda **corroborada** si el **nombre del archivo** nombra la misma editorial canónica
  (paréntesis del nombre que BL-INT2 resuelve a ese `Publisher`, o etiqueta entre corchetes que lo resuelve). La
  carpeta inmediata no corrobora a la superior (no es independiente: la nombra la misma persona con el mismo criterio).
  Comparación: lo **escrito** se muestra tal cual (D5), pero la comparación con la editorial de la serie y entre
  menciones es contra el **nombre canónico** de BL-INT2.
- **R2b Qué origen devuelve `_edicion`.** Se conserva el orden de fuentes de BL-INT2 R6: carpeta inmediata, carpetas
  superiores, nombre. Si la carpeta **inmediata** y una **superior** mencionan la **misma** editorial, devuelve la
  inmediata, origen `CARPETA`: ya no hay pista (R1, D2) y rige BL-INT1 (serie con otra editorial →
  `EDICION_SIN_SERIE_PROPIA`). Solo si la inmediata **no** resuelve una editorial y la superior sí, el origen es
  `CARPETA_SUPERIOR` y hay pista. Que el nombre repita la editorial no cambia el origen devuelto (sigue siendo la
  carpeta superior): por eso la corroboración (R2) se calcula aparte.
- **R3 Texto escrito.** `Interpretacion` gana `edicion_escrita: str | None`: el texto tal como figura en la
  carpeta o el nombre («Panini»), para mostrarlo fiel. `edicion` sigue siendo el nombre canónico (BL-INT2 R5).
- **R4 Veredicto nuevo `EDICION_POR_CONFIRMAR`** (`"edicion_por_confirmar"`), cuando: hay serie candidata de
  `decide()`, la `EDICION` es **pista no corroborada**, y la serie tiene editorial **conocida y distinta**
  (normalizada). Es una **retención**: no ofrece destino. No es `CANDIDATA`: hay una contradicción comprobable entre lo
  que dice la carpeta y la serie.
- **R5 Pista sin contradicción.** Pista no corroborada y serie **sin editorial** (o igual): no hay con qué contrastarla.
  Veredicto como hoy (`CANDIDATA`); la pista se anota en el informe (contador, §6), no se usa de motivo. Es D3.
- **R6 Corroborada.** Con corroboración, o con `EDICION` de origen `NOMBRE`/`CARPETA`, se mantiene BL-INT1: serie con
  editorial distinta → `EDICION_SIN_SERIE_PROPIA`; igual o sin editorial → `CANDIDATA`.
- **R7 Precedencia, en el orden REAL de `evaluar`** (no el supuesto de BL-INT1 §3): 1) por tipo de la mejor lectura,
  **antes** de consultar la serie: `ILEGIBLE`, `RECOPILATORIO`, `SIN_NUMERO` (un recopilatorio con pista o editorial sale
  por su rama; nunca llega a `EDICION_POR_CONFIRMAR`); 2) si es `NUMERADO`, tras `decide()`: sin serie →
  `ABSTENCION` (o `RETENIDA_TRADUCCION` si hay señal de traducción); con serie: `RETENIDA_TRADUCCION` >
  `EDICION_SIN_SERIE_PROPIA` > **`EDICION_POR_CONFIRMAR`** > `CANDIDATA`; 3) pasada de grupo: solo una `CANDIDATA`
  puede pasar a `COPIA_DISTINTA`; los veredictos de retención no se degradan. Una señal explícita de traducción de
  aficionados gana a cualquier editorial: la pista de una carpeta no convierte una traducción en «edición de Panini».
- **R8 `decide()` y `_edicion` no cambian.** Solo `evaluar` (veredicto), `Interpretacion` (campo `edicion_escrita`) y
  `TEXTOS`. Solo lectura, como el piloto.

## 3. Lo que ve el coleccionista (texto exacto)

Vocabulario del glosario §14 («carpeta», «edición», «número»); frases de entrada ≤ 20 palabras; sin «veredicto»,
«pista», «corroborar», códigos ni «interpretación».

| Caso | Veredicto | Texto |
|---|---|---|
| 1. La carpeta superior es la única pista; la serie es de otra editorial | `EDICION_POR_CONFIRMAR` (retención; **no** `CANDIDATA`) | «La carpeta superior menciona Panini. Falta confirmar la edición de este archivo.» (12 palabras) |
| 2. El nombre del propio archivo acredita la edición (p. ej. «(Panini)» en el nombre) y la serie es del original | `EDICION_SIN_SERIE_PROPIA` (como BL-INT1) | «Esta edición (Panini) no está en tu catálogo; la ficha que hay es la del original.» |
| 2b. Igual, pero la serie es de esa editorial | `CANDIDATA` | «Se puede organizar como el número 3.» |
| 3. Señal explícita de traducción de aficionados (etiqueta entre corchetes) | `RETENIDA_TRADUCCION` (como BL-INT1) | «Traducción de aficionados: no se organiza sola. Decídelo tú.» |

**Por qué el caso 1 no vuelve a `CANDIDATA`.** `CANDIDATA` dice «se puede organizar»; con una serie de otra editorial
y una carpeta que apunta a una tercera, afirmarlo repetiría la incertidumbre que motivó la revisión. La retención se
mantiene, pero con un motivo **que solo afirma lo que se sabe** (la carpeta lo menciona) y pide la acción correcta
(confirmar). El texto no dice que el archivo sea de Panini ni que sea del original.

**Caso 3 y D2 de BL-INT1.** Sin cambios: la traducción de aficionados se retiene siempre; no se decide si es «otra
edición» (D8 de BL-INT1) ni se toca `services/ia_mensaje.py` (punto 3 del mensaje de IA, que la trata como original
para esa tarea). Si la carpeta superior dice «(Panini)» **y** el nombre lleva «[Traducción …]», gana la traducción.

### 3b. Enmienda: línea resumen de la consola (aprobada por el PO)

La consola imprime, antes del detalle, una línea por veredicto presente: el recuento a la izquierda (6 columnas) y un
resumen. Hasta ahora el resumen era el texto cortado en el primer `{`, que para este veredicto daba «La carpeta superior
menciona», sin sentido.

- **R9 Resumen.** Para `EDICION_POR_CONFIRMAR` la línea completa es `f"{n:>6}  La carpeta superior menciona una
  editorial. Falta confirmar la edición."` (10 palabras; sin la editorial, porque es un resumen de varios archivos que
  pueden mencionar editoriales distintas). Los demás veredictos conservan su resumen actual, sin cambios.
- **R10 Texto por archivo.** `texto_de(veredicto)` sigue devolviendo el texto con la editorial **escrita** en la carpeta
  («La carpeta superior menciona Panini. Falta confirmar la edición de este archivo.»), como se validó en la
  medición del 2026-12-12. **Aclaración:** `--detalle` hoy imprime solo el ordinal, el código del veredicto, el tipo, el
  número leído y la serie (sin nombres ni texto); esta enmienda **no** le añade el texto. El texto por archivo es el de
  `texto_de`, y la prueba lo fija.
- **R11 Sin otros cambios.** No se tocan `evaluar`, `_edicion` ni `decide()`.

| | Criterio | Prueba |
|---|---|---|
| C17 | La línea **completa** del resumen de `EDICION_POR_CONFIRMAR` es la de R9 | `test_resumen_edicion_por_confirmar_linea_completa` |
| C18 | Los resúmenes de los demás veredictos no cambian | `test_resumen_de_los_demas_veredictos_sin_cambios` |
| C19 | `texto_de` conserva la editorial escrita y `--detalle` no imprime texto, nombres ni editorial | `test_texto_por_archivo_con_editorial_escrita_y_detalle_sin_nombres` |

## 4. Impacto sobre lo ya medido

**Referencia.** `bf724888` **con las editoriales del catálogo ya corregidas** (medición del 2026-12-12). Con ese mismo código
y el catálogo anterior (series sin editorial), la 2.ª carpeta daba 11 `CANDIDATA`; esa no es la referencia. La
comparación válida para BL-INT3 parte de 11 `EDICION_SIN_SERIE_PROPIA` y espera 11 `EDICION_POR_CONFIRMAR`: **se
mantienen las retenciones y se corrigen las 11 explicaciones**.

| Carpeta (ordinal) | Archivos | Referencia (bf724888, catálogo corregido) | Con BL-INT3 |
|---|---|---|---|
| 1.ª | 8 | 8 `CANDIDATA` | igual (sin pista) |
| 2.ª («(Panini)» en la carpeta superior) | 11 | 11 `EDICION_SIN_SERIE_PROPIA` | **11 `EDICION_POR_CONFIRMAR`** (cambia el motivo, no el resultado: 0 vinculables) |
| 3.ª | 13 | 6 copia, 6 retenida, 1 candidata | igual (sin paréntesis de editorial) |
| 4.ª | 6 | 6 recopilatorio | igual |
| 28 archivos (carpeta española) | 28 | sin medir con BL-INT2 | sin medir; fuera de esta historia |

Contadores esperados para la 2.ª: retenciones injustificadas **0**, motivos editoriales incorrectos **0** (el texto ya
no afirma una edición), retenidas por pista **11**.

## 5. Pruebas (sintéticas, puras; una por criterio)

| | Criterio | Prueba |
|---|---|---|
| C1 | Carpeta superior sin corroboración + serie de otra editorial → `EDICION_POR_CONFIRMAR` sin destino | `test_pista_de_carpeta_superior_sin_corroborar_se_retiene` |
| C2 | El caso 1 no es `CANDIDATA` ni `EDICION_SIN_SERIE_PROPIA` | `test_pista_de_carpeta_no_es_candidata_ni_edicion_concluyente` |
| C3 | Editorial en el nombre del archivo, serie del original → `EDICION_SIN_SERIE_PROPIA` (BL-INT1) | `test_edicion_acreditada_por_el_nombre_frena_como_edicion` |
| C4 | Editorial en el nombre y serie de esa editorial → `CANDIDATA` | `test_edicion_acreditada_misma_casa_es_candidata` |
| C5 | Pista de carpeta superior y la **misma** editorial en el nombre → corroborada (R6) | `test_pista_corroborada_por_el_nombre` |
| C6 | Etiqueta entre corchetes que resuelve a la editorial corrobora | `test_pista_corroborada_por_etiqueta` |
| C7a | La carpeta inmediata no corrobora a la superior: inmediata sin editorial y superior con editorial → origen `CARPETA_SUPERIOR` (pista) | `test_carpeta_inmediata_sin_editorial_no_corrobora_a_la_superior` |
| C7b | Inmediata y superior mencionan la **misma** editorial → `_edicion` devuelve origen `CARPETA` (R2b) y, con serie de otra editorial, sale `EDICION_SIN_SERIE_PROPIA`, no `EDICION_POR_CONFIRMAR` | `test_carpeta_inmediata_y_superior_misma_editorial_es_origen_carpeta` |
| C7c | El nombre repite la editorial de la superior: origen sigue siendo `CARPETA_SUPERIOR` pero está corroborada → `EDICION_SIN_SERIE_PROPIA` | `test_nombre_repite_editorial_de_la_superior_corrobora_sin_cambiar_el_origen` |
| C7d | Un recopilatorio con pista sale `RECOPILATORIO` (R7: antes de consultar la serie) | `test_recopilatorio_con_pista_sale_por_su_rama` |
| C8 | Pista + serie **sin** editorial → `CANDIDATA` y cuenta como «pista sin contraste» (R5) | `test_pista_sin_editorial_de_serie_no_retiene_pero_se_cuenta` |
| C9 | Pista + serie de la misma editorial → `CANDIDATA` | `test_pista_misma_casa_es_candidata` |
| C10 | Traducción de aficionados + pista → `RETENIDA_TRADUCCION` (precedencia R7) | `test_traduccion_con_pista_de_carpeta_sigue_retenida_como_traduccion` |
| C11 | Texto exacto del caso 1, con el texto **escrito** («Panini», no «Panini Comics») y ≤ 20 palabras | `test_texto_edicion_por_confirmar_fiel_y_breve` |
| C12 | Vocabulario prohibido ausente en el texto nuevo | `test_texto_edicion_por_confirmar_sin_terminos_prohibidos` |
| C13 | `edicion_escrita` guarda el texto de la carpeta; `edicion` el canónico | `test_edicion_escrita_y_canonica` |
| C14 | `_edicion` y `decide()` no cambian (caracteriza BL-INT2 C1–C15) | las pruebas de BL-INT2, intactas |
| C15 | Banco sintético: 0 retenciones injustificadas; «motivos editoriales incorrectos» contados aparte (0 esperado); pistas sin contraste contadas aparte | `test_banco_pista_cero_injustificadas_y_motivos_aparte` |
| C16 | Informe agregado con el nuevo veredicto, sin nombres ni rutas | `test_informe_agregado_incluye_edicion_por_confirmar_sin_nombres` |

Banco: se amplía con filas de contexto de carpeta superior con y sin corroboración, traducción con pista y serie sin
editorial. Una carpeta es **un** contexto: se cuentan contextos y archivos por separado.

## 6. Riesgos

- **Falso negativo (dejar de frenar una edición realmente distinta).** No aumenta: la pista sigue **reteniendo** si hay
  contradicción comprobable. Lo que se pierde es la frase concreta «la ficha es la del original» cuando de verdad
  es una edición de Panini; el coleccionista lee «falta confirmar» y decide. Sin contradicción comprobable (R5), el
  comportamiento es el de BL-INT2 y **esa** incertidumbre sigue (D3).
- **Carpetas con editorial y catálogo sin editorial.** Muchas series no tendrán `Publisher`; R5 las deja `CANDIDATA`. Se
  mide cuántas (contador de pistas sin contraste) antes de decidir retenerlas.
- **Falso positivo de reconocimiento** (BL-INT2 C14b, «(Grupo)»): ahora, si es una pista de carpeta superior, solo
  produce «falta confirmar», no una edición afirmada.
- **Coste visual:** un veredicto más en el informe. Es la salida de consola del piloto (D6 de BL-INT1); sin pantalla.
- **Sin evidencia real** del caso «misma editorial → `CANDIDATA`» (§1): cobertura solo sintética.

## 7. Cómo se medirá

1. Banco sintético (C15), con contadores separados.
2. Las cuatro carpetas originales, solo lectura, **cada tanda con confirmación previa del operador**; nada se lanza sin
   aviso. Se compara con la referencia de §4 (`bf724888` **con el catálogo corregido**, no con el anterior); esperado: solo la 2.ª cambia (§4). Cualquier otro cambio es fallo.
3. La de 28 archivos, **tanda independiente** y con su propia confirmación.

## 8. Decisiones del PO

| | Decisión | Propuesta |
|---|---|---|
| D1 | ¿Historia nueva o enmienda de BL-INT2? | **Aprobado: BL-INT3 nueva** (§0): BL-INT2 reconoce el nombre; BL-INT3 decide qué se afirma según su origen |
| D2 | Alcance de «pista»: ¿solo `CARPETA_SUPERIOR` o también la carpeta inmediata? | Solo la superior ahora; la inmediata se mide aparte (no hay dato real que la separe) |
| D3 | Pista sin contraste (serie sin editorial): ¿`CANDIDATA` o retener? | **Aprobado:** se conserva el resultado que corresponda sin freno editorial (`CANDIDATA`, `COPIA_DISTINTA`…), con contador; retener antes de medir frenaría toda carpeta «(Panini)» de series sin editorial |
| D4 | ¿Qué corrobora? | Nombre del archivo (paréntesis o etiqueta con la misma editorial canónica) |
| D5 | Texto: ¿mostrar lo escrito en la carpeta («Panini») o el nombre del catálogo («Panini Comics»)? | Lo escrito (fiel a lo que ve la persona); campo `edicion_escrita` |
| D6 | Nombre del veredicto | `EDICION_POR_CONFIRMAR` |
| D7 | Política de traducciones (D2 de BL-INT1) | **Aprobado:** sin cambios; se retiene con señal explícita de traducción. El motor solo puede explicar lo que observa en la carpeta; que la revisión manual sepa más (p. ej. que la 2.ª carpeta es traducción) no lo convierte en dato del motor |

# Especificación — integración BL-INT7 → comprobador de E4 (BL-IA08b)

> **Estado: PROPUESTA para revisión del PO (2026-12-15).** Solo documento: sin código, sin pruebas, sin llamadas al modelo, sin consultas externas, sin tocar producción.
> Autorizada por el PO el 2026-12-15 (prioridad 1), **coordinada con BL-INT7b**. **El validador NO se activa en producción.**
> Orden SDD (CLAUDE.md §9): `spec:` (esta) → `test:` en rojo → implementación mínima → `refactor:`; nada se programa hasta la aprobación.
> Parte de: [`especificacion-BL-INT7.md`](especificacion-BL-INT7.md) (7a, ya en `main`: `core/numeracion.py`) y §14 (enmienda I: una observación sintáctica
> no acredita numeración editorial); de [`especificacion-BL-IA08b.md`](especificacion-BL-IA08b.md) §10–§11.1 (`core/compatibilidad_numerica.py`, E4-1).

## 1. Qué debe garantizar (las cinco condiciones del PO)

1. **Solo una entrega editorial suficientemente acreditada** puede provocar una incompatibilidad.
2. **Una posición de lectura, un año, un volumen, un aniversario o una numeración secundaria ambigua nunca descartan** una edición.
3. **Una cantidad declarada nunca se convierte en un rango.**
4. Se conserva la **trazabilidad** de la evidencia y de la regla aplicada.
5. El comprobador es **reutilizable** por el matcher determinista y por el agente de IA.

## 2. Dos entradas, un solo comprobador

| Entrada | Procede de | Qué aporta |
|---|---|---|
| **El número del archivo** | `observar_numeracion(nombre)` (BL-INT7 7a): tupla de `Expresion` con función candidata, estado y regla | Qué cifras hay, **no** qué significan |
| **La numeración de la fuente** | Ficha / detalle (`Evidencia`, E4-1) | Qué sabe la fuente de la edición candidata |

El comprobador de E4-1 no cambia de nombre ni de lugar: se **añade un adaptador puro** entre ambos, `core/numeracion_a_comprobador.py` (sin red, BD ni disco; solo dataclasses, enums y `re`).

## 3. Acreditación de la entrega (condición 1)

La salida de 7a es **observación sintáctica**: dice qué está escrito, no que sea el número editorial (§14). Por eso el adaptador **no produce `entrega` por defecto**.
`FuncionNumero.ENTREGA` solo sale si la persona o la evidencia acreditan la función, con un valor de **`Acreditacion`** (vocabulario cerrado):

| Valor | Cuándo | Estado |
|---|---|---|
| `ninguna` | solo observación sintáctica (el caso general) | **por defecto; nunca basta** |
| `confirmada_por_persona` | la persona asignó o confirmó el vínculo de ese archivo con un número del catálogo | disponible |
| `clase_adjudicada_0b` | el patrón de nombre pertenece a una clase que el PO adjudicó como entrega editorial en la validación 0B | **lista vacía hasta que 0B lo adjudique** |

Con `ninguna`, toda cifra sale como `FuncionNumero.DESCONOCIDA` y el comprobador devuelve `indeterminada` (`funcion_no_confirmada`). **Es la regla R0 de seguridad.**

## 4. Qué nunca alimenta una incompatibilidad (condición 2)

Aunque la acreditación sea suficiente, el adaptador solo emite `entrega` para **una** cifra. Cualquiera de estas circunstancias la convierte en no-entrega (el comprobador da `indeterminada`):

| Expresión de 7a (`funcion_candidata`) | Función que recibe el comprobador |
|---|---|
| `posicion_lectura` (hipótesis o sin atribuir) | `posicion_lectura` |
| `anio` | `anio` |
| `volumen` | `volumen` |
| `numero_propio` de un anual o especial | `parte_titulo` (no es de la serie) |
| `entrega` («1 de 2», «Parte 2») | `parte_titulo` |
| `rango` | no se emite número (rango → `numero_no_canonico`) |
| `numeraciones_secundarias`, `numeracion_editorial_alternativa` | no se emite número; **su presencia anula `entrega`** del mismo nombre (ambigüedad: R2) |
| `descartado` (resolución, páginas, aniversario…) | no se emite |
| `sufijo` con función `sin_atribuir` | el número con sufijo no es canónico: `indeterminada` |

**R2:** si el nombre trae una numeración secundaria, **ninguna** cifra del nombre es `entrega` (no se sabe cuál es la de portada, la acumulada o la de etapa).
**Aniversarios y fechas:** nunca son número (7a ya los descarta con motivo).

## 5. Sistema de numeración (enmienda J, §14 de BL-INT7)

Acumulada y portada pueden representar **las mismas publicaciones con valores distintos**. `Evidencia` gana un campo **`sistema`** (`portada`, `acumulada`, `de_etapa`, `desconocido`; por defecto `desconocido`) y `comprobar` recibe el `sistema` del número del archivo.

- Un **descarte** o una **confirmación por presencia** exige `sistema` conocido e **igual** en el archivo y en la evidencia. Si no, `indeterminada`, fundamento nuevo **`sistema_no_identificado`** (si alguno es `desconocido`) o diagnóstico `evidencia_de_otro_sistema:<n>` (si ambos son conocidos y distintos).
- El sistema del archivo sale de `numeracion_editorial_alternativa` (candidata, sin atribuir): **mientras sea candidata, el sistema es `desconocido`**. Solo `confirmada_por_persona` puede fijarlo.
- Las fuentes se etiquetan con su sistema: Comic Vine, Tebeosfera y GCD → `portada` **solo** cuando el inventario E4-2 lo acredite; hasta entonces, `desconocido` (y por tanto sin descarte).

## 6. Cantidad y rangos (condición 3)

El constructor de evidencias desde una ficha (`evidencias_de_ficha`) es la **única** puerta, y se fija:

- `numeros_declarados` → **solo** `TipoEvidencia.CANTIDAD`. **Nunca** `EXTREMOS`, `PARCIAL` ni `EXHAUSTIVA`; no se deriva «1 a N».
- Lista de números de la fuente (p. ej. `issue_descriptors` de GCD) → `PARCIAL` (nunca `EXHAUSTIVA` sin declaración de la fuente).
- `primero`/`ultimo` de la fuente → `EXTREMOS` con `limites_editoriales=False` (observados), salvo que el piloto E4-2 acredite su fiabilidad para esa fuente (decisión del PO).

## 7. Trazabilidad (condición 4)

`Resultado` (E4-1) gana dos campos y se sigue serializando a JSON **sin rutas ni nombres**:

- `regla`: id de la regla del comprobador que decidió (`E4-R0` acreditación, `E4-R1` exhaustiva, `E4-R2` secundarias, `E4-R3` presencia, `E4-R4` límites, `E4-R5` sistema, `E4-R6` contradicción, `E4-R9` sin evidencia).
- `origen_archivo`: `(regla_int7, inicio, fin)` de la `Expresion` usada (posiciones y regla de BL-INT7, **sin el texto del nombre**) o `None`.

El fundamento y las fuentes ya existían (E4-1); con esto, de un veredicto se llega a la expresión del nombre y a la evidencia de la fuente.

## 8. Reutilización (condición 5)

Una sola función pública, `veredicto_para_archivo(nombre, evidencias, *, ambito, acreditacion=Acreditacion.NINGUNA, numero_confirmado=None, sistema=Sistema.DESCONOCIDO) -> Resultado | None`, usada **sin cambios** por:
- **el matcher**, que podrá usarla como evidencia adicional (nunca como descarte único; fuera de esta especificación);
- **el agente**, que solo recibe el **veredicto** (valores de vocabulario cerrado; sin listas, rutas ni carpeta), sujeto a la **enmienda del ADR 0032** (§10) y al dictamen de SecOps.

**Número confirmado (SecOps B1).** `confirmada_por_persona` acredita el vínculo del archivo con **un número del catálogo**, no **qué cifra del nombre** es ese número. Por eso la función recibe `numero_confirmado` (el número vinculado) y solo trata como `entrega` la cifra de 7a **cuya base coincide** con él. Si el nombre trae varias cifras y ninguna o más de una coincide, el resultado es `indeterminada` (`funcion_no_confirmada`). Prueba **I16** `test_cifra_que_no_coincide_con_el_numero_confirmado_da_indeterminada`.

**Sistema del archivo (B2).** El parámetro `sistema` lo fija **solo** la persona (al confirmar el vínculo) o una clase adjudicada en 0B; nunca el parser. Por defecto `desconocido`, que impide descartar (§5). Prueba **I17** `test_el_sistema_del_archivo_no_sale_del_parser`.

**Funciones no listadas (B3).** `numero_escrito` (la función principal de 7a) y `base` son el candidato a `entrega` y solo lo son con acreditación y coincidencia con `numero_confirmado`; `total` (de «1 de 2») es `parte_titulo`. **Toda función de 7a no listada en §4 da `desconocida`** y por tanto `indeterminada`. Prueba **I18** `test_funcion_no_listada_da_desconocida`.

## 9. Lo que NO hace esta especificación

Activar el validador, tocar el matcher, el agente o el prompt, cambiar `parse_comic_filename`, cambiar 7a o 7b, hacer consultas externas o llamadas al modelo. **El validador queda apagado**: cuando se especifique (E4-3c), irá detrás de un ajuste de producción en `false`.

## 10. Coordinación con BL-INT7b y con la enmienda del ADR 0032

- **De BL-INT7b se necesita (no bloquea la integración):** que `numeracion_editorial_alternativa` y los sufijos mantengan `sin_atribuir`; que cualquier nueva función quede en el vocabulario de §4; que 0B publique la lista de clases adjudicadas (`clase_adjudicada_0b`).
- **De la enmienda del ADR 0032** ([borrador](borrador-enmienda-adr-0032-numeracion.md)): el agente solo recibirá `compatibilidad` + `fundamento` + `cobertura_completa` + `funcion` del número, sin extremos (el ADR 0032 §3.4 los excluye). Esta especificación **no** cambia lo que sale al proveedor.

## 11. Pruebas (una por criterio; pendientes de aprobación)

| ID | Prueba | Qué fija |
|---|---|---|
| I1 | `test_sin_acreditacion_nada_es_entrega` | R0: observación sintáctica sola → `indeterminada` |
| I2 | `test_confirmada_por_persona_permite_entrega` | única vía hoy hacia `incompatible` |
| I3 | `test_clase_0b_vacia_no_acredita` | la lista de clases adjudicadas empieza vacía |
| I4 | `test_posicion_lectura_nunca_descarta` | también con acreditación |
| I5 | `test_anio_volumen_aniversario_nunca_descartan` | tabla de §4 |
| I6 | `test_numero_propio_de_anual_no_es_entrega_de_la_serie` | §4 |
| I7 | `test_rango_y_sufijo_dan_indeterminada` | §4 |
| I8 | `test_secundaria_anula_la_entrega_del_nombre` | R2 |
| I9 | `test_sistema_desconocido_no_descarta` y `test_sistema_distinto_no_descarta` | §5 |
| I10 | `test_cantidad_nunca_se_convierte_en_rango` | §6, también con `numeros_declarados` igual a 12, 1 o 999999 |
| I11 | `test_lista_de_gcd_es_parcial_nunca_exhaustiva` | §6 |
| I12 | `test_extremos_observados_no_descartan` | §6 |
| I13 | `test_resultado_serializa_sin_rutas_ni_nombres_y_con_traza` | §7 |
| I14 | `test_matcher_y_agente_usan_la_misma_funcion` | §8 |
| I15 | `test_adaptador_puro` | solo `dataclasses`, `enum`, `re`, `collections` y los módulos de `core/` |

## 12. Fases

E4-3a adaptador y pruebas (puro, sin conectar); E4-3b veredicto en el mensaje del agente (tras la enmienda del ADR 0032 y SecOps); E4-3c validador (apagado por defecto, con su especificación). Cada una, con su autorización.

## 13. Sistema de numeración en el comprobador: contrato exacto (Q-2 de BL-INT7b; APROBADA)

**Decisión del PO (2026-12-22): opción B.** El sistema de numeración es un **campo propio**, no parte de la cadena `ambito`. Confirma el §5 de
esta especificación y responde a Q-2 (D-1) de BL-INT7b. **Contrato APROBADO por el PO (2026-12-22)**, incluido el cambio de lectura del §13.3;
SecOps lo dictaminó apto en `bdd35847` (con S1 y S2). Solo documento: sin código ni pruebas todavía; el código necesitará su propio dictamen.

### 13.1 Contrato
- `Sistema` (`StrEnum`, en `core/compatibilidad_numerica.py`): `portada`, `acumulada`, `de_etapa`, `desconocido`.
- `Evidencia.sistema: Sistema = desconocido`; `NumeroDeArchivo.sistema: Sistema = desconocido`.
- `comprobar(numero, funcion, evidencias, *, ambito, sistema=Sistema.DESCONOCIDO)`; `comprobar_numeros` usa el de cada número.
- `FUNDAMENTOS` gana `sistema_no_identificado`. El ADR 0032 §3.4 **ya lo nombra** entre los fundamentos que no salen hacia el proveedor: no se enmienda.
- `numeros_coleccion.a_evidencia` no declara sistema (queda `desconocido`).

### 13.2 Reglas (tras función, número canónico y ámbito; antes de los veredictos por evidencia)
1. Sistema del número `desconocido` → `indeterminada`, `sistema_no_identificado`. **Un `sistema` que no sea un valor válido** (texto suelto, `None`),
   en el número o en una evidencia, **cuenta como `desconocido`**: nunca es un error ni un sistema conocido (SecOps S2).
2. Solo cuentan, para confirmar **y** para descartar, las evidencias del mismo ámbito cuyo sistema es **conocido e igual**.
3. Las de otro sistema conocido dejan el diagnóstico `evidencia_de_otro_sistema:<n>`.
4. Sin evidencias comparables: `sistema_no_identificado` si alguna es de sistema desconocido; si no, `sin_evidencia_suficiente`.
5. Las contradicciones se evalúan solo entre evidencias comparables.
6. **Freno al descarte (SecOps S1).** Si una evidencia del mismo ámbito y de sistema `desconocido` **contiene el número** en su lista, el resultado no
   puede ser `incompatible`: pasa a `indeterminada`, `sistema_no_identificado`. Puede ser del mismo sistema y desmentir la exhaustiva o los límites.
   No confirma nada. Con **otro sistema conocido** no aplica: el mismo número puede existir de verdad en dos sistemas.

### 13.3 Cambio sobre lo ya aprobado (hay que aceptarlo expresamente)
Las filas de [`especificacion-BL-IA08b.md`](especificacion-BL-IA08b.md) §10.2 y las pruebas de E4-1 no declaran sistema. Con estas reglas, todas
pasarían a `indeterminada`. Pasan a leerse **«para el mismo sistema conocido»** y sus pruebas lo declaran; los veredictos de la tabla no cambian.
En producción no cambia nada: el comprobador no está conectado.
Lo mismo vale para la prueba P12 del parser de colecciones (BL-IA08c): declara el sistema en la evidencia y en el número; sin declararlo, la
evidencia del parser no confirma nada (E4-C17).

### 13.4 Consecuencia práctica
El sistema del archivo solo lo fija la persona o una clase adjudicada en 0B (§8), y las fuentes quedan `desconocido` hasta que el inventario
acredite otra cosa (§5). **Hoy, por tanto, el comprobador no confirmaría ni descartaría ningún caso real.** BL-INT7b llama `desconocido` a todo
número sin palabra de sistema, así que 7b no lo mejora.

**P-S1, resuelta por el PO (2026-12-22): opción A.** Las opciones que se plantearon:
- **A (elegida):** dejar §5 como está. Es prudente; el coste es que E4 no aporta nada hasta que haya sistemas acreditados.
- **B:** distinguir «sin palabra de sistema» de «hay varios sistemas y no se sabe cuál», y dejar que el primero confirme (nunca descarte)
  con una fuente igualmente sin declarar. Cambia §5 y el dictamen B2 de SecOps.

### 13.5 Pruebas (una por regla)
| Id | Prueba | Qué fija |
|---|---|---|
| E4-C12 | `test_numero_sin_sistema_no_confirma_ni_descarta` | regla 1, también con un valor no válido (S2) |
| E4-C13 | `test_evidencia_sin_sistema_no_cuenta` | reglas 2 y 4 |
| E4-C14 | `test_otro_sistema_conocido_no_cuenta_y_deja_diagnostico` | reglas 3 y 4 |
| E4-C15 | `test_mismo_sistema_conocido_conserva_la_tabla_10_2` | §13.3 |
| E4-C16 | `test_contradiccion_solo_entre_sistemas_comparables` | regla 5 |
| E4-C17 | `test_la_evidencia_del_parser_de_colecciones_no_declara_sistema` | §13.1 |
| E4-C18 | `test_presencia_en_evidencia_sin_sistema_impide_descartar` | regla 6, con exhaustiva y con límites editoriales (S1) |

Notas de SecOps para la implementación (no condicionan): la regla 6 solo mira la lista de números (una evidencia de extremos con sistema
desconocido no frena el descarte; hoy no se genera ninguna con límites acreditados), y E4-C12 debe probar el valor no válido también dentro
de una `Evidencia`.

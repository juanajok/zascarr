# Especificación BL-IA08b — compatibilidad de numeración (E4)

> **Estado: orientación aprobada por el PO (2026-12-14) con las enmiendas de §10, que prevalecen sobre §2, §4 y §7. Autorizado solo E4-0; E4-1 pendiente del inventario.** Sin código, sin llamadas al modelo, sin consultas externas, sin gasto, sin cambios en producción.
> Origen: cierre de MA ([resultado-CAP-A-BL-IA08.md](resultado-CAP-A-BL-IA08.md) §8) y especificación madre [especificacion-BL-IA08.md](especificacion-BL-IA08.md).

## 1. Problema

Para AXIS y casos parecidos, la pregunta es si **la numeración que presenta el archivo es compatible con la edición candidata**. Hoy el agente solo ve una
cantidad declarada (BL-IA08a), evidencia débil. Se propone que **el motor determinista**, no el modelo, calcule la compatibilidad y entregue un resultado
estructurado; el modelo lo usa como hecho, y un validador impide que llegue al coleccionista una propuesta **contradictoria acreditada**.

## 2. Evidencia de numeración (vocabulario cerrado)

| Evidencia | Ejemplo | Qué permite concluir |
|---|---|---|
| `cantidad` | 12 entregas | Se conoce el total; no qué números hay |
| `extremos` | 1–12 | Primer y último número, **sujetos a la semántica de la fuente** |
| `parcial` | 1, 2, 4, 7 | Existen esos números; **no** se descarta otro |
| `exhaustiva` | 1…12 declarada completa | Se puede contrastar la **pertenencia** de un número |
| `desconocida` | sin información | **No se puede descartar por numeración** |
| `orden_lectura` | 21 | Puede carecer de correspondencia editorial |

Un campo ausente es `desconocida`, nunca «compatible».

## 3. Inventario de cobertura por fuente (lectura de código y de la captura CAP-A; sin peticiones nuevas)

| Fuente | Qué ofrece hoy | Dónde | Peticiones extra | Observaciones |
|---|---|---|---|---|
| Comic Vine | `count_of_issues` (búsqueda, ya mapeado en 08a); `first_issue` y `last_issue` (referencias a números) | Detalle de volumen (`field_list` de `get_volume`) | 1 por volumen candidato | Búsqueda **no** trae extremos. «volume» = serie. Extremos son referencias con `issue_number` en texto (decimales, sufijos, especiales posibles). Sin lista exhaustiva salvo paginar `/issues/` (muchas peticiones) |
| Tebeosfera | `Numeración: a–b` o un solo número (ficha de colección); enlaces `/numeros/` de la ficha (`numeros_slugs`) | Detalle de colección (`get_collection`) | 1 por colección candidata | La búsqueda no trae `Numeración`. Los enlaces enumeran números **fichados**, no necesariamente todos: no acreditan exhaustividad. Pendiente de comprobar en vivo |
| GCD | `issue_descriptors` y `active_issues` (listas) **ya vienen en la respuesta de búsqueda** (verificado en la captura: 6 y 6); `issue_count` **no** vino | Búsqueda | 0 | Lista de números **indexados en GCD**, que puede ser incompleta; sin `issue_count` no hay forma de acreditar que sea exhaustiva |
| AniList | `chapters`, `volumes` | Búsqueda | 0 | Cantidades de capítulos/tomos; D8: nunca equivalen a `numeros_declarados` ni a numeración editorial |

**Qué se puede reutilizar por caché.** Detalle de volumen/colección por id (estable; caducidad larga) y la lista de GCD, que ya está en la búsqueda.
**Qué falta medir** (con autorización, solo lectura y con cortesía): cómo representa cada fuente especiales, decimales, sufijos, variantes y
renumeraciones; y **cómo se acredita que una lista es exhaustiva** (hoy ninguna fuente lo declara de forma inequívoca; sin esa señal solo hay `extremos`
o `parcial`). Esa medición debe hacerse **primero con respuestas almacenadas y fixtures**; las consultas externas adicionales piden su autorización.

## 4. Comprobador determinista reutilizable

Módulo puro (sin red, BD ni modelo), propuesto `core/compatibilidad_numerica.py`, usado por el matcher y por el agente. Entrada: `numero` normalizado,
`funcion` (entrega / año / posición / volumen / total / parte del título, ver BL-INT7) y la evidencia de §2. Salida estructurada:

```
{"numero": "21", "funcion": "entrega", "compatibilidad": "incompatible",
 "fundamento": "enumeracion_exhaustiva", "cobertura_completa": true}
```

`compatibilidad` ∈ {`compatible`, `incompatible`, `indeterminada`}. Reglas:

1. `incompatible` **solo** con `exhaustiva` (número fuera de la lista), o con `extremos` cuya semántica esté confirmada para esa fuente y número fuera de rango **y** sin
   renumeraciones/especiales declarados. En cualquier otro caso, `indeterminada`.
2. `funcion` distinta de «entrega» o sin confirmar → `indeterminada` (un año, un total o el orden de lectura no se contrastan con la numeración editorial).
3. `cantidad` sola jamás produce `incompatible` (C16: no es numeración).
4. Ante duda, `indeterminada` (el sistema informa; la persona decide).

**Validador.** Si el resultado es `incompatible` con fundamento acreditado y función confirmada, una propuesta del agente que contradiga ese hecho **no llega al coleccionista**
(se convierte en abstención con motivo visible). Es una restricción, no una decisión nueva: coherente con «la IA solo propone».

## 5. Enmienda necesaria del ADR 0032 (estudio; no redactada ni aprobada)

- §3.2 punto 12 envía los números **registrados** de la serie candidata del catálogo, no los de la ficha de la fuente. Enviar listas de la fuente al proveedor
  es un dato nuevo (terceros, hasta cientos de elementos). **Propuesta mínima:** no enviar listas; enviar solo el **veredicto estructurado** (`compatibilidad`,
  `fundamento`, `cobertura_completa`) por ficha, y `extremos` (dos enteros o cadenas ≤ 16). Es un punto 6/9 nuevo en la lista cerrada.
- Texto de terceros: solo valores normalizados (enteros/etiquetas de vocabulario cerrado), nunca cadenas libres.
- Requiere dictamen de SecOps sobre el SHA final (CLAUDE.md §5.8 y ADR 0032 §7). Tope de 32 KiB: el veredicto añade bytes por ficha (por medir).

## 6. Dependencias con BL-INT7

BL-INT7 («función semántica de los números»; `especificacion-corpus-regresion-parser.md` §6, sin especificación aprobada) decide si un número del archivo es
entrega, año, posición, volumen, total o parte del título. **La regla 2 de §4 depende de ella:** hasta que exista, `funcion` solo puede ser
«confirmada» en los casos que el parser ya trate sin ambigüedad, y el validador debe quedar apagado o limitado a ellos. Además el 7,8 % de archivos
(`sin_numero`) de la línea de investigación de BACKLOG no tendría `numero` que contrastar.

## 7. Pruebas (pendientes de la aprobación; una por criterio)

| Criterio | Prueba propuesta |
|---|---|
| Un número fuera de una lista exhaustiva es `incompatible` con fundamento | `test_fuera_de_lista_exhaustiva_es_incompatible` |
| Lista parcial nunca da `incompatible` | `test_lista_parcial_es_indeterminada` |
| Extremos sin semántica confirmada → `indeterminada` | `test_extremos_sin_semantica_confirmada` |
| Cantidad sola → `indeterminada` (C16) | `test_cantidad_sola_no_descarta` |
| Función no confirmada o distinta de entrega → `indeterminada` | `test_funcion_no_confirmada_no_descarta` |
| Decimales, sufijos, especiales y renumeración → `indeterminada` salvo regla explícita | `test_numeros_especiales_indeterminados` |
| El validador convierte la contradicción acreditada en abstención y no toca el resto | `test_validador_bloquea_solo_contradiccion_acreditada` |
| El mensaje al proveedor no lleva listas de la fuente | `test_mensaje_sin_listas_de_numeros_de_la_fuente` |
| Matcher y agente comparten el mismo módulo | `test_un_solo_comprobador` |
| Sin red ni modelo | `test_comprobador_puro` |

## 8. Fases

1. **E4-0** (0 € de IA, sin red): inventario con respuestas almacenadas/fixtures, representación de especiales y decisión de qué evidencia puede acreditar exhaustividad.
2. **E4-1**: comprobador y pruebas (SDD + TDD), sin conectar al agente.
3. **E4-2**: detalle de volumen/colección bajo demanda (peticiones extra, con cortesía y caché) — **requiere autorización** y la enmienda del ADR 0032 + SecOps.
4. **E4-3**: validador en el agente y uso en el matcher, **solo tras BL-INT7**.

## 9. Fuera de alcance

Llamadas al modelo, consultas externas, gasto, cambios en producción, enmienda del ADR (solo estudiada), editorial y año de fin (08a), investigación en vivo emparejada.

## 10. Enmiendas del PO (2026-12-14; prevalecen sobre §2, §4 y §7)

### 10.1 Dos dimensiones del contrato
- **Dimensión A — qué representa el número del archivo** (`funcion`): entrega editorial, posición de lectura, volumen, tomo, año, total, parte del título, desconocida.
  `orden_lectura` **sale** de la lista de evidencias de §2 y pasa aquí.
- **Dimensión B — qué conoce la fuente** (`evidencia`): cantidad declarada, extremos, enumeración parcial, enumeración exhaustiva, cobertura desconocida.
  Una fuente puede dar varias a la vez: **se combinan conservando procedencia y contradicciones**.

### 10.2 Tabla de decisión (supuesto: la evidencia corresponde a la edición, volumen y tipo de publicación adecuados)
| Evidencia | Número solicitado | Resultado |
|---|---|---|
| Cantidad declarada de 12 | 7 | Indeterminada |
| Cantidad declarada de 12 | 21 | Indeterminada |
| Lista parcial [1, 2, 4, 7] | 7 | **Compatible** |
| Lista parcial [1, 2, 4, 7] | 3 | Indeterminada |
| Lista exhaustiva [1…12] | 7 | **Compatible** |
| Lista exhaustiva [1…12] | 21 | **Incompatible** |
| Extremos acreditados 1–12, sin continuidad acreditada | 7 | Indeterminada |
| Límites editoriales acreditados 1–12 | 21 | **Incompatible** |
| Orden de lectura confirmado | 21 | Indeterminada |
| Función numérica desconocida | cualquiera | Indeterminada |

Una compatibilidad positiva **no identifica la edición**: es una evidencia más para el matcher.

### 10.3 Extremos: prudencia reforzada
`first_issue`/`last_issue` de Comic Vine **no demuestran** mínimo y máximo numéricos (renumeraciones, numeración heredada, ceros, decimales, sufijos, especiales y anuales,
reinicios de volumen); que no se declare una renumeración tampoco prueba que no la hubo. **Ningún descarte basado solo en extremos de Comic Vine** hasta acreditar su semántica.
Mismo criterio en Tebeosfera: se distingue un **rango editorial explícito** de una mera enumeración de fichas. Se distingue «límites editoriales acreditados» (descartan) de «extremos observados» (no).

### 10.4 Criterios de prueba añadidos (numeración propia E4, para no chocar con C1–C17 de BL-IA08)
| Criterio | Comportamiento | Prueba |
|---|---|---|
| E4-C1 | Presencia explícita en lista parcial → compatible | `test_presencia_en_lista_parcial_es_compatible` |
| E4-C2 | Ausencia en lista parcial → indeterminada | `test_ausencia_en_lista_parcial_es_indeterminada` |
| E4-C3 | Evidencias contradictorias entre fuentes → indeterminada y diagnóstico | `test_contradiccion_entre_fuentes_es_indeterminada_con_diagnostico` |
| E4-C4 | Cantidad igual a la longitud de la lista **no** acredita exhaustividad | `test_cantidad_igual_a_longitud_no_acredita_exhaustividad` |
| E4-C5 | Evidencia de otro volumen o edición nunca descarta | `test_evidencia_de_otra_edicion_nunca_descarta` |
| E4-C6 | Posición de lectura y entrega editorial del mismo nombre se evalúan por separado (enlaza con BL-INT7) | `test_posicion_de_lectura_y_entrega_independientes` |

### 10.5 Matriz de capacidades de E4-0 y capacidad general
El entregable de E4-0 es la matriz de [inventario-E4-0-numeracion.md](inventario-E4-0-numeracion.md), con la procedencia de cada celda (**comprobado en respuesta real / simulado en pruebas / deducido del código**).
El comprobador se diseña como **servicio de dominio del núcleo**, independiente del proveedor de IA (parser, matcher, agente y revisión manual); BL-IA08b es solo dónde nace.

### 10.6 Decisiones de ejecución
E4-0 autorizado; E4-1 pendiente del inventario; E4-2 (peticiones adicionales) sin autorizar; E4-3 pendiente de BL-INT7; enmienda del ADR 0032 pendiente; M1 ciega de MA pendiente; nuevas llamadas al modelo sin autorizar.

## 11. Contrato exacto de E4-1 (`core/compatibilidad_numerica.py`; aprobado E4-1 el 2026-12-14)

Módulo **puro**: solo `dataclasses`, `enum`, `re` y `collections.abc`; sin red, BD, ficheros, `zascarr.models` ni modelo. Los enums viven en el propio módulo (importar `models`
arrastraría SQLAlchemy a un núcleo puro; no son valores persistidos). **No se conecta** al agente, al matcher ni a ninguna ruta (eso es E4-3).

**Tipos**
- `FuncionNumero` (`StrEnum`): `entrega`, `posicion_lectura`, `volumen`, `tomo`, `anio`, `total`, `parte_titulo`, `desconocida`.
- `TipoEvidencia`: `cantidad`, `extremos`, `parcial`, `exhaustiva`, `desconocida`.
- `Evidencia` (frozen): `tipo`, `fuente` (texto de procedencia), `ambito` (identifica edición+volumen+tipo de publicación a la que pertenece), `numeros: tuple[str, ...] = ()`,
  `cantidad: int | None = None`, `minimo`, `maximo: str | None = None`, `limites_editoriales: bool = False` (los extremos están acreditados como límites; si no, son solo observados).
- `Compatibilidad`: `compatible`, `incompatible`, `indeterminada`.
- `Resultado` (frozen): `numero`, `funcion`, `compatibilidad`, `fundamento` (vocabulario cerrado, §abajo), `cobertura_completa: bool`, `fuentes: tuple[str, ...]` (las que sostienen el veredicto), `diagnostico: tuple[str, ...]`.
- `NumeroDeArchivo` (frozen): `valor: str`, `funcion: FuncionNumero`.

**Funciones**
- `comprobar(numero, funcion, evidencias, *, ambito) -> Resultado`.
- `comprobar_numeros(numeros: Sequence[NumeroDeArchivo], evidencias, *, ambito) -> tuple[Resultado, ...]`: uno por número, en orden, **cada uno por separado** (E4-C6).

**Reglas** (en este orden; la primera que aplica decide)
1. `funcion != entrega` → `indeterminada`, fundamento `funcion_no_confirmada`.
2. **Número canónico** = solo dígitos, tras quitar espacios y ceros a la izquierda, entre 1 y 999 999 («007» = «7»). Cualquier otro valor (`0`, decimales, sufijos, intervalos, vacío, texto)
   → `indeterminada`, `numero_no_canonico`. Los elementos no canónicos de una lista se ignoran para buscar **presencia** y hacen que esa lista **no pueda dar ausencia** (la exhaustiva con un elemento no canónico no descarta).
3. Solo cuentan las evidencias con `ambito` igual al pedido; el resto no descarta ni confirma y deja `diagnostico` `evidencia_de_otro_ambito:<n>` (E4-C5).
4. Veredicto por evidencia: `parcial` y `exhaustiva` con el número presente → `compatible` (`presencia_en_lista` / `enumeracion_exhaustiva`); `exhaustiva` limpia con el número ausente → `incompatible`
   (`enumeracion_exhaustiva`, `cobertura_completa=True`); `extremos` con `limites_editoriales` y número fuera de [min, max] canónicos → `incompatible` (`limites_editoriales`);
   todo lo demás (parcial ausente, extremos dentro del rango o solo observados, `cantidad`, `desconocida`) → `indeterminada`. **La cantidad igual a la longitud de una lista no convierte la lista en exhaustiva** (E4-C4).
5. Combinación: `compatible` y `incompatible` a la vez → `indeterminada`, fundamento `evidencias_contradictorias`, `diagnostico` `contradiccion:<fuente>|<fuente>`. Si no, manda `incompatible`, luego `compatible`, y sin ninguno `indeterminada` con fundamento `sin_evidencia_suficiente`.

**Vocabulario cerrado de `fundamento`:** `presencia_en_lista`, `enumeracion_exhaustiva`, `limites_editoriales`, `evidencias_contradictorias`, `funcion_no_confirmada`, `numero_no_canonico`, `sin_evidencia_suficiente`.

**Pruebas E4-1** (`tests/test_compatibilidad_numerica.py`): las 10 filas de §10.2, E4-C1…E4-C6, las reglas 1–3 (función, número canónico, ámbito), `test_comprobador_puro` (análisis de imports) y que un resultado no contiene cadenas libres de la fuente.

### 11.1 Enmiendas del PO tras la revisión de #1533 (2026-12-14; prevalecen sobre §11)

Revisión de SHA `64b38c27`: tres defectos reproducibles, corregidos por SDD + TDD (pruebas en rojo antes del arreglo).

1. **Enumeración vacía.** Una evidencia `exhaustiva` **sin números** (el valor por defecto) no descarta nunca: una respuesta vacía puede ser un fallo de extracción. Solo una exhaustiva **no vacía** puede dar `incompatible`; una `parcial` vacía sigue sin aportar.
2. **Independencia del orden.** El resultado completo (veredicto, fundamento, cobertura, fuentes y diagnóstico) es el mismo para cualquier permutación de las evidencias. Precedencia explícita:
   1) contradicción acreditada → `indeterminada`; 2) enumeración exhaustiva; 3) presencia en lista parcial; 4) límites editoriales; 5) evidencia insuficiente.
   El fundamento y la cobertura son los de la **mayor precedencia dentro del veredicto ganador**; `fuentes` conserva **todas** las que sostienen ese veredicto, sin duplicados y **ordenadas alfabéticamente**.
   En una contradicción, el diagnóstico es `contradiccion:<fuentes en contra, ordenadas y separadas por coma>|<fuentes a favor, ídem>`; `fuentes` queda vacía.
3. **Número excesivamente largo.** La longitud significativa (sin ceros a la izquierda) se comprueba **antes** de convertir a entero: más de 6 cifras significativas → `numero_no_canonico`, sin excepciones. Vale para el número pedido y para los de las evidencias.
4. **Ámbito.** Un `ambito` vacío o solo espacios, en la petición, no permite confirmar ni descartar: `indeterminada`, fundamento nuevo `ambito_no_identificado` (se evalúa tras función y número). Una evidencia con ámbito vacío nunca coincide.
5. **Cero.** Se mantiene `indeterminada` (`numero_no_canonico`); BL-INT7 deberá conservar «#0» como literal válido, aunque E4-1 aún no sepa contrastarlo.

**Vocabulario de `fundamento`:** se añade `ambito_no_identificado`.

| Criterio | Comportamiento | Prueba |
|---|---|---|
| E4-C7 | Una enumeración exhaustiva vacía nunca descarta | `test_enumeracion_exhaustiva_vacia_nunca_descarta` |
| E4-C8 | Permutar las evidencias conserva íntegramente el resultado | `test_permutar_las_evidencias_conserva_el_resultado` |
| E4-C9 | Las fuentes coincidentes quedan registradas de forma estable | `test_fuentes_coincidentes_registradas_de_forma_estable` |
| E4-C10 | Una cadena numérica excesivamente larga no provoca excepciones | `test_cadena_numerica_excesivamente_larga_no_provoca_excepciones` |
| E4-C11 | Un ámbito vacío o desconocido no permite confirmar ni descartar | `test_ambito_vacio_no_confirma_ni_descarta` |

# Especificación BL-IA08b — compatibilidad de numeración (E4)

> **Estado: borrador para aprobación del PO (2026-12-14).** Sin código, sin llamadas al modelo, sin consultas externas, sin gasto, sin cambios en producción.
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

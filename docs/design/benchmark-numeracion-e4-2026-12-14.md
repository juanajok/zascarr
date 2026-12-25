# Ficha de benchmarking — compatibilidad de numeración (BL-IA08b, E4)

> Ficha según `docs/design/benchmark-referencias.md` (CLAUDE.md §13). Nivel 2 (toca decisiones sobre ficheros y alimenta una restricción determinista).
> **Es insumo para la especificación, no aprobación; decide el PO.** Lectura de código público: **sin ejecutar nada de las referencias, sin copiar código** (barrera legal).

**Historia / problema observado.** BL-IA08b: saber si el número que presenta el archivo es compatible con la edición candidata, sin falsos descartes
([especificación](especificacion-BL-IA08b.md), [inventario E4-0](inventario-E4-0-numeracion.md)). Comportamiento actual: `core/compatibilidad_numerica.py` (E4-1, fusionado en #1533), sin conectar al agente ni al matcher.

**Referencias y versión leída.**
- Kapowarr, commit `c191dda6617929c81292483a8cc07f631111dae2` (GPL-3.0): `backend/implementations/matching.py`, `backend/implementations/comicvine.py`, `backend/implementations/file_matching.py`.
- Mylar3, commit `cdc94a44425b6f3f9cdb9b6e5f9d88ae2fee3316` (GPL-3.0): `mylar/helpers.py` (`issuedigits`).
- Suwayomi: **no revisado** (su unidad es el capítulo; sin relación directa con la numeración editorial).

## Cómo lo resuelve cada una (lo verificado en código)

| Idea | Referencia | Qué hace |
|---|---|---|
| Cantidad de números como señal **blanda** | Kapowarr `select_best_volume_result_for_file` | Suma 1 si los archivos cubren exactamente `issue_count`; resta 1 si el número más alto de un archivo supera `issue_count`. **Nunca descarta** solo por la cantidad |
| Cota mínima en vez de cuenta exacta | Kapowarr, mismo método | Un rango como «3a-4b» «cubre **al menos** 2 números»: no se sabe cuántos hay entre medias, se razona con un límite inferior |
| Rangos como tuplas | Kapowarr `force_range` | Un número o un rango se tratan igual al comparar |
| «Volumen como número» | Kapowarr `match_volume_number` | Si la serie está marcada así, el «volumen» del archivo se contrasta con los números reales de la serie; si no, se compara con el volumen o su año. Es separar la **función** del número |
| Lista completa de números de la fuente | Kapowarr `comicvine.py` | Carga todos los números del volumen desde Comic Vine y los guarda con un valor numérico calculado (`calculated_issue_number`) para ordenar y buscar rangos |
| Clave de ordenación con sufijos | Mylar3 `issuedigits` | Entero × 1000 más la ordinal de letras para sufijos (`au`, `ai`, `inh`, `now`, `bey`, `mu`…); conversión con `int()` sin guarda |

## Supuestos que NO valen en ZascArr
- Kapowarr **decide** vinculando; aquí el sistema informa y la persona decide. Su puntuación blanda no se traslada como umbral automático.
- Su lista de números es «lo que Comic Vine tiene registrado», no la serie real: no acredita exhaustividad (ver inventario E4-0).
- Ninguna de las dos referencias declara una lista como exhaustiva ni trata la ausencia como descarte.

## Decisión por idea (adoptar / adaptar / mejorar / construir sobre lo propio / descartar)

| Idea | Resultado | Motivo y prueba |
|---|---|---|
| Cantidad solo como señal blanda, jamás descarte | **Adoptar** (ya está) | Coincide con E4-C4 y la tabla de decisión (`test_cantidad_igual_a_longitud_no_acredita_exhaustividad`) |
| Cota mínima / rangos como tuplas | **Adaptar** | Encaja con «extremos observados» sin continuidad; hay que decidir cómo representar rangos del archivo («1-3») en el comprobador (hoy: `numero_no_canonico` → indeterminada) |
| Separar la función del número («volumen como número») | **Adaptar** | Es la dimensión A del contrato y la dependencia de BL-INT7; ZascArr necesita además posición de lectura, año, total y parte del título |
| Lista completa de la fuente vía Comic Vine | **Adaptar, sin autorizar** | Es la petición extra de E4-2 (paginación de `/issues/`, cortesía de 1 s por petición y caché). Su exhaustividad real depende de Comic Vine |
| Clave de ordenación con letras de Mylar3 | **Descartar** | Frágil (ordinales de letras), sin guarda en la conversión; no hace falta para el comprobador, que trabaja con números canónicos |
| Comprobador propio con vocabulario cerrado y resultado estructurado | **Construir sobre lo propio / mejorar** | Ninguna referencia devuelve un veredicto trazable (fundamento, fuentes, cobertura); es lo que necesita el agente. Criterio: E4-C1…E4-C11 |

## Límites de esta ficha
- Lectura de dos referencias, a un commit concreto, sin ejecutarlas ni medirlas. «No encontrado» no prueba ausencia en otra versión.
- No se comprobó cómo cada una representa renumeraciones, especiales o números decimales en su base de datos.
- Siguientes pasos que requerirían autorización: E4-2 (peticiones reales), y revisar Kapowarr/Mylar3 en profundidad para especiales y renumeraciones si BL-INT7 lo pide.

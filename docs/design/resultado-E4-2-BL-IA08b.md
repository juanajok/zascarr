# Resultado del piloto E4-2 — numeración publicada por Comic Vine y Tebeosfera (BL-IA08b)

> **2026-12-15.** Solo cifras agregadas: las respuestas crudas están en local (`~/zascarr-g0b/cap-a/e4-2/`, 0600, ≤ 30 días) y **no entran en el repositorio** (CLAUDE.md §5.3; Tebeosfera tiene derecho sui generis).
> Solicitud: [`solicitud-E4-2-piloto-BL-IA08b.md`](solicitud-E4-2-piloto-BL-IA08b.md) (ejecutor dictaminado **apto** por SecOps). 0 € de IA; solo identificadores públicos; sin nombres de archivo ni rutas.

## 1. Ejecución

| Dato | Valor |
|---|---|
| Peticiones HTTP | **22 de 30** (Comic Vine 12 = 6 volúmenes × 2; Tebeosfera 10 = 1 por colección); sin reintentos, sin errores, sin parada por tope |
| Objetivos | 6 volúmenes de Comic Vine (2 AXIS y 4 de control) y 10 colecciones de Tebeosfera (2 Vértice, 2 AXIS, 4 de control, 2 «época») |
| Ajustes | las 4 fuentes estaban activas; no se tocó la base de datos ni la biblioteca |
| Limpieza | `/tmp/g0b3` borrado en la Pi y comprobado |

## 2. Comic Vine (6 volúmenes, de 2 a 77 números)

| Comprobación | Resultado |
|---|---|
| `cantidad` = total de la lista = longitud de la lista | **6 de 6** |
| `first_issue` = número menor de la lista y `last_issue` = mayor | **6 de 6** (1 a N en todos) |
| Duplicados o números no numéricos en la lista | **0** |
| Peticiones por serie | 2 (detalle + lista de ≤ 100 números) |

**Lectura.** En estos 6 volúmenes los extremos publicados coinciden con la lista y con la cantidad. **La muestra no acredita nada más:** son series modernas, de numeración simple, sin especiales, decimales, sufijos ni renumeraciones, y Comic Vine **no declara** que la lista sea exhaustiva (la consistencia es interna). No hay ninguna garantía de que `first_issue`/`last_issue` sean **límites editoriales** y no solo el menor y el mayor número que alguien registró.

## 3. Tebeosfera (10 colecciones, de 2 a 37 números)

| Comprobación | Resultado |
|---|---|
| Campo «Numeración» presente en la ficha | **3 de 10** (AXIS «1 a 3», Compendio «1 a 2» y la 3.ª época, que solo da el inicio «0») |
| Enlaces `/numeros/` propios de la colección (tras quitar enlaces de otras series) | **10 de 10** coinciden con el número declarado en la búsqueda |
| Las dos de Vértice (32 y 35 números) | sin campo «Numeración», pero con enlaces 1…32 y 1…35 |
| Peticiones por colección | 1 (la misma página trae la ficha y los enlaces) |

**Lectura.** La página de colección permite **contar y enumerar** los números, y el recuento cuadra con lo declarado, **pero**: hay que filtrar los enlaces ajenos (1–3 por página, de otras series), no hay un campo que diga «completa» y el parser actual (`_parse_collection`) solo recoge el campo «Numeración» (3 de 10). Como evidencia es de tipo **`parcial` o `exhaustiva` no declarada**, según la decisión del PO.

## 4. Respuestas a las preguntas del PO

1. **¿Los extremos publicados son extremos editoriales fiables?** En Comic Vine coinciden con la lista en 6 de 6, pero **no hay base para tratarlos como límites editoriales** (§2). En Tebeosfera el campo «Numeración» solo existe en 3 de 10 fichas. **Se mantienen como `EXTREMOS` observados con `limites_editoriales=False`; no descartan.**
2. **¿Alguna fuente permite acreditar exhaustividad?** **Ninguna la declara.** Tebeosfera ofrece la lista completa de enlaces que cuadra con su recuento en 10 de 10; Comic Vine, lista y cantidad coherentes en 6 de 6. Es consistencia, no declaración. **Propuesta (decide el PO):** una lista de Tebeosfera con recuento coincidente podría tratarse como `EXHAUSTIVA` solo para colecciones **cerradas** (con año de fin) y con un parser que filtre los enlaces propios; hasta entonces, `PARCIAL`.
3. **Especiales, decimales, sufijos y renumeraciones:** **no se observaron en esta muestra** (ninguna serie los traía); queda sin responder.
4. **Coste:** Comic Vine 2 por serie (3 si se pide el detalle de un número); Tebeosfera 1 por colección, cacheable con la ficha.

## 5. Límites

Muestra de 16 objetivos, series de un solo ámbito (X-Men en español y en inglés) y todas con numeración sencilla. **No hay conclusión sobre casos con numeración irregular.** El sistema de numeración (portada, acumulada, etapa) no se pudo comprobar.

## 6. Siguientes pasos (sin autorizar)

- Un piloto 2 con series de numeración irregular (especiales, decimales, renumeradas), con su propia autorización.
- Decidir si el recuento por enlaces de Tebeosfera se trata como exhaustivo en colecciones cerradas (decisión del PO) y programar el parser (con su especificación y pruebas).

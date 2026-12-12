# Especificación BL-INT2 — Reconocer la editorial aunque el nombre sea más corto que el del catálogo

> **Estado:** PROPUESTA, pendiente de aprobación del PO (SDD, CLAUDE.md §9). Sin código ni pruebas hasta entonces.
> **ID:** BL-INT2 es propuesto (continúa a BL-INT1); decide el PO.
> **Enmienda:** [especificacion-BL-INT1.md](especificacion-BL-INT1.md) §2 («Edición») y D4.
> **Datos:** todos los nombres de este documento son **sintéticos**; de la biblioteca real, solo cifras agregadas.

## 1. Problema

BL-INT1 reconoce la edición (rol `EDICION`) solo si el texto del paréntesis, normalizado, es **igual** al nombre
de un `Publisher` del catálogo (`core/interpretaciones.py::_edicion`). Los coleccionistas escriben la forma
corta: «(Panini)», «(Planeta)», «(DC)»; el catálogo guarda «Panini Comics», «Planeta DeAgostini», «DC Comics».

Caso medido en la Pi (solo contadores, 2026-12-11): una carpeta con «(Panini)» de 11 archivos salió `CANDIDATA`
en los 11 porque la edición **no se detectó**; la regla `EDICION_SIN_SERIE_PROPIA` quedó sin ejercer. Una segunda
carpeta española de 28 archivos tampoco pudo activarla. Hoy la regla de frenar una edición cuya serie es otra
casa **no se activa** con los nombres que escribe la gente.

Alcance: solo cómo `_edicion` decide que un paréntesis es una editorial. No cambia `decide()`, el parser,
la base de datos ni los veredictos; sigue siendo solo lectura.

## 2. Regla

Sea `g` el texto del paréntesis normalizado (`_norm`: minúsculas, sin tildes, solo `[a-z0-9 ]`) y `P` el conjunto de
nombres normalizados de `Publisher`.

- **R1 Exacta primero.** Si `g ∈ P`, es esa editorial (comportamiento de BL-INT1, sin cambios).
- **R2 Prefijo de palabras.** Si no hay exacta, `g` casa con `p ∈ P` cuando las **palabras** de `g` son las primeras
  palabras de `p` (`g` ≠ `p`). «panini» casa con «panini comics»; «plan» **no** casa con «planeta» (palabra
  incompleta); «comics» **no** casa con «panini comics» (no es prefijo).
- **R3 Sin ambigüedad.** Si por R2 casan **dos o más** editoriales distintas («marvel» con «marvel comics» y
  «marvel italia»), no se reconoce ninguna: se prefiere no frenar a frenar contra la casa equivocada.
- **R4 Mínimo.** `g` debe tener al menos 2 caracteres y alguna letra (un año «2005» o «1» no es editorial).
  Las siglas de 2 letras («dc») valen: es el caso de uso.
- **R5 Nombre canónico.** El fragmento `EDICION` guarda el nombre **del catálogo** (el `Publisher` encontrado),
  no el texto escrito. Motivo: `evaluar` compara `_norm(publisher_de(serie)) != _norm(edicion)`; con el texto corto
  («Panini» ≠ «Panini Comics») frenaría una serie de la misma casa por error.
- **R6 Orden de fuentes y origen.** Sin cambios: carpeta inmediata, carpetas superiores, nombre; dentro de cada
  texto, el último paréntesis primero. Se devuelve la primera coincidencia (exacta o por prefijo) en ese orden;
  una exacta en una fuente posterior **no** gana a un prefijo de una fuente anterior.
- **R7 Sin catálogo.** Sin `Publisher`, no se reconoce nada (D4 de BL-INT1, igual).
- **R8 Un solo sentido.** Solo «lo escrito es más corto que el catálogo». «(Panini Comics España)» contra
  «Panini Comics» **no** casa (decisión D2 abajo).

## 3. Lo que no cambia

`decide()`, `parse_comic_filename`, los veredictos, la precedencia, los textos de la persona y el informe agregado.
Una carpeta que antes daba `CANDIDATA` porque la edición no se detectaba puede pasar a `EDICION_SIN_SERIE_PROPIA`:
es el efecto buscado y se informa en el contador, no es regresión.

## 4. Criterios y pruebas (todas puras, sin BD)

| | Criterio | Prueba |
|---|---|---|
| C1 | Exacta sigue funcionando | `test_editorial_exacta_sin_cambios` |
| C2 | «(Panini)» casa con «Panini Comics» | `test_editorial_prefijo_de_palabras` |
| C3 | Palabra incompleta no casa («Plan» / «Planeta») | `test_editorial_palabra_incompleta_no_casa` |
| C4 | No prefijo no casa («Comics» / «Panini Comics») | `test_editorial_no_prefijo_no_casa` |
| C5 | Dos editoriales casan por prefijo → ninguna | `test_editorial_prefijo_ambiguo_no_se_reconoce` |
| C6 | Exacta gana al prefijo en el mismo texto («Marvel» con «Marvel» y «Marvel Comics») | `test_editorial_exacta_gana_al_prefijo` |
| C7 | Años y números no son editorial | `test_editorial_anio_no_es_editorial` |
| C8 | Sigla de 2 letras («DC») casa con «DC Comics» | `test_editorial_sigla_corta` |
| C9 | El fragmento lleva el nombre del catálogo | `test_editorial_fragmento_guarda_nombre_canonico` |
| C10 | Serie de la misma casa («Panini Comics») con «(Panini)» → `CANDIDATA`, no `EDICION_SIN_SERIE_PROPIA` | `test_editorial_corta_misma_casa_no_frena` |
| C11 | Serie de otra casa con «(Panini)» → `EDICION_SIN_SERIE_PROPIA` | `test_editorial_corta_otra_casa_frena` |
| C12 | Más larga que el catálogo no casa (R8) | `test_editorial_mas_larga_no_casa` |
| C13 | Origen y orden de fuentes (R6) | `test_editorial_orden_de_fuentes` |
| C14 | Banco sintético: 0 `CANDIDATA` equivocadas, con filas de forma corta añadidas | `test_banco_editorial_corta_cero_errores` |

C1, C6 y C13 caracterizan lo que ya hace BL-INT1; deben pasar antes y después.

## 5. Decisiones del PO

| | Decisión | Propuesta |
|---|---|---|
| D1 | ¿Prefijo de palabras (R2) o tabla de alias por editorial? | Prefijo: es dato del catálogo, sin lista fija ni mantenimiento |
| D2 | ¿Aceptar también lo escrito más largo que el catálogo (R8)? | No en esta historia; se mide antes |
| D3 | Ambigüedad (R3): ¿no reconocer o elegir la más corta? | No reconocer (prudente) |
| D4 | Siglas de 2 letras (R4) | Admitidas |

## 6. Riesgos de falsos positivos

- **Editoriales que comparten primer término** («Marvel Comics» y «Marvel Italia»; «Planeta DeAgostini» y «Planeta Cómic»):
  «(Marvel)» casa por prefijo con ambas, así que R3 no reconoce ninguna. Es prudente pero puede dejar sin frenar una
  edición real; se acepta (el coste es un informe menos, nunca un vínculo erróneo). Con una exacta («Marvel» existe
  como `Publisher`) manda R1.
- **Primer término genérico** («Edicion», «Grupo», «Nuevo»): casaría con una editorial real cuyo nombre empiece así si
  no hay otra homónima. Efecto: un veredicto `EDICION_SIN_SERIE_PROPIA` equivocado en el informe; la persona decide
  y nada se escribe. Se mide en §7 (contador de editoriales reconocidas por prefijo y revisión de cada una a mano).
- **Prefijo que coincide con una etiqueta que no es editorial** («(Especial)», «(Integral)»): solo casa si existe un
  `Publisher` cuyo nombre empiece por esa palabra; C7 y C14 cubren años y números, y el banco añade etiquetas de este tipo.
- **Misma casa con otro nombre largo** («Panini» en una serie de «Panini España»): R5 compara contra el nombre del
  catálogo de la **serie**; si difiere del `Publisher` reconocido se frena. Es el comportamiento de BL-INT1.

## 7. Cómo se medirá

1. **Banco sintético** (C14): se añaden filas con la forma corta de una editorial (series con editorial igual, otra
   casa, homónimas por prefijo). Criterio: 0 `CANDIDATA` equivocadas, y las reconocidas por prefijo se cuentan aparte.
2. **Las cuatro carpetas ya medidas** (solo contadores, con el mismo `zascarr-interpretar --carpeta … --detalle`, solo
   lectura, previa confirmación del operador por tanda): para cada una se compara el reparto de veredictos **antes**
   (guardado en la medición del 2026-12-11) y **después**. Esperado: la carpeta con «(Panini)» (11 archivos) pasa de
   11 `CANDIDATA` a `EDICION_SIN_SERIE_PROPIA` solo si la serie candidata tiene otra editorial en el catálogo, y
   sigue `CANDIDATA` si es «Panini Comics»; las demás (8, 13 y 6 archivos) y la carpeta española de 28 no cambian,
   salvo la que lleve una editorial en forma corta. Cualquier cambio fuera de ese patrón es fallo de la regla.
3. Informe: contadores por veredicto, nº de editoriales reconocidas por prefijo y nº de ambiguas (R3). Sin nombres,
   rutas ni títulos. Si algún contador es ≥ 1 ambigua, se anota la forma (sin nombre real) para decidir D3.

# Especificación BL-INT7b — Resolver qué representa cada número, con qué evidencia y qué incertidumbre queda

> **Estado: BORRADOR para revisión del PO. Solo documento:** sin código, sin pruebas, sin migraciones, sin tocar importador,
> matcher ni producción. Orden SDD (CLAUDE.md §9): `spec:` (esta PR) → `test:` en rojo → implementación mínima → `refactor:`.
> **Diseño avanzable; CIERRE retenido** (decisión del PO, 2026-12-15). **Arquitectura APROBADA y componente de resolución decidido** (§0, §1.1; resoluciones del PO del 2026-12-15). La **segunda medición diagnóstica** (2026-12-15, Pi, solo
> lectura, build `f8643cf6`, `numeracion.py` SHA-256 `e42ab767…`) ya está incorporada como **dato sin validación humana** (§13.1): fija
> el reparto de las clases C y E y obliga a un cambio de diseño (protecciones «revisables», §5.2 paso 2). Lo que sigue marcado
> **«PENDIENTE DE MEDICIÓN»** (§13) **no se cierra**: requiere adjudicación humana o una medición posterior.
> **Base de esta adjudicación:** `origin/main` = `5f77e01b`, fusión de BL-INT7a.2 (2026-12-21), que aporta el reconocimiento de `#1-12 USA` y `#1-5 USA`. La base original de la especificación fue `origin/main` = `f8643cf6` (2026-12-15). `core/numeracion.py` = `05ca5a6a` (BL-INT7a, PR 1538);
> `core/compatibilidad_numerica.py` y `especificacion-BL-IA08b.md` (E4-1) en `origin/main` (`8a04d2b4`).
> **Datos:** todos los nombres son **sintéticos** (`Zorvak`, `Quendel`, `Tavira`, `Olmeque`). De la biblioteca real solo se citan las
> cifras agregadas de la medición de 7a que aportó el PO (6004 archivos); ninguna serie, archivo ni ruta reales.
> **Adjudicación de los casos 84 y 85 (hoja privada, 2026-12-21):** incorporada como las funciones
> `numero_editorial`, `numero_edicion_original` y `rango_contenidos`, con el campo `ambito`; la composición
> efectiva del recopilatorio no se acredita. Se prueban con C7b-131…133 y equivalentes sintéticos (§6.5).
> **Relacionada:** [`especificacion-BL-INT7.md`](especificacion-BL-INT7.md) (7a), [`propuesta-numeraciones-alternativas.md`](propuesta-numeraciones-alternativas.md),
> [`propuesta-publicacion-contenido-lectura.md`](propuesta-publicacion-contenido-lectura.md), [`especificacion-BL-IA08b.md`](especificacion-BL-IA08b.md) (E4),
> [`benchmark-parsers-nombres-BL-INT7.md`](benchmark-parsers-nombres-BL-INT7.md), [`benchmark-INT7-fase2-lexer.md`](benchmark-INT7-fase2-lexer.md).

## 0. Qué es y qué no es

**Qué es.** La capa que, **sobre lo que 7a observa y conserva**, resuelve de forma **conjunta** qué representa cada expresión
numérica de un nombre (número editorial, volumen, parte, posición de lectura, rango, numeración alternativa, número propio de un
anual o especial, año…), con **la evidencia que respalda cada lectura** y **la incertidumbre que queda**. Su salida es
`{número, alternativas, incertidumbre}` más una explicación por candidato (por qué se elige o se descarta).

**Objetivo de 7b (del PO):** explicar *qué representa cada número, qué evidencia lo respalda y qué incertidumbre conserva*.
**Prioridad:** ganar información semántica **sin perder la capacidad de identificación que ya tiene ZascArr**. Sustituir el parser
actual **no** es objeto de esta historia: se decide **después** de medir la combinación (§9).

**Arquitectura APROBADA por el PO (2026-12-15, tras el benchmark semántico de 7b, PR 1548).** Fue hipótesis a contrastar; el benchmark la confirmó con la decisión de componente de §1.1. Forma aprobada:

`nombre + contexto → [parser actual] y [7a] → lecturas candidatas → reglas declarativas → resolución de conflictos → {principal, alternativas, descartadas} → resultado explicado → matcher / E4`

El diagrama de abajo la resume. Se rige por **seis condiciones** (§5.0), cada una con criterio y prueba. El parser actual aporta una **hipótesis**, nunca verdad automática (§5.1).

```
nombre + contexto (carpeta)
   ├─► parse_comic_filename (parser actual) ─► HIPÓTESIS adicional (nunca verdad automática, solo en transición)
   └─► observar_numeracion (BL-INT7a)       ─► expresiones con literal, posición, origen, función candidata, estado, regla
                       │
                       ▼
        resolución semántica 7b  (esta especificación)
                       │
                       ▼
        {número, alternativas, incertidumbre} + razones
                       │
          ┌────────────┴─────────────┐
          ▼                          ▼
   matcher (futuro, por decidir)   E4 / compatibilidad_numerica (BL-IA08b)
```

**Qué NO es** (límites duros, §10): no vincula, no crea publicaciones, no cambia `parse_comic_filename` ni sus consumidores, no
persiste nada, no mira la carpeta para inventar un número, no consulta fuentes externas, **no usa un modelo de lenguaje**, no
acredita la numeración editorial (enmienda I de 7a: una observación sintáctica no es confirmación editorial; 7b la **ordena**, no la
**acredita**), no muestra nada al coleccionista.

### 0.1 Aviso de nomenclatura (a resolver por el PO; **no se resuelve en silencio**)

La especificación de 7a (§7.2) usó **«7b»** para otra cosa: *«Entrega 7b (correcciones de campos vigentes, solo si el PO las aprueba
caso a caso)»*, es decir, cambiar `parse_comic_filename` para los defectos `S-07…S-27`. La orden del PO para esta historia define
**7b = capa semántica de resolución**. Son dos historias distintas. **Propuesta de esta especificación:** 7b = resolución semántica
(este documento); las correcciones del parser vigente pasan a llamarse **BL-INT7c** (nombre provisional, pendiente de que el PO lo
acepte), y **no** forman parte de 7b: 7b no cambia `parse_comic_filename` (R8, I-3). Si el PO prefiere otro reparto, cambia el nombre,
no el contrato. Hasta entonces, «7b» en este documento es siempre la capa semántica.

### 0.2 Dependencia: BL-INT7a.1 (historia aparte, spec en otra sesión)

Las lagunas de 7a que 7b **no corrige** —rangos con espacios y «al»; `v2`/`V2`/`v.2`; anual con año intercalado; `Special`/`Tomo`; prefijo
sin espacio; sufijos y decimales descartados; separador punto— van a **BL-INT7a.1**. 7b la referencia solo como **dependencia**: mientras no
se implemente, 7b recupera lo descartado como lectura revisable (Q-12) y **no** modifica `numeracion.py`. Los hallazgos H-01…H-10 de §14 se
derivan a esa historia. **La PR 1549 (spec de BL-INT7a.1)** incorpora sus propias decisiones (Q-1 aditivo, Q-8 «Tomo» se implementa en 7a.1…)
y las enmiendas **N** (rangos ambiguos) y **O** (URL `%20`): se **referencian, no se duplican aquí**. Los «Q-n» de 1549 son suyos y **no** los
de §15 de esta spec. La enmienda **M** (Anexo A) se redacta aquí por haberla resuelto el PO en 7b, y se implementa en 7a.1; su numeración
de criterios (C-73…) es provisional y debe **coordinarse con 1549** para evitar colisiones.

### 0.3 Línea prioritaria de 7b: resolución contextual por carpeta (PO, 2026-12-18)

Una **medición real de 7a.1** (anonimizada) mostró que el conflicto entre «título con cifra terminal» y «rango ambiguo» **no se resuelve
mirando un solo nombre**: 27 archivos vinculados de **una** carpeta con el patrón `Zorvak 99 - 01 … Zorvak 99 - 27` pasan, con 7a.1, a
`AMB-RANGO-DECRECIENTE` (Enmienda N) y pierden `numero_escrito`, aunque el parser vigente y 7a daban el número correcto (la segunda cifra); es
el **52,9 %** de las pérdidas de `numero_escrito` entre 7a y 7a.1. La **resolución contextual por carpeta** (regla `RS-TIT1`, §6.3) pasa a ser
**línea prioritaria**, siempre con las protecciones para **carpetas heterogéneas, sagas y órdenes personales de lectura**, coherente con la
independencia de evidencias (C7b-82…84) y con el principio de **no usar puntuaciones arbitrarias y abstenerse ante conflictos irresolubles**.

## 1. Benchmark (CLAUDE.md §13): solo las lagunas relevantes

No se repite lo hecho. ComicTagger **no se reabre** (decisión del PO; evaluación cerrada en `benchmark-INT7-fase2-lexer.md` §9).
El benchmark vigente ya dice (`benchmark-parsers-nombres-BL-INT7.md` §2.3, §3 bis.2): **ninguna referencia** conserva todas las
expresiones, registra descartes con motivo ni separa observación de función atribuida; **todas eligen *el* número**. Eso decide la
dirección («construir sobre lo propio»). Lo que **faltaba** para 7b y se completa aquí:

| # | Laguna del benchmark vigente | Qué se hizo | Resultado |
|---|---|---|---|
| L1 | Cómo **eligen entre candidatos** las referencias (el benchmark dijo «eligen uno» pero no *con qué criterio*) | Lectura estática de Kapowarr `c191dda66179` (el mismo commit del benchmark), `backend/base/file_extraction.py:271-315` y `:495-545` | Orden **fijo** de siete expresiones regulares (`issue_regex`…`issue_regex_7`), dentro de cada una «el último» (`sorted(..., reverse=True)`), una preferencia (`"part"` no primero) y **exclusión por solape de posición** con años, volumen y «especial» ya reclamados (`check_overlapping_pos`, `:521-526`). Sin lista de alternativas ni motivo. Si no hay número y no hay especial, **asume** tomo único (`SpecialVersion.TPB`, `:557-559`) |
| L2 | Cómo representar **dos lecturas en conflicto** sin elegir | Ya cubierto: GuessIt/Rebulk (`ConflictSolver`, `Match.span`) en el benchmark §3 ítem 8 | Sin cambios; se reutiliza esa decisión |
| L3 | Precedente propio de **varias lecturas** con fragmento y origen | `core/interpretaciones.py` (BL-INT1; `Origen`, `K_MAXIMO`, `MARGEN_EMPATE`) en `origin/main` | Se reutiliza el patrón y el `Origen`; **no** se reutilizan sus puntuaciones (7b no puntúa: §5.4) |
| L4 | Precedente propio de **ejecución comparativa sin efecto** | `cli/interpretar.py` (BL-INT1, «solo lectura, la salida son contadores»), `scripts/medicion/*` y `medicion-BL-INT4-2026-12-13.md` | Se reutiliza la **forma** (transacción de solo lectura que acaba en `ROLLBACK`, salida agregada) para el modo sombra (§9) |
| L5 | Mylar3 `possible_issuenumbers` / `mod_position`: criterio de desempate | **No revisado (NR).** Se anota; no bloquea porque L1 ya muestra el patrón dominante (orden fijo + solape de posición) | NR |

**Decisión por componente** (orden del PO: adoptar → adaptar → extender → construir → descartar; la parte insuficiente se nombra):

| # | Componente de 7b | Decisión | Qué se toma y qué es insuficiente |
|---|---|---|---|
| 1 | Lexer / fragmentos / expresiones | **Adoptar lo propio ya hecho** (7a: `Fragmento`, `Expresion`) | Ya existe y está fusionado; 7b **no** vuelve a trocear el nombre: consume `NumeracionObservada.expresiones` |
| 2 | Exclusión por solape (un tramo reclamado no vuelve a leerse como número) | **Adaptar** (Kapowarr `check_overlapping_pos`) | 7a ya lo aplica (`reclamado`). Insuficiente: se aplica **antes** de conocer las demás lecturas; 7b lo hace **conjuntamente** (§5.2) |
| 3 | Varias lecturas competidoras con intervalo y **resolución de conflictos** | **Adaptar el modelo de Rebulk y construir el componente mínimo propio** (§1.1; decidido por el PO, 2026-12-15) | Sin dependencia nueva en esta fase. El catálogo `RS-*` (§6) son **reglas declarativas** (identificador, condición, efecto) |
| 4 | Elegir **un** número «ganador» | **Descartar** (todas las referencias, L1) | Contradice R2/R7: 7b elige solo cuando una regla nombrada lo justifica; si no, **indeterminada** |
| 5 | «Sin número ⇒ asumir tomo único» (Kapowarr, L1) | **Descartar como regla; adoptar como alternativa nombrada** | Asumir no es evidencia; 7b lo ofrece como lectura candidata `tomo_unico` **sin atribuir** (§4.3) |
| 6 | Parser actual como fuente | **Construir sobre lo propio** | Entra como **hipótesis** de origen `parser_actual` (§5.1), no como verdad |
| 7 | Estados epistémicos | **Adoptar el vocabulario de 7a** (`Estado`: observación / hipótesis / sin atribuir) y **extender** con la **resolución** (§4.4) | Ninguna referencia lo tiene (benchmark §3 bis.2 #9) |
| 8 | Comparador numérico | **Adoptar lo propio** (E4: `core/compatibilidad_numerica.py`) | 7b no compara con fuentes; le da a E4 entradas con función y sistema (§8) |
| 9 | Numeraciones alternativas (portada/acumulada/etapa) | **Construir sobre lo propio** | Ninguna referencia (benchmark §2.1); se apoya en `propuesta-numeraciones-alternativas.md` |
| 10 | Modo sombra | **Adaptar lo propio** (L4) | §9 |

**Principio rector (PO):** adoptar, adaptar y extender **antes** de construir. La ventaja diferencial de ZascArr debe concentrarse en **tebeo español, coexistencia de numeraciones, conservación de la incertidumbre e identificación bibliográfica de ediciones**; lo genérico (motor de conflictos, lexer) se adquiere, no se construye, salvo que el benchmark lo desaconseje. Las filas 1, 2, 4, 5, 6 y 9 son decisiones de *contenido* (vocabulario, estados, alternativas).

### 1.1 Decisión de componente: resolución de conflictos (CERRADA por el PO, 2026-12-15)

**Decisión: ADAPTAR el modelo de Rebulk** (coincidencias con intervalo, relaciones entre coincidencias, reglas de conflicto) **y CONSTRUIR el componente mínimo propio de resolución. Ninguna dependencia nueva en esta fase.** Fuente: benchmark semántico de 7b, `docs/design/benchmark-INT7b-fase2-semantica.md` (PR 1548, rama `claude/benchmark-int7b-fase2-semantica-39f9d1`, `e01dbffa`); **esta redacción no ha leído ese documento** (aún no fusionado): la decisión y las adaptaciones por referencia proceden del aviso del PO y deben cotejarse con él antes del cierre.

| Referencia | Qué se **adapta** a 7b (la idea; no se copia código ni expresiones, CLAUDE.md §13) | Dónde |
|---|---|---|
| **Rebulk** | representación de coincidencias, intervalos, relaciones y reglas de conflicto | §4.1 `Lectura`, §5.0, §6 |
| **GuessIt** | resolución **contextual** de interpretaciones competidoras | §5.2 paso 6 |
| **Kapowarr** | solapamientos, rangos, exclusiones (ya leído, L1) | §5.2 pasos 2 y 4 |
| **Mylar3** | prefijos y marcadores de volumen | `RS-F3`, `RS-F4`, `RS-F1` |
| **ComicTagger** | formatos y «N de M» (sin reabrir la evaluación del lexer) | `RS-F2*` (§6.1) |
| **comicfn2dict** | trazabilidad hasta el texto original | `Lectura.inicio/fin`, R1 |
| **Kavita** | **referencia documental pendiente** (sin adaptación comprometida) | — |

**Alcance de «construir»:** solo lo que ninguna referencia resuelve (benchmark §3 bis.2 #3, #9): estados epistémicos, alternativas conservadas, abstención, numeraciones coexistentes, tebeo español. **Nada de framework genérico de reglas ni reproducción de Rebulk** (condición 6, §5.0). Ventaja diferencial: tebeo español, coexistencia de numeraciones, conservación de la incertidumbre, identificación bibliográfica de ediciones.

**Barrera legal:** no se copia código ni expresiones de ninguna referencia (CLAUDE.md §13); solo la idea. No se añade dependencia.

## 2. Problema, con lo medido en 7a

Medición de 7a (6004 archivos, solo lectura, agregados; aportada por el PO): **4948** iguales al parser actual (82 %), **484** sin
número en ambos, **520** solo con número en el parser actual, **9** solo en 7a, **43** con número distinto; **1419** (23,6 %) con
información adicional en 7a (397 volúmenes, 210 años, 85 entregas, 672 posiciones de lectura, 190 numeraciones secundarias, 93
números propios, 117 tipos, 42 rangos, 350 candidatos con letra sin atribuir, 5 numeraciones alternativas explícitas, 1565 cifras
protegidas o descartadas).

**Lectura (del PO, incorporada):** los 520 **no** son regresiones sin más: `numero_escrito` de 7a es una **vista parcial** de las
expresiones conservadas. «Vol 02», «Parte 1» o «Annual #01» conservan volumen, entrega, tipo y número propio **sin**
`numero_escrito`, mientras que el parser actual los convierte en `issue_number`. Es decir: 7a **separa** funciones, pero **nadie
decide aún** cuál es el número del archivo. Esa decisión conjunta es 7b.

**Defectos reproducibles de 7a** (§6; cada uno es hallazgo registrado, **no se corrige aquí**). Ejemplo: `Zorvak 164-169` →
rango sin `numero_escrito`, pero `Zorvak 164 - 169` → `numero_escrito` 169 y el primer extremo descartado: viola R4.

## 3. Entradas y salidas (contrato exacto)

Función **pura** `resolver_numeracion(nombre, *, carpeta=None, observada=None, parser=None) -> NumeracionResuelta`
(`core/numeracion_resuelta.py`, nuevo; sin BD, red, disco ni modelo de lenguaje; `dataclass(frozen=True)`, `from __future__ import annotations`).

**Entradas**

| Parámetro | Tipo | Obligatorio | Notas |
|---|---|---|---|
| `nombre` | `str` | sí | nombre de archivo; con o sin extensión (igual que 7a) |
| `carpeta` | `str \| None` | no | solo para **pistas** con `origen=carpeta` (P4/A6 de 7a): **nunca** rellena el número del archivo |
| `observada` | `NumeracionObservada \| None` | no | si falta, se obtiene de `observar_numeracion(nombre, carpeta=carpeta)`. Permite inyectar un lexer alternativo y probar con fixtures |
| `parser` | `ParsedComicName \| None` | no | si falta, se obtiene de `parse_comic_filename(nombre)`. La resolución **no modifica** ninguno de los dos |

**Salida `NumeracionResuelta`** (frozen, serializable a JSON con `a_dict()`; sin el nombre ni la carpeta, igual que 7a C-36)

| Campo | Contenido |
|---|---|
| `serie` | la de 7a/parser (7b no corrige la serie: §10.4) |
| `lecturas` | tupla completa de `Lectura` (§4.1): **todas** las expresiones de 7a **más** la hipótesis del parser actual (R1) |
| `principal` | `Lectura \| None`: el número editorial de la **publicación** (`ambito=publicacion`) elegido, **solo** si `resolucion` = `unica` o `preferida`; nunca una lectura de edición original ni un rango de contenidos |
| `alternativas` | tupla de `Lectura` de función **numérica** (número editorial, tomo único, numeración alternativa…) que **compiten** o **acompañan** al principal; **nunca** vacía si `resolucion` = `indeterminada` y hay candidatos |
| `descartadas` | tupla de `Lectura` con `decision=descartada` (derivada de `lecturas` y `razones`; cada una conserva evidencia y motivo, condición 3) |
| `resolucion` | `Resolucion` (§4.4): `unica` / `preferida` / `indeterminada` |
| `incertidumbres` | tupla de `Incertidumbre` (§4.5), vocabulario cerrado; vacía solo con `unica` |
| `razones` | tupla de `Razon` (§4.6): una por candidato **elegido o descartado** (R6) |

**Errores:** `ValueError` si `observada` no corresponde al `nombre` (los literales no coinciden con `nombre[inicio:fin]` para
`origen=nombre`); `TypeError` por tipos. **No hay otros errores:** cualquier nombre produce una resolución (a lo sumo
`indeterminada` con `sin_numero`).

**Entrada contextual de carpeta (PO, 2026-12-18).** Además de la función por nombre, `resolver_carpeta(nombres: Sequence[str], *, titulo_catalogo: str | None = None) -> tuple[NumeracionResuelta, ...]`
resuelve **los nombres hermanos de una carpeta** juntos (mismo orden de entrada y de salida). `titulo_catalogo` es opcional (título de la serie en el
catálogo, si lo hay). Es **pura**: solo recibe cadenas (nombres anonimizables); **la carpeta y sus nombres no salen hacia ningún proveedor de IA**
(ADR 0032: la carpeta nunca). Sin `nombres` de hermanos, equivale a `resolver_numeracion` por nombre.

**Datos que toca: ninguno persistente.** Sin migración, sin columna nueva, sin `metadata_`, sin ficheros, sin red. Ningún texto visible.

## 4. Modelo semántico

### 4.0 Cuatro niveles (PO, 2026-12-15; se mantienen en toda la especificación)

| Nivel | Qué es | Ejemplo (`Zorvak 3 de 12`) | Dónde vive |
|---|---|---|---|
| 1. **Expresión observada** | hay un `3` escrito, con su posición | `3` en [7, 8) | 7a (`Expresion`) |
| 2. **Función candidata** | el `3` *podría ser* el número editorial | `funcion=numero_editorial`, `estado=hipotesis` (= «**número candidato**», **confirmado por el PO**) | `Lectura.funcion` + `Lectura.estado` |
| 3. **Interpretación preferida** | la lectura mejor respaldada (`principal`) | `principal` = ese 3 si `resolucion` ∈ {`unica`, `preferida`} | `NumeracionResuelta.principal` |
| 4. **Identificación acreditada** | evidencia suficiente para identificar la entrega | **no existe en 7b** (I-1) | fuera: catálogo, fuente o decisión de la persona |

Una interpretación preferida **puede seguir siendo hipótesis**: elegirla como `principal` **no** la convierte en entrega confirmada para E4. Se
mantiene la prudencia de **D-7**: hasta validar los criterios de confirmación, **E4 recibe `DESCONOCIDA`**.

### 4.1 `Lectura`

Una **lectura** es *una* interpretación de *una* expresión (o de un grupo de expresiones, como un rango) con su evidencia.

| Campo | Contenido |
|---|---|
| `id` | ordinal estable dentro de la resolución (`L1`, `L2`…); orden = posición, luego función |
| `literal`, `inicio`, `fin`, `origen` | procedencia exacta (R1). Para `origen=parser_actual`: `inicio=fin=None` (el parser vigente no da posición) y `literal` = su `issue_number` |
| `fuente` | `observada` (7a) / `parser_actual` / `pista_carpeta` |
| `funcion` | valor de `Funcion` (§4.2) |
| `sistema` | `Sistema` (§4.3); `no_aplica` salvo para número editorial y numeraciones alternativas |
| `ambito` | `publicacion` / `edicion_original` / `recopilatorio` / `no_aplica` (§4.3 bis); separa la numeración de la edición española, la de la edición original y el rango de contenidos recopilados |
| `estado` | el `Estado` de 7a **sin promover** (observación / hipótesis / sin atribuir) |
| `evidencias` | tupla de `Evidencia` (§4.6): `(regla, tipo, a_favor/en_contra, fragmento)` |
| `detalle` | los datos propios (base, sufijo y unión, extremos del rango, parte/total…) tal cual los conserva 7a |

### 4.2 `Funcion` (R3; vocabulario cerrado)

| Función | Qué representa | Procede de (7a `funcion_candidata`) | Equivalente E4 (§8) |
|---|---|---|---|
| `numero_editorial` | número que identifica la **publicación** dentro de su serie y sistema; solo con `ambito=publicacion` | `numero_escrito` (+ `base`, `sufijo`, `decimal`) y `parser_actual` | `entrega` |
| `numero_propio` | número de un anual o especial (`Anual 2`), separado del de la serie | `numero_propio` + `tipo` | `entrega` **solo si** el ámbito es el del anual/especial; si no, `desconocida` |
| `volumen` | `Vol N`; su `ambito` indica la edición (`edicion_original` para «v2» de la serie original en un recopilatorio) | `volumen` | `volumen` |
| `parte` | división de una entrega: «1 de 2», «Parte 2» | `entrega` | `parte_titulo` |
| `posicion_lectura` | prefijo de posición personal | `posicion_lectura` | `posicion_lectura` |
| `rango` | `a`–`b` de una **publicación** agrupada; `ambito=publicacion` | `rango` | `desconocida` (§8.3) |
| `numero_edicion_original` | número de la **edición original** (p. ej., USA), no de la edición española; `ambito=edicion_original`; nunca principal editorial | `numero_escrito` con marcador de edición original o contexto de recopilatorio | `desconocida` para el catálogo español (D-7) |
| `rango_contenidos` | rango de números de la edición original que declara el **contenido recopilado** (p. ej., `#1-12 USA`); `ambito=recopilatorio`; no es número editorial ni acredita la composición | `rango` con marcador USA/edición original en un recopilatorio | `desconocida` (§8.3) |
| `numeracion_alternativa` | cifra secundaria con `sistema` candidato | `numeraciones_secundarias` + `numeracion_editorial_alternativa` | `entrega` en **otro sistema** (§8.2) |
| `anio` | año o fecha | `anio` | `anio` |
| `tomo` | «Tomo N» (enmienda M, Anexo A): puede ser publicación numerada, recopilatorio o volumen; **su presencia sola no determina cuál** | `tomo` (7a, tras la enmienda M) | `tomo` (con número) / `desconocida` (hasta resolver) |
| `tomo_unico` | **lectura candidata** de un archivo sin número (§4.3) | — (ausencia) | `tomo` |
| `descartada` | cifra que no es número (aniversario, resolución, token…) | `descartado` | — |
| `candidato` | cifra con función no atribuida (A5, pista de carpeta) | `candidato` | `desconocida` |

Atributos, no funciones: **sufijo** (letras tras el número: forma observada, **función sin atribuir**, V1 de 7a), **decimal**,
**ceros a la izquierda** (literal). Viajan en `detalle` de la lectura de `numero_editorial`.

### 4.3 `Sistema` de numeración (de `propuesta-numeraciones-alternativas.md` §2)

`portada`, `acumulada`, `de_etapa`, `desconocido`, `no_aplica`. Un número editorial **sin** palabra de sistema es `desconocido`,
**no** `portada` (no se supone). El sistema solo pasa de `desconocido` a otro valor por **regla de vocabulario cerrado** (hereda
`ALT-ACUMULADA`/`ALT-DE_ETAPA`/`ALT-DE_PORTADA` de 7a) y siempre como **hipótesis**, nunca como hecho. Mismo `numero_escrito` con
distinta secundaria **≠ copias** (J de 7a): 7b **no** produce ninguna relación entre dos nombres (la función es por nombre).

### 4.3 bis `Ambito` de edición (vocabulario cerrado; independiente de `Sistema`)

| Valor | Qué significa | Ejemplos |
|---|---|---|
| `publicacion` | numeración de la edición española/publicación catalogada | `Zorvak #2` |
| `edicion_original` | numeración de la edición original (p. ej., USA); no identifica la entrega española | `Zorvak [ZVv2 #2 USA]`, volumen `v2` de la serie original |
| `recopilatorio` | rango de contenidos que el recopilatorio declara haber reunido; no es número editorial | `Zorvak [ZVv2 #1-12 USA]` |
| `no_aplica` | funciones ajenas a una edición (año, posición, parte…) | `(1998)`, `051 -` |

`ambito` no se deduce de `sistema` ni al revés. Los marcadores `USA`/`edición original` y el contexto de
recopilatorio lo fijan; la ausencia de marcador **no** autoriza a suponer `publicacion` para una cifra que
procede de una edición original. Reglas: `RS-EDICION` y `RS-RANGO-CONT` (§6).

### 4.4 `Resolucion` (estados de la **resolución**, distintos de los `Estado` de cada lectura)

| Valor | Significa | Quién puede usarlo |
|---|---|---|
| `unica` | Hay **un** único conjunto coherente de lecturas | el matcher puede usar `principal` como pista; **nunca** como acreditación editorial |
| `preferida` | Hay varias lecturas coherentes y una **regla de desempate nombrada y medida** elige una; el resto va a `alternativas` | el matcher **debe** poder ver las alternativas; E4 **no** puede descartar usando solo `principal` (§8.4) |
| `indeterminada` | Hay lecturas incompatibles **sin** regla de desempate (R7), o no hay ninguna lectura numérica | nadie la reduce a un número; se conservan todas |

**Invariante I-1:** ningún valor de `Resolucion` equivale a «acreditado». No existe campo, estado ni texto de acreditación editorial
(hereda C-57 de 7a). **Invariante I-2:** `preferida` solo existe para reglas de desempate **aprobadas tras la medición** (§13); mientras
tanto la resolución solo puede ser `unica` o `indeterminada`.

### 4.5 `Incertidumbre` (vocabulario cerrado; qué queda sin saber)

| Valor | Cuándo |
|---|---|
| `numero_o_posicion` | un prefijo de posición compite con un número editorial posible |
| `numero_o_volumen` | un `Vol N` (o un número tras «Vol») podría ser el número del tomo |
| `rango_sin_extremo_individual` | hay rango y **ningún** extremo es número individual (R4) |
| `sufijo_sin_funcion` | hay sufijo cuya función no se atribuye |
| `sistema_desconocido` | hay más de una cifra numérica editorial posible y no se sabe el sistema |
| `discrepancia_con_parser_actual` | el parser actual y 7a no coinciden |
| `numero_propio_o_serie` | el número de un anual podría ser el de la serie (S-07…S-12) |
| `titulo_o_rango` | una cifra terminal del título podría ser parte del título o extremo de un rango (`RS-TIT1`) |
| `edicion_original_sin_numero_editorial` | hay numeración de la edición original (número o rango), pero no número editorial de la publicación española |
| `composicion_recopilatorio` | un rango declara contenidos de la edición original, pero no acredita la composición efectiva del recopilatorio |
| `sin_numero` | no hay ninguna lectura numérica |
| `solo_parser_actual` | la única lectura numérica procede del parser actual (sin respaldo de 7a) |

### 4.6 `Razon` y `Evidencia` (R6)

`Razon(lectura_id, decision, regla, motivo)`; `decision` ∈ {`elegida`, `alternativa`, `descartada`, `conservada`}; `motivo` ∈ vocabulario
cerrado (`unica_candidata`, `extremo_de_rango`, `es_volumen`, `es_posicion`, `es_anio`, `es_aniversario`, `es_numero_propio`,
`es_parte`, `otra_numeracion`, `parser_actual_sin_respaldo`, `desacuerdo_sin_regla`, `protegida`…). Cada `Razon` cita la regla (`RS-nn`,
§5) y el id de la lectura; **no** lleva texto libre del nombre (el literal ya está en la lectura). `Evidencia(regla, tipo, sentido,
fragmento)` con `sentido` ∈ {`a_favor`, `en_contra`}: por qué una lectura se sostiene o se debilita.

## 5. Resolución conjunta

### 5.0 Seis condiciones de la arquitectura (PO, 2026-12-15)

| # | Condición | Criterio | Prueba |
|---|---|---|---|
| 1 | **Sin volver a tokenizar:** 7b consume las expresiones observadas por 7a | el módulo no importa `fragmentar` ni recorre el nombre con expresiones regulares propias para localizar cifras; con `observada` inyectada y el lexer de 7a inutilizado, la resolución funciona | C7b-62 `test_resolucion_no_vuelve_a_tokenizar` |
| 2 | **Reglas declarativas identificables:** cada regla tiene identificador, condición y efecto | catálogo de `Regla(id, condicion, efecto)`; ids únicos; toda `Razon` cita un id del catálogo | C7b-63 `test_reglas_declarativas_con_identificador_condicion_y_efecto` |
| 3 | **Conservación de alternativas:** los descartes mantienen evidencia y motivo | cada lectura `descartada` conserva su `Evidencia` y su `motivo` del vocabulario cerrado | C7b-64 `test_descartes_conservan_evidencia_y_motivo` |
| 4 | **Determinismo:** el orden accidental de registro de reglas nunca decide | permutar el orden de **registro de las reglas** da la misma resolución; y, **metamórfica:** permutar el orden de **entrada de los candidatos** da resolución idéntica | C7b-65 `test_orden_de_registro_de_reglas_no_decide`; C7b-66 `test_metamorfica_permutar_candidatos_resolucion_identica` |
| 5 | **Sin puntuaciones arbitrarias:** precedencias semánticas explícitas y **abstención** ante conflictos irresolubles | no hay campo ni cálculo numérico de confianza; las precedencias son una tabla nombrada (firme > función estructural > desempate aprobado); un conflicto sin regla → `indeterminada` | C7b-67 `test_sin_puntuaciones_precedencias_explicitas_y_abstencion` |
| 6 | **Implementación mínima:** sin framework genérico de reglas ni reproducción de Rebulk | sin dependencia nueva (`pyproject.toml` intacto); sin importar `rebulk`/`guessit`; sin clase de motor genérico (solo la tabla de reglas y una función que la aplica); tamaño provisional ≤ **600** líneas (PO, 2026-12-22; antes 400, estimación anterior a las ampliaciones del contrato). Si vuelve a crecer, estudiar extraer la resolución de carpetas y el adaptador E4 | C7b-68 `test_implementacion_minima_sin_framework_ni_dependencia_nueva` |

### 5.0 bis Independencia de evidencias (PO, 2026-12-17; definición de «mismo fragmento» aprobada)

**Varias representaciones de un mismo fragmento del nombre nunca cuentan como evidencias independientes.** Ejemplo: en `Zorvak.02`, el
descarte original de 7a (`cifra-en-titulo`), el candidato `CAND-PUNTO` de BL-INT7a.1 y la hipótesis `PA-ISSUE` del parser actual son **tres
representaciones del mismo `02`**: forman **una sola** evidencia. Añadir representaciones de la misma evidencia **no aumenta su fuerza ni
cambia por sí solo la resolución**. Generaliza la condición 1 de Q-12 (coincidencia de ambos parsers).

- **Definición (APROBADA por el PO, 2026-12-17):** dos evidencias son **la misma** si sus lecturas se refieren a fragmentos del nombre que **se solapan** (`[inicio, fin)`;
  para `parser_actual`, sin posición: el fragmento que contiene su literal, o el único si es ambiguo, marcado `posicion_inferida`).
- **Fuerza** = número de **fragmentos independientes** (grupos disjuntos) que respaldan la lectura, nunca el número de representaciones.
- Invariante **I-8:** la resolución es función de los fragmentos independientes, no del recuento de lecturas.

| Id | Prueba | Qué comprueba |
|---|---|---|
| C7b-82 | `test_representaciones_del_mismo_fragmento_no_son_evidencias_independientes` | `Zorvak.02`: descarte 7a + `CAND-PUNTO` + parser actual = **1** evidencia |
| C7b-83 | `test_metamorfica_duplicar_la_representacion_no_cambia_el_resultado` | añadir una copia (otra representación del mismo fragmento) a las lecturas de entrada produce **resolución idéntica** (`resolucion`, `principal`, `alternativas`, `incertidumbres`) |
| C7b-84 | `test_fuerza_cuenta_fragmentos_independientes` | dos fragmentos disjuntos respaldan más que tres representaciones de uno |

**Total declarado y `parte` de D11 (PO, 2026-12-17; resolución de la 1549).** 7a.1 **conserva** la `entrega` de D11; 7b interpreta su total
como **«total declarado»**: **no** prueba que exista una entrega ni exhaustividad y **no** genera una segunda evidencia independiente (el total
y el ordinal son la misma expresión textual: una sola fuerza, I-8). El `parte` interno de D11 es **estructura sintáctica**: 7b **no** lo
interpreta como fragmento de una publicación salvo marcador explícito (`Parte N`, `RS-F2b`). Pruebas: C7b-87, C7b-90, C7b-91, C7b-92.

### 5.1 Hipótesis del parser actual

Se añade **una** lectura `fuente=parser_actual`, `funcion=numero_editorial`, `estado=hipotesis`, `regla=PA-ISSUE`, con
`literal = issue_number` (normalizado, como hoy; el literal escrito **no** existe en el parser) **solo si** `issue_number != ""`.
Además, si el parser marca `is_annual`, `is_special` o `is_pack`, esos flags viajan en `detalle` (no crean lecturas nuevas). **La
hipótesis del parser nunca es verdad automática** (orden del PO): compite con las de 7a y su peso lo fija §5.3, no su origen.

### 5.2 Procedimiento (determinista, sin puntuación numérica)

Se aplica en este orden; cada paso deja `Razon`:

1. **Reunir.** `lecturas` = todas las expresiones de 7a (cada una con su función candidata) + hipótesis del parser (R1). Ninguna
   se borra: las que no llegan al resultado quedan en `lecturas` y en `razones` como `descartada`/`conservada`.
2. **Proteger, distinguiendo firmes de revisables** (cambio tras la 2.ª medición, §13.1). **Protecciones firmes** `RS-P*`: año,
   aniversario, resolución, páginas y token con `+` (`P1`, `P2`, `P3`, `P7a`): **no** pueden volver a ser número editorial; una lectura
   del parser actual que coincida con una cifra así pasa a `descartada` con motivo (`es_anio`…). **Protecciones revisables** `RS-V*`: los
   descartes de 7a por **inferencia de forma** (`cifra-en-titulo`, `cifra-pegada-a-letra`, `cifra-letra-en-titulo`,
   `decimal-sin-almohadilla`, `etiqueta-con-cifra`) son **hipótesis revisables, no veredictos**: la lectura queda `funcion=descartada`
   con `revisable=True`, y si la cifra coincide con la del parser actual, **vuelve a la competencia como alternativa** (`cifra_revisable`),
   nunca como principal salvo regla `RS-D*` aprobada. **Tres condiciones del PO (2026-12-15):** (1) que ambos parsers coincidan en una misma
   cifra cuenta como **una sola evidencia textual** (no se suman: `Evidencia` de ambas fuentes se funden en una con `fuentes=(7a, parser)`);
   (2) recuperar una cifra descartada **no la promueve** automáticamente a principal: solo la deja competir como alternativa;
   (3) las protecciones **firmes** (año, aniversario, resolución, páginas, `X+66`) **prevalecen** sobre cualquier coincidencia con el parser
   antiguo.
3. **Separar funciones y ámbito (estructural, R3).** Una cifra con función `volumen`, `parte`, `posicion_lectura` o `numero_propio` **no**
   es candidata a `numero_editorial` por el mero hecho de ser la única cifra: se conserva con su función. Una cifra o rango marcado
   `USA`/edición original recibe `ambito=edicion_original` o `recopilatorio` y **no** compite como `numero_editorial` de la edición
   española. (Esto explica la mayor parte de los 520: «Vol 02», «Parte 1», «Annual #01».)
4. **Rangos (R4).** Una lectura `rango` o `rango_contenidos` **no** genera lecturas individuales de ninguno de sus extremos. Los extremos son
   `detalle` del rango. Una lectura numérica individual **solo** puede coexistir con el rango si procede de una expresión **distinta**
   y no solapada. Consecuencia: ninguna regla puede «ascender» un extremo a `numero_editorial`; en un recopilatorio, `#1-12 USA` es
   `rango_contenidos` (`ambito=recopilatorio`), no una entrega ni un rango editorial.
5. **Anuales y especiales (R5).** Si hay `tipo` anual/especial con `numero_propio`, ese número es **propio** (`numero_propio`) y
   **no** compite con el número de la serie. Si además hay un número editorial de serie (`#12 Anual 2`), ambos se conservan por
   separado. Un anual sin número propio (`Annual` sin cifra) **no** inventa uno. La palabra de tipo que forma parte del título
   (`Special Forces #3`) no activa R5 (hereda C-50 de 7a).
6. **Competencia entre candidatos a número editorial.** Los candidatos son: lecturas `numero_editorial` con `ambito=publicacion` de 7a, la del parser actual y,
   si no hay ninguna, `tomo_unico` (sin atribuir). Las lecturas de `edicion_original`, `rango_contenidos`, `volumen`, `parte`,
   `numero_propio` o `posicion_lectura` **no** son candidatas a `principal` editorial; se conservan como alternativas o
   descartadas. Se evalúan **conjuntamente** (R2) con la matriz de §5.3. Si queda **uno** → `unica`; si hay conflicto sin regla
   aprobada → `indeterminada` (R7).
7. **Incertidumbres y razones.** Se rellenan según §4.5 y §4.6.

### 5.3 Matriz de comparación 7a ↔ parser actual (qué ocurre en cada clase de la medición)

Las **clases** son las de la medición de 7a (4948 / 484 / 520 / 9 / 43). Lo que hace 7b en cada una **es el diseño**; **cuántas veces
ocurre cada subcaso y qué regla de desempate corresponde NO se cierra** (§13).

| Clase | Situación | Resolución diseñada (estructural) | Estado del diseño |
|---|---|---|---|
| **A. Iguales** (el mismo número) | 7a `numero_escrito` = parser | `unica`; ambas lecturas se conservan; `RS-C1` «dos observadores coinciden» = **una sola evidencia textual** (no se suman ni se tratan como acreditación) | cerrado |
| **B. Sin número en ambos** | ninguna lectura numérica | `indeterminada`, `sin_numero`; alternativa `tomo_unico` **sin atribuir** | cerrado (la frecuencia de cada subcausa: pendiente) |
| **C. Solo parser** (520) | el parser da número y 7a no tiene `numero_escrito` | **C1 — otra función:** la cifra del parser coincide con una lectura de 7a de otra función (volumen, parte, número propio): la del parser pasa a **alternativa** `parser_actual_sin_respaldo` (`es_volumen`/`es_parte`/`es_numero_propio`); `indeterminada` con `numero_o_volumen`/`numero_propio_o_serie`; el número no se descarta. **C2a — descartada:** 7a la **descartó** (`cifra-en-titulo`, `cifra-pegada-a-letra`, `cifra-letra-en-titulo`…): lectura revisable; si coincide con el parser, **compite como alternativa** `cifra_revisable` (§5.2 paso 2), nunca principal automático. **C2b — candidato:** 7a la dejó como `candidato` **sin atribuir** (no descartada): alternativa `solo_parser_actual`. **C2c — perdida:** ninguna expresión de 7a la contiene: alternativa `solo_parser_actual`. **C-año:** el parser tomó un año como número: la **protección firme prevalece** (`es_anio`), no compite. **C3 — rango:** 7a la conserva como rango → `RS-R4` | **forma cerrada. Reparto medido, exclusivo (§13.1, sin validación humana):** C2a **316**, C1 = 90 (número propio) + 31 (volumen) + 11 (entrega) = 132, C2b **36**, C2c 22, C-año 14, C3 **0** exclusivos (1 solape con rango). **C2a y C2b se mantienen separados** (su suma aritmética 352 no es una categoría). **Reglas de preferencia: PENDIENTE** |
| **D. Solo 7a** (9) | 7a tiene `numero_escrito`, el parser no | `unica` con `principal` de 7a, incertidumbre `discrepancia_con_parser_actual` | forma cerrada; número de casos: 9 (dato de 7a) |
| **E. Distintos** (43) | ambos dan número y difieren | `indeterminada` con **ambos** como alternativas, salvo regla aprobada | **Origen medido:** los 43 los produce **la regla `D3-SUELTO`** (§13.1, H-07). Qué regla de desempate, si alguna, corresponde: **PENDIENTE** (necesita adjudicación) |

**Principio de no pérdida (I-4):** el `issue_number` del parser actual aparece **siempre** en `lecturas` y, si es numérico, en
`principal` o en `alternativas` (o en `descartada` solo con motivo estructural `RS-P*`). Es la garantía de «no perder la capacidad
de identificación» en la salida de 7b; el modo sombra (§9) la **mide** en datos reales.

### 5.4 Qué NO hace la resolución

- **No puntúa** ni usa pesos numéricos: hay reglas con nombre y motivo, o `indeterminada`. (Un puntaje esconde por qué; R6 exige razón.)
- **No desempata por posición, por ceros ni por «ser el último»** salvo regla medida (§13). Los ceros a la izquierda y el orden no son prueba (heredado de 7a §5.2).
- **No usa la carpeta** para fijar un número del archivo (P4): `candidato` con `origen=carpeta`, sin atribuir.

## 6. Reglas de resolución (catálogo; cada una con caso sintético)

Las `RS-nn` son las reglas **estructurales cerradas** (no dependen de la medición). Las de desempate (`RS-D*`) están **reservadas**
y **sin contenido** hasta §13.

| Regla | Qué decide | Caso sintético | Resultado |
|---|---|---|---|
| `RS-P1` | año/aniversario/resolución protegidos no son número editorial | `Zorvak 30 Aniversario #5` | principal 5; «30» `descartada` `es_aniversario` |
| `RS-F1` | `Vol N` es volumen, no número editorial | `Zorvak Vol 02` (el parser dice 2) | `indeterminada`: alternativas = volumen 2 (7a) + número 2 (parser, `es_volumen`); incertidumbre `numero_o_volumen`, `solo_parser_actual` |
| `RS-F2` | **sustituida** por `RS-F2a…f` (§6.1) | — | «Parte N» sigue siendo parte: ver `RS-F2b` |
| `RS-F3` | prefijo con separador es **posición hipótesis**; no compite si hay número editorial con `#` | `051 - Zorvak #34` | principal 34; posición 51 (hipótesis) conservada |
| `RS-F4` | prefijo sin otro número editorial: no se promueve | `051 - Zorvak` | `indeterminada` `sin_numero`; `candidato` 51; incertidumbre `numero_o_posicion` |
| `RS-EDICION` | marcador `USA`/edición original o volumen de la serie original en un recopilatorio fija `ambito=edicion_original`; no es número editorial español | `Zorvak [ZVv2 #2 USA]`; `Zorvak [ZVv2 #1-12 USA]` (el `v2`) | número/rango original conservado; `ambito=edicion_original`; **sin** `principal` editorial; incertidumbre `edicion_original_sin_numero_editorial` |
| `RS-RANGO-CONT` | rango marcado `USA`/edición original en un recopilatorio declara **contenidos recopilados** | `Zorvak [ZVv2 #1-12 USA]`; `Quendel [QK #1-5 USA]` | `funcion=rango_contenidos`, `ambito=recopilatorio`; `resolucion=indeterminada`; **sin** `principal`; incertidumbres `edicion_original_sin_numero_editorial` y `composicion_recopilatorio`; no acredita la composición |
| `RS-R4` | un extremo de rango no es número individual | `Zorvak 164 - 169`, `Zorvak 164-169` | **ambas** formas: rango (164, 169), **sin** principal; `rango_sin_extremo_individual`; si el rango es de contenidos originales se aplica `RS-RANGO-CONT` |
| `RS-R5a` | anual/especial con número propio | `Zorvak #12 Annual 2` | principal 12 (serie); propio 2 (anual); ninguno sustituye al otro |
| `RS-R5b` | anual sin número de serie | `Zorvak Annual 2` | número propio 2; **sin** principal de serie; `numero_propio_o_serie` |
| `RS-S1` | sufijo: forma conservada, función sin atribuir | `Zorvak #34B` | principal `34B` (literal), `sufijo_sin_funcion`; **no** se funde con `34` |
| `RS-S2` | rango con sufijo final (entrega partida) | `Zorvak #049-051a` | rango; `sufijo_fin` sin atribuir; **no** genera 49, 50, 51 |
| `RS-N1` | doble numeración editorial | `Zorvak #03 (acumulado 122)` | principal `03` (`sistema` desconocido); alternativa 122 `numeracion_alternativa` hipótesis `acumulada`; `sistema_desconocido` |
| `RS-N2` | mismo número, distinta secundaria: **no** copias | `Zorvak #03 (99)` y `Zorvak #03 (122)` | dos resoluciones independientes; ninguna menciona la otra |
| `RS-N3` | decimal | `Zorvak #12.5` | principal `12.5` (base 12, decimal sin atribuir); no se funde con 12 ni con 13 |
| `RS-A1` | «Año N» argumental no es año calendario ni número | `Zorvak #03 Año 2` | principal 03; «2» **sin atribuir** (hoy 7a lo descarta `cifra-en-titulo`; 7b lo conserva como `candidato` con `incertidumbre`: diseño en §13, **PENDIENTE DE MEDICIÓN** si se promueve) |
| `RS-T1` | sin ninguna lectura numérica | `Zorvak Quendel` | `indeterminada`, `sin_numero`; alternativa `tomo_unico` sin atribuir |
| `RS-C1` | coincidencia con el parser actual | `Zorvak #34` | `unica`; **una** evidencia textual con ambas fuentes; no se suma ni se trata como acreditación (condición 1 de Q-12) |
| `RS-V1` | descarte por forma recuperable | `Zorvak.02` | lectura `descartada` revisable; la cifra del parser compite como alternativa `cifra_revisable`; **no** principal (condición 2) |
| `RS-TOMO` | «Tomo N» (enmienda M) | `Zorvak Tomo 3`; `Zorvak Tomo 3 de 5` | función candidata propia `tomo`; `posibles` = {publicación numerada, recopilatorio, volumen}; **no** es `numero_editorial` ni `volumen` por sí sola. **Precedencia:** `RS-TOMO` **prevalece sobre** la interpretación genérica de «N de M» sin marcador (`RS-F2a…g`): con `Tomo 3 de 5` **no** se aplica `RS-F2a` (no hay «número candidato 3 + total 5») sino «Tomo candidato 3 de un total declarado de 5» |
| `RS-ANIO-N` | una cifra suelta pegada a un año del título no se elige si el parser vigente no la lee como número (PO, 2026-12-22; §12.8) | `061.- Zorvak_2001_07(Quendel)` | `indeterminada`; `candidato` 07 sin atribuir en `alternativas`; año descartado; `numero_o_posicion`, `sin_numero` |
| `RS-D*` | desempates (posición vs editorial, 7a vs parser) | — | **reservadas; PENDIENTE DE MEDICIÓN** |

### 6.1 «N de M» (PO, 2026-12-15): reglas por marcador y expresiones competidoras

**Principio:** se **separa** el reconocimiento de la *estructura ordinal* («N de M» / «N of M» = ordinal N + total declarado M) de la
*atribución de su función* (número, parte, volumen, ordinal secundario). Lo primero lo observa 7a (`entrega`, `D11-N-DE-M`); lo segundo lo decide
la regla según el **marcador** que acompaña y las **expresiones competidoras**. **El total declarado NO prueba que exista una entrega ni
exhaustividad** (coherencia con BL-IA08/E4: la `cantidad` sola jamás descarta, E4-C4). El total viaja como `total_declarado`, **nunca** como
`Evidencia` exhaustiva. «Número candidato» = lectura `numero_editorial` con estado `hipotesis` (no `observacion`).

| Regla | Marcador / condición | Caso sintético | Interpretación preferida |
|---|---|---|---|
| `RS-F2a` | sin marcador | `Zorvak 3 de 12`; `Zorvak 3 of 12` | número **candidato** 3 + total declarado 12 |
| `RS-F2b` | `Parte N` | `Zorvak Parte 3 de 12` | **parte** 3 de 12 (sin número editorial) |
| `RS-F2c` | `#N` explícito + «de M» | `Zorvak #3 de 12` | número editorial **explícito** 3 + total 12 |
| `RS-F2d` | `Vol N de M` | `Zorvak Vol 3 de 12` | **volumen** 3 de 12 |
| `RS-F2e` | «(N de M)» tras número editorial explícito | `Zorvak #45 (3 de 12)` | número editorial 45 + **ordinal secundario pendiente de atribución** |
| `RS-F2f` | número editorial explícito + `Parte N de M` | `Zorvak #45 - Parte 3 de 12` | número editorial 45 + parte 3 de 12 |
| `RS-F2g` | «N de M» competidor de otra expresión | `Zorvak 3 de 12 - Parte 2` | número candidato 3 + total 12 + parte 2 |

**Corpus:** se mantienen las expectativas **C-004** (`… Hexel Dravia 1 de 4` → número 1, total 4), **C-009** (`Serie 3 de 12` → número 3, total 12) y
**C-012** (`Serie 3 of 12`, ídem) de `especificacion-corpus-regresion-parser.md`. Con esto C-009 y C-012 dejan de ser «ILEGIBLE con alternativas
12 y 3» del piloto BL-INT1. Las interpretaciones son **sintácticas**: la identificación bibliográfica sigue requiriendo evidencia (I-1).

### 6.2 Casos del PO (interpretación sintáctica; la identificación bibliográfica seguirá requiriendo evidencia)

| Regla | Caso sintético | Resolución |
|---|---|---|
| `RS-TOMO` | `Zorvak Tomo N` | función candidata propia `tomo` (puede ser publicación numerada; enmienda M) |
| `RS-S3` | `Zorvak 38b` (sin `#`) | **candidato íntegro** `38b`: base 38 + sufijo `b`, significado pendiente; no se descarta como título |
| `RS-N4` | `Zorvak 22.1` (sin `#`) | **candidato decimal literal** `22.1`; **nunca** `22` ni `221` |
| `RS-T2` | `Zorvak.02` | `02` admitido como **candidato numérico terminal**; se protegen títulos con cifras y extensiones técnicas |
| `RS-A2` | `Zorvak Año 2 #25 - Anual` | `25` número explícito; «Año 2» **expresión independiente**; «Anual» tipo sugerido; **sin atribuir** automáticamente el 25 a la serie regular ni al anual (`numero_propio_o_serie`) |

**Dependencia:** hoy 7a **descarta** `38b`, `22.1` y `Zorvak.02` (hallazgos H-02, H-08, H-09). Hasta que **BL-INT7a.1** los reconozca, 7b los
**recupera como lectura revisable** (Q-12, condiciones 1–3); no corrige 7a. Las reglas `RS-S3`, `RS-N4` y `RS-T2` leen lo que 7a emita en
cualquiera de los dos casos (reconocido o revisable).

### 6.3 `RS-TIT1`: cifra terminal del título frente a rango ambiguo (resolución contextual por carpeta)

**Conflicto.** Una expresión `[Título] N - M` admite a la vez la lectura **A** «`[Título N]` - `[Número M]`» y la lectura **B** «`[Título]` + rango
ambiguo `N - M`». 7a.1 conserva B como `AMB-RANGO-DECRECIENTE` (rango decreciente, Enmienda N) y 7a/parser vigente dan A. 7b **conserva ambas
lecturas** y las contrasta con cinco evidencias; **ningún nombre aislado decide**.

| # | Evidencia | A (título con cifra + número) | B (rango) | Si falta |
|---|---|---|---|---|
| 1 | **Título reconocido** (la `serie` del parser incluye `N`) | a favor | — | neutral (y **no** independiente del parser: misma representación, §5.0 bis) |
| 2 | **Título de la serie en el catálogo**, si está disponible | a favor si existe un título con la cifra | a favor si existe el título sin cifra y **no** el titulado con cifra | **neutral; su ausencia nunca es evidencia en contra** |
| 3 | **Repetición de la cifra fija** `N` en los nombres hermanos | a favor | en contra | neutral |
| 4 | **Variación de la segunda cifra** `M`: correlativa (valores distintos, en secuencia) frente a constante | correlativa → a favor | extremos distintos cada vez (también `N` varía) → a favor | neutral |
| 5 | **Marcadores editoriales explícitos** (`#M`, `n.º M`, `Vol`, `Parte`, marcador de rango `a`/`al`) | `#M` / `n.º` tras el guion → a favor | marcador de rango explícito → a favor | neutral |

**Cifra fija repetida frente a otra que varía de forma correlativa = pista contextual fuerte** (evidencias 3 y 4 forman **una sola** evidencia
«patrón de la carpeta», no dos: observan los mismos nombres; y **no** suma fuerza por tener más hermanos: una vez superado el umbral cuenta una
vez, §5.0 bis e I-8). 

**Regla (declarativa: id `RS-TIT1`).**
- **Condición:** un nombre con ambas lecturas (A y B) **y** `resolver_carpeta` con hermanos de la misma carpeta.
- **Efecto:** `preferida` A solo si el **patrón de la carpeta** (3∧4) **o** la evidencia 2 respaldan A **y no hay** evidencia fuerte en contra
  (evidencia 5 hacia B, o hermanos con extremos distintos). Si hay evidencias fuertes opuestas → **abstención** (`indeterminada`, ambas lecturas
  conservadas, incertidumbre nueva `titulo_o_rango`). Sin hermanos ni catálogo → `indeterminada`.
- **Precedencia:** firme > estructural > `RS-TIT1`. Una **protección firme** (año, aniversario…) nunca se anula por esta regla. `RS-TOMO` y `RS-F2*`
  (`N de M`) no se ven afectadas.
- **Sin puntuaciones:** ni «puntos» ni umbral de confianza; solo **umbrales discretos**.
- **Umbrales discretos (PO, 2026-12-18; APROBADOS como PROVISIONALES hasta medirlos, PM-10):** el **grupo comparable** son los nombres
  hermanos de la misma carpeta con la misma forma `[título] N - M`. `A` se prefiere solo si **todas** se cumplen:
  (1) **≥ 4 archivos distintos** en el grupo y **≥ 4 valores diferentes** de la segunda cifra;
  (2) **unanimidad** del título normalizado y de la primera cifra `N` dentro del grupo;
  (3) **≥ 3 números consecutivos** entre los valores de la segunda cifra (la continuidad se evalúa **sobre el valor numérico**, así que cruzar `99 → 100` no rompe la secuencia ni se confunde con un rango);
  (4) **las copias no refuerzan:** nombres idénticos o archivos con el mismo contenido cuentan **una vez** (§5.0 bis, I-8);
  (5) **abstención ante contradicciones** (hermanos con extremos distintos o marcador de rango explícito) → `indeterminada`;
  (6) **E4 recibe `DESCONOCIDA`** (D-7), y la lectura sigue siendo hipótesis (I-1).
  Si no se cumplen, el resultado es `indeterminada` con ambas lecturas conservadas. Son umbrales de partida, no de producción: no se endurecen ni se relajan sin medición.
- **Sin excepciones por título concreto:** la regla no conoce ningún título, serie ni lista; solo la **forma** (`[palabras de título] N - M`).

**Resultados sintéticos** (nombres siempre sintéticos; **«actual conocido»** = comportamiento verificado en `main` `ac7e1a2f`, 2026-12-18;
**«deseado aprobado»** = resultado aprobado por el PO el 2026-12-18 con los umbrales provisionales de arriba; su aplicación sigue condicionada a la adjudicación de la muestra de 92 y a la medición PM-10, y **no hay implementación**):

| Caso | Actual conocido (parser / 7a / 7a.1) | Deseado aprobado |
|---|---|---|
| `Zorvak 99 - 04` (nombre solo) | parser: serie `Zorvak 99`, número `4`; 7a.1: dos candidatos `AMB-RANGO-DECRECIENTE`, sin `numero_escrito` | **`indeterminada`**: A (título «Zorvak 99» + número 04) y B (rango decreciente) conservadas; `titulo_o_rango` |
| `Zorvak 99 - 01 … Zorvak 99 - 27` (27 hermanos, una carpeta) | parser: serie `Zorvak 99`, número 1…27; 7a.1: `AMB-RANGO-DECRECIENTE` en todos | **`preferida` A** para cada uno: título «Zorvak 99», número 01…27 (patrón: `99` fijo, segunda cifra correlativa; cumple los umbrales: 27 archivos, 27 valores, 27 consecutivos), hipótesis, **no** acreditada (I-1); E4 recibe `DESCONOCIDA` (D-7) |
| `Zorvak 99 - 99` | parser: serie `Zorvak 99`, número `99`; 7a/7a.1: `numero_escrito` 99 | **número 99** (observación estructural; `RS-TIT1` no se activa: no hay ambigüedad de orden) |
| `Zorvak 99 - 100` | parser: serie `Zorvak 99`, número `100`; 7a.1: rango `99–100` | **`indeterminada`**: rango 99–100 (B) y título + número 100 (A) conservados; el `100` del parser queda en `alternativas` (I-4). Con patrón de carpeta que cumple los umbrales (p. ej. `Zorvak 99 - 097…101`, que cruza 99 → 100) → `preferida` A para todos, sin leer rango |

**Pruebas negativas** (la regla **no** convierte un rango auténtico en título de serie):
- carpeta con **rangos de extremos distintos** cada vez (`Zorvak 01 - 05`, `Zorvak 06 - 10`, `Zorvak 11 - 15`…): la cifra «fija» no existe → B;
- **carpetas heterogéneas** (títulos distintos con cifras terminales, p. ej. `Quendel 3 - 01`, `Tavira 7 - 02`): sin patrón común → `indeterminada`;
- **sagas** (la cifra fija es número de saga y la segunda cifra **no** es correlativa o se repite: `Zorvak 99 - 04`, `Zorvak 99 - 04`): sin correlación → no se activa;
- **órdenes personales de lectura** (prefijo de posición `051 - Zorvak #12`): la cifra fija debe ir **tras palabra de título**, no como prefijo de posición → `RS-F3`/`RS-F4`, no `RS-TIT1`;
- **pocos hermanos** (menos de 4 archivos o de 4 valores, o menos de 3 consecutivos), **copias** que no suman, o **hermanos de otra carpeta**: sin patrón → `indeterminada`.

**Reutilizar antes de construir (PO).** Se **adopta** lo ya aprobado: las lecturas A/B ya vienen de 7a/7a.1 (no se retokeniza, condición 1); el
modelo de **reglas declarativas y conflicto con relaciones** de Rebulk, **adaptado** (§1.1); la **resolución contextual** de GuessIt, **adaptada**;
Kapowarr (exclusión por solape) y comicfn2dict (trazabilidad al texto) como ya anotado. Del repositorio se **reutiliza** la lección de
`core/interpretaciones.py` (cohorte de carpeta: `HUECO_MIN_ARCHIVOS = 5`, `HUECO_MIN_NUMERADOS = 0.80`) **solo como punto de partida** de los umbrales
**provisionales**, y de la señal de hermanos de BL-INT4: sugerir solo con **unanimidad** de los hermanos y con **≥ 3**, **guarda de anual**, y que
usarla como *peso* es circular (por eso aquí es una **condición de regla**, no una puntuación). **Se construye** solo lo que nadie resuelve: el
contraste A/B por carpeta, con abstención.

### 6.4 `RS-COL1` y `RS-COL2`: tomo de la colección y orden interno del arco (PO, 2026-12-22; Q-15 resuelta; solo documentación)

Origen: la revisión bibliográfica de un patrón de la muestra privada (colección con número de tomo tras la serie y numeración interna del
arco tras su título) lo aceptó así. Ejemplos **siempre sintéticos**; nada de la biblioteca real.

**Tres reglas independientes** que pueden producir la **misma función candidata** (`tomo`) por **evidencias distintas**:
- **`RS-TOMO`** (§6, enmienda M): marcador explícito «Tomo».
- **`RS-COL1` (P1):** estructura nominal y contexto de colección: en `[Serie] N - [Título del arco] …`, la cifra **inmediatamente posterior al título de la serie** es **candidata** a tomo de la colección.
- **`RS-COL2` (P2):** numeración interna asociada al título de un arco: las cifras **posteriores al título del arco** son su orden interno. Se conserva **sin desplazar** la numeración de la colección (coexisten).

**Un nombre aislado no declara tomo.** Un nombre aislado puede generar **ambas funciones candidatas** (tomo y orden interno), pero **no** declara automáticamente que la primera cifra sea un tomo de colección: sin el contexto de la carpeta, `RS-COL1` queda como **hipótesis candidata**, nunca `preferida`.

**Condiciones provisionales para preferir `RS-COL1`** (PO, 2026-12-22; **umbrales provisionales sujetos a medición**, PM-11). Se cumplen **todas**:
1. al menos **4 archivos distintos** del mismo grupo comparable;
2. al menos **4 valores distintos** de la cifra inmediatamente posterior al título de la serie;
3. al menos **3 valores consecutivos** entre ellos;
4. **título de serie normalizado común**;
5. **evidencia de una segunda estructura independiente**: numeración interna que **se reinicia al cambiar de arco**, **subtítulos diferentes** o **respaldo bibliográfico**;
6. **ausencia de marcadores contradictorios** (enmienda siguiente).

**Enmienda a la condición 6 (PO, 2026-12-22).** La primera implementación bloqueaba toda la colección si **cualquier** hermano llevaba «Tomo»,
volumen, parte o rango; en una colección real, dos archivos «Tomo NN» que solo repetían un tomo impedían 21 preferencias. Ahora:

| Situación | Tratamiento |
|---|---|
| **Marcador contradictorio en el propio archivo** (tomo, volumen, parte, rango o `#` con otro número que N) | ese archivo no se prefiere **ni cuenta** para el patrón; los demás no cambian |
| **Marcador compatible en otro archivo** | neutral: ni bloquea ni suma. Lo son un tomo o volumen que no choca, una parte y **un** rango aislado |
| **Un solo N en conflicto** | se abstienen los archivos de ese N y no cuentan; el resto se prefiere si por sí mismo cumple las condiciones |
| **Dos o más N en conflicto** | hay dos sistemas que no se pueden separar: se abstiene **todo el grupo** |

Un N está **en conflicto** si: (a) otro archivo declara tomo o volumen N con **otro subtítulo**; (b) otro archivo declara, con el **mismo**
subtítulo, un tomo que coincide con el orden interno y no con ningún N de ese arco; (c) otro archivo escribe `#N`; (d) dos archivos dan a N
subtítulos distintos; o (e) **dos o más** rangos distintos abarcan N de la colección. Sin subtítulo no hay conflicto en (a) ni en (b). El corte
«uno / dos o más» es **provisional** (PM-11), como los umbrales 1–3, que no cambian.

Las copias no refuerzan la evidencia (I-8); la ausencia de catálogo es neutral; E4 recibe `DESCONOCIDA` en **todas** las hipótesis contextuales (D-7). Sin las condiciones → `indeterminada` con las alternativas conservadas.
Sin excepciones por título concreto (§6.3): la regla ve solo la **forma**.

**Año frente a título numérico (Q-15a).** **Prevalece la protección firme del año** (`RS-P*`): la correlación de años **nunca** la anula.
Precisión: **proteger el año frente a su promoción a número editorial no demuestra que forme parte del título**; esa atribución sigue siendo **hipótesis contextual**.

| Ejemplo sintético | Actual conocido (verificado en `main`, 2026-12-22) | Resultado deseado aprobado |
|---|---|---|
| `Zorvak 18 - El Reino Perdido 03` | parser: serie `Zorvak`, número `18`; 7a: `18` **descartada** `cifra-en-titulo`, `numero_escrito` `03` | aislado: tomo **candidato** 18 y orden interno 03, ambos conservados; `preferida` solo con las 6 condiciones |
| `Zorvak 35 - El Enemigo Oculto 03` | parser: `35`; 7a: `35` descartada, `numero_escrito` `03` | ídem: tomo candidato 35, interno 03 |
| `Zorvak 22 - 1946`, `- 1947`, `- 1948` | parser: serie `Zorvak 22`, número **año** (error); 7a: `22` `numero_escrito`, año `anio` | tomo **candidato** 22; **año integrado en el título (hipótesis contextual)**; el año no es entrega |
| `Zorvak 22 - 1948 (2015)` | parser: error análogo; 7a: `22`, `1948`/`2015` años | tomo candidato 22; 1948 **posiblemente** integrante del título; **2015 año de edición candidato** |

**Patrón «99» frente a colección (Q-15c):** depende de **qué cifra permanece estable y cuál progresa** dentro del grupo.

| | Grupo sintético | Resultado |
|---|---|---|
| A | `Zorvak 99 - 01 … 04` (primera cifra constante; segunda variable y correlativa; sin subtítulo de arco) | prevalece **`RS-TIT1`**: título «Zorvak 99», entregas 01–04 |
| B | `Zorvak 17 - El Reino Perdido 02`, `18 … 03`, `19 … 04`, `20 … 05`, `21 … 06`, `22 - 1948` (primera cifra variable y correlativa; título de colección estable; segunda numeración dependiente del arco) | prevalecen **`RS-COL1` y `RS-COL2`** (tomos 17–22) |
| C | `Zorvak Tomo 99 - Parte 01 … 04` | prevalecen los **marcadores explícitos** (99 = tomo candidato; el resto, partes); `RS-TOMO` |
| D | `Zorvak 99 - 04` aislado | alternativas conservadas, **`indeterminada`** |

**Encaje con lo ya escrito (revisión de choques, sin resolver en silencio):**
1. **`RS-COL1` y `RS-TIT1` son excluyentes por construcción:** `RS-TIT1` exige la primera cifra **constante**; `RS-COL1` exige que la cifra tras la serie sea **variable y correlativa** (≥ 4 valores). Dos observaciones del mismo grupo no se cuentan dos veces (C7b-127). Si **ambas cifras progresan** sin subtítulo ni evidencia diferenciadora → `indeterminada` (C7b-125).
2. **Ajuste respecto a la redacción anterior de §6.4 (cambio señalado):** la versión del 2026-12-22 (SHA `7db65d2c`) decía que un nombre aislado daba «tomo = 18» como lectura esperada y que «el año forma parte del título». Q-15 lo **matiza**: aislado es solo **candidato** (b) y el año integrado en el título es **hipótesis** (a). El texto, las pruebas C7b-114/115 y la trazabilidad se ajustan a eso; el PO debe confirmar que la formulación de P1/P2 («identifica el tomo», «forma parte del título») se lee con esas condiciones.
3. **`RS-TOMO` frente a `RS-COL1`:** pueden coincidir en `tomo` por **evidencias distintas** (marcador frente a estructura); si coinciden en el mismo fragmento son **una** evidencia (§5.0 bis).
4. **Precedencia:** protecciones firmes (`RS-P*`: año) > marcadores explícitos (`RS-TOMO`, partes) > estructura (`RS-COL1/2`, `RS-TIT1`) > nada. Los marcadores explícitos prevalecen sobre el patrón estadístico (C7b-124).
5. **Solapes de pruebas, avisados:** C7b-126 (cuatro años consecutivos) y C7b-118 cubren casos vecinos (118: primera cifra fija 22; 126: años en cualquier posición); C7b-129 (recopilatorios con rangos sucesivos) y C7b-97 (rangos de extremos distintos) también; no son duplicados pero se revisan juntas.
6. **Con el comportamiento actual (I-4):** 7a descarta la primera cifra como `cifra-en-titulo` y el parser la da como número: queda en `principal ∪ alternativas` como `tomo` candidato y no se pierde.

### 6.5 Adjudicación de los casos 84 y 85 (hoja privada; equivalentes sintéticos)

Los casos reales están en la hoja privada; aquí se conserva su estructura con nombres sintéticos. No se
copian nombres ni rutas reales.

| Caso | Patrón sintético | P1: número editorial español | P2: qué representa cada otra cifra | 7b |
|---|---|---|---|---|
| 84 | `Zorvak [ZVv2 #1-12 USA] (Editorial) [CRG]` | **desconocido** (no acreditado) | `1-12`: rango de contenidos de la edición original (USA); `v2`: posible volumen de la serie original; la composición efectiva del recopilatorio no se acredita | `principal=None`; `rango_contenidos` (`ambito=recopilatorio`); `volumen` (`ambito=edicion_original`); `resolucion=indeterminada` |
| 85 | `Quendel [QK #1-5 USA] (Editorial) [CRG]` | **desconocido** (no acreditado) | `1-5`: rango de contenidos de la edición original (USA); composición no acreditada | `principal=None`; `rango_contenidos` (`ambito=recopilatorio`); `resolucion=indeterminada` |

**Consecuencia de diseño (PO, 2026-12-21):** el reconocimiento de estos rangos por 7a.2 queda resuelto, pero
la interpretación bibliográfica completa sigue pendiente. 7b **no** convierte `#1-12 USA` en número editorial
español ni en `principal`; distingue número editorial de la publicación, numeración de la edición original y
rango de contenidos recopilados. Las pruebas de integración C7b-131…133 garantizan que un rango marcado `USA`
nunca proporciona por sí solo el número editorial español.

**Encaje con lo que observa 7a.2 (verificado con los ejemplos sintéticos, 2026-12-22):**
1. **El marcador lo lee 7b.** 7a.2 da `rango` (`1-12`, `1-5`) o `numero_escrito` (`#2`), sin `ambito`. 7b lo asigna si `USA` o «edición original» está en el
   **mismo grupo** entre corchetes o paréntesis que la cifra; un marcador en otro grupo no basta.
2. **El `v2` pegado no llega como volumen.** En `ZVv2`, 7a.2 lo descarta (`cifra-pegada-a-letra`). 7b lo recupera como `volumen` en estado
   **hipótesis** solo si el fragmento termina en `v` + cifras y comparte grupo con una numeración de la edición original; el descarte queda en `razones`.
3. **El parser no reabre la puerta.** Si el parser da un número sobre un fragmento con `ambito` distinto de `publicacion`, su hipótesis **hereda** ese
   `ambito`: se conserva como alternativa (I-4) y nunca es `principal`.

## 7. Vocabulario de superficie (conforme al glosario CLAUDE.md §14)

**Ninguno en esta historia:** 7b no pinta nada. Cuando un consumidor lo muestre, usará el glosario:

- «**número**» (unidad bibliográfica); «**volumen**»; «**posición en tu lista**» (A7 de 7a); «**anual**»/«**especial**» solo como sugerencia
  («parece un anual»); «**parte**» para «1 de 3»;
- **«entrega» no entra en superficie.** En E4 `entrega` significa «número editorial» y en 7a «parte de una entrega» (§8.1): el término
  está sobrecargado y **no está en el glosario**. En código se usan `numero_editorial` y `parte`;
- nunca: «hipótesis», «sin atribuir», «lectura», «resolución», «principal», «alternativa» (excepto «otra posibilidad»), «sufijo»,
  «base», «token» ni los ids de regla. «**Indeterminada**» se dirá «no se puede saber con seguridad cuál es el número»;
- el literal se muestra tal cual (`012a`), nunca «corregido» (hereda 7a §8);
- «posición de lectura», «numeración acumulada/de etapa/de portada» **no están en el glosario**: se añadirían allí con su regla antes
  de usarse en pantalla (CLAUDE.md §14).

## 8. Contrato compartido con E4 (R9) — sin modelo de lenguaje

E4 (`core/compatibilidad_numerica.py`, `8a04d2b4`) es un comparador puro. 7b le proporciona **entradas estructuradas** y E4 **no depende**
de ningún proveedor de IA ni de texto libre. Se define el **adaptador** `a_numeros_de_archivo(resolucion) -> tuple[NumeroDeArchivo, ...]`
(en 7b, **no** en E4; E4 no importa 7b: no hay dependencia circular).

### 8.1 Correspondencia de vocabularios

| 7b `Funcion` | E4 `FuncionNumero` | Nota |
|---|---|---|
| `numero_editorial` | `entrega` | solo `ambito=publicacion` y si `sistema` es compatible con el de la evidencia (§8.2) |
| `numero_edicion_original` | `desconocida` | para el catálogo español no identifica la entrega; nunca se pasa como `entrega` (D-7) |
| `rango_contenidos` | `desconocida` | rango de contenidos de la edición original; no acredita composición |
| `numero_propio` | `entrega` en el ámbito del anual/especial; si no, `desconocida` | el `ambito` de E4 debe identificar el anual/especial |
| `volumen` | `volumen` | |
| `parte` | `parte_titulo` | E4 no tiene «parte de una entrega»; se mapea al más cercano. **Divergencia** (D-3) |
| `posicion_lectura` | `posicion_lectura` | |
| `rango` | `desconocida` | E4 no sabe de rangos (D-4) |
| `numeracion_alternativa` | `entrega` **en otro sistema**, o `desconocida` | D-1 |
| `anio` | `anio` | |
| `tomo_unico`, `candidato` | `tomo` / `desconocida` | `tomo_unico` es hipótesis: **no** se pasa como `tomo` confirmado |
| `descartada` | — (no se pasa) | |

**Nomenclatura (D-2):** la palabra `entrega` significa en E4 «número editorial» y en 7a «parte N de M». 7b usa `numero_editorial` y `parte`;
el adaptador traduce. Si el PO prefiere unificar el nombre, es un cambio de 7a o de E4: **se expone, no se resuelve aquí**.

### 8.2 Divergencias con la especificación de E4 (expuestas, **no resueltas**)

| Id | Divergencia | Efecto | Propuesta (para decidir) |
|---|---|---|---|
| **D-1** | E4 no tiene **sistema de numeración**: el `ambito` es una cadena opaca «edición+volumen+tipo». 7a §14 exige que el comprobador «conozca el sistema usado antes de comparar» | E4 podría dar `incompatible` a `#03` contra una lista exhaustiva en numeración **acumulada** (1…150) o al revés | Opción A: el sistema entra en el `ambito` (cadena), sin cambiar E4. Opción B: `Evidencia.sistema` y `NumeroDeArchivo.sistema` explícitos y regla «sistemas distintos o desconocido → `indeterminada`, `sistema_no_comparable`». **Recomendación: B** (la A oculta una regla de seguridad en una cadena); requiere enmienda de E4-1 con revisión. **Decide el PO.** |
| **D-2** | `entrega` (E4) ≠ `entrega` (7a) | confusión de contrato | §8.1 |
| **D-3** | E4 no tiene `parte` | `1 de 3` se mapea a `parte_titulo`; no se contrasta, correcto | Añadir `parte` a `FuncionNumero` es opcional; no cambia ningún veredicto |
| **D-4** | E4 sólo contrasta **un** número canónico (`_canonico`): `0`, decimales, sufijos e intervalos → `numero_no_canonico` | `12A`, `12.5`, `#0` (S-02) y rangos **nunca** descartan: coherente con prudencia | 7b entrega el **literal**; la prudencia de E4 se mantiene (E4 §11.1 punto 5 pide que BL-INT7 conserve «#0»: 7a lo conserva y 7b también) |
| **D-5** | E4 evalúa **cada número por separado** (E4-C6); 7b entrega **varias lecturas** para un mismo archivo | hace falta una regla para combinarlas | §8.4 |
| **D-6** | 7a §14 dice que la compatibilidad de E4 «debe conocer el sistema»; E4 §6 dice que depende de «la función» de BL-INT7. Ambas se cumplen solo si 7b da función **y** sistema | — | §8.3 |

### 8.3 Reglas del adaptador (propuestas; cierre sujeto a D-1)

1. **Solo `numero_editorial` con `ambito=publicacion`** (y `numero_propio` con ámbito de anual) se pasan como `entrega`; cualquier otra función —incluidas `numero_edicion_original` y `rango_contenidos`— se pasa con su
   función E4 o como `desconocida` y E4 las deja `indeterminada` (regla 1 de E4).
2. **Una lectura con `estado ≠ observacion`** de forma (hipótesis o sin atribuir) se pasa como `entrega` **solo** si la **forma**
   (literal numérico canónico) es observación; si la **función** es hipótesis, el adaptador la marca (`funcion_confirmada=False`) y E4
   la trata como no confirmada (`funcion_no_confirmada`). **Hoy E4 no tiene ese bit**: ver D-7.
3. Un `rango`, un sufijo, un decimal o un `0` se pasan como el literal y E4 responde `numero_no_canonico`: **7b no los «canonicaliza»**.

**D-7:** E4 recibe `funcion` ya decidida («confirmada»). Con 7b, la función de un número es casi siempre **hipótesis**. Para respetar
la regla 1 de E4 («función sin confirmar → indeterminada») el adaptador pasa `FuncionNumero.DESCONOCIDA` cuando la función es
hipótesis y `ENTREGA` solo cuando lo es **la única lectura coherente y observada** (`unica` + `numero_escrito` de 7a con `#`). **Qué
umbral de «confirmada» se admite es PENDIENTE DE MEDICIÓN y decisión del PO**; por defecto (hasta entonces) el adaptador pasa siempre
`DESCONOCIDA`, es decir, **E4 no puede descartar nada con 7b** (la opción prudente).

### 8.4 Varias lecturas → un veredicto E4 (propuesta conservadora)

`comprobar_numeros` evalúa cada lectura por separado. Para un archivo con alternativas, el veredicto agregado es:

- `incompatible` **solo si todas** las lecturas numéricas candidatas (principal **y** alternativas, incluida la del parser actual) son
  `incompatible` con la misma evidencia y del mismo ámbito y sistema;
- `compatible` si **alguna** lo es (una compatibilidad positiva no identifica la edición: E4 §10.2);
- en cualquier otro caso, `indeterminada` (con `diagnostico` de las lecturas discrepantes).

Esto es **función de 7b** (agregador puro en `core/numeracion_resuelta.py`), no de E4. Un `principal` aislado **nunca** basta para
descartar si hay alternativas (R7). Se prueba con `C7b-34…36` (§12).

## 9. Ejecución comparativa en paralelo (R8): modo sombra

**Definición.** El **modo sombra** ejecuta la resolución 7b **junto al** comportamiento vigente sobre los mismos nombres, **sin
alterar ni un byte del resultado productivo**: el importador, el matcher y la revisión **siguen usando solo** `parse_comic_filename`.
7b se evalúa **fuera de la ruta de producción**. **Esta especificación solo lo define; no lo implementa.**

### 9.1 Dónde corre (sin tocar producción)

- **Fase S0 (offline, sin Pi):** sobre el corpus sintético de BL-INT5 y un banco sintético ampliado (§12). Es la única que cierra esta
  PR como diseño.
- **Fase S1 (biblioteca real, solo lectura, agregada):** como `zascarr-interpretar` (BL-INT1): lectura de nombres en una transacción de
  solo lectura que termina en `ROLLBACK`, **salida de contadores** (sin rutas, sin nombres, sin títulos). Requiere **autorización
  expresa por tanda** (memoria del proyecto: acceso a la Pi solo lectura). No hay opción para aplicar ni deshacer.
- **Fase S2 (sombra en línea):** **no se define** como parte de 7b. Si el PO la quisiera (7b calculado junto al parser en el ciclo del
  importador, solo registrando), exige su propia especificación, flag apagado por defecto y análisis de coste en la Pi.

### 9.2 Qué se registra (solo agregados, sin datos de la biblioteca)

Por archivo, **clasificación** (nunca el nombre):

| Eje | Valores |
|---|---|
| Clase de acuerdo (§5.3) | A / B / C1 / C2 / C3 / D / E |
| `resolucion` de 7b | `unica` / `preferida` / `indeterminada` |
| `incertidumbres` | las de §4.5 |
| Reglas disparadas | ids `RS-*` y `PA-*` (conteo) |
| Pérdida de identificación | el número del parser actual **no** está en `principal ∪ alternativas` (I-4) → **debe ser 0 sin motivo `RS-P*`** |
| Ganancia semántica | cifras que el parser actual llamaba número y 7b reasigna a otra función (volumen, parte, propio, rango, posición) |
| Violaciones de R4 | extremo de rango como principal |
| Casos «indeterminada» | por incertidumbre y por subclase |
| Tiempo | mediana y p95 por nombre (≥ 1000 repeticiones, `perf_counter`), en x86; en Pi solo con autorización |

**Corpus fijado por identificador (cambio tras la 2.ª medición):** cada ejecución de sombra declara de entrada la **huella de la población**
(huella de la lista de ids de archivo, no solo recuentos) y la **versión del módulo** (SHA-256 de `numeracion.py`). Entre el 14 y el
15 de diciembre las huellas de población y de resultados de 0A **difirieron** (vinculados 4698 → 4699, histograma de tamaño de carpeta
en 3 casillas, tramo candidato 4402 → 4397) y, como el informe previo no guardó identificadores, **solo se puede afirmar «casi la misma
población»**. Dos ejecuciones solo son comparables si coinciden las huellas de ids; si no, se informa como poblaciones distintas
(criterio S-11).

Y, para **adjudicación**, una **muestra estratificada** por clase (tamaño y semilla **PENDIENTES DE MEDICIÓN**): para cada elemento la
salida de 7b y la del parser actual **anonimizadas a la forma** (nunca el texto real), que adjudica el PO o, si no hay humanos
disponibles, una **simulación con subagentes** (decisión del PO del 2026-12-14: vale como evidencia si la decisión y la deuda
quedan escritas y visibles; la adjudicación humana sigue siendo la referencia).

### 9.3 Criterios de salida (de la sombra a la decisión de producción)

Los criterios **duros** no dependen de la medición; los **umbrales** sí.

| Id | Criterio | Tipo |
|---|---|---|
| S-1 | **Cero** violaciones de R4 en el corpus y en S1 | duro |
| S-2 | **Cero** pérdidas de identificación sin motivo estructural `RS-P*` (I-4) | duro |
| S-3 | **Cero** salidas que contengan nombre, carpeta o ruta reales (agregados) | duro |
| S-4 | En la **muestra adjudicada**, cada vez que el parser actual acertó el número, ese número está en `principal ∪ alternativas` | duro |
| S-5 | `principal` **solo** cuando `resolucion` ∈ {`unica`, `preferida`}; `preferida` solo con regla `RS-D*` aprobada (I-2) | duro |
| S-6 | Proporción de `indeterminada` en la clase **A** (iguales) = 0 salvo motivo documentado | duro |
| S-11 | Toda comparación declara la huella de ids y el SHA del módulo; sin ellas, no se compara | duro |
| S-7 | Tasa de acierto de `principal` en la muestra adjudicada ≥ **umbral** | **PENDIENTE DE MEDICIÓN** |
| S-8 | Proporción máxima de `indeterminada` global | **PENDIENTE DE MEDICIÓN** |
| S-9 | **Presupuesto provisional (PO, 2026-12-15):** 7b ≤ **150 µs/nombre adicionales**; cadena completa (parser + 7a + 7b) ≤ **400 µs/nombre**; RSS adicional ≤ **8 MiB**; memoria transitoria ≤ **1 MiB por nombre** | **provisional; medición definitiva en Pi 4 real PENDIENTE** (con autorización) |
| S-10 | Coste de la adjudicación y del subconjunto «Solo parser» (520): cuántos son C1/C2/C3 | **PENDIENTE DE MEDICIÓN** |

**Salida de la historia:** se cumplen S-1…S-6 y los umbrales S-7…S-10 que fije el PO. Entonces —y solo entonces— se especifica **aparte** si
el matcher consume `principal ∪ alternativas` (nueva historia, con comparación antes/después sobre el catálogo, regla de
prudencia de `propuesta-numeraciones-alternativas.md` §5). **Sustituir el parser actual se decide después de medir la combinación.**

## 10. Qué NO hace (cada punto con prueba)

1. No vincula, no crea publicaciones ni toca `files.issue_id`, `Issue.issue_number` ni `sort_order`.
2. No modifica `parse_comic_filename`, `ParsedComicName`, `observar_numeracion` ni sus consumidores (I-3).
3. No persiste: sin migración, sin columna, sin `metadata_`.
4. No corrige `serie` (la de 7a/parser); las contaminaciones de `serie` son BL-INT7c (§0.1).
5. No importa `models`, `sqlalchemy`, `httpx`, ni abre ficheros; no usa modelo de lenguaje.
6. No lee la carpeta para rellenar un número del archivo.
7. No relaciona dos nombres entre sí (ni «copias» ni «mismo número»): la unidad es **un nombre**.
8. No infiere totales de un rango ni genera los números intermedios.
9. No acredita ni «confirma» numeración editorial (I-1).
10. No muestra nada al coleccionista.

## 11. Invariantes

| Id | Invariante |
|---|---|
| I-1 | Ninguna salida expresa «acreditado» o «confirmado» editorialmente |
| I-2 | `preferida` requiere regla `RS-D*` aprobada y medida; sin ellas, solo `unica` o `indeterminada`. Aprobadas: `RS-D1`…`RS-D5` (BL-INT7b-2, 2026-12-22), solo con la carpeta |
| I-3 | `parse_comic_filename` y `observar_numeracion` devuelven lo mismo antes y después de añadir 7b (instantánea, como C-34 de 7a) |
| I-4 | El `issue_number` del parser actual aparece siempre en la salida (principal, alternativa o descartada **solo** por protección **firme** `RS-P*`; una protección revisable `RS-V*` nunca lo retira) |
| I-5 | Toda cifra del nombre aparece en `lecturas` con su procedencia (R1); la unión de `lecturas` ⊇ expresiones de 7a |
| I-6 | La resolución es **determinista** y no depende del orden de las expresiones |
| I-7 | La salida es serializable a JSON sin nombre, carpeta ni ruta |
| I-8 | La resolución depende de los **fragmentos independientes**, no del número de representaciones de un mismo fragmento (§5.0 bis) |
| I-9 | Se distinguen los cuatro niveles de §4.0: ninguna salida de 7b equivale a «identificación acreditada» |
| I-10 | Un rango marcado `USA`/edición original en un recopilatorio es `rango_contenidos` (`ambito=recopilatorio`): **nunca** `numero_editorial` ni `principal`; no acredita la composición del recopilatorio |

## 12. Criterios y pruebas (una por criterio; SDD + TDD)

Convención: `tests/test_numeracion_resuelta.py`; ids `C7b-nn`. Cada prueba debe **fallar hoy** por la razón esperada (el módulo no
existe) y el rojo se acredita en la PR de implementación. Los casos son **sintéticos**.

### 12.1 Requisitos del PO (R1–R9)

| Req. | Id | Prueba | Qué comprueba |
|---|---|---|---|
| R1 | C7b-01 | `test_resolucion_conserva_todas_las_expresiones_y_su_procedencia` | `lecturas` ⊇ expresiones de 7a; cada una con literal, `inicio`, `fin`, `origen`, función, estado, regla (I-5) |
| R1 | C7b-02 | `test_resolucion_incluye_la_hipotesis_del_parser_actual` | con `issue_number != ""` hay una lectura `fuente=parser_actual`, estado hipótesis, `PA-ISSUE` |
| R1 | C7b-03 | `test_resolucion_hipotesis_del_parser_no_es_verdad_automatica` | la del parser nunca produce `unica` por sí sola sin evidencia de 7a; con solo ella: `solo_parser_actual` |
| R2 | C7b-04 | `test_resolucion_es_conjunta_y_no_depende_del_orden` | permutar las expresiones de entrada produce la misma resolución (I-6) |
| R2 | C7b-05 | `test_resolucion_no_elige_numero_con_una_expresion_aislada` | `Vol 02 #12`, `051 - Zorvak #34 (1998)`: el principal sale de la evaluación conjunta |
| R3 | C7b-06 | `test_resolucion_distingue_las_funciones` | un nombre sintético por función (editorial, volumen, parte, posición, rango, alternativa, propio): cada cifra con su `funcion` |
| R3 | C7b-07 | `test_resolucion_vol_no_es_numero_editorial_pero_no_se_pierde` | `Zorvak Vol 02`: `indeterminada`; volumen 2 y número 2 (parser) en alternativas (`RS-F1`) |
| R3 | C7b-08 | `test_resolucion_parte_no_es_numero_editorial` | `Zorvak Parte 1` (`RS-F2b`) |
| R4 | C7b-09 | `test_resolucion_extremo_de_rango_no_es_numero_individual` | `Zorvak #164-169`: sin principal; `rango_sin_extremo_individual` |
| R4 | C7b-10 | `test_resolucion_rango_con_y_sin_espacios_se_trata_igual` | `Zorvak 164-169`, `Zorvak 164 - 169`, `Zorvak #164 - 169` → **misma** resolución (cierra H-01) |
| R4 | C7b-11 | `test_resolucion_rango_con_sufijo_final_no_genera_intermedios` | `Zorvak #049-051a` (`RS-S2`) |
| R4 | C7b-12 | `test_resolucion_ninguna_regla_asciende_un_extremo` | análisis: ninguna `Razon` con `decision=elegida` apunta a una lectura cuyo literal sea extremo de rango |
| R5 | C7b-13 | `test_resolucion_numero_propio_del_anual_no_es_el_de_la_serie` | `Zorvak #12 Annual 2`: principal 12; propio 2 |
| R5 | C7b-14 | `test_resolucion_anual_sin_serie_no_inventa_numero` | `Zorvak Annual 2`: propio 2, sin principal, `numero_propio_o_serie` |
| R5 | C7b-15 | `test_resolucion_especial_con_palabra_intermedia` | `#12 - Especial Olmeque 2` |
| R5 | C7b-16 | `test_resolucion_palabra_de_tipo_del_titulo_no_activa_numero_propio` | `Special Forces #3` |
| R6 | C7b-17 | `test_resolucion_cada_candidato_tiene_razon` | cada lectura numérica aparece en `razones` con decisión, regla y motivo del vocabulario cerrado |
| R6 | C7b-18 | `test_resolucion_razones_citan_regla_existente` | todo `RS-*` citado existe en el catálogo de §6 |
| R6 | C7b-19 | `test_resolucion_razon_sin_texto_libre` | `Razon` no contiene cadenas del nombre fuera del literal de la lectura |
| R7 | C7b-20 | `test_resolucion_indeterminada_con_hipotesis_incompatibles` | dos candidatos numéricos distintos sin regla `RS-D*` → `indeterminada` con ambos |
| R7 | C7b-21 | `test_resolucion_indeterminada_conserva_todas_las_alternativas` | ninguna alternativa se pierde |
| R7 | C7b-22 | `test_resolucion_preferida_exige_regla_aprobada` | un nombre solo nunca es `preferida`, y `RS-D*` contiene solo las cinco reglas aprobadas (I-2) |
| R8 | C7b-23 | `test_resolucion_no_cambia_parse_comic_filename_ni_observar` | instantánea sobre los 41 casos del corpus BL-INT5 (I-3) |
| R8 | C7b-24 | `test_resolucion_no_pierde_el_numero_del_parser_actual` | I-4 sobre el corpus y el banco sintético |
| R8 | C7b-25 | `test_sombra_clasifica_las_clases_de_acuerdo` | clases A/B/C1/C2/C3/D/E calculadas por función pura (la herramienta de sombra no se implementa en esta PR; se prueba la función de clasificación) |
| R8 | C7b-26 | `test_sombra_salida_solo_agregados` | la salida de la clasificación no contiene nombre, carpeta ni ruta (S-3) |
| R9 | C7b-27 | `test_adaptador_e4_traduce_funciones_segun_tabla` | §8.1 |
| R9 | C7b-28 | `test_adaptador_e4_no_pasa_hipotesis_como_entrega_confirmada` | D-7: por defecto `DESCONOCIDA` |
| R9 | C7b-29 | `test_adaptador_e4_conserva_el_literal_de_sufijos_decimales_y_cero` | E4 los deja `numero_no_canonico` |
| R9 | C7b-30 | `test_adaptador_e4_rango_es_desconocida` | D-4 |
| R9 | C7b-31 | `test_e4_no_importa_numeracion_resuelta` | análisis de imports: sin ciclo |
| R9 | C7b-32 | `test_resolucion_y_adaptador_son_puros_sin_modelo` | sin red, BD, ficheros ni cliente de IA |
| R9 | C7b-33 | `test_resolucion_sin_sistema_no_se_supone_portada` | número editorial sin palabra de sistema → `desconocido` |
| R9 | C7b-34 | `test_agregador_incompatible_solo_si_todas_las_lecturas_lo_son` | §8.4 |
| R9 | C7b-35 | `test_agregador_compatible_si_alguna_lo_es` | §8.4 |
| R9 | C7b-36 | `test_agregador_principal_solo_no_basta_si_hay_alternativas` | R7 |

### 12.2 Numeraciones alternativas y observación ≠ acreditación

| Id | Prueba | Qué comprueba |
|---|---|---|
| C7b-37 | `test_resolucion_doble_numeracion_acumulada_y_portada` | `#03 (acumulado 122)` y `#122`: dos resoluciones; ninguna iguala la otra |
| C7b-38 | `test_resolucion_mismo_numero_distinta_secundaria_no_son_copias` | `#03 (99)` / `#03 (122)`: ninguna salida relaciona los nombres (`RS-N2`; hereda C-60/C-61) |
| C7b-39 | `test_resolucion_reinicio_de_etapa_no_deduce_orden` | `#01 (etapa 2)` / `#24 (etapa 1)` |
| C7b-40 | `test_resolucion_alternativa_es_hipotesis_nunca_hecho` | `sistema` ≠ `desconocido` solo con regla `ALT-*` y estado hipótesis |
| C7b-41 | `test_resolucion_no_expresa_acreditacion_editorial` | no existe campo ni estado de acreditación (I-1; hereda C-57) |
| C7b-42 | `test_resolucion_prefijo_sin_otro_numero_no_se_promueve` | `051 - Zorvak` (`RS-F4`) |
| C7b-43 | `test_resolucion_posicion_no_ocupa_el_numero_editorial` | `051 - Zorvak #34`: 51 sigue siendo posición |
| C7b-44 | `test_resolucion_decimal_no_se_funde` | `#12.5` ≠ `12` ≠ `13` |
| C7b-45 | `test_resolucion_sufijo_se_conserva_sin_atribuir_funcion` | `#34B`, `#12 A`, `#12-A` |
| C7b-46 | `test_resolucion_anio_y_aniversario_protegidos` | `(1998)`, `30 Aniversario` |
| C7b-47 | `test_resolucion_carpeta_nunca_rellena_el_numero` | P4/A6 |
| C7b-48 | `test_resolucion_sin_numero_ofrece_tomo_unico_sin_atribuir` | `RS-T1` |
| C7b-49 | `test_resolucion_serializa_a_json_sin_nombre_ni_carpeta` | I-7 |

### 12.3 Pruebas de los hallazgos de 7a (§6)

Las pruebas `C7b-10` (H-01), `C7b-50` (H-02), `C7b-51` (H-03) y `C7b-52` (H-04) **no corrigen 7a**: comprueban que la **salida de
7b** no hereda el defecto. Los hallazgos se corrigen, si procede, en **historias propias** (§6).

| Id | Prueba | Hallazgo |
|---|---|---|
| C7b-50 | `test_resolucion_cifra_letra_pegada_sin_almohadilla_se_conserva_como_alternativa` | H-02 (`Zorvak 12B`) |
| C7b-51 | `test_resolucion_anio_argumental_no_se_pierde` | H-03 (`Año 2`) |
| C7b-52 | `test_resolucion_prefijo_vs_numero_equivalente_sintetico` | H-04 (**solo** cuando exista el equivalente sintético fiel) |
| C7b-53 | `test_resolucion_descarte_por_forma_es_revisable` | `Zorvak.02`: `cifra-en-titulo` → lectura `descartada` con `revisable=True`; la cifra del parser vuelve como alternativa `cifra_revisable` (§5.2 paso 2) |
| C7b-54 | `test_resolucion_proteccion_firme_no_es_revisable` | año, aniversario, resolución, páginas y `X+66` nunca vuelven a competir |
| C7b-55 | `test_resolucion_prefijo_como_numero_del_parser_se_conserva` | `12 Zorvak Vol 02` (parser `12`, 7a candidato + volumen): `12` en alternativas, `numero_o_posicion`, `numero_o_volumen` (H-04/H-06) |
| C7b-57 | `test_resolucion_coincidencia_de_parsers_es_una_sola_evidencia` | condición 1 de Q-12: ambos parsers con la misma cifra = una `Evidencia` con dos fuentes |
| C7b-58 | `test_resolucion_cifra_recuperada_no_se_promueve_a_principal` | condición 2: `Zorvak.02` sin regla `RS-D*` → alternativa, no principal |
| C7b-59 | `test_resolucion_proteccion_firme_prevalece_sobre_el_parser_antiguo` | condición 3: el parser toma un año; la cifra sigue `descartada` firme |
| C7b-60 | `test_resolucion_c2a_y_c2b_se_clasifican_por_separado` | descartada y candidato no se agrupan en la clasificación de sombra (C7b-25) |
| C7b-61 | `test_resolucion_tomo_n_funcion_propia_sin_decidir` | `Zorvak Tomo 3`: función `tomo`, `posibles`, sin `numero_editorial` ni `volumen` |
| C7b-69 | `test_nde_m_sin_marcador_numero_candidato_y_total` | `RS-F2a`: `Zorvak 3 de 12`, `3 of 12`; coincide con C-009 y C-012 |
| C7b-70 | `test_nde_m_corpus_c004_numero_1_total_4` | C-004 |
| C7b-71 | `test_nde_m_parte_es_parte_de_total` | `RS-F2b` |
| C7b-72 | `test_nde_m_almohadilla_es_numero_explicito_y_total` | `RS-F2c` |
| C7b-73 | `test_nde_m_volumen_es_volumen_de_total` | `RS-F2d` |
| C7b-74 | `test_nde_m_parentesis_es_ordinal_secundario_sin_atribuir` | `RS-F2e` |
| C7b-75 | `test_nde_m_numero_y_parte_de_total_son_expresiones_distintas` | `RS-F2f` y `RS-F2g` |
| C7b-76 | `test_nde_m_total_declarado_no_prueba_entrega_ni_exhaustividad` | el total no genera `Evidencia` exhaustiva ni descarte en E4 |
| C7b-77 | `test_nde_m_reconocer_estructura_y_atribuir_funcion_son_pasos_distintos` | la estructura ordinal y la función se registran por separado |
| C7b-78 | `test_caso_38b_sin_almohadilla_candidato_integro` | `RS-S3` |
| C7b-79 | `test_caso_22_1_decimal_literal_nunca_22_ni_221` | `RS-N4` |
| C7b-80 | `test_caso_zorvak_02_candidato_numerico_terminal` | `RS-T2`, y un título con cifra no lo activa |
| C7b-81 | `test_caso_anio_n_25_anual_sin_atribuir` | `RS-A2` |
| C7b-56 | `test_sombra_exige_huella_de_ids_y_sha_del_modulo` | S-11: sin ambas la comparación se rechaza |

### 12.4 `RS-TIT1`: resolución contextual por carpeta

| Id | Prueba | Qué comprueba |
|---|---|---|
| C7b-93 | `test_tit1_carpeta_correlativa_prefiere_titulo_con_cifra_y_numero` | 27 hermanos `Zorvak 99 - 01…27`: cada uno `preferida` A; serie «Zorvak 99»; número 01…27 |
| C7b-94 | `test_tit1_nombre_solo_zorvak_99_04_es_indeterminada_con_ambas_lecturas` | sin hermanos ni catálogo: `indeterminada`, A y B conservadas, `titulo_o_rango` |
| C7b-95 | `test_tit1_zorvak_99_99_es_numero_99` | `RS-TIT1` no se activa |
| C7b-96 | `test_tit1_zorvak_99_100_conserva_rango_y_alternativa` | `indeterminada`; el `100` del parser en `alternativas` (I-4) |
| C7b-97 | `test_tit1_rangos_autenticos_de_extremos_distintos_no_se_convierten_en_titulo` | negativa: `01 - 05`, `06 - 10`… → B |
| C7b-98 | `test_tit1_carpeta_heterogenea_no_activa_la_regla` | negativa: títulos distintos con cifra terminal |
| C7b-99 | `test_tit1_saga_con_segunda_cifra_constante_no_activa_la_regla` | negativa |
| C7b-100 | `test_tit1_prefijo_de_posicion_no_es_cifra_terminal_de_titulo` | negativa: orden personal de lectura |
| C7b-101 | `test_tit1_pocos_hermanos_o_de_otra_carpeta_no_activan_la_regla` | negativa |
| C7b-102 | `test_tit1_marcador_explicito_de_rango_contra_patron_abstiene` | evidencias fuertes opuestas → `indeterminada` |
| C7b-103 | `test_tit1_ausencia_de_titulo_en_catalogo_no_es_evidencia_en_contra` | catálogo ausente = neutral |
| C7b-104 | `test_tit1_patron_de_carpeta_es_una_sola_evidencia_con_cualquier_numero_de_hermanos` | coherencia con I-8 y C7b-82…84; duplicar hermanos no cambia el resultado (metamórfica) |
| C7b-105 | `test_tit1_permutar_los_nombres_de_la_carpeta_no_cambia_el_resultado` | determinismo (condición 4, metamórfica) |
| C7b-106 | `test_tit1_sin_excepciones_por_titulo_concreto` | análisis estático: el módulo no contiene nombres de series ni listas de títulos |
| C7b-107 | `test_tit1_preferida_sigue_siendo_hipotesis_y_e4_recibe_desconocida` | I-1, I-9, D-7 |
| C7b-108 | `test_tit1_la_carpeta_no_sale_hacia_ningun_proveedor` | la entrada de hermanos no se serializa ni se envía (ADR 0032) |
| C7b-109 | `test_tit1_continuidad_097_a_101_cruza_99_100_sin_confundir_rango` | `Zorvak 99 - 097…101` (5 archivos, primera cifra fija, segunda cruzando 99 → 100): `preferida` A para los cinco; el `99 - 100` no se lee como rango |
| C7b-110 | `test_tit1_umbrales_minimos_4_archivos_4_valores_3_consecutivos` | con 3 archivos, 3 valores o sin 3 consecutivos → `indeterminada` (una prueba por umbral, parametrizada) |
| C7b-111 | `test_tit1_copias_identicas_no_refuerzan` | duplicar nombres o contenido no alcanza el umbral |

### 12.5 `RS-COL1` / `RS-COL2`: tomo de la colección y orden interno del arco

| Id | Prueba | Qué comprueba | Ejemplo |
|---|---|---|---|
| C7b-112 | `test_col1_numero_tras_la_serie_es_tomo_de_la_coleccion` | la cifra inmediatamente posterior a la serie es candidata `tomo` (hipótesis) | `Zorvak 18 - El Reino Perdido 03` → tomo 18 |
| C7b-113 | `test_col2_cifra_final_tras_el_titulo_del_arco_es_orden_interno` | la cifra tras el título del arco es el orden interno | `… El Reino Perdido 03` → orden interno 03 |
| C7b-114 | `test_col2_el_orden_interno_no_desplaza_el_tomo` | se conservan ambos; el orden interno no desplaza al tomo candidato (aislado: solo candidato, nunca `preferida`) | `Zorvak 18 - El Reino Perdido 03` |
| C7b-115 | `test_col2_un_anio_tras_la_serie_es_hipotesis_de_titulo_no_entrega` | `1948` no es entrega; «parte del título» es hipótesis contextual; `Zorvak 22 - 1948 (2015)`: 2015 año de edición candidato | `Zorvak 22 - 1948` |
| C7b-116 | `test_col1_col2_segunda_variante_enemigo_oculto` | mismo resultado con otro título de arco | `Zorvak 35 - El Enemigo Oculto 03` → tomo 35, interno 03 |
| C7b-117 | `test_col_el_numero_del_parser_no_se_pierde_i4` | el `18`/`35` del parser queda en `principal ∪ alternativas` | casos 1 y 3 |
| C7b-118 | `test_col_el_anio_gana_a_rs_tit1_con_cuatro_anios_correlativos` | **≥ 4 años correlativos** (`Zorvak 22 - 1945…1948`): alcanzan el umbral mínimo de `RS-TIT1` y aun así la protección firme del año prevalece; con 3 años la prueba no discriminaría (podría pasar con la precedencia mal implementada) | caso 2 con hermanos |
| C7b-119 | `test_col_sin_palabras_de_titulo_no_activa_col2` | `Zorvak 99 - 04` no se lee como arco con orden interno; sigue `RS-TIT1` | negativa |
| C7b-120 | `test_col_no_hay_excepciones_por_titulo_concreto` | análisis estático: ningún nombre de serie ni de arco en el módulo | — |
| C7b-121 | `test_col_la_lectura_es_hipotesis_y_e4_recibe_desconocida` | I-1, D-7 | — |
| C7b-122 | `test_tit1_primera_cifra_constante_y_segunda_correlativa_prefiere_titulo` | `Zorvak 99 - 01…04` sin subtítulo de arco → `RS-TIT1` (Q-15c A) | A |
| C7b-123 | `test_col_primera_cifra_correlativa_y_segunda_reiniciada_por_arco_prefiere_col1_col2` | `Zorvak 17 - El Reino Perdido 02 … 22 - 1948` → `RS-COL1/2`, tomos 17–22 (Q-15c B) | B |
| C7b-124 | `test_col_marcadores_explicitos_de_tomo_y_parte_prevalecen_sobre_el_patron` | `Zorvak Tomo 99 - Parte 01…04` → `RS-TOMO` y partes (Q-15c C) | C |
| C7b-125 | `test_col_ambas_cifras_progresan_sin_subtitulo_es_indeterminada` | ambas cifras progresan, sin evidencia diferenciadora → `indeterminada`, alternativas conservadas (Q-15c D) | D |
| C7b-126 | `test_col_cuatro_anios_consecutivos_nunca_se_convierten_en_entregas` | una carpeta con cuatro años consecutivos conserva los años protegidos | años |
| C7b-127 | `test_col_una_observacion_contextual_no_se_cuenta_dos_veces_via_tit1_y_col1` | una única observación no suma en `RS-TIT1` y `RS-COL1` (I-8, C7b-82…84) | — |
| C7b-128 | `test_col_dos_colecciones_mezcladas_en_una_carpeta_no_se_refuerzan` | los grupos comparables no se mezclan (título normalizado distinto) | — |
| C7b-129 | `test_col_carpeta_de_recopilatorios_con_rangos_sucesivos_conserva_los_intervalos` | rangos sucesivos (`01-04`, `05-08`…) no se convierten en título ni en tomo | — |
| C7b-130 | `test_col1_condiciones_provisionales_una_prueba_por_umbral` | con 3 archivos, 3 valores, sin 3 consecutivos, título no común, sin segunda estructura o con dos marcadores contradictorios → solo candidato (parametrizada, 6 casos; el sexto, enmendado: antes bastaba un «Tomo 23») | `Zorvak 17…22` |
| C7b-134 | `test_col1_hermano_con_tomo_compatible_no_cambia_las_preferencias` | añadir un «Tomo» compatible deja idénticas las resoluciones de los demás | `Zorvak Tomo 8`, `Zorvak Tomo 18 - El Reino Perdido` |
| C7b-135 | `test_col1_recopilatorio_aislado_no_invalida_la_coleccion` | ídem con un rango, un volumen o una parte | `Zorvak 17-20`, `Zorvak Vol 2` |
| C7b-136 | `test_col1_marcador_contradictorio_propio_solo_protege_ese_archivo` | el archivo se abstiene; los demás no cambian; no cuenta para los umbrales | `Zorvak 23 - El Reino Perdido 07 (Tomo 5)` |
| C7b-137 | `test_col1_un_solo_numero_en_conflicto_se_protege_sin_bloquear_el_resto` | condiciones (a)–(d), un N cada vez | `Zorvak Tomo 18 - La Torre Hueca`, `Zorvak #18` |
| C7b-138 | `test_col1_dos_sistemas_incompatibles_impiden_la_preferencia` | (a)–(e) con dos o más N: abstención de todo el grupo | `Zorvak #17`, `Zorvak #18` |
| C7b-139 | `test_col1_orden_y_duplicados_no_cambian_el_resultado_con_hermanos_marcados` | permutar o duplicar no cambia nada | — |
| C7b-140 | `test_col1_lo_protegido_no_completa_los_umbrales` | si sin lo protegido quedan < 4 valores, nadie se prefiere | `Zorvak 17…20` |

**Trazabilidad** (criterio → prueba → ejemplo sintético):

| Criterio (PO) | Pruebas | Ejemplos |
|---|---|---|
| P1: tomo = número tras la serie | C7b-112, C7b-114, C7b-116, C7b-117 | `Zorvak 18 - …`, `Zorvak 35 - …` |
| P2: orden interno = cifra final tras el título del arco | C7b-113, C7b-114, C7b-116 | `… Perdido 03`, `… Oculto 03` |
| P2/Q-15a: el año no es entrega; «parte del título» es hipótesis contextual | C7b-115, C7b-118, C7b-126 | `Zorvak 22 - 1948`, `… (2015)` |
| Consecuencia: el orden interno no desplaza la numeración de la colección | C7b-114 | `Zorvak 18 - El Reino Perdido 03` |
| Q-15b: condiciones para preferir `RS-COL1`; independencia frente a `RS-TOMO` | C7b-123, C7b-124, C7b-127, C7b-130 | B, C |
| Q-15c: patrón «99» frente a colección | C7b-119, C7b-122, C7b-123, C7b-124, C7b-125 | A, B, C, D |
| Robustez (mezcla, recopilatorios) | C7b-128, C7b-129 | — |
| Condición 6 enmendada: contradicción propia, compatible o de sistemas | C7b-130, C7b-134…140 | — |

### 12.6 Integración de edición original y contenidos recopilados (adjudicación 84/85)

Estas pruebas son la garantía de integración pedida por el PO: un rango marcado `USA` no proporciona por sí
solo el número editorial de la edición española.

| Id | Prueba | Qué comprueba |
|---|---|---|
| C7b-131 | `test_integracion_rango_usa_1_12_no_da_numero_editorial_espanol` | `Zorvak [ZVv2 #1-12 USA]`: `principal=None`; ninguna lectura `numero_editorial` con `ambito=publicacion`; `rango_contenidos` con `ambito=recopilatorio`; `v2` como `volumen` con `ambito=edicion_original`; `resolucion=indeterminada`; incertidumbres `edicion_original_sin_numero_editorial` y `composicion_recopilatorio` |
| C7b-132 | `test_integracion_rango_usa_1_5_no_da_numero_editorial_espanol` | `Quendel [QK #1-5 USA]`: sin `principal`; `rango_contenidos` (`ambito=recopilatorio`); `resolucion=indeterminada`; no acredita composición |
| C7b-133 | `test_integracion_ambito_no_se_confunde_con_sistema` | `Zorvak [ZVv2 #2 USA]` → `numero_edicion_original`; `Zorvak #2` → `numero_editorial` (`ambito=publicacion`); `Zorvak [ZVv2 #1-12 USA]` → `rango_contenidos`; el `ambito` no se deduce del `sistema` ni de la ausencia de marcador |

Los casos reales 84 y 85 de la hoja privada son el origen de estas pruebas; los nombres de la tabla son
sintéticos y conservan la estructura (`ZVv2`/`#1-12 USA`, `#1-5 USA`).

C7b-133 comprueba además el encaje de §6.5: marcador en otro grupo sin efecto, `v2` recuperado solo como hipótesis e hipótesis del parser con el `ambito` heredado.

### 12.7 Precisiones para poder probar 7b-1 (2026-12-22; coordinación, a revisar por el PO en la PR de implementación)

Al escribir las pruebas, estos puntos admitían más de una lectura. Se fija la más prudente; ninguno cambia un resultado aprobado.

| # | Punto | Se fija |
|---|---|---|
| 1 | `Zorvak 99 - 100` (§6.3) y `Zorvak 164 - 169` (C7b-10) tienen la misma forma | la lectura «título + número» solo existe si la `serie` del parser termina en la primera cifra y su número es la segunda (evidencia 1). Si no, es solo rango. Sigue sin decidir por sí sola |
| 2 | Función del **orden interno** (`RS-COL2`): no está en el vocabulario de §4.2 | `candidato` con `detalle.papel = "orden_interno"`; no se amplía el vocabulario |
| 3 | `principal` cuando se prefiere `RS-COL1` | es la lectura `tomo` de la colección, con `ambito=publicacion`, en estado hipótesis. En ningún otro caso `principal` es un tomo |
| 4 | I-2 y C7b-22 exigen `RS-D*` para `preferida`; `RS-TIT1` y `RS-COL1` la producen con umbrales aprobados | `resolver_numeracion` nunca da `preferida`; `resolver_carpeta` solo por esas dos reglas |
| 5 | Evidencia 2 (catálogo) frente a «solo si todas» los umbrales (§6.3) | los umbrales definen el patrón de carpeta; un `titulo_catalogo` igual a «título + cifra» también basta si no hay evidencia fuerte en contra. Un título distinto es neutral |
| 6 | Palabras sin cifra que observa 7a (`Annual`, `acumulado`…) | se conservan en `contexto`, campo nuevo de `NumeracionResuelta`; no son lecturas |
| 7 | `base`, `sufijo` y `decimal` de 7a | viajan en `detalle.componentes` de la lectura de su número, con literal, posición, regla y estado |
| 8 | Número de «N de M» | `literal` conserva la expresión entera; el ordinal va en `detalle.numero` y el total en `detalle.total_declarado` |
| 9 | «Tomo N» sin otra lectura | incertidumbre `numero_o_volumen`: no se sabe si es publicación, recopilatorio o volumen |
| 10 | Candidatos sin atribuir y ningún número editorial (`Zorvak 22.1`) | `sin_numero`, como en `RS-F4`; el candidato va a `alternativas` |
| 11 | Clasificación de sombra (C7b-25, 26, 56, 60) | módulo aparte, `core/numeracion_sombra.py`: funciones puras, sin herramienta ni acceso a datos |
| 12 | C7b-52 (H-04) | sigue sin equivalente fiel; la prueba solo fija que `12 - Zorvak 2` conserva la posición y no la promueve |
| 13 | `RS-COL1`/`RS-COL2` cuando el parser y 7a coinciden en la última cifra | no se aplican: la clase A nunca queda indeterminada (S-6) |
| 14 | Identificadores internos que faltaban en §6 | `RS-NUM` (número escrito sin más), `RS-P2` (aniversario, resolución, páginas, `X+66`), `RS-EDICION-V` (el `v2` de §6.5), `RS-TOMO-TOTAL` (el «N de M» de un tomo) y `RS-SIN` (lo que ninguna regla reconoce se conserva sin atribuir) |
| 15 | Tamaño provisional del módulo (§5.0, condición 6: ≤ 400 líneas) | **≤ 600, aprobado por el PO (2026-12-22)** como límite provisional de revisión arquitectónica. Con §12.8 está en **600 justas**: lo siguiente que crezca exige separar antes la resolución por carpeta o el adaptador de E4 |
| 16 | Anual con número propio marcado y otra cifra suelta detrás (`Zorvak Anual #19 Quendel 5`), hallado al medir la muestra | `indeterminada` con ambos: si el parser da el número propio y el «número de serie» es solo una cifra suelta sin `#`, `RS-R5a` no basta para elegirla |

### 12.8 `RS-ANIO-N`: cifra suelta pegada a un año del título (PO, 2026-12-22)

**Problema.** En `061.- Zorvak_2001_07(Quendel)`, 7b-1 elegía `07` como resolución `unica`. El nombre no lo justifica: `2001_07` admite, al
menos, título con año + número, título + fecha (año y mes) y título con año + posición dentro de un evento.

**Condición** (las tres a la vez):

1. la cifra es un número **suelto** de 7a (`D3-SUELTO`): sin `#` ni otro marcador;
2. va **pegada** a un año del título (`anio-en-titulo`): entre ambos solo hay separadores, ninguna palabra ni paréntesis;
3. el parser vigente **no** da esa cifra como número.

**Efecto.** La cifra se conserva como `candidato` sin atribuir, no hay `principal`, la resolución es `indeterminada` y E4 la recibiría como
`DESCONOCIDA`. El año sigue descartado y la posición `061`, conservada.

**Límites.** La condición 3 es la guarda de S-6 (la clase A nunca queda indeterminada), **no una prueba** de que el número sea correcto: que el
parser y 7a coincidan es una sola evidencia. Por eso `Zorvak 2001 07` sigue `unica`, como hasta ahora. Con palabras entre el año y la cifra
(`Zorvak 2001 Quendel 07`) tampoco se aplica: no hay lectura de fecha ni caso medido.

| Id | Prueba | Aserción | Ejemplo |
|---|---|---|---|
| C7b-141 | `test_anio_en_titulo_y_cifra_suelta_se_abstiene` | sin `principal`; 07 `candidato` en `alternativas`; año y posición no compiten; a E4, `DESCONOCIDA` | `061.- Zorvak_2001_07(Quendel)` |
| C7b-142 | `test_anio_en_titulo_misma_forma_misma_abstencion` | no depende del separador, del prefijo, del año ni del tamaño de la cifra | `Zorvak_2001_07(Quendel)`, `Zorvak 2001 - 07` |
| C7b-143 | `test_anio_en_titulo_no_penaliza_numeros_legitimos` | siguen `unica` con su número | `Zorvak 1976 02 [Quendel]`, `Zorvak (2001) 07`, `Zorvak - 01 - Editorial - 2021` |
| C7b-144 | `test_anio_en_titulo_un_marcador_devuelve_el_numero` | metamórfica: añadir `#` o quitar el año basta para que vuelva a ser `unica` | `061.- Zorvak_2001_#07(Quendel)` |
| C7b-145 | `test_anio_en_titulo_en_carpeta_tampoco_se_prefiere` | ni una serie de hermanos correlativos lo convierte en `preferida` | `…_2001_01` a `…_2001_06` |

## 13. PENDIENTE DE MEDICIÓN (no se cierra en esta PR)

Retenido por decisión del PO hasta la segunda medición diagnóstica. **Ninguno de estos puntos se infiere de la primera medición.**

| Id | Pendiente | Qué decide | Dónde |
|---|---|---|---|
| PM-1 | ~~Reparto de los 520~~ **MEDIDO** (§13.1, sin validación humana). **Sigue pendiente:** cuántos de los 316 «descartado» son realmente el número (adjudicación) y si basta `indeterminada` con alternativas | reglas de preferencia | §5.3 |
| PM-2 | ~~Origen de los 43~~ **MEDIDO**: todos por `D3-SUELTO` (10 donde el parser había tomado un año; 32 con el número del parser descartado como `cifra-en-titulo`). **Sigue pendiente:** en cuántos acierta cada lado | si `RS-D*` ha de existir | §5.3, §13.1 |
| PM-3 | **¿Gana el prefijo de posición al número editorial en algún caso real?** La medición lo cita **dentro de los 32** de `D3-SUELTO` (sin desglosar cuántos). **Sigue sin equivalente sintético fiel** (§14, H-04), así que **no se atribuye a ninguna regla** hasta tenerlo | si hace falta una regla `RS-D1` o es un defecto de 7a | §6, `RS-F3/F4` |
| PM-4 | Tasa de acierto de `principal` en la muestra adjudicada (S-7), proporción máxima de `indeterminada` (S-8), coste (S-9) | criterios de salida | §9.3 |
| PM-5 | Umbral de «función confirmada» que E4 admitirá (D-7) | si E4 puede descartar con 7b | §8.3 |
| PM-6 | Tratamiento de `Año N` argumental (`RS-A1`) y de las 350 «letras sin atribuir» | si se promueven a lectura propia | §6 |
| PM-7 | **El cierre de la spec sigue pendiente de la adjudicación de la muestra (hoja de 92 archivos)**; tamaño/semilla de la muestra estratificada y quién adjudica | | §9.2 |
| PM-8 | Si la sombra S1 se hace sobre la Pi y con qué tanda de autorización | | §9.1 |
| PM-10 | **`RS-TIT1`:** umbrales **aprobados como provisionales** (PO, 2026-12-18: ≥ 4 archivos, ≥ 4 valores, ≥ 3 consecutivos, unanimidad de título y primera cifra, copias no refuerzan, abstención); **sigue pendiente medirlos**: qué parte del 52,9 % se recupera, falsos positivos sobre rangos auténticos y si el umbral de 3 consecutivos es el adecuado | pasar de provisional a definitivo / regla `RS-D*` (I-2) | §6.3 |
| PM-11 | **`RS-COL1`:** umbrales provisionales (≥ 4 archivos, ≥ 4 valores, ≥ 3 consecutivos, título común, segunda estructura independiente, sin marcadores contradictorios): medir recuperación y falsos positivos sobre colecciones reales | pasar de provisional a definitivo | §6.4 |
| PM-9 | Prevalencia de dobles numeraciones, rangos con sufijo y posiciones intercaladas (de las evidencias cualitativas 0B) | si merecen regla propia o se quedan en `indeterminada` | §6 |

### 13.1 Segunda medición diagnóstica (2026-12-15; Pi, solo lectura; **sin validación humana**)

Agregados aportados por el PO; no se reproducen aquí. Build `f8643cf6`, `numeracion.py` SHA-256 `e42ab767…`. Son **datos descriptivos**, no
adjudicación: no dicen cuál de las dos lecturas es la correcta.

**Reparto de los 520 «solo parser»** (384 vinculados, 136 pendientes; 84 carpetas; 143 formas de nombre distintas). Reparto
**exclusivo** por prioridad volumen > entrega > número propio > rango > secundaria > candidato > posición > año > decimal > descartado > perdido:

| Función de 7a que contiene la cifra del parser | Exclusivo | Solape (aparece aunque haya otra) |
|---|---|---|
| descartado | 316 | 320 |
| número propio | 90 | 91 |
| candidato sin atribuir | 36 | 37 |
| volumen | 31 | 31 |
| perdido (ninguna expresión la contiene) | 22 | — |
| año | 14 | 14 |
| entrega | 11 | 11 |
| rango / secundaria / posición | 0 / 0 / 0 | 1 (rango) / — / — |
| decimal | — | 1 |

De los 316 «descartado»: 296 por `cifra-en-titulo`, 26 por `cifra-pegada-a-letra`, 2 por `cifra-letra-en-titulo`, 1 por aniversario (hay solape).
**Consecuencias para el diseño:** (a) la mayor parte del grupo C es **C2a** (7a **descartó** la cifra: 316), de ahí las protecciones **revisables**
(§5.2 paso 2); **C2b** (36) es otra cosa: 7a **no descartó**, dejó un candidato sin atribuir. Se miden y tratan **por separado**
(no se agrupan; su suma aritmética 352 no es una categoría); (b) C1 (número propio 90, volumen 31, entrega 11 = 132) es lo que 7b separa por
`RS-F*`/`RS-R5`; (c) el año (14) lo resuelve la protección firme; (d) **C3: 0 exclusivos** (1 solape con rango): el parser actual no «elige un
extremo» en este grupo.

**Los 43 «distintos»** (29 vinculados, 14 pendientes): **todos** los produce la regla `D3-SUELTO`; en **10** el parser actual había tomado un
año; en **32** el número del parser queda descartado como `cifra-en-titulo` (dos números separados por el título: gana el último; prefijo de
posición que gana al número editorial; rango con espacios `164 - 169` → 169, **viola R4**). → H-01, H-07.
**Los 9 exclusivos de 7a** (5 eran «pack/rango» en el parser): `Año N #25 - Anual` → 25 + tipo; `(#0)` → 0; `#1-5 USA` → 1 con el 5 descartado (R4). → H-10.
**Sufijos:** de 50 `N_sufijo` de 0A, 30 reconocidos y 20 descartados (13 con volumen); ningún sufijo exclusivo de 7a. → H-09.
**Sin número:** 468 (0A, no pack, patrón `sin_numero`) + 25 packs que 0A clasifica «rango» = 493.

**Límite de población:** las huellas de población y resultados de 0A **difieren** de las del 2026-12-14 (vinculados 4698 → 4699; tamaño de
carpeta, 3 casillas; tramo candidato 4402 → 4397; iguales 6007/6004/482/933/5231). Solo se puede decir «casi la misma población»; el informe
previo no guardó identificadores (§9.2, S-11).

**Qué sigue pendiente tras esta medición:** acierto real de cada lado (adjudicación humana de la hoja de 92 archivos que prepara el PO fuera
del repo), reglas `RS-D*`, umbrales S-7…S-10, prevalencia de rangos con sufijo y posiciones intercaladas (PM-9), `Año N` (PM-6).

### 13.2 Cruce de la muestra con 7a.2 (2026-12-22; en local sobre la medición del 2026-12-21; **sin validación humana**)

La referencia es el **dictamen técnico** vigente (la revisión posterior de 69 casos más los 21 de la colección con arcos), **no** una
adjudicación humana. Son 90 archivos de la muestra: 63 con número candidato y 27 indeterminados. Quedan fuera los casos 84 y 85 (§6.5) y los cinco del título «99»,
que tienen dictamen aparte. Un primer cruce (17/22/26 sobre 65) usó una versión anterior del dictamen y **queda sustituido** por este.

| Resultado | Parser vigente | 7a.2 (`numero_escrito`) |
|---|---:|---:|
| Coincide con el candidato | 49 | 13 |
| Número diferente | 13 | 22 |
| Sin número | 1 | 28 |
| Da número en un caso indeterminado | 21 | 9 |
| Sin número en un caso indeterminado | 6 | 18 |

**Cómo leerlo.** El parser vigente elige un número; 7a.2 representa expresiones y funciones posibles. El 13 de 63 es coincidencia directa de
`numero_escrito`, **no** una tasa de precisión de 7a.2. Dar número en un caso indeterminado **no** es un error acreditado.

Los 50 casos sin coincidencia de 7a.2 **no** los cubren solo `RS-COL1`/`RS-COL2`:

| Grupo | Patrón o función que conserva la cifra candidata | Casos |
|---|---|---:|
| Número diferente (22) | colección y numeración interna del arco (`RS-COL1`/`RS-COL2`) | 18 |
| | cabecera y orden del arco | 3 |
| | número propio de anual y ordinal secundario | 1 |
| Sin número (28) | descartada por forma (revisable, §5.2) | 13 |
| | número propio | 7 |
| | candidato sin atribuir | 6 |
| | volumen | 2 |

PM-10 y PM-11 siguen siendo umbrales **experimentales**: este cruce no los mide, porque 7b no está implementada.

### 13.3 Medición de 7b-1 implementada (2026-12-22; en local, sobre la medición del 2026-12-21)

Sin tocar la Pi, sin escrituras y sin abrir archivos. Los mismos 97 archivos para el resolutor y para el parser vigente. **Los dictámenes
técnicos y las adjudicaciones del PO van por separado**: los técnicos no son verdad humana.

| Resultado | PO (28): 7b-1 | PO (28): vigente | Técnico (69): 7b-1 | Técnico (69): vigente |
|---|---|---|---|---|
| Selección coincidente con el dictamen | 26 | 23 | 7 | 31 |
| Número conservado como alternativa, sin elegir | 0 | — | 34 | — |
| Selección discrepante | 0 | 3 | 0 | 10 |
| Abstención con candidato conocido (el número no aparece) | 0 | 0 | 1 (H-11) | 1 |
| Sin número dictaminado y se abstiene | 2 | 2 | 27 | 6 |
| Sin número dictaminado y aun así da uno | 0 | 0 | 0 | 21 |

Sobre los 68 con número dictaminado: el parser vigente coincide en 54, discrepa en 13 y falta en 1; 7b-1 selecciona 33, no discrepa en ninguno,
conserva 34 como alternativa y falta en 1. **Antes de la enmienda de `RS-COL1`** (§6.4) seleccionaba 12 y conservaba 55: los 21 de diferencia son
una sola colección, bloqueada por dos hermanos con «Tomo». Ninguna otra resolución de la población cambió. Los 21 son de una única colección: la mejora no demuestra que la regla
generalice.

La muestra **no es ciega**: sirvió para escribir las reglas, y tanto la única selección discrepante (§12.7, punto 16) como el bloqueo se corrigieron
tras verla. Estas cifras no acreditan precisión real.

**Las 34 alternativas pendientes, por causa** (ninguna se resuelve sin regla y aprobación): 11 en que 7a descarta por forma la cifra que da el
parser; 8 anuales y especiales (número propio o de serie); 6 en que el número es la cifra inicial, posible posición; 3 volúmenes; 3 con cifra
inicial del número y orden interno al final, con prefijo de posición; y 3 de una saga con dos numeraciones de colección.

**Población completa (6182):** `unica` 5066 (81,9 %), `preferida` 48 (27 `RS-TIT1`, 21 `RS-COL1`), `indeterminada` 1068 (17,3 %); violaciones de
R4: 0; números del parser perdidos: 0; clase A siempre `unica` (5050 de 5050). De 28 archivos con forma `RS-COL1`, 7 siguen indeterminados.
Sobrecoste mediano ~0,1 ms por nombre en un PC de desarrollo (sin medir en la Pi). PM-11 **sigue abierta**: hay una sola colección real que la activa.
`RS-ANIO-N` (§12.8) cambió **una** resolución de toda la población. Otros 10 archivos tienen un año del título pegado a una cifra suelta: en
todos el parser vigente lee esa misma cifra y siguen `unica`.

**Umbral de conflictos de `RS-COL1`: aceptado por el PO para el módulo experimental (2026-12-22), con PM-11 abierta.** Es conservador, pero
discontinuo. Carpetas sintéticas con dos arcos y ningún, uno o dos `#N` contradictorios (archivos preferidos):

| Archivos de la colección | Sin conflicto | Un conflicto | Dos conflictos |
|---|---:|---:|---:|
| 4 | 4 | 0 | 0 |
| 8 | 8 | 7 | 0 |
| 40 | 40 | 39 | 0 |

Dos conflictos bloquean 38 archivos coherentes de 40. No se sustituye por un porcentaje hasta tener más colecciones independientes.

**Las `unica` de clase E** (7b elige en contra del parser), revisadas una a una. En la primera medición eran **8**; tras §12.7 (punto 16), **7**;
tras §12.8 **quedan 6**:

| Forma (sintética) | Casos | Diagnóstico |
|---|---|---|
| `Zorvak - 01 - Editorial - 2021` | 6 (las que quedan) | el parser toma el año; el dictamen técnico coincide con 7b en el número, pero lo llama **tomo** y 7b `numero_editorial`: la función sigue sin acreditar |
| `061.- Zorvak_2001_07(Quendel)` | 1 | descartar el año era correcto; **elegir `07` no estaba justificado**. **Corregida**: ahora se abstiene con 07 como candidato (§12.8) |
| `Zorvak Anual #19 Quendel 5` | 1 | selección errónea, **ya corregida**: ahora se abstiene (§12.7, punto 16) |

## 14. Hallazgos de 7a (registrados como historia/hallazgo; **no se corrigen en esta PR**)

H-01…H-06 se verificaron ejecutando; H-07…H-10 proceden de la 2.ª medición (§13.1). De sus patrones se **reprodujeron** `Zorvak.02`, `02a (Tavira 3)`, `Vol 02 12a` y `12 Zorvak Vol 02` (7a: `12` candidato + volumen; **el parser da `12`**, o sea el prefijo como número); **no** se reprodujeron `Tomo N` ni `#1-5 USA` con equivalentes mínimos (se anota, no se afirma). Verificados ejecutando `observar_numeracion` y `parse_comic_filename` de `origin/main` (`f8643cf6`) sobre nombres **sintéticos**.
`numero_escrito` = vista de 7a; «parser» = `issue_number` actual.

| Id | Hallazgo | Caso sintético (reproducido) | 7a | Parser | Causa | Qué viola | Propuesta |
|---|---|---|---|---|---|---|---|
| **H-01** | El tratamiento de un rango **depende de los espacios** | `Zorvak 164-169` | rango, sin `numero_escrito` | `''` | `_RE_RANGO_SIN` exige el guion pegado (§3.5 L.16 de 7a) | — (consistente con L.16) | — |
| | | `Zorvak 164 - 169` | `164` descartado (`cifra-en-titulo`); `numero_escrito` **169** | `164` | con espacios, no es rango (L.16); `numero_suelto` elige «el último» (`numeracion.py:454-473`) | **R4**: un extremo se vuelve número | **BL-INT7a.1** (decisión del PO sobre L.16); 7b la **neutraliza** (C7b-10) |
| | | `Zorvak #164 - 169` | rango (con `#` se admiten espacios) | `164` | L.16 | — | contraste: con `#` es rango |
| **H-02** | Cifra+letra pegada **sin `#`** se descarta como título | `Zorvak 12B` | `12B` → `cifra-letra-en-titulo` | `12B` | P5/§3.5.14 (diseño: `3D`, `2000AD`) | pérdida de **identificación** respecto al parser | 7b conserva la del parser como alternativa (`PA-ISSUE`) y la marca `solo_parser_actual` |
| **H-03** | «**Año N**» argumental se descarta | `Zorvak #03 Año 2` | `2` → `cifra-en-titulo` | `3` | no hay regla de «Año N»; `_RE_ANIO` solo reconoce 1900–2099 | información | `RS-A1` (§13, PM-6) |
| **H-04** | **Prefijo de posición vs número editorial**: no reproducido como defecto | `12 - Zorvak 2` → 12 posición, 2 número; `12 - Zorvak Vol 2` → 12 `candidato` **sin** número editorial (el parser da `2`, que es el volumen) | ver caso | | `POS-CANDIDATO` cuando no hay otro número editorial | ¿el prefijo era el número? **no se sabe** | **no atribuido a regla** (PM-3). Se necesita un equivalente sintético fiel de la observación del PO antes de abrir historia |
| **H-05** | El parser **contamina `serie`** con la palabra de tipo | `Zorvak Parte 1` → `serie='Zorvak Parte'`; `Zorvak Annual #01` → `serie='Zorvak Annual'`; `Zorvak #12 (1998) Annual 2` → `serie='Zorvak #12 Annual'` | `serie` heredada | idem | defecto del **parser vigente** (7a no lo corrige, §3.5.12) | | **BL-INT7c** (§0.1) |
| **H-07** | **`D3-SUELTO` produce los 43 «distintos»** (2.ª medición, §13.1): el número suelto «el último que cierra el nombre» gana a otros candidatos | `Zorvak 164 - 169` (extremo inicial descartado = R4, ver H-01); «dos números separados por título: gana el último»; «prefijo de posición que gana al número editorial»; en 10 el parser había tomado un año | `numero_suelto` (`numeracion.py:454-473`) | **R4** y la prioridad de la forma sobre la función | **BL-INT7a.1** (`D3-SUELTO`); 7b lo neutraliza con `RS-V*` y la competencia conjunta |
| **H-08** | **Número suelto tras el título o tras «Tomo»** se descarta como `cifra-en-titulo` (296 de los 316 descartados) | `Zorvak.02` (reproducido: 7a descarta `cifra-en-titulo`; parser `2`). `Zorvak Tomo 3` **no** reproduce la pérdida (7a da `3` por `D3-SUELTO`): el patrón de la medición con «Tomo N» necesita otro equivalente sintético | descartado `cifra-en-titulo` | `2` | «tomo» **no está en el vocabulario cerrado** (A1–A7) y `numero_suelto` exige cierre o paréntesis/guion/tipo | información; **no se recupera como número** | ¿laguna de 7a o la cubre 7b? Propuesta: 7b lo conserva como alternativa revisable (`RS-V*`) y propone `tomo` al vocabulario como **pregunta del PO** (Q-11) |
| **H-09** | **Sufijos con letra descartados:** de 50 `N_sufijo` de 0A, 7a reconoce 30 y descarta 20 como `cifra-letra-en-titulo` (13 además con volumen); **ningún sufijo exclusivo** de 7a | `Zorvak Vol 02 12a` (reproducido: `12a` → `cifra-letra-en-titulo`, volumen 2; parser `12a`); `Zorvak 02a (Tavira 3)` (reproducido: `02a` descartado, `3` secundaria; parser `2a`) | descartado + secundaria | sufijo | P5 aplicado sin `#`; el número del subtítulo pasa a secundaria | pérdida de **identificación** respecto a 0A | 7b conserva la cifra como alternativa revisable; ver H-02 |
| **H-10** | **Formas con `R4` y cero** (los 9 exclusivos de 7a) | `#1-5 USA` → `1` con el `5` descartado (**R4**; patrón de la medición: el sintético `Zorvak #1-5 USA` **no** lo reproduce, 7a da rango, parser `''`); `Zorvak (#0)` → `0` (correcto, E4 lo conserva); `Año N #25 - Anual` → 25 + tipo | | | extremo de rango convertido en número | **R4** | `RS-R4` |
| **H-06** | **Vista parcial**: `numero_escrito` es `None` donde hay información | `Zorvak Vol 02`, `Zorvak Parte 1`, `Zorvak Annual #01` | volumen / parte / propio **sin** número editorial | `2`, `1`, `1` | no es defecto: es la separación de funciones | | La resuelve 7b (`RS-F1/F2/R5`) |
| **H-11** | «**de M**» / «of M» sin ordinal se toma por total de entregas aunque sea parte del título (2026-12-22) | `Zorvak 70 The Spirit of 2000`; `Zorvak 70 La sombra de 2000` | `70` descartado (`cifra-en-titulo`); `entrega` con `parte` nula y total 2000 | `2000` | `_RE_N_DE_M` hace opcional la primera cifra | información: el año del título deja de verse como año | corrección en BL-INT7a.3 (`especificacion-BL-INT7a3.md`) |

### 14.1 H-11: caso legítimo, corrección propuesta y efecto lateral

**Por qué existe el ordinal ausente.** En la medición del 2026-12-21 (6182 archivos) hay 9 entregas `D11-N-DE-M` sin ordinal: 7 legítimas (5 con la
forma `Zorvak 01 (de 05)` y 2 con la forma `Zorvak #1(de2)`) y 2 defectuosas, con la forma `… of 2000`. Las 70 con ordinal no están afectadas.
(Recuento corregido el 2026-12-23: decía 5 legítimas y 72 con ordinal.) **La corrección está en [`especificacion-BL-INT7a3.md`](especificacion-BL-INT7a3.md).**

**Corrección propuesta:** admitir el ordinal ausente **solo** si «de M» / «of M» va justo tras un paréntesis de apertura. Ensayada en una copia aislada (sin
fusionar), cambia 2 archivos de 6182, los defectuosos: `2000` pasa a `anio`. El `70` **sigue** descartado por forma; recuperarlo es tarea de 7b.

| Caso sintético | Hoy | Con la corrección |
|---|---|---|
| `Zorvak 70 The Spirit of 2000` | entrega, total 2000 | `anio` 2000, sin entrega |
| `Zorvak 01 (de 05)` | `01` + total 5 | igual |
| `Zorvak (de 12)`, `Zorvak 3 of 12`, `Zorvak Tomo 3 de 5` | entrega | igual |
| `Zorvak de 6` | entrega, total 6 | `numero_escrito` 6 |
| `Zorvak 70 La noche de 12` | entrega, total 12 | `numero_escrito` **12**, no 70 |

**Efecto lateral (Q-16), resuelto por el PO el 2026-12-23:** en las dos últimas filas la cifra queda **sin atribuir** (`candidato`), no
`numero_escrito` como en el ensayo. No aparecen en la biblioteca medida.

## 14 bis. Anexo A — Enmienda M a la especificación de 7a (vocabulario: «Tomo»)

**Resolución del PO (2026-12-15; contrato ampliado 2026-12-17):** «Tomo» entra en el vocabulario de 7a mediante **enmienda numerada**. Esta es su redacción; **no modifica**
`especificacion-BL-INT7.md` ni `core/numeracion.py` en esta PR: **la implementación es una historia aparte** (**BL-INT7a.1**, con su `test:` en rojo).
Se numera **M** por seguir a L en 7a.

**Enmienda M (propuesta de redacción)**

1. §4.1 (vocabulario cerrado): se añade el tipo `tomo`, con palabras `tomo` (completa, insensible a mayúsculas y acentos, literal conservado;
   `tomografía`, `atomo` **no**). Siguen las reglas de A2: una expresión ambigua que forme parte del título se conserva como título.
2. §3.2 / §7.1: nueva **función candidata propia `tomo`** (D6 bis) con su número (`Tomo 3` → `tomo`, `3`). Estado **hipótesis**; regla `VOC-TOMO`.
3. Semántica: «Tomo N» **puede ser** (a) una publicación numerada, (b) un recopilatorio, (c) un volumen; la presencia de la palabra **por sí sola
   no determina cuál**. Se anota en `detalle["posibles"]` = `["publicacion_numerada", "recopilatorio", "volumen"]`, sin elegir (V1: no se promueve a
   observación). **No** es `numero_escrito` ni `volumen` (no se mezcla con `Vol N`, D8, ni con el glosario §14: «volumen» ≠ «tomo»).
4. El número de «Tomo N» **no** se descarta como `cifra-en-titulo` (cierra la parte de H-08 que afecta a la palabra «Tomo»).
5. `tomo` sin número no genera expresión numérica (queda en el título).
6. §8 (superficie): «tomo» **no está en el glosario de CLAUDE.md §14** como término propio; se añadiría allí (con la distinción respecto a «volumen») antes de usarse en pantalla.

| Criterio | Prueba (nombrada; en 7a, historia aparte) | Qué comprueba |
|---|---|---|
| C-73 | `test_numeracion_tomo_n_tiene_funcion_candidata_propia` | `Zorvak Tomo 3` → tipo `tomo` hipótesis + número 3 |
| C-74 | `test_numeracion_tomo_no_determina_publicacion_recopilatorio_o_volumen` | `posibles` con las tres opciones; ninguna elegida |
| C-75 | `test_numeracion_tomo_no_es_volumen_ni_numero_escrito` | `Vol 2` sigue siendo volumen; `Tomo 3` no genera `numero_escrito` ni `volumen` |
| C-76 | `test_numeracion_tomo_palabra_completa_insensible_y_literal` | `TOMO 3`, `tomo 3` sí; `Tomografía 3` no |
| C-77 | `test_numeracion_tomo_sin_numero_no_genera_expresion` | `Zorvak Tomo` |
| C-78 | `test_numeracion_tomo_titulo_ambiguo_queda_en_el_titulo` | `Tomo Rojo` (sin número) sigue siendo título |
| C-79 | `test_numeracion_tomo_no_cambia_parse_comic_filename` | I1/I2 de 7a intactos |

**Propiedad de los criterios (PO, 2026-12-17).** La **implementación** de «Tomo» y sus criterios de reconocimiento son **de BL-INT7a.1**
(PR 1549, `docs/design/especificacion-BL-INT7a1.md`): **C-A1-39…43** (más C-A1-14, que ejecuta C-73…C-79 sin copiarlos y C-A1-15). Aquí **no se
duplican**; esta tabla solo da la correspondencia con los casos del contrato «Tomo» (sin tabla paralela divergente: la 1549 lleva la misma):

| Caso (contrato «Tomo») | Criterio de 7b (Anexo A) | Criterio de 7a.1 (propietario) |
|---|---|---|
| `Zorvak Tomo 3` → Tomo 3 candidato | C-73 | C-A1-39 |
| `Zorvak Tomo 3 #12` → Tomo 3 + número explícito 12 | (contrato) | C-A1-40 |
| `Zorvak Tomo 3 de 5` → Tomo 3 + total declarado 5 | (contrato) | C-A1-41 |
| `Zorvak Vol 2 Tomo 3` → volumen 2 y tomo 3 distintos | (contrato) | C-A1-42 |
| `Zorvak Tomo 03 (1998)` → Tomo `03` + año 1998 | (contrato) | C-A1-43 |
| C-74…C-79 (posibles, no es volumen, palabra completa, sin número, título, `parse` intacto) | C-74…C-79 | C-A1-14 (los ejecuta) |

**Lo que se conserva en 7b es solo la parte de resolución:** `RS-TOMO` (§6) y estas pruebas de **resolución** (no de reconocimiento), que
parten de la salida de 7a.1 ya con `tomo`:

| Id | Prueba | Qué comprueba |
|---|---|---|
| C7b-85 | `test_resolucion_tomo_3_es_candidato_sin_elegir_funcion` | `Zorvak Tomo 3`: función `tomo`, `posibles` intactos, sin `numero_editorial` ni `volumen` |
| C7b-86 | `test_resolucion_tomo_3_con_numero_explicito_12_principal_12` | `Zorvak Tomo 3 #12`: principal 12 (explícito); el tomo conservado aparte |
| C7b-87 | `test_resolucion_tomo_3_de_5_total_no_prueba_entrega` | `Zorvak Tomo 3 de 5`: **consume** la `entrega` de D11 de 7a.1 (`parte=3`, `total=5`) y `tomo`=3, y produce «Tomo candidato 3 de un total declarado de 5». **Matcher:** sin número editorial confirmado por esta expresión. **E4:** sin evidencia de exhaustividad ni de existencia de una entrega concreta (`DESCONOCIDA`, D-7) |
| C7b-90 | `test_rs_tomo_prevalece_sobre_nde_m_sin_marcador` | `Zorvak Tomo 3 de 5` no dispara `RS-F2a` (ni `numero_editorial` candidato 3); `Zorvak 3 de 5` sí |
| C7b-91 | `test_total_declarado_no_es_segunda_evidencia_independiente` | el total 5 de `Tomo 3 de 5` y el `tomo`=3 proceden de la **misma** expresión textual: una sola fuerza (§5.0 bis, I-8); duplicar la representación no cambia el resultado |
| C7b-92 | `test_parte_interna_de_d11_no_es_fragmento_de_publicacion` | el `parte=3` de la `entrega` D11 es **estructura sintáctica**: 7b no lo interpreta automáticamente como fragmento de una publicación (solo con marcador `Parte`, `RS-F2b`) |
| C7b-88 | `test_resolucion_volumen_2_y_tomo_3_no_se_funden` | `Zorvak Vol 2 Tomo 3` |
| C7b-89 | `test_resolucion_tomo_03_conserva_literal_y_anio` | `Zorvak Tomo 03 (1998)`: literal `03`, año aparte |

## 15. Preguntas abiertas para el PO

| Id | Pregunta | Recomendación | Bloquea |
|---|---|---|---|
| Q-1 | **Nombre:** «7b» = resolución semántica; correcciones del parser vigente → «BL-INT7c» (§0.1). ¿Se acepta? | Sí | el nombre del backlog |
| Q-2 | **D-1:** ¿el sistema de numeración entra en E4 como campo propio (B) o en el `ambito` (A)? | **B**, con enmienda de E4-1 y revisión | E4-3 |
| Q-3 | **D-2:** ¿se unifica el nombre `entrega`? (E4 = número editorial; 7a = parte de una entrega) | usar `numero_editorial`/`parte` en 7b y en superficie; no tocar E4 ni 7a ya fusionados | no |
| Q-4 | **D-7:** hasta la medición, el adaptador pasa siempre `DESCONOCIDA` a E4 (E4 no descarta con 7b). ¿Conforme? | Sí (prudencia) | uso de 7b en E4 |
| Q-5 | **H-01:** ¿es intencionado que `164 - 169` (con espacios, sin `#`) no sea rango (L.16)? Si no, ¿entra en BL-INT7a.1? | Revisar L.16: con dos cifras de ≤ 4 dígitos separadas por ` - ` el riesgo de «no ser rango» es mayor que el de serlo | corpus |
| Q-6 | **R8:** ¿se autoriza la fase S1 (Pi, solo lectura, agregados) tras el cierre de la segunda medición? | por tanda, como hasta ahora | sombra |
| Q-7 | **Adjudicación** de la muestra: ¿humana, simulada con subagentes (deuda visible) o mixta? | mixta: subagentes para escala, humana para el 10 % | S-7 |
| Q-8 | **`tomo_unico`** como alternativa sin atribuir para archivos sin número (idea de Kapowarr, convertida en hipótesis): ¿se admite? | Sí, como alternativa sin atribuir; **nunca** como `principal` | no |
| Q-9 | **Orden de historias:** 7b-1 módulo puro y corpus → sombra S0/S1 → decisión de consumo (matcher/E4); numeración vigente en §16. ¿Conforme? | Sí | plan |
| Q-11 | **«Tomo»** (H-08) | **RESUELTA (PO): SÍ**, enmienda **M** (Anexo A); se implementa en **BL-INT7a.1**, que posee sus criterios (C-A1-39…43). **A5/C-52 se mantiene** (prefijo sin otro número = candidato sin atribuir) | — |
| Q-13 | **Arquitectura y motor de resolución** (§0, §1.1) | **RESUELTA (PO, 2026-12-15):** arquitectura aprobada; se adapta el modelo de Rebulk y se construye el componente mínimo propio; sin dependencia nueva | — |
| Q-12 | **Protecciones revisables** (§5.2 paso 2): ¿se acepta que `cifra-en-titulo` y similares sean hipótesis revisables y no veredictos? | **RESUELTA (PO, 2026-12-15): SÍ, con tres condiciones** (§5.2 paso 2) | — |
| Q-15 | **Choques de `RS-COL1`/`RS-COL2` con `RS-TIT1` y `RS-TOMO`** (§6.4): (a) año frente a título numérico, (b) `RS-COL1` frente a `RS-TOMO`, (c) patrón «99» frente a colección | **RESUELTA (PO, 2026-12-22)**: (a) prevalece la protección firme del año, atribución al título = hipótesis; (b) reglas independientes, condiciones provisionales de `RS-COL1`; (c) decide qué cifra es estable y cuál progresa (casos A–D). Queda por confirmar la matización de la redacción anterior de P1/P2 (§6.4, punto 2 del encaje) |
| Q-16 | **H-11:** sin paréntesis, ¿la cifra de «de 12» / «of 12» que cierra el nombre debe poder ser `numero_escrito`, o quedar sin atribuir? | **Resuelta (2026-12-23): sin atribuir** (`candidato`): no se afirma ni un total ni un número | la corrección de H-11, no 7b-1 |
| Q-17 | **Edición original y contenidos recopilados** (casos 84 y 85): función y ámbito propios, distintos del `rango` de la publicación | **RESUELTA (PO, 2026-12-22): SÍ**, incorporada en §4.3 bis, §6.5 y §12.6 (C7b-131…133) antes de 7b-1 | — |
| Q-10 | **Glosario:** «posición de lectura» y los nombres de sistemas de numeración no están en CLAUDE.md §14 | añadirlos antes de cualquier pantalla | superficie |

## 16. Plan y definición de hecho

**Fases** (SDD + TDD; una PR por historia):

1. **7b-0 (esta PR):** especificación en borrador. Diseño avanzable; **cierre retenido** (§13); arquitectura y componente de resolución **decididos** (§0, §1.1).
2. **7b-1 (depende de BL-INT7a.1 solo para recuperar sin «revisables»):** `test:` en rojo (C7b-01…145) → `core/numeracion_resuelta.py` mínimo → `refactor:`. Sin conectar a nada.
   **Condiciones (PO, 2026-12-22): implementación experimental.** Módulo puro, sin matcher, importador ni E4 y sin escrituras en la biblioteca. Se compara con
   el parser vigente sobre los mismos 97 archivos de la muestra y se cuentan **por separado** selección correcta, alternativa conservada, resolución
   incorrecta y abstención. Los dictámenes técnicos y las adjudicaciones humanas se informan en columnas distintas. La validación humana sigue siendo
   necesaria para decidir su paso a producción.
3. **7b-2 (PO, 2026-12-22):** recuperar las 11 alternativas que 7a descarta por forma; historia y especificación propias (BL-INT7b-2).
4. **7b-3 (antes 7b-2):** herramienta de **sombra** S0 (banco sintético) y, con autorización, S1 (agregados). Salida: informe con S-1…S-10.
5. **7b-4 (antes 7b-3):** decisión del PO sobre el consumo (matcher/E4) y su especificación.

**Definición de hecho de 7b-0:** esta especificación fusionada tras revisión del PO **con** §13 resuelto por la segunda medición y las
preguntas de §15 respondidas. **7b-1** estará hecha cuando C7b-01…145 estén en verde, el rojo previo acreditado en la PR, I-3 comprobada
y `docs/BACKLOG.md` con la nota «cómo se cerró» (CLAUDE.md §9).

## 17. Riesgos y límites

- **Dictámenes de 0B:** las seis preguntas de 0B pasan a ser **dictámenes provisionales** (no respuestas del coleccionista) y el **contenido físico** sigue reservado a su validación. Nada de esta especificación los trata como verdad; las evidencias cualitativas 0B citadas (PM-9) son orientativas.

- **Sobrediseño:** 7b añade una capa; si la medición muestra que casi todo es clase A, la capa es pequeña y su valor es la
  **explicación** (R6), no el cambio de número. Por eso la prioridad del PO es información sin perder identificación.
- **«Indeterminada» demasiado frecuente** vuelve inútil la salida: S-8 lo acota (pendiente).
- **Coincidir no es acreditar:** el parser actual y 7a no son observadores independientes (7a llama al parser para `serie`; ambos leen la
  misma cadena). `RS-C1` lo dice y I-1 lo protege.
- **Reglas de desempate sin datos son apuestas:** por eso están **vacías** hasta §13 (I-2).
- Las cifras de 7a son las que aportó el PO; no se han reproducido aquí (sin acceso a la biblioteca). Los casos de §14 son **sintéticos**
  y se ejecutaron en `origin/main` `f8643cf6`.
- No cierra ni sustituye decisión alguna del PO ni autoriza ejecutar nada en la Pi.

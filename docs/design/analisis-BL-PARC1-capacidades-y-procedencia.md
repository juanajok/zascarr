# Análisis BL-PARC1 — Política de capacidades por tipo de serie y relación bibliográfica de procedencia

> **Estado:** **análisis documental** (2026-12-13), historia **nueva y aparte**; **ID provisional: BL-PARC1** (lo fija el PO).
> **Solo documentación:** sin refactor, sin migraciones, sin ejecutar 0A, sin abrir archivos, sin Pi.
> **Código verificado en:** `origin/main` = `b458a43426bed8a6caa4839a023c4c4f32e0eebf` (`git grep`/lectura sobre ese SHA).
> **Continúa:** [propuesta-contenido-parcial.md](propuesta-contenido-parcial.md) y el análisis preliminar de C-bis-2
> (PR [#1518](https://github.com/juanajok/zascarr/pull/1518), `analisis-impacto-cbis2.md`, aún no fusionado: este
> documento **no lo modifica**; lo completa en sus puntos pendientes §6.1–6.4).
> **Límite honesto:** los consumidores se leyeron **en lo que decide el comportamiento por tipo de serie**; no se
> leyó cada línea de cada módulo. Lo no leído se dice en cada fila.

## 1. Objetivo

(a) Cerrar la revisión de los consumidores que #1518 dejó «por revisar». (b) Estimar una **política centralizada de
capacidades por tipo de serie** y comparar el coste de **C-bis-1** (entidad propia) frente a **C-bis-2** (serie de
episodios con `Series`/`Issue`). (c) Dejar cerrada la decisión sobre `parent_series_id` y estudiar la **relación
bibliográfica opcional** episodio↔publicación.

## 2. Revisión de consumidores pendientes (a)

**Qué ocurriría hoy con una serie de episodios** (una `Series` de otro tipo, sin tipo nuevo todavía; es decir, el
comportamiento **por defecto** actual de cualquier consumidor que no conozca el tipo):

| Consumidor | Qué decide por tipo hoy (verificado) | Comportamiento hoy con una serie de episodios | Riesgo | Capacidad que necesita |
|---|---|---|---|---|
| `services/politica.py::querer_de_serie` (`:139-185`) | **El único punto que decide qué se busca.** Solo conoce `ONE_SHOT` (`:139`). Para el resto: si `huecos_de_serie` es computable, pide `1..total_issues` o los huecos | Con **total y fuente = Comic Vine** (`UNIDAD_DE_GRAPA = {comic_vine}`, `services/series.py:467`) **pediría los números como grapas**. Sin total o con otra fuente: `Querer(frozenset(), False, motivo)`, **no inventa** | **Medio**: seguro solo por la guarda de la fuente, no por el tipo | `busqueda_automatica` |
| `services/orchestrator.py::_series_para_sincronizar` (`:1130-1170`) | Elige series por `wishlist_policy ∈ {MISSING, ALL}` **o** pertenecer a una colección con `auto_search=INCLUIR`; **no mira `kind`** | Una serie de episodios en una colección «incluir» entra en el ciclo; lo que se genere lo decide `querer_de_serie` | **Medio**: la rama «colección incluida» no pasa por el tipo | `busqueda_automatica` |
| `services/wishlist.py` (`add`, `search_series`) | `add(series_id, …)` acepta cualquier serie; `search_series` filtra por título, sin `kind` | Se puede **desear a mano** una serie de episodios (acción explícita de la persona) | **Bajo**: es manual; no hay búsqueda automática | `deseo_manual` (sí para todos) |
| `services/upgrades.py::escanear_mejoras` (`:61-110`) | Recorre **todo `Issue` con archivo disponible**; llama a `buscar_mejoras(db, serie, issue)` (`calidad.py:149`) sin mirar `kind` | Los episodios **entrarían en el escaneo de mejoras** y se buscarían en Prowlarr por el título de **su** serie (no por el de la revista) | **Medio**: búsqueda externa no pedida; no cubre la revista | `mejoras_automaticas` |
| `services/exportacion_kavita.py` (`:135-140`) | Exporta `Series ⋈ Issue ⋈ File` por pertenencia a la colección; **no mira `kind`** | Se exportaría como una serie más; no altera posesión | **Bajo** para posesión; **decisión de producto** pendiente (¿se exporta?) | `exportable` |
| `services/comicinfo.py::_aplicar_editorial` (`:140-150`) | Usa `serie.metadata_source`/`publisher_id`; sin `kind` | Escribiría ComicInfo con la editorial de la serie de episodios; **no** deduciría la de la revista | **Bajo**; no se leyó el resto del módulo | — |
| `services/review.py:291` | Filtra `kind != ONE_SHOT` al ofrecer series para asignar | La serie de episodios **se ofrece** (lo deseado) | Bajo | `asignable_por_defecto` |
| `services/inicio.py` | Cifras desde `resumen.py` y `Desglose` por archivos; sin `kind` | `resumen.py:110` ya salta `ONE_SHOT`; una serie de episodios sin total no suma | **Bajo** | `cuenta_en_huecos` (derivada) |

**Resultado de la revisión:**
1. **Ningún** consumidor sigue hoy una relación episodio→revista (no existe), así que **ninguno puede contar un episodio como
   posesión de la revista**: criterio (b) de R1 **se cumple hoy por ausencia**, y debe seguir cumpliéndose cuando la
   relación nueva exista (§7).
2. Los **tres** consumidores con efecto externo (`politica`, `orchestrator`, `upgrades`) **no consultan el tipo** y se
   libran solo por circunstancias (falta de total, fuente distinta de Comic Vine): criterio (c) de R1 **no se cumple
   con el patrón actual**; confirma la conclusión de #1518 §4.
3. **No leído:** el resto de `comicinfo*` (qué otros campos escribe), el agrupado por carpetas de `exportacion_kavita`,
   y `tagger`/`etiquetas`. Quedan para la especificación.

## 3. Política centralizada de capacidades (b)

### 3.1 Idea
Una **tabla de capacidades por tipo de serie** consultada por todos los consumidores, que expresa **qué se puede hacer**,
no **qué tipo es**. Un tipo **no declarado** recibe capacidades **seguras** (todo lo que busca o inventa, apagado).

```text
capacidades(kind) -> Capacidades   # dataclass inmutable
puede(kind, capacidad) -> bool     # para Python
tipos_con(capacidad) -> frozenset[SeriesKind]   # para filtros SQL (Series.kind.in_(...))
```

`tipos_con` resuelve el problema de los filtros SQL (`seguimiento.py:254`, `review.py:291`, `series.py:493-504`), que no
pueden llamar a una función Python: usan `in_(tipos_con(...))`, de modo que un tipo desconocido **queda fuera** (falla
cerrado). Este documento **no** fija nombres de código; son ilustrativos.

### 3.2 Tabla de capacidades (orientativa, del PO) y valores por defecto

| Capacidad | `regular` | `one_shot` | `episodios` (nuevo) | **Tipo desconocido (defecto seguro)** |
|---|---|---|---|---|
| Numeración propia | sí | según contrato actual (una publicación) | sí | **no** |
| Huecos | según total | no aplica como grapas | **según secuencia acreditada** | **no calculables** |
| Búsqueda automática de grapas | según configuración | no | **no** | **no** |
| Seguimiento convencional | según configuración | no | **no** | **no** |
| Progreso de lectura | sí | sí | sí | **sí** |
| Procedencia editorial opcional por episodio | — | — | **sí** | **no** |

Tipos existentes no listados por el PO: `annual` y `special` **conservan el comportamiento actual**, que hoy es el de
`regular` (solo `web/library.py:75-76` los nombra; ninguna otra bifurcación). La política los declara **igual que
`regular`** para no cambiar nada.
Capacidades adicionales que esta revisión detecta (a validar por el PO): `mejoras_automaticas` (no para episodios),
`exportable` (a decidir), `asignable_por_defecto` (sí), `cuenta_en_huecos` (derivada de «Huecos»).

### 3.3 Qué NO resuelve una prueba estática
La prueba «ningún `== SeriesKind` fuera de la política» (propuesta en #1518) es **insuficiente**: no ve `!=`
(`seguimiento.py:254`, `review.py:291`), filtros SQL (`series.py:493-504`), ni consumidores que **no consultan** el tipo
(`upgrades`, `exportacion_kavita`). Se complementa con **pruebas de comportamiento** (§5).

## 4. Estimación y comparación de coste: C-bis-2 frente a C-bis-1

> **Son estimaciones de criterio, no mediciones.** Se dan en módulos tocados (contados) y en trabajo relativo; no hay
> cifras de horas. Para medir de verdad, el siguiente paso sería un *spike* de solo lectura que cuente referencias.

### 4.1 Lo que cuesta la **política de capacidades** (común a C-bis-2; deseable también en C-bis-1)
| Concepto | Estimación |
|---|---|
| Módulo de política | 1 módulo nuevo, pequeño, con su tabla |
| Consumidores a cambiar | **11 módulos con `ONE_SHOT`** (contados en #1518 §2) **+ 3 sin tipo** hoy (`orchestrator`, `upgrades`, y la rama de colecciones incluidas) = **~14** |
| Naturaleza del cambio | mayormente **mecánica** (sustituir `== ONE_SHOT` por `puede(...)`); los **3 sin tipo** son **funcionales** |
| Riesgo | regresión de los tipos existentes → pruebas de §5 («los existentes conservan su comportamiento») |
| Migración | ninguna por la política; **una** (`ALTER TYPE series_kind ADD VALUE`) si se añade `episodios` |

### 4.2 Comparación

| Aspecto | **C-bis-2** (`Series`/`Issue` + tipo `episodios` + política) | **C-bis-1** (entidad propia) |
|---|---|---|
| Pasan R1(a): lógica específica independiente | Con política central, **una** política usada por ~14 consumidores (aceptable por R1) | **Cero** consumidores existentes tocados |
| Pasan R1(b): episodio contado como posesión | Evitable por construcción + prueba de comportamiento | Evitable por construcción (no está en `Issue`) |
| Pasan R1(c): consumidor nuevo | **Sí**, si el defecto es seguro (§3) | **Sí**, trivialmente (no existe en `Issue`) |
| Lo que **reutiliza** | biblioteca, ordenación, lector, progreso, listas, búsqueda, metadatos | nada: **se reconstruye** |
| Lo que **hay que construir** | tipo + política + refactor de ~14 módulos + relación de procedencia | modelo (entidad, versiones, relación), servicios, pantallas de biblioteca/ficha, lector, progreso, listas, búsqueda, metadatos, exportación |
| Riesgo dominante | regresión de lo existente durante el refactor | **duplicación** de funciones que ya existen y deriva entre ambas |
| Reversibilidad | media (el refactor queda aunque se revierta el tipo) | alta (aislado) |
| Orden de magnitud (criterio) | **medio**: ~14 módulos + 1 tipo + pruebas | **alto**: una vertical completa nueva |

**Lectura:** C-bis-2 es **más barato** si el PO acepta el refactor de política; C-bis-1 evita tocar lo existente a costa
de reconstruir lo que la biblioteca ya ofrece. El refactor de política **es valioso por sí solo** (cierra el hueco
del criterio (c) para cualquier tipo futuro) y **no obliga** a elegir C-bis-2. **Este documento no recomienda
todavía entre los dos**; deja la decisión al PO tras el ADR.

## 5. Pruebas de comportamiento (precaución del PO)

Candidatas para la futura especificación; no se implementan aquí. Verifican **efectos**, no la sintaxis del código:

| # | Comportamiento | Prueba |
|---|---|---|
| B1 | Un episodio **nunca cubre un hueco de su revista** (ni de ninguna serie de grapas) | `test_un_episodio_nunca_cubre_un_hueco_de_su_revista` |
| B2 | Una serie de episodios **nunca genera búsqueda automática** de la revista ni de grapas (con política `missing`/`all`, total y fuente Comic Vine incluidos, y pertenencia a colección «incluir») | `test_episodios_nunca_generan_busqueda_automatica` |
| B3 | Una serie de episodios **sin total no inventa números pendientes** | `test_serie_de_episodios_sin_total_no_inventa_pendientes` |
| B4 | Un **tipo desconocido** no activa capacidades de búsqueda, seguimiento ni mejoras | `test_tipo_desconocido_no_activa_busqueda` |
| B5 | Los **tipos existentes conservan su comportamiento** tras el refactor (instantánea de salidas de `querer_de_serie`, `huecos_de_serie`, `resumen`, `seguimiento`, `review` para `regular`, `annual`, `special`, `one_shot`) | `test_tipos_existentes_conservan_su_comportamiento` |
| B6 | Los episodios **no entran** en el escaneo de mejoras automáticas | `test_episodios_no_entran_en_mejoras_automaticas` |
| B7 | Ningún consumidor **sigue la relación de procedencia** para contar posesión de la revista | `test_la_procedencia_no_cuenta_como_posesion` |
| B8 | Los filtros SQL usan `tipos_con(...)`: un tipo añadido en una prueba (no declarado) queda **excluido** de seguimiento y búsqueda | `test_filtros_sql_fallan_cerrado_con_tipo_nuevo` |
| B9 | El progreso de lectura funciona igual en los cuatro tipos | `test_progreso_de_lectura_en_todos_los_tipos` |

La prueba estática («sin `== SeriesKind` fuera de la política») se mantiene **como red adicional**, nunca como única garantía.

## 6. Decisión cerrada: `parent_series_id` **no** es la procedencia editorial

**DESCARTADO** reutilizar `parent_series_id` como procedencia editorial. Verificado en `b458a434`:

- La migración [`20261111_0027_series_anuales.py`](../../alembic/versions/20261111_0027_series_anuales.py) lo define así en
  su cabecera: «`parent_series_id` es una **relación de presentación, no identidad**» y `kind` «es una clasificación de
  SERIE (un anual es una línea de numeración propia), no de `Issue.format`».
- El modelo lo repite en el docstring de `SeriesKind` (`models/__init__.py:62-64`) y lo protege con una restricción
  `parent_series_id IS NULL OR parent_series_id <> id` (`:574`); la columna está en `:632`.
- Relaciona **series con series**; la procedencia que se necesita es **contenido↔publicación** (un `Issue`, o una
  referencia ausente). Además **no se usa** en ningún consumidor de `src/` fuera del modelo.

Usarlo mezclaría **presentación** (agrupar un anual bajo su serie) con **identidad bibliográfica** (de dónde sale un
episodio), y no puede expresar «procedencia desconocida», «varias publicaciones» ni «publicación ausente».

## 7. Relación bibliográfica **opcional** contenido↔publicación

**Modelo conceptual para el ADR; no se aprueban tablas ni columnas.**

### 7.1 Qué debe permitir

| Requisito | Cómo lo expresa el concepto |
|---|---|
| **Publicación ausente de la biblioteca** | la relación apunta a una **referencia bibliográfica**, que **no** exige un `Issue` ni archivo |
| **Correspondencia desconocida** | el episodio **no tiene** relación, o la tiene con estado `desconocida`; **no** es un error |
| **Varias publicaciones del mismo episodio** | relación **N:M**: un episodio puede aparecer en varias publicaciones |
| **Reediciones y recopilaciones** | cada relación lleva su **rol**: `original`, `reedicion`, `recopilacion` |
| **Original frente a edición digitalizada** | la **versión** (el archivo) apunta a **la publicación concreta de la que se digitalizó**, que puede no ser la original |

### 7.2 Estructura (conceptual)

```text
Serie de episodios
  └─ Episodio                                   ← el contenido que se posee, numera y lee
       ├─ aparece_en ──► Publicación            ← OPCIONAL, N:M, con rol y estado
       │                   (referencia: revista/tomo, nº, año; ausente de la biblioteca o,
       │                    si existe, enlazable a un Issue)
       └─ Versión 1 ── Archivo ── digitalizada_de ──► Publicación   ← la publicación concreta escaneada
          Versión 2 ── Archivo ── digitalizada_de ──► (desconocida)
```

Atributos de `aparece_en`: **rol** (`original`, `reedicion`, `recopilacion`), **estado** (`conocida`, `desconocida`),
**quién lo afirma** (la persona, una propuesta que la persona aceptó, o una fuente externa) y nota opcional.
Una **Publicación** es una referencia bibliográfica; **no es** automáticamente un `Issue` de la biblioteca.

### 7.3 Ejemplo sintético
Serie de episodios «Capitán Brava» (24 episodios):
- Episodio 1 → «Aventuras Semanales» nº 1 (rol `original`, `conocida`).
- Episodio 2 → «Aventuras Semanales» nº 2 (`original`, `conocida`).
- Episodio 12 y 24 → **procedencia desconocida** (sin relación o estado `desconocida`).
- Episodio 2 → además «Álbum Recopilatorio» nº 1 (rol `recopilacion`).
- La versión B del episodio 2 fue digitalizada del álbum, no de la revista (`digitalizada_de` = el álbum).
Ninguna de esas publicaciones existe como `Issue` de la biblioteca ni hace falta que exista.

### 7.4 Dónde vive la publicación «ausente»
Dos alternativas para el ADR:
- **(i) Un `Issue` sin archivos** en una `Series` de la revista. Reutiliza algo existente, pero **crea números de revista**
  (lo que el PO quiso evitar) y puede alterar huecos de esa serie si tiene total.
- **(ii) Una referencia bibliográfica ligera** (publicación, número, año, identificador externo opcional), **independiente
  de `Issue`**, enlazable a un `Issue` si la persona lo tiene. **Preferible conceptualmente** (no toca series ni huecos),
  a costa de una entidad nueva pequeña.
Este análisis **no decide**; marca (ii) como la que mejor encaja con R1(b).

### 7.5 Significado compartido de «edición» (matcher determinista y agente LLM)
Para que ambos hablen de lo mismo, se separan **tres cosas** que hoy se confunden:

| Término propuesto | Significado | No confundir con |
|---|---|---|
| **Publicación de procedencia** | dónde apareció el contenido (revista, álbum, tomo): un dato bibliográfico | «edición» del ADR 0020 |
| **Edición digitalizada** | la publicación **concreta** de la que procede el archivo (puede ser una reedición) | la original |
| **Versión** | un archivo concreto del mismo contenido (escaneo, traducción) | duplicado por bytes |

**Cuidado de vocabulario:** en ZascArr «**edición**» ya significa «otra serie» (ADR 0020, glosario §14). Por eso la propuesta usa
«publicación de procedencia» y «edición digitalizada» **como términos de la relación**, no como sustituto de «edición»
del glosario; se pedirá al PO decidir antes de aplicar nada al §14.

### 7.6 Invariantes de la relación
1. **Nunca** cuenta como posesión de la publicación (R1(b)): ningún consumidor la sigue para decir «tienes la revista».
2. Es **opcional**: un episodio sin ella es un episodio completo y válido.
3. La **persona** la declara o acepta; nada se infiere del nombre del archivo.
4. Es **reversible** y deja huella.

## 8. Criterios de aceptación candidatos (para la futura especificación)

1. Existe una política de capacidades consultable desde Python y desde SQL (`tipos_con`), con valor por defecto seguro para tipos no declarados (§3).
2. B1–B9 de §5 pasan; en particular B5: ningún tipo existente cambia de comportamiento.
3. Los tres consumidores con efecto externo (`politica`, `orchestrator`, `upgrades`) consultan la política (§2).
4. Un episodio puede existir **sin** publicación de procedencia, con una, con varias o con procedencia desconocida (§7).
5. La relación de procedencia no entra en `numeros_poseidos*`, huecos ni completitud.
6. `parent_series_id` no se usa como procedencia (§6).
7. Una versión puede apuntar a una publicación **distinta de la original** (§7.2).

## 9. Preguntas abiertas para el PO

| # | Pregunta | Propuesta |
|---|---|---|
| E1 | ¿Se acepta el refactor de política (~14 módulos) como trabajo previo, aunque se elija C-bis-1? | Sí, como historia propia con B5 |
| E2 | ¿`mejoras_automaticas` y `exportable` para episodios: sí o no? | No mejoras; exportable a decidir |
| E3 | Publicación ausente: ¿(i) `Issue` sin archivos o (ii) referencia ligera? | (ii) |
| E4 | ¿Se aprueban «publicación de procedencia» y «edición digitalizada» como términos de la relación, sin tocar «edición» del §14? | Sí |
| E5 | ¿Quién afirma la procedencia: solo la persona, o también una propuesta del agente aceptada? | Persona; el agente solo propone |
| E6 | ¿Se hace un *spike* de solo lectura que **cuente** referencias de `Series.kind` para sustituir la estimación por una medición? | Sí |

## 10. Qué no se hace aquí y qué falta

No hay refactor, migración, ejecución de 0A ni apertura de archivos. Pendiente: ADR definitivo (espera a la medición 0A/0B
y a la decisión E1–E6); lectura de los módulos no leídos (§2, punto 3); *spike* de conteo (E6).

## 11. Cómo se trabaja: SDD + TDD

Esta historia es **documental** (la especificación es el entregable). Si se aprueba el refactor, tendrá su propia
`especificacion-<ID>.md` con B1–B9 en rojo antes de programar.

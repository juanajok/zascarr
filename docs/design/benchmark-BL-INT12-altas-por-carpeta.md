# Benchmark BL-INT12 — Dar de alta, por carpeta, las series que faltan

> **Historia:** BL-INT12 (propuesta). **Fecha:** 2026-12-24. **Nivel 2** (fuentes externas y escritura en el catálogo).
> **ZascArr contrastado:** `3c3fecc7`. Es insumo: **decide el PO**. Las referencias se han leído, no ejecutado, y no se ha copiado código.
> Completa, sin repetirlas, [`ficha-propuestas-desde-carpetas.md`](ficha-propuestas-desde-carpetas.md) (2026-10-05),
> [`benchmark-U19-recorrido-vincular.md`](benchmark-U19-recorrido-vincular.md) y
> [`benchmark-carpeta-fuentes-2026-11-14.md`](benchmark-carpeta-fuentes-2026-11-14.md). Los ejemplos son inventados.

## Conclusión

**Construir sobre lo propio.** ZascArr ya busca la serie de una carpeta, la crea con vista previa y vincula sus archivos sin moverlos. Faltan tres cosas:

1. **Que una confirmación valga para la carpeta.** Hoy, si ningún año ni volumen respalda la serie, no se marca ningún archivo: una carpeta de 40
   obliga a marcar 40. Pasa en 49 de las 67 carpetas medidas. Es lo que más separa el recorrido actual del objetivo.
2. **Una lista de series que faltan.** Hoy se ven carpetas, no títulos ausentes.
3. **Trabajar un título dentro de una carpeta mezclada.** Hoy solo se puede elegir la carpeta entera o un archivo.

Ninguna referencia resuelve el punto 1 con seguridad: Kapowarr, Sonarr y Radarr proponen el mejor o el primer resultado y dan por bueno todo el grupo.

## Problema y medición de partida

*Como coleccionista, quiero que una carpeta de 40 archivos me pida confirmar una serie y revisar sus excepciones, no tomar 40 decisiones.*

Medición de solo lectura en la instalación real (2026-12-24, BL-INT8 E7; el informe va en la PR juanajok/zascarr#1604):

| Pendientes sin serie candidata | Archivos | Carpetas o grupos |
|---|---:|---:|
| Carpetas de un solo título | 575 | 235 |
| De ellas, con 3 archivos o más | **382** | **67** (64 títulos) |
| Grupos de 3 o más del mismo título en carpetas mezcladas | 178 | 27 |

El mismo título no prueba la misma serie: son decisiones estimadas, no aciertos.

## Qué hace ya ZascArr

| Pieza | Qué aporta |
|---|---|
| `services/revision_carpetas.py` | Agrupa los pendientes por carpeta y avisa, archivo por archivo, de lo que no cuadra |
| `services/descubrimiento_grupo.py` | Propone la consulta, busca en las fuentes a petición y ordena por parecido, sin elegir |
| `services/alta_serie.py` | Crea o reutiliza con vista previa; detecta parecidas; se puede deshacer |
| `services/vinculacion_previa.py` | Muestra los archivos y sus números, propone los inequívocos y vincula sin mover |
| `scripts/medicion/proponer_series_ausentes.py` | Agrupa por título y carpeta los que no tienen serie (solo medición) |

**Precedente propio.** En noviembre se dieron de alta series por lotes, revisando antes cada propuesta (`lote*-series-ausentes-2026-11-11.md`). El
censo advirtió de títulos que había que corregir a mano y descartó crear todo desde los nombres.

### Dónde se rompe hoy la «una decisión por carpeta»

Simulación con las funciones reales y 40 nombres inventados (`Zorvak 01` a `Zorvak 40`), suponiendo que todos los archivos se pueden vincular:

| Carpeta | Serie elegida | Marcados de entrada | Con «Marcar todos» |
|---|---|---:|---:|
| `Zorvak (2019)` | Zorvak, 2019 | 40 | 40 |
| `Zorvak`, sin año en los nombres | Zorvak, 2019 | **0** | **0** |
| `Zorvak (2019)` | Zorvak, sin año | **0** | **0** |
| `Zorvak (2019)` | la fuente la titula de otra forma | **0** | **0** |
| `Zorvak (2010)`, con el año de cada número en el nombre | Zorvak, 2010 | 23 | 23 |

- **Causa:** `titulo_exacto_sin_corroboracion`, `titulo_distinto` y `anio_discrepa` cuentan como conflicto de cada archivo, y ni la propuesta ni
  «Marcar todos» incluyen archivos en conflicto. La guarda nació para que una **sugerencia automática** no enlace por el título, y ahí es correcta. Aquí la serie la
  acaba de elegir la persona. Es el mismo efecto que originó BL-ASIS2.
- **Año de cada número:** se compara con el de inicio de la serie, con un margen de ±1, así que una serie larga pierde los números posteriores.
- **Carpeta mezclada** `Heroes varios (2019)` con tres títulos: al elegir uno se marcan bien solo los suyos (10 de 18), pero la consulta propuesta es
  siempre «Heroes varios», y hay que escribir a mano la buena para cada título.

### Medición de la fase 0 (2026-12-24)

Solo lectura en la instalación real (`1b9da29d`), autorizada por el PO. Misma población que BL-INT8 (huella `a65c1649fecc`, módulos `9b7e6b9938c3`); los
recuentos del catálogo no cambiaron. Se probó, para cada grupo, el título y el año **que más archivos marcan**: es el mejor caso de hoy.

| Grupos de 3 archivos o más sin serie candidata | Grupos | Archivos | Hoy, nada marcado | Hoy, todo marcado |
|---|---:|---:|---:|---:|
| Carpetas de un solo título | 67 | 382 | **49 (297 archivos)** | 15 (71) |
| Títulos dentro de carpetas mezcladas | 27 | 178 | **26 (175)** | 0 |

- «Marcar todos» no mejora ninguna cifra. En las carpetas de un título, 2 no tienen nada que se pueda marcar y 1 se marca en parte.
- **Por qué:** 48 de las 67 carpetas y 25 de los 27 grupos no llevan ni año ni volumen, ni en la carpeta ni en los nombres.
- **Techo de la regla propuesta:** 64 carpetas completas (363 archivos) y 25 grupos mezclados (160). Es una simulación de marcas, no de aciertos.
- La consulta que se propone hoy ya coincide con el título en 50 de las 67 carpetas y en 25 de los 27 grupos mezclados.
- No mira si los archivos siguen en su sitio ni si un número ya existe en la serie elegida.

## Cómo lo resuelve cada referencia

| Referencia | Commit y código | Cómo descubre y da de alta |
|---|---|---|
| **Kapowarr** (GPL-3.0) | `c191dda`; `features/library_import.py`, `implementations/matching.py` (`select_best_volume_result_for_file`), `implementations/comicvine.py` (`filenames_to_cvs`) | Agrupa por título, anual, tipo y año (±1), así que separa los títulos de una carpeta mezclada. Busca **una vez por título**, en tandas de 10 con pausa, y solo 20 carpetas por pasada. Propone un volumen por grupo, el de más puntos, aunque empate. Toma el volumen y el tipo del **primer archivo** del grupo. Al importar crea y vincula a la vez, y si el volumen ya existía **mueve** los archivos |
| **Mylar3** (GPL-3.0) | `cdc94a4`; `mylar/librarysync.py`, `mylar/webserve.py` (`preSearchit`) | Guarda lo encontrado en una tabla de preparación, por título y volumen. Busca con el título, los años y la cantidad de archivos. Una vez pedida la importación, con **un solo resultado válido lo da de alta sin enseñarlo**; con varios los guarda como «Manual Intervention» para que elija la persona |
| **Sonarr** (GPL-3.0) | `f8e9c8e`; `RootFolders/RootFolderService.cs`, `AddSeries/ImportSeries/Import/*` | Una fila por carpeta que no es de ninguna serie. Cola de búsquedas de una en una, que se puede parar. **Preselecciona el primer resultado.** Cada fila queda lista, sin coincidencia, ya existente o duplicada; el pie cuenta las listas, las pendientes y las que ya están, y «seleccionar todo» solo toma las importables. Importa sin mover y sin lanzar búsquedas |
| **Radarr** (GPL-3.0) | `4de0836`; `Store/Actions/importMovieActions.js` | El mismo modelo: cola y primer resultado preseleccionado. Una carpeta es una película; no aporta nada sobre numeración |
| **beets** (MIT, música) | `c7422d1`; `importer/stages.py` (`user_query`, `group_albums`), `autotag/match.py` (`_recommendation`) | Una decisión por álbum: aceptar, dejar como está, saltar o, si la carpeta está mezclada, **«como álbumes»**, que la reparte por sus etiquetas y pregunta por cada uno. Ante dos candidatos parecidos no recomienda. Que falten o sobren pistas **pone techo a la confianza** |

## Supuestos que no valen aquí

- **Una fuente completa.** Las cuatro primeras dependen de Comic Vine, TVDB o TMDB. Aquí las fuentes son opcionales y las ediciones españolas pueden no estar.
- **Una carpeta, una serie** (Sonarr, Radarr). Hay carpetas de autor, de evento y mezcladas.
- **El primer resultado basta.** Elegir la edición no se deduce del nombre (nota de cobertura del 2026-12-04 en el backlog).
- **Crear y vincular son un solo permiso** (Kapowarr, Mylar3). Aquí cada efecto tiene su confirmación.

## Resultado por idea

| Idea | De | Resultado | Motivo |
|---|---|---|---|
| Recorrido carpeta → serie → archivos, con vistas previas y deshacer | ZascArr | **Construir sobre lo propio** | Ya está en uso; falta que la decisión valga para el grupo |
| Lista de lo que falta, con estado por fila y recuentos | Sonarr | **Adaptar** | Por título, no por carpeta: 64 títulos en 67 carpetas |
| Separar una carpeta mezclada por título | Kapowarr, beets | **Adaptar** | Amplía el alcance que ya existe para un archivo |
| Buscar una vez por título | Kapowarr | **Adoptar** | Menos peticiones a las fuentes |
| Que lo que falta o sobra limite la confianza | beets | **Adaptar** | Como aviso visible, sin puntos |
| Decir por qué un archivo queda fuera del grupo | ZascArr | **Mejorar** | Kapowarr decide con el primer archivo y no lo explica; aquí las señales ya son de cada archivo |
| Cola que busca todas las series pendientes | Sonarr, Kapowarr | **Aplazar** | A 2,5 s por petición, 64 títulos son al menos 160 s solo en Tebeosfera. Antes hay que saber si buscar de una en una molesta |
| Preseleccionar el primer resultado o el de más puntos | Sonarr, Radarr, Kapowarr | **Descartar** | Un título genérico acertaría el nombre y fallaría la edición |
| Dar de alta sin preguntar si hay un solo resultado | Mylar3 | **Descartar** | Uno solo no prueba que sea la edición |
| Mover los archivos al vincular | Kapowarr | **Descartar** | ADR 0007: vincular no mueve |
| Crear las series desde los nombres, sin revisar | Komga, Kavita (`series-ausentes-2026-11-11.md`) | **Descartar** | Catálogo sin identidad comprobada |

## Matriz (pesos por defecto del procedimiento; notas de 1 a 5)

| Criterio | Peso | Ampliar lo propio | Modelo Sonarr | Modelo Kapowarr |
|---|---:|---:|---:|---:|
| Encaje con el Coleccionista | 25 | 5 | 3 | 3 |
| Coste en la Pi | 20 | 4 | 3 | 2 |
| Seguridad, legalidad y licencia | 20 | 5 | 3 | 2 |
| Cobertura del requisito | 15 | 4 | 3 | 4 |
| Adaptabilidad | 10 | 5 | 2 | 2 |
| Mantenimiento | 5 | 5 | 5 | 4 |
| Coste de salida | 5 | 5 | 3 | 3 |
| **Total (máximo 500)** | | **465** | **300** | **270** |

Las notas son un juicio técnico, no una medida.

## Propuesta de fases

| Fase | Qué cambia | Requisito |
|---|---|---|
| **0. Medir** | Hecha el 2026-12-24: 49 de 67 carpetas y 26 de 27 grupos, sin nada marcado | — |
| **1. Una confirmación por carpeta** | Cuando la persona elige la serie para esa carpeta, se ofrecen juntos los archivos que comparten título y no se contradicen. Las excepciones quedan aparte, con su motivo | Decisión D-3 |
| **2. Lista de series que faltan** | Títulos ausentes ordenados por archivos, que abren el asistente de hoy | Fase 1 |
| **3. Un título dentro de una carpeta mezclada** | El asistente trabaja con «carpeta y título» y propone ese título como consulta | Fase 1 |

La fase 1 va primero porque sin ella la lista solo llevaría antes al mismo trabajo. No parece necesitar tablas nuevas; lo confirmará la especificación.

**Invariantes:** nada se crea ni se vincula sin confirmar; crear y vincular siguen siendo dos permisos; no se mueve ni se abre ningún archivo; la guarda no
cambia para las sugerencias automáticas; funciona sin fuentes, creando la serie a mano.

## BL-INT11 y BL-INT12

[`especificacion-corpus-regresion-parser.md`](especificacion-corpus-regresion-parser.md) §6 reserva BL-INT11 para «identificación parcial y agrupación de decisiones». **Propuesta: no
unirlas, y pasar la agrupación a BL-INT12.**

- **BL-INT12:** la serie **falta**. Darla de alta y decidir por grupo. Absorbe BL-ASIS2, que es la misma guarda.
- **BL-INT11:** la serie **existe** y falta saber el número o la edición. No necesita altas ni fuentes.

Comparten pantalla, pero no datos ni riesgo. La fase 1 servirá a las dos.

## Pruebas que deben existir antes de implementar

1. Carpeta `Zorvak` sin año, serie elegida por la persona: 40 archivos en una confirmación (hoy, 0).
2. La misma carpeta con serie **sugerida** por el sistema: sigue sin marcar nada.
3. Dos archivos `Mirlena` en esa carpeta: quedan fuera, con su motivo.
4. Un archivo con otro volumen o un número repetido: queda fuera aunque el título coincida.
5. Serie larga con el año de cada número en el nombre: no se excluye por ser posterior al inicio; sí por ser anterior.
6. Carpeta mezclada con tres títulos: tres decisiones, y cada consulta propone su título.
7. Dos carpetas del mismo título: la segunda ofrece usar la serie ya creada.
8. Todas las fuentes apagadas: el recorrido termina creando la serie a mano y no hace peticiones.

## Decisiones para el PO

> El 2026-12-24 el PO pidió seguir de forma autónoma. Se avanza con las recomendaciones, **sin fusionar**; siguen siendo suyas y se pueden cambiar.

- **D-1.** ¿Se separan BL-INT11 y BL-INT12 como se propone, y BL-INT12 absorbe BL-ASIS2? *Recomendación: sí.*
- **D-2.** ¿Se acepta el orden de fases 0, 1, 2 y 3, con la cola de búsquedas aplazada? *Recomendación: sí.*
- **D-3.** Que la persona elija la serie, ¿vale como respaldo para los archivos que comparten título y no se contradicen? *Recomendación: sí, solo en ese
  recorrido y con la lista a la vista antes de confirmar.* La
  [especificación](especificacion-BL-INT12.md) lo resuelve con una acción explícita, sin relajar ninguna guarda automática.

## Límites

- **NOT RUN:** ninguna referencia se ha ejecutado y no se ha probado el recorrido en el navegador. La simulación usa las funciones que deciden las marcas, no
  la vista previa completa.
- No se ha encontrado en Kapowarr una prueba de la elección del volumen (sí tres de la agrupación); no equivale a que no exista.
- Se leyó la rama por defecto de cada proyecto, no su última versión publicada.
- **Caduca:** 2027-02-22, o antes si cambian el asistente o la medición.

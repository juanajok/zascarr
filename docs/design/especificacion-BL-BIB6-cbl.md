# Especificación — BL-BIB6: importar y exportar órdenes de lectura en CBL

> **Estado: APROBADA por el PO el 2026-12-04** con todas las propuestas de §6 (tanda 2 del benchmark de
> YACReader) y el ajuste de glosario: el término es «lista de lectura» (no «lista» a secas) y se quita
> «o lista de lectura» de la definición de «saga». Siguiente paso: pruebas en rojo (SDD + TDD).
> **Revisión R1 (antes de las pruebas, para que el contrato sea implementable):** (a) el formulario
> de confirmación manda un campo `issue_<posición>` por entrada (casilla o grupo de radios), no una
> lista `issue_id`: sin JavaScript, los radios de cada «por confirmar» necesitan nombre propio, y el
> orden del fichero sale de la posición; el formulario se lee con tope de 2.100 campos (Starlette
> corta en 1.000). (b) El servidor no guarda la vista previa, así que un error al confirmar (nada
> elegido, nombre no válido) pinta «Importar una lista» con el error y la salida para volver a subir
> el fichero, no la vista previa rellena. (c) La pista de cada fila va en `.muted` (U17 reserva
> `.caption` para notas en bloque).
> **R2, aprobada por el PO el 2026-12-04:** el texto de un repetido pasa a «Repetido: ya aparece
> antes en el fichero.» (la regla de textos G2 no admite indicaciones de posición como «arriba»).
> **R3, aprobada por el PO el 2026-12-05** (hallazgo CX1 del benchmark de Codex): en N3–N5, si la
> entrada y el número tienen identificador de Comic Vine (de número o de serie) y **no coinciden**,
> un candidato único deja de ser «encontrado» y pasa a **«por confirmar»**, con «Ninguno» elegido y
> la nota «Mismo nombre y número, pero en Comic Vine figura como otro.» No se descarta (R-12, CA-22).
> **R4, aprobada por el PO el 2026-12-05** (dictamen SecOps del SHA `c788d7f0`, PR #1417): (a) el
> tope de 240 KiB se comprueba también dentro de `leer_cbl`, no solo al leer el `UploadFile`; (b)
> además de los caracteres de control `Cc`, se quitan los controles bidireccionales U+202A–U+202E y
> U+2066–U+2069 de los textos importados y exportados; (c) si la confirmación trae más de 2.100
> campos, se pinta «Importar una lista» con un aviso en español, no el 400 JSON de Starlette.
> **Base contrastada:** `origin/main` `99e550d5` (2026-12-03), rama `feat/bib6-cbl`.
> **Tarjeta:** [#1385](https://github.com/juanajok/zascarr/issues/1385). **Origen:** idea B2 de
> [`benchmark-yacreader-2026-12-02.md`](benchmark-yacreader-2026-12-02.md) §3.1, §3.2 y §6.
> **Depende de:** listas de lectura (#1080, BL-BIB4, cerrada).

## 0. Resumen

Los órdenes de lectura de eventos circulan como ficheros **CBL** (XML). Hoy, para leer un evento
en orden hay que montar la lista número a número desde cada ficha. Se añade:

- **Importar** un fichero CBL a una lista nueva o al final de una que ya existe, casando cada
  entrada con los **números** de la biblioteca, con **vista previa** (encontrados / por confirmar /
  no están en tu biblioteca) y **confirmación**. No se crean series ni números, no se busca ni se
  descarga nada y no se sigue ninguna URL.
- **Exportar** una lista a CBL.

De YACReader se toma la **idea** de casar por niveles (ID de Comic Vine → serie + volumen/año +
número → serie sin volumen → solo letras y dígitos) y de separar «aceptado» de «candidato»; nada de
su código (§9).

## 1. Alcance

**Entra:**

- `core/cbl.py` (nuevo, puro): leer un CBL XML de forma segura y escribirlo.
- `services/listas_cbl.py` (nuevo): casación contra la BD y alta de los números elegidos, sobre
  `services/listas_lectura.py`.
- Rutas en `web/listas_lectura.py`: subir, confirmar y exportar (§2.1, §2.5, §2.6).
- Plantillas: bloque «Importar una lista» en `listas.html`; vista previa `lista_importar.html`
  (nueva); enlaces «Exportar a CBL» y «Añadir desde un fichero CBL» en `lista_detalle.html`.
- Glosario §14 de CLAUDE.md: «lista de lectura» y «orden de lectura (CBL)» (§6, D-8).
- Pruebas (§5).

**No entra:**

- **CBL JSON («v2»)**: no hay especificación pública verificable (§2.0; D-1).
- **Importar desde una URL** o «sincronizar» una lista con su fuente (Kavita lo hace cada 3 días):
  sería una petición del servidor a una URL del usuario (§5.7, SSRF) y un automatismo.
- Crear series, números o deseados para lo que falta; buscar o descargar; consultar Comic Vine.
- Huecos dentro de la lista para los números que faltan (YACReader los guarda como *placeholder*):
  `reading_list_items` apunta a `Issue` (§7; D-6).
- Reglas de correspondencia recordadas entre importaciones (las *remap rules* de Kavita).
- El «siguiente» del lector según la lista (idea V3, otra tarjeta).

## 2. Contrato

### 2.0 El formato CBL (lo verificado y lo supuesto)

CBL nació como las listas de lectura de ComicRack y hoy lo leen Komga, Kavita y YACReader. No hay
una especificación formal publicada; este contrato se apoya en (a) la documentación de Komga y
Kavita y (b) un **censo propio de 26 ficheros** del repositorio comunitario
[DieselTech/CBL-ReadingLists](https://github.com/DieselTech/CBL-ReadingLists) en el commit
`bce45c11` (1.713 ficheros `.cbl`; muestra aleatoria de 25 + «Aquaman no events», 3.325 entradas).

```xml
<?xml version="1.0" encoding="utf-8"?>
<ReadingList xmlns:xsd="http://www.w3.org/2001/XMLSchema"
             xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <Name>[DC Comics] Aquaman no events (WEB-CBRO)</Name>
  <NumIssues>436</NumIssues>
  <Books>
    <Book Series="Aquaman" Number="40" Volume="1962" Year="1968">
      <Database Name="cv" Series="2050" Issue="137570" />
    </Book>
    …
  </Books>
  <Matchers />
</ReadingList>
```

| Elemento / atributo | Qué es | Estado |
|---|---|---|
| Raíz `<ReadingList>` | Siempre esa raíz | **Verificado** (26/26) |
| `<Name>` | Nombre de la lista | **Verificado** (26/26); Komga y Kavita lo usan como nombre |
| `<NumIssues>` | Número de entradas declarado | **Verificado** (26/26). Informativo: se cuentan los `Book` reales |
| `<Books>/<Book>` | Una entrada, **en orden de lectura** | **Verificado**; Komga: «the books in order» |
| `Book@Series` | Título de la serie | **Verificado** (3.325/3.325) |
| `Book@Number` | Número dentro de la serie; texto, no entero | **Verificado**: 99 % enteros; también `23.1`, `1.MU`, `78.BEY` |
| `Book@Volume` | **Año de inicio de la serie** (convención de Comic Vine), no el ordinal «Vol. 2» | **Verificado** en el censo (3.325/3.325 son un año 19xx/20xx). Que algún fichero use un ordinal es **supuesto**; se trata en §2.3 |
| `Book@Year` | Año de publicación del número | **Verificado** (presente en 3.325/3.325). No se usa para casar (§2.3) |
| `<Database Name="cv" Series="…" Issue="…"/>` | IDs de Comic Vine de la serie y del número | **Verificado** (3.325/3.325 con `Name="cv"`). Otros valores de `Name` (p. ej. Metron) son **supuesto**: se ignoran |
| `<Matchers/>` | Reglas de ComicRack | **Verificado** (vacío 26/26). Se ignora |
| `<!DOCTYPE>` | — | **Verificado**: 0/26 lo traen. Se rechaza (§2.2) |
| Tamaño | Mediana 7,5 KB; p95 127 KB; p99 144 KB; máx. 415 KB (7 de 1.713 pasan de 240 KB) | **Verificado** (tamaños del árbol del repositorio) |
| Entradas por fichero | Máx. en la muestra: 710. Estimado para el mayor: ~3.300 (≈ 127 bytes por entrada) | Muestra verificada; máximo **estimado** |
| CBL JSON («v2») | Kavita importa y exporta «CBL v2 (.json)» desde 0.9.0 | **Sin esquema público encontrado**: no se especifica (D-1) |

Los ficheros de DieselTech **no declaran licencia**: no se copian como datos de prueba; las
pruebas usan CBL sintéticos escritos a mano (§5).

### 2.1 Subida

- **Dónde:** bloque «Importar una lista» en `/ui/listas` y enlace «Añadir desde un fichero CBL» en
  la ficha de una lista (lleva `?destino=<id>` a la vista previa).
- **Formulario:** `POST /ui/listas/importar`, `enctype="multipart/form-data"`, campo `fichero`
  (`<input type="file" accept=".cbl,.xml">`) y, opcional, `destino` (UUID de una lista). Es el
  **primer `UploadFile` de la UI** (hoy no hay ninguno; `python-multipart` ya es dependencia,
  `pyproject.toml:17`). Esquema explícito: `fichero: UploadFile = File(...)`, `destino: str =
  Form("")` (CLAUDE.md §3.1.3).
- **Tope de tamaño: 240 KiB** (245.760 bytes) del fichero, comprobado en dos capas: al leer
  `UploadFile` por trozos (nunca `read()` sin tope) y dentro de `leer_cbl` (R4). Por debajo del
  límite global del cuerpo, 256 KiB (`config.py:56-57`, `middleware_cuerpo.py`), que deja ~16 KiB
  para el multipart. Cubre el 99,6 % del repositorio comunitario (D-5).
- **Tipo:** se decide por el contenido (§2.2), no por la extensión ni por el `Content-Type` del
  navegador, que no son de fiar. La extensión solo filtra el diálogo del navegador.
- La subida **no escribe nada**: ni BD ni disco (el fichero se lee en memoria y se descarta).
  Responde con la vista previa (200) o con `listas.html` y el error (400).

### 2.2 Parseo seguro (`core/cbl.py::leer_cbl(datos: bytes) -> ListaCbl`)

- **Parser:** `pyexpat` de la stdlib, en modo *streaming* con manejadores, sin construir el árbol.
  Sin dependencia nueva (§2 de CLAUDE.md): `defusedxml` haría lo mismo que los dos manejadores de
  abajo; `lxml` (ya dependencia) se descarta porque el propio repo avisa contra él para XML de
  terceros (`core/importer_triage.py:26-28`).
- **Sin DTD:** `StartDoctypeDeclHandler`, `EntityDeclHandler` y `ExternalEntityRefHandler`
  lanzan `CblNoAdmitidoError` **en cuanto aparecen**, antes de expandir nada, y
  `SetParamEntityParsing(XML_PARAM_ENTITY_PARSING_NEVER)`. Con eso no hay XXE ni «billion laughs»
  aunque el fichero venga en UTF-16 (la búsqueda de `<!DOCTYPE` en bytes no basta). Además, la
  imagen trae expat 2.7.4, con límite de amplificación (lo vigila
  `tests/test_comicinfo_entidades_anidadas.py`).
- **Topes durante el parseo** (se aborta en cuanto se pasan, sin seguir leyendo):
  profundidad de elementos ≤ 8; entradas `Book` ≤ **2.000** (D-5); texto de `Name` ≤ 255;
  `Series` ≤ 500 y `Number` ≤ 20 (las columnas `Series.title` y `Issue.issue_number`); un atributo
  más largo invalida **esa entrada**, no el fichero.
- **Raíz** distinta de `ReadingList` → `CblIlegibleError`. Elementos y atributos desconocidos se
  ignoran (también `Matchers`, `NumIssues` y cualquier `Database` con `Name` ≠ `cv`).
- **Nada de URLs:** ningún valor del fichero se usa como URL, ruta o consulta a terceros.
- **Salida:** `ListaCbl(nombre: str, entradas: list[EntradaCbl])`, con
  `EntradaCbl(posicion, serie, numero, volumen, anio, cv_serie, cv_numero, valida)`; los IDs de
  Comic Vine solo si son enteros positivos de ≤ 18 cifras; textos con espacios plegados, sin
  caracteres de control `Cc` ni controles bidireccionales (U+202A–U+202E y U+2066–U+2069).
- Se llama con `asyncio.to_thread` (CPU acotada por los topes; CLAUDE.md §4).

### 2.3 Casación (`services/listas_cbl.py`)

Cada entrada válida se casa contra los **números** (`Issue`). Se prueba **por niveles, en orden**;
el primer nivel que da **al menos un** número decide y los siguientes no se miran:

| Nivel | Regla | Columnas |
|---|---|---|
| **N1** ID de número | `Issue.comic_vine_id = cv_numero` | `models/__init__.py:701` (única) |
| **N2** ID de serie + número | `Series.comic_vine_id = cv_serie` y mismo número | `:599`, `Issue.number_key` (`:687`) |
| **N3** Serie + año + número | Mismo título normalizado, `Series.start_year = volumen` y mismo número | `Series.title_norm` (`:541-545`), `start_year` (`:594`) |
| **N4** Serie sin año + número | Mismo título normalizado y mismo número, **solo** entre series con `start_year` y `volume` vacíos | `:547`, `:594` |
| **N5** Solo letras y dígitos + número | Como N4, pero comparando el título sin espacios («Spider-Man» = «Spiderman») | `title_norm` sin espacios |

- **Título normalizado:** `core/matcher.py::normalize_title` (`:183-208`), que es el espejo de la
  columna generada `title_norm` (migración 0006). No se crea otra normalización.
- **Mismo número:** `Issue.number_key` contra `f_number_key(Number)` calculado en SQL (minúsculas y
  sin ceros a la izquierda; migración 0030, `:31-39`): `#007` = `#7`; `23.1` ≠ `23`.
- **`Volume` como ordinal (supuesto, §2.0):** si `Volume` no es un año (fuera de 1900–2099), N3
  compara con `core/volumen.py::volumen_explicito(Series.volume, Series.title)` (`:41-47`) en vez de
  `start_year`, y N4/N5 excluyen las series que declaren otro volumen.
- **Guarda de N4/N5:** una serie **con año o volumen conocido y distinto** del fichero no casa por
  nombre. «Aquaman (1986) #1» no se casa con tu «Aquaman (2011) #1». Es la misma idea que
  BL-MATCH1 (el matcher no enlaza un archivo que declare otro volumen).
- **Identificador que contradice (R3):** en N3–N5, un identificador de Comic Vine presente en los
  dos lados y distinto (`cv_numero` o `cv_serie`) hace que la entrada quede **por confirmar** aunque
  haya un solo candidato. Si falta en un lado, no contradice.
- **Resultado por entrada:**
  - un único número en el nivel decisivo → **encontrado** (se añade si la persona no lo desmarca);
  - dos o más → **por confirmar**: se muestran **hasta 5** (orden: `start_year`, título, `volume`),
    sin ninguno elegido;
  - ninguno en ningún nivel, o entrada no válida → **no está en tu biblioteca**.
- **Repetidos:** si dos entradas del fichero caen en el mismo número, cuenta la **primera**; las
  siguientes se marcan «repetido» y no se añaden (la clave primaria de `reading_list_items` es
  `(reading_list_id, issue_id)`, `models/__init__.py:1357-1367`).
- **Coste acotado:** N1 y N2 en una consulta cada uno con `IN` (≤ 2.000 IDs); N3–N5 en una sola
  consulta de los números de las series cuyo `title_norm` (o su versión sin espacios) está en el
  conjunto de títulos del fichero; la casación se hace en memoria sobre esas filas (función pura
  `casar(entradas, filas)`, probada sin BD). Nada de una consulta por entrada.

### 2.4 Vista previa (`lista_importar.html`, respuesta 200 a la subida)

Textos exactos (español llano; «número», «serie», «lista de lectura», nunca «issue», «match» ni «token»):

- Título de la página y `h1`: **«Importar una lista»**.
- Frase de entrada (15 palabras): **«Revisa cómo encaja cada número del fichero con tu biblioteca
  antes de crear la lista.»**
- Resumen (`role="status"`): **«De N números del fichero: A encontrados, C por confirmar y F no
  están en tu biblioteca.»** Si hay repetidos, añade **«R repetidos solo se añaden una vez.»**
- **Encontrados (A)** — una fila por entrada, casilla marcada, `name="issue_id"` `value=<uuid>`:
  «Aquaman (1962) #40» (texto del fichero) → enlace a la ficha del número en tu biblioteca
  («Aquaman (1962) #40»), con una pista en `.caption`:
  N1/N2 **«Mismo número en Comic Vine»**, N3 **«Misma serie, año y número»**,
  N4 **«Misma serie y número; tu serie no tiene año»**, N5 **«Mismo nombre, escrito distinto»**.
- **Por confirmar (C)** — por entrada, un `fieldset` con `legend` «Aquaman #1 (1986)» y radios:
  cada candidato («Aquaman (1986) #1», «Aquaman (1994) #1»…) y **«Ninguno: no añadirlo»**, que es
  el elegido por defecto.
- **No están en tu biblioteca (F)** — en `<details>` si F > 10, con su texto del fichero y, si la
  entrada no se pudo leer, «(falta la serie o el número en el fichero)». Debajo:
  **«No se añaden a la lista. ZascArr no los busca ni los descarga.»**
- **Repetidos** — en la fila: **«Repetido: ya aparece antes en el fichero.»**, sin casilla.
- **Destino** (si no llegó `destino`): radios **«Crear una lista nueva»** (campo «Nombre» con el
  `<Name>` del fichero recortado a 120 caracteres, `NOMBRE_MAX` de `services/listas_lectura.py:24`)
  y **«Añadir al final de una lista que ya tengo»** (`<select>` con las listas). Con `destino`:
  «Se añadirán al final de «Nombre de la lista».»
- Garantía junto a la acción: **«No se crean series ni se descarga nada: solo se ordena lo que ya
  tienes.»**
- Botón principal (`.primary`, único): **«Guardar la lista»**. Enlace secundario «Cancelar» →
  `/ui/listas`.
- La vista previa **no guarda estado en el servidor**: todo lo elegido viaja en el formulario de
  confirmación, en el orden del fichero.

### 2.5 Confirmación (`POST /ui/listas/importar/confirmar`)

- Campos explícitos, leídos por su nombre (R1): `issue_<posición>` (uno por entrada elegida; vacío =
  «Ninguno»; el orden es el de la posición), `destino` (`nueva` o UUID), `name`, `description` y
  `no_estan` (solo para el aviso final; se acota a 0–2.000). Con el radio «Añadir al final de una
  lista que ya tengo», `destino=existente` y el UUID va en `lista` (el `<select>`). Cualquier otro
  campo se ignora.
- Validación: como mucho 2.000 `issue_id`; cada uno UUID válido de un `Issue` que existe (los que
  dejaron de existir entre la vista previa y la confirmación se saltan y se cuentan); repetidos
  fuera, conservando la primera aparición.
- **Qué se escribe** (una transacción, un `commit`):
  - destino `nueva`: `servicio.crear(db, name, description)` (valida nombre y descripción como hoy)
    y un `ReadingListItem` por número, `position` 1…n en el orden recibido;
  - destino lista existente: los números que **ya están** en la lista se saltan (conservan su
    sitio); los demás se añaden **al final**, en el orden recibido, desde `max(position) + 1`
    (una consulta, no `anadir()` por número).
  - Nada más: no se tocan `Series`, `Issue`, `ReadingProgress`, ni se guarda el fichero (D-7).
- Respuesta: `_hecho` (303 o `HX-Redirect`) a `/ui/listas/{id}?guardado=importada&n=<añadidos>&f=<no_estan + saltados>`,
  y la ficha muestra **«Lista importada: N números añadidos.»** y, si F > 0, **«F no estaban en tu
  biblioteca y no se añadieron.»** (`n` y `f` se leen como enteros acotados; otro valor no pinta
  aviso).

### 2.6 Exportación (`GET /ui/listas/{lista_id}/exportar.cbl`)

- Enlace **«Exportar a CBL»** en la ficha de la lista (no es acción principal).
- XML construido con `xml.etree.ElementTree` (escapado automático, como `api/opds.py:9,20`),
  UTF-8 con declaración, en el orden de `position`:
  - `<Name>`: nombre de la lista; `<NumIssues>`: total; `<Matchers/>` vacío (compatibilidad).
  - `<Book Series=… Number=… Volume=… Year=…>`: `Series.title`; `Issue.issue_number`;
    `Volume` = `Series.start_year` (convención del formato, §2.0); `Year` = año de
    `Issue.release_date`. Un dato que falta **no se emite** (no se inventa `Volume="0"`).
  - `<Database Name="cv" Series=… Issue=…/>` **solo** si hay `Issue.comic_vine_id`; `Series` solo
    si hay `Series.comic_vine_id`.
  - Nada más: ni rutas, ni nombres de archivo, ni IDs internos, ni progreso de lectura.
- Textos sin caracteres no válidos en XML 1.0 (se quitan los de control, salvo tab y salto).
- Cabeceras: `Content-Type: application/xml; charset=utf-8`, `Cache-Control: no-store`,
  `Content-Disposition: attachment; filename="<nombre>.cbl"` con el nombre reducido a
  `[A-Za-z0-9 _-]` (máx. 80; vacío → `lista-zascarr.cbl`): sin comillas, `;` ni saltos de línea.
- Lista inexistente → 404 con la página «La lista ya no existe.» de `lista_detalle.html`.
- Ida y vuelta: exportar e importar en la misma biblioteca da los mismos números, en el mismo orden,
  todos «encontrados» (N1–N3).

### 2.7 Errores visibles (`listas.html` con `ui.aviso("amber", …)`, 400)

| Caso | Texto |
|---|---|
| Sin fichero o vacío | «Elige un fichero CBL.» |
| Pasa de 240 KiB | «El fichero pasa de 240 KB. Divide la lista en partes más pequeñas.» |
| Confirmar con más de 2.100 campos | «La lista trae demasiados campos de una vez. Divídela en partes más pequeñas.» (vista previa con 400) |
| Cuerpo > 256 KiB (lo corta el middleware antes de la ruta) | 413 de texto plano «La petición es demasiado grande.» (limitación aceptada, D-5) |
| No es XML, o la raíz no es `ReadingList` | «No se puede leer el fichero: no parece una lista CBL.» |
| Trae `DOCTYPE` o entidades | «Este fichero trae declaraciones internas que no se aceptan por seguridad. Prueba con otra copia de la lista.» |
| Más de 2.000 números, o anidado más de 8 niveles | «La lista tiene más de 2.000 números. Divídela en partes más pequeñas.» / «No se puede leer el fichero: no parece una lista CBL.» |
| Ninguna entrada | «El fichero no trae ningún número.» |
| Confirmar sin números elegidos | «No hay ningún número que añadir.» (vista previa con 400) |
| Confirmar contra una lista borrada | «La lista ya no existe.» |
| Nombre vacío o largo | Los de `ListaInvalidaError` de hoy (`services/listas_lectura.py:52-57`) |

Ningún error muestra la excepción del parser, la línea ni el contenido del fichero (A2).

## 3. Requisitos (EARS)

- **R-1** CUANDO se sube un CBL XML válido de ≤ 240 KiB y ≤ 2.000 entradas, el sistema mostrará la
  vista previa sin escribir en la BD ni en disco.
- **R-2** SI el fichero declara `DOCTYPE`, entidades o entidades externas, ENTONCES se rechaza sin
  expandir nada, con el texto de §2.7.
- **R-3** SI el fichero pasa de 240 KiB, de 2.000 entradas o de 8 niveles, ENTONCES se rechaza en
  cuanto se detecta, sin leer el resto.
- **R-4** Cada entrada se casa por niveles N1→N5; el primer nivel con algún número decide.
- **R-5** CUANDO el nivel decisivo da un único número, la entrada es «encontrada» y va marcada;
  CUANDO da varios, es «por confirmar», con «Ninguno» elegido; CUANDO no hay ninguno, «no está en
  tu biblioteca».
- **R-6** N4 y N5 no casan con una serie que tenga año o volumen conocido y distinto del fichero.
- **R-7** CUANDO dos entradas caen en el mismo número, solo la primera se añade.
- **R-8** CUANDO se confirma, se escriben solo `reading_lists` (si es nueva) y `reading_list_items`,
  en una transacción, en el orden del fichero; en una lista existente, lo ya presente conserva su
  sitio y lo nuevo va al final.
- **R-9** El sistema nunca crea series, números ni deseados, ni hace peticiones de red al importar.
- **R-10** CUANDO se exporta una lista, se descarga un CBL XML con los campos de §2.6, en el orden
  de la lista, que el propio importador vuelve a leer como «encontrados».
- **R-11** Ningún valor del fichero ni de la BD rompe el XML exportado ni la cabecera
  `Content-Disposition`.
- **R-12** SI el único candidato por nombre tiene un identificador de Comic Vine distinto del de la
  entrada, ENTONCES no irá marcado: quedará «por confirmar» y se dirá por qué.

## 4. Criterios de aceptación

| CA | Dado | Cuando | Entonces |
|---|---|---|---|
| CA-1 | Un CBL de 3 entradas que existen con su ID de CV | Se sube | Vista previa: 3 encontrados, «Mismo número en Comic Vine»; BD sin cambios |
| CA-2 | Entrada sin ID de número pero con ID de serie de CV | Se sube | Encontrado por N2 |
| CA-3 | Sin IDs; «Aquaman», `Volume="1986"`, `Number="1"`; tu biblioteca tiene Aquaman (1986) y Aquaman (2011) | Se sube | Encontrado el de 1986 (N3) |
| CA-4 | Igual, pero tu Aquaman no tiene año ni volumen | Se sube | Encontrado por N4, «tu serie no tiene año» |
| CA-5 | Igual, pero tu único Aquaman es de 2011 | Se sube | No está en tu biblioteca (guarda R-6) |
| CA-6 | «Spiderman» en el fichero, «Spider-Man» sin año en la biblioteca | Se sube | Encontrado por N5 |
| CA-7 | Dos series sin año llamadas igual con el #1 | Se sube | Por confirmar, 2 candidatos y «Ninguno» elegido |
| CA-8 | `#007` en el fichero, `7` en la biblioteca; `23.1` frente a `23` | Se sube | El primero casa; el segundo no |
| CA-9 | Un CBL con `DOCTYPE` y entidad externa a `file:///etc/passwd`; otro con «billion laughs»; otro en UTF-16 con `DOCTYPE` | Se sube | Rechazados con el texto de seguridad; nada se lee del disco |
| CA-10 | Fichero de 240 KiB + 1 byte; 2.001 entradas; 9 niveles | Se sube | Rechazado con su texto; el parser no llega al final |
| CA-11 | No XML; raíz `<ComicInfo>`; vacío | Se sube | «no parece una lista CBL» / «Elige un fichero CBL.» |
| CA-12 | Entrada repetida en el fichero | Vista previa y confirmación | Se marca «Repetido» y se añade una vez, en la primera posición |
| CA-13 | Vista previa de 5 entradas (3 encontradas, 1 por confirmar elegida, 1 no está), destino nueva | Confirma | Lista nueva con 4 números en el orden del fichero; aviso «4 números añadidos» y «1 no estaba…» |
| CA-14 | Lista existente con #2 dentro | Confirma un CBL con #1, #2, #3 | #2 conserva su sitio; #1 y #3 al final, en ese orden |
| CA-15 | Un `issue_id` borrado entre vista previa y confirmación | Confirma | Se salta y se cuenta; el resto se guarda |
| CA-16 | Cualquier importación | — | Ninguna serie, número o deseado nuevo; ninguna petición HTTP saliente |
| CA-17 | Lista con números con y sin ID de CV, serie sin año | Exporta | XML válido, en orden; `Database` solo donde hay ID; sin `Volume` donde no hay año |
| CA-18 | Nombre de lista con `"`, `;`, saltos, `<`, `&` y caracteres de control | Exporta | XML bien formado; `filename` saneado |
| CA-19 | Una lista exportada | Se vuelve a importar | Todos encontrados, mismo orden |
| CA-20 | Las plantillas | Se pintan | Textos de §2.4, un solo `.primary`, `label` en el fichero, `fieldset`/`legend` en cada «por confirmar», texto ≥ 14 px |
| CA-21 | Regresión | Suite de listas (#1080) | Verde |
| CA-22 | Entrada con ID de número 111 (o de serie 100) y tu único «Aquaman» #1 tiene 999 (o 555) | Se sube | Por confirmar, «Ninguno» elegido y la nota de R3; con el ID ausente en un lado o igual, como antes |
| CA-23 | Un CBL de 240 KiB + 1 byte | Se pasa a `leer_cbl` sin pasar por la ruta | `CblDemasiadoGrandeError` con el texto de CA-10; no se parsea |
| CA-24 | `Name` de 10.000 caracteres; `Name`/`Series` con U+202E; un control `\x01` en un atributo | Se importa y se exporta | El nombre queda en 255; sin U+202E en la salida; el XML con `\x01` se rechaza |
| CA-25 | Confirmación con 2.101 campos | Se envía | 400 con la página «Importar una lista» y su aviso; ninguna escritura |

## 5. Pruebas

CBL **sintéticos** escritos en las propias pruebas (sin ficheros de terceros, §2.0).

| Prueba | Fichero | CA |
|---|---|---|
| `test_leer_cbl_lee_nombre_y_entradas_en_orden` | `tests/test_cbl_lectura.py` | CA-1 |
| `test_leer_cbl_rechaza_doctype_y_entidad_externa` | `tests/test_cbl_lectura.py` | CA-9 |
| `test_leer_cbl_no_expande_entidades_anidadas` | `tests/test_cbl_lectura.py` | CA-9 |
| `test_leer_cbl_rechaza_doctype_en_utf16` | `tests/test_cbl_lectura.py` | CA-9 |
| `test_leer_cbl_corta_al_pasar_de_2000_entradas` | `tests/test_cbl_lectura.py` | CA-10 |
| `test_leer_cbl_corta_a_mas_de_8_niveles` | `tests/test_cbl_lectura.py` | CA-10 |
| `test_leer_cbl_rechaza_otra_raiz_y_no_xml` | `tests/test_cbl_lectura.py` | CA-11 |
| `test_leer_cbl_invalida_solo_la_entrada_con_atributo_largo` | `tests/test_cbl_lectura.py` | §2.2 |
| `test_leer_cbl_ignora_ids_no_numericos_y_bases_que_no_son_cv` | `tests/test_cbl_lectura.py` | §2.2 |
| `test_casar_por_id_de_numero_de_comic_vine` | `tests/test_listas_cbl_casacion.py` | CA-1 |
| `test_casar_por_id_de_serie_y_numero` | `tests/test_listas_cbl_casacion.py` | CA-2 |
| `test_casar_por_serie_anio_y_numero` | `tests/test_listas_cbl_casacion.py` | CA-3 |
| `test_casar_por_serie_sin_anio` | `tests/test_listas_cbl_casacion.py` | CA-4 |
| `test_no_casa_por_nombre_con_otro_anio_conocido` | `tests/test_listas_cbl_casacion.py` | CA-5 |
| `test_casar_solo_letras_y_digitos` | `tests/test_listas_cbl_casacion.py` | CA-6 |
| `test_dos_candidatos_quedan_por_confirmar` | `tests/test_listas_cbl_casacion.py` | CA-7 |
| `test_el_primer_nivel_con_resultado_decide` | `tests/test_listas_cbl_casacion.py` | R-4 |
| `test_numero_con_ceros_casa_y_decimal_no` | `tests/test_listas_cbl_casacion.py` | CA-8 |
| `test_repetido_solo_cuenta_la_primera_vez` | `tests/test_listas_cbl_casacion.py` | CA-12 |
| `test_identificador_distinto_deja_por_confirmar` | `tests/test_listas_cbl_casacion.py` | CA-22 |
| `test_identificador_ausente_o_igual_no_contradice` | `tests/test_listas_cbl_casacion.py` | CA-22 |
| `test_leer_cbl_rechaza_mas_de_max_bytes` | `tests/test_cbl_lectura.py` | CA-23 |
| `test_el_nombre_se_recorta_y_los_controles_bidi_no_pasan` | `tests/test_cbl_lectura.py` | CA-24 |
| `test_confirmar_con_demasiados_campos_pinta_la_pagina` | `tests/test_web_listas_cbl.py` | CA-25 |
| `test_vista_previa_explica_el_identificador_que_contradice` | `tests/test_web_listas_cbl.py` | CA-22 |
| `test_casacion_hace_consultas_acotadas` (Postgres real) | `tests/test_listas_lectura_pg.py` | §2.3 |
| `test_subir_cbl_muestra_vista_previa_sin_escribir` | `tests/test_web_listas_cbl.py` | CA-1, R-1 |
| `test_subir_cbl_grande_da_error_legible` | `tests/test_web_listas_cbl.py` | CA-10 |
| `test_subir_cbl_inseguro_da_error_de_seguridad` | `tests/test_web_listas_cbl.py` | CA-9 |
| `test_confirmar_crea_lista_en_orden_del_fichero` | `tests/test_web_listas_cbl.py` | CA-13 |
| `test_confirmar_en_lista_existente_anade_al_final` | `tests/test_web_listas_cbl.py` | CA-14 |
| `test_confirmar_salta_numeros_borrados` | `tests/test_web_listas_cbl.py` | CA-15 |
| `test_importar_no_crea_series_ni_hace_peticiones` | `tests/test_web_listas_cbl.py` | CA-16 |
| `test_vista_previa_textos_y_accesibilidad` | `tests/test_web_listas_cbl.py` | CA-20 |
| `test_exportar_cbl_campos_y_orden` | `tests/test_listas_cbl_exportar.py` | CA-17 |
| `test_exportar_cbl_escapa_nombre_y_sanea_filename` | `tests/test_listas_cbl_exportar.py` | CA-18 |
| `test_exportar_e_importar_da_lo_mismo` | `tests/test_listas_cbl_exportar.py` | CA-19 |

**Rojo esperado:** todas fallan hoy por `ImportError` (no existen `core/cbl.py` ni
`services/listas_cbl.py`) o 404/405 (no existen las rutas). La regresión de #1080
(`tests/test_listas_lectura_1080.py`, `tests/test_listas_lectura_pg.py`) sigue verde (CA-21).
`test_casacion_hace_consultas_acotadas` se salta sin `TEST_DATABASE_URL`, como el resto de pruebas
con Postgres. Las de seguridad (CA-9) se pasan a SecOps con el SHA candidato.

## 6. Decisiones para el PO

- **D-1 (propuesta: solo XML).** No hay esquema público del CBL JSON («v2» de Kavita); el
  repositorio comunitario solo publica `.cbl` XML (1.713 ficheros). Se añadiría cuando haya un
  esquema verificable y demanda.
- **D-2 (propuesta: las dos).** Importar a una lista **nueva** (por defecto) o **al final** de una
  existente. Sin «reemplazar el contenido»: borra sin querer el orden que la persona ya montó.
- **D-3 (propuesta: la primera aparición).** Un número repetido en el fichero (habitual en listas
  «con eventos») se añade una vez, en su primer sitio. El modelo no permite repetir (clave primaria),
  y cambiarlo exige migración y tocar #1080.
- **D-4 (propuesta: «encontrado» también por nombre si es único).** Un único candidato en N4/N5
  se marca encontrado (desmarcable), gracias a la guarda R-6. Alternativa más prudente: dejar N4/N5
  siempre «por confirmar» (más clics en bibliotecas sin datos de Comic Vine, que son la mayoría:
  las fuentes están apagadas por defecto, ADR 0013).
- **D-5 (propuesta: 240 KiB y 2.000 números; sin tocar el middleware).** Cubre el 99,6 % de las
  listas públicas; los 7 ficheros mayores (órdenes «maestros» de Marvel de ~400 KB) ya se publican
  partidos en partes. Subir el tope exige una excepción por ruta en `LimiteCuerpoMiddleware`, que es
  una pieza de seguridad (NFR-03). Limitación aceptada: si el cuerpo pasa de 256 KiB, la respuesta
  es el 413 de texto plano del middleware, no la página con el aviso.
- **D-6 (propuesta: los que faltan no se guardan).** Lo que no está en tu biblioteca solo se informa
  en la vista previa y en el aviso final. Guardar «huecos» (como YACReader) pide una tabla nueva y
  cambiar la pantalla de la lista: historia aparte si hay demanda.
- **D-7 (propuesta: no se recuerda el CBL de origen).** Ni el fichero ni su nombre se guardan; la
  descripción de una lista nueva queda vacía y editable. Recordarlo solo serviría para «sincronizar»,
  que queda fuera.
- **D-8 (propuesta: glosario).** Añadir a CLAUDE.md §14 «**lista de lectura**» (#1080: números
  concretos en un orden; no es colección ni saga) y «**orden de lectura (CBL)**» (el fichero que se
  importa o exporta; en superficie «fichero CBL», nunca «archivo», que es el tebeo del disco).
- **D-9 (propuesta: P2).** Valor alto para grapa americana y eventos; escaso para tebeo español
  (benchmark §3.2).

## 7. Datos que toca

- **Sin migración ni columnas nuevas.** Lee `series` (`title_norm`, `start_year`, `volume`,
  `comic_vine_id`) e `issues` (`number_key`, `comic_vine_id`, `release_date`); escribe solo
  `reading_lists` (lista nueva) y `reading_list_items`, como #1080.
- Sin disco: el fichero subido se queda en memoria (≤ 240 KiB; `python-multipart` no lo vuelca a
  disco por debajo de 1 MiB) y se descarta.
- Logs: solo recuentos (entradas, encontrados, por confirmar, no están) y el motivo de un rechazo;
  nunca el nombre del fichero ni su contenido (CLAUDE.md §5.4).

## 8. Seguridad (requiere dictamen de SecOps sobre el SHA final)

- **XXE / entidades:** DTD rechazada por manejadores de expat antes de expandir nada, en cualquier
  codificación; sin resolución de entidades externas; expat ≥ 2.4.1 como segunda barrera (§2.2,
  CA-9). Sin `defusedxml` ni `lxml`.
- **DoS:** tope de 240 KiB leído por trozos, 256 KiB global en el middleware, ≤ 2.000 entradas,
  ≤ 8 niveles, atributos acotados; casación con consultas acotadas (§2.3); parseo fuera del bucle
  de eventos.
- **Sin red ni SSRF:** ningún valor del fichero se usa como URL; no hay importación por URL; la
  casación no consulta Comic Vine (§5.7 no aplica porque no hay petición).
- **Escritura:** solo `issue_id` que existen, con esquema `Form` explícito (sin asignación masiva);
  la confirmación no confía en la vista previa (revalida todo).
- **Exportación:** XML por `ElementTree` (escapado), sin caracteres de control; `filename` reducido a
  una lista blanca (sin inyección de cabeceras); `no-store`; `nosniff` lo pone
  `middleware_cabeceras.py:23`. No se exportan rutas ni IDs internos.
- **CSRF y acceso:** las rutas viven bajo `/ui/`, así que pasan por la comprobación de
  origen y la autenticación de `services/auth.py` (`:251-277`) como el resto de formularios.
- No toca `services/seguridad.py`, `web/ajustes.py` ni `services/reautenticacion.py` (§5.8 no aplica).

## 9. Barrera legal y fuentes

- YACReader (GPL-3.0): solo la idea de los niveles y de «aceptado / candidato»
  (`cbl/cbl_matcher.{h,cpp}`, citado en el benchmark §9); ninguna línea de su código.
- CBL es un formato de datos; leerlo no exige código de nadie. Los ficheros de DieselTech no
  declaran licencia: se midieron, no se copian.
- Fuentes del formato: [Komga — Read lists](https://komga.org/docs/guides/readlists);
  [Kavita — Reading lists](https://wiki.kavitareader.com/guides/features/readinglists/);
  [DieselTech/CBL-ReadingLists @ `bce45c11`](https://github.com/DieselTech/CBL-ReadingLists/tree/bce45c1129203621112faec8c9815832f20b295c).

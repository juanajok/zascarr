# Especificación — BL-BIB5: guardar con un nombre una búsqueda de la Biblioteca

> **Estado: APROBADA por el PO el 2026-12-04** con todas las propuestas de §6 (tanda 2 del benchmark de
> YACReader) y el ajuste de glosario: el término es «lista de lectura» (no «lista» a secas) y se quita
> «o lista de lectura» de la definición de «saga». Siguiente paso: pruebas en rojo (SDD + TDD).
> **Aclaración (al implementar):** tras un `POST` sin htmx la redirección no lleva el nombre, así que
> `?guardado=` pinta «Búsqueda guardada.», «Nombre cambiado.» o «Búsqueda borrada.» (§2.4).
> **Base contrastada:** `origin/main` `99e550d5` (2026-12-03), rama `feat/bib5-vistas-guardadas`.
> **Tarjeta:** [#1384](https://github.com/juanajok/zascarr/issues/1384) («Guardar con nombre una
> vista de la Biblioteca»; alcance aprobado por el PO el 2026-12-03). **Origen:** idea B1 de
> [`benchmark-yacreader-2026-12-02.md`](benchmark-yacreader-2026-12-02.md) §3.2 (veredicto
> **Adaptar**; era el «Aplazar» n.º 6 del Anexo B). **Contrato del que parte:**
> [`especificacion-BL-IT01-acotar-biblioteca.md`](especificacion-BL-IT01-acotar-biblioteca.md)
> (la URL es el estado de la Biblioteca).

## 0. Resumen

Hoy una combinación que se usa a menudo («Manga sin leer de Planeta») hay que rehacerla filtro a
filtro o guardarla como marcador del navegador. Se añade **«Guardar esta búsqueda»**: guarda con un
nombre la consulta **ya canónica** de la Biblioteca y la ofrece después en la propia pantalla para
volver a ella; en una pantalla aparte se cambia el nombre o se borra. **Sin lenguaje de consulta
nuevo:** lo guardado es la misma query que construye `_qs` (`web/library.py:332-364`) y se
**re-valida** con el mismo normalizador al guardar y cada vez que se pinta el enlace. YACReader lo
resuelve con `smart_list(name, query)`; se toma solo ese contrato mínimo (nombre + consulta), no sus
carpetas de listas (B4, aplazada) ni su código (GPL-3.0: patrón, no implementación; CLAUDE.md §13).

## 1. Alcance

**Entra:**

- Tabla nueva `library_saved_views` y migración **0053** (§2.6).
- Servicio `services/busquedas_guardadas.py` (única fuente de verdad: validar nombre, tope,
  duplicados, crear, renombrar, borrar, listar; CLAUDE.md §3.1.1).
- Función pura `consulta_guardable(query) -> str | None` en `web/library.py`, junto a
  `consulta_canonica_de_biblioteca` (`web/library.py:1080-1122`), que ya usa `web/retorno.py:98`.
- Router `web/busquedas_guardadas.py` (prefijo `/ui/biblioteca/busquedas`), plantillas nuevas y dos
  inserciones en `biblioteca.html` y `_rejilla_biblioteca.html`.
- Entrada «búsqueda guardada» en el glosario (CLAUDE.md §14.1) y fila `BL-BIB5` en `docs/BACKLOG.md`
  al cerrar.

**No entra:** carpetas de búsquedas (B4), reordenar a mano, una búsqueda «inicial» que se abra sola
(D-5), contadores por búsqueda guardada (costarían un `COUNT` por fila en la Pi), compartir entre
usuarios (no hay usuarios), API JSON, Escaparate (no lleva filtros: `web/library.py:248-255`),
JavaScript nuevo (ADR 0001/0021) y `localStorage` (la persona usa la Pi desde varios dispositivos y
el estado de la Biblioteca es del servidor y de la URL, no del navegador).

## 2. Contrato

### 2.1 Qué se guarda: la consulta guardable

La **forma guardable** de una búsqueda es la query que emite `_qs` sobre los filtros normalizados
con `page=1`, `modo="gestion"`, `vista="tarjetas"` y `densidad="intermedia"`, quitando el `page=1`
final (D-6: se guardan filtros y orden, no la presentación). Nunca lleva `page`, `vista`,
`densidad` ni `modo`. El fragmento la calcula desde `Filtros` (sin SQL) para el campo oculto.

`consulta_guardable(consulta: str) -> str | None` (pura, sin BD) **comprueba** que una cadena
recibida (del formulario o de la BD) es exactamente una forma guardable; no repara:

1. Si `len(consulta) > MAX_CONSULTA` (**4096**, el mismo tope que `MAX_VOLVER`,
   `web/retorno.py:15-17`) o está vacía → `None` (vacía = Biblioteca entera, D-8).
2. Con `completa = consulta + "&page=1"`: si `consulta_canonica_de_biblioteca(completa) != completa`
   → `None`. Esa función ya rechaza nombres repetidos o desconocidos, caracteres de control,
   `page`/años no numéricos y cualquier valor que `_leer_filtros` corregiría
   (`web/library.py:1087-1122`).
3. Si la cadena contiene `vista=`, `densidad=` o `modo=` (presentación) → `None`.
4. Si pasa, devuelve `consulta` tal cual.

Ejemplo: en `/ui/biblioteca?tradition=manga&publisher_id=<uuid>&leido=no&vista=lista&page=3` la
forma guardable es `tradition=manga&publisher_id=<uuid>&leido=no`; un `POST` con
`q=&tradition=manga` (no canónica: `_qs` omite `q` vacío) o con `tradition=manga&vista=lista` se
rechaza.

`reconstruir_guardable(consulta: str) -> str` (para §2.6 b): `parse_qsl`, quedarse solo con los
nombres de `_PARAMETROS_DE_ESTADO` menos la presentación y `page`, pasar por `_leer_filtros` y emitir
la forma guardable. Nunca lanza.

**URL de apertura** (la única que se pinta): `"/ui/biblioteca?" + c + "&page=1"`, donde `c` es
`consulta_guardable(fila.query)` o, si da `None`, `reconstruir_guardable(fila.query)` (con el aviso de
§2.6 b; si queda vacía, `/ui/biblioteca?page=1`). La ruta es fija; nunca se usa la cadena de la BD
sin pasar por una de las dos ni se acepta un destino del cliente.

### 2.2 Dónde aparece (Biblioteca)

**a) «Guardar esta búsqueda»**, dentro del fragmento `_rejilla_biblioteca.html`, justo después de la
fila de chips (`_rejilla_biblioteca.html:44-75`), solo si la forma guardable de la búsqueda actual
(§2.1) no está vacía y no hay `error`. Va dentro del fragmento para que siga a los filtros sin SQL
extra (sale de los `Filtros` finales, ya en el contexto junto a `url_canonica`: `web/library.py:724`):

```html
<details class="guardar-busqueda" id="guardar-busqueda">
  <summary class="btn sm">Guardar esta búsqueda</summary>
  <form method="post" action="/ui/biblioteca/busquedas"
        hx-post="/ui/biblioteca/busquedas" hx-target="#guardar-busqueda" hx-swap="outerHTML">
    <input type="hidden" name="consulta" value="{{ forma_guardable }}">
    <label for="busqueda-nombre">Nombre</label>
    <input type="text" id="busqueda-nombre" name="nombre" maxlength="80" required
           aria-describedby="busqueda-nombre-ayuda">
    <p class="caption" id="busqueda-nombre-ayuda">Por ejemplo: «Manga sin leer de Planeta».</p>
    <button type="submit" class="btn">Guardar</button>
  </form>
</details>
```

No es botón principal (CLAUDE.md §6: el amarillo es la tarea de la pantalla, que es buscar).

**b) La lista**, en `biblioteca.html` entre el formulario `#filtros` y `_biblioteca_auxiliar.html`
(`biblioteca.html:57-60`), cargada aparte para no tocar el presupuesto de 5 SELECT de la página que
fijan `tests/test_web_library.py:347-368` (mismo patrón que `#actualizar-biblioteca`,
`_biblioteca_auxiliar.html:19-20`):

```html
<div id="busquedas-guardadas" hx-get="/ui/biblioteca/busquedas/lista"
     hx-trigger="load" hx-swap="outerHTML">
  <a href="/ui/biblioteca/busquedas">Búsquedas guardadas</a>
</div>
```

El enlace es el respaldo sin htmx. La respuesta de `/lista`:

- 0 búsquedas: un `<div id="busquedas-guardadas"></div>` vacío (sin texto: no suma al presupuesto de
  palabras, U21).
- ≥ 1: `<details id="busquedas-guardadas" class="busquedas-guardadas">` cerrado, con
  `<summary>Búsquedas guardadas (N)</summary>`, un `<ul>` de enlaces `<a href="{{ url_apertura }}">{{ nombre }}</a>`
  (navegación completa: la página aplica y explica los filtros como hoy) y al final
  `<a href="/ui/biblioteca/busquedas">Cambiar nombres o borrar</a>`.
- Si algún filtro guardado ya no pasa la re-validación (§2.4 b), bajo su enlace:
  `<span class="muted">Algún filtro ya no existe; se abrirá sin él.</span>` (no `.caption`: U17 la
  reserva para notas en bloque).
- Error de BD: el mismo enlace de respaldo, sin cifra ni «no tienes» (nunca un vacío que parezca real).

### 2.3 Pantalla de gestión `/ui/biblioteca/busquedas`

- `<h1>` «Búsquedas guardadas»; frase de entrada: «Vuelve a una búsqueda de tu biblioteca, cámbiale el
  nombre o bórrala.» (14 palabras). Enlace «Volver a la Biblioteca» (`/ui/biblioteca`).
- Una fila por búsqueda: nombre (enlace de apertura), resumen de sus filtros con las **mismas
  etiquetas de los chips** (`_filtros_activos`, `web/library.py:379-432`; sin nombres resueltos de
  editorial/personaje/saga/autor para no gastar SELECT: «Editorial elegida», «Personaje elegido»,
  «Saga elegida», «Autor elegido»), el aviso de §2.4 b si toca y dos acciones:
  - **Cambiar el nombre**: `<details>` con un formulario `POST /ui/biblioteca/busquedas/{id}/nombre`
    (campo `nombre`, botón «Guardar el nombre»).
  - **Borrar**: botón `hx-get="/ui/biblioteca/busquedas/{id}/borrar/confirmar"` que pinta en su sitio
    una confirmación integrada (patrón `_ignorar_confirmar.html`, sin `hx-confirm` ni diálogo nativo,
    CLAUDE.md §6): título «¿Borrar «{nombre}»?», efecto «Solo se borra la búsqueda guardada. Tus series
    y tus archivos no cambian.», botones «Sí, borrar» (`hx-post …/borrar`) y «Volver sin borrar»
    (`autofocus`, `hx-get …/borrar/cancelar`). Sin htmx, el `href` del botón lleva a la misma
    confirmación como página completa con un formulario `POST`.
- Sin búsquedas: `ui.estado_vacio("Aún no has guardado ninguna búsqueda", "Filtra la Biblioteca y
  pulsa «Guardar esta búsqueda».", ("Ir a la Biblioteca", "/ui/biblioteca"))`.
- `menu.py:73` ya marca Biblioteca para todo `/ui/biblioteca…`; no se añade entrada de menú.

### 2.4 Endpoints

Todos con `Cache-Control: no-store`; los `POST` con campos `Form(...)` explícitos (nunca el cuerpo
crudo, CLAUDE.md §3.1.3 y §5.5). El servicio recibe un esquema Pydantic explícito
(`BusquedaGuardadaEntrada(nombre: str, consulta: str)`, `extra="forbid"`) o argumentos con nombre,
nunca `LibrarySavedView(**form)`. Un `{id}` que no es UUID se declara `UUID` en la ruta (404/422 de
FastAPI sobre un id manipulado es aceptable: ningún enlace de la UI lo produce).

| Método y ruta | Entrada | Respuesta |
|---|---|---|
| `GET /ui/biblioteca/busquedas` | — | Página de gestión (§2.3). `?guardado=creada\|renombrada\|borrada` pinta el aviso de éxito; otro valor se ignora |
| `GET /ui/biblioteca/busquedas/lista` | — | Parcial de §2.2 b |
| `POST /ui/biblioteca/busquedas` | `nombre`, `consulta` | htmx: `#guardar-busqueda` con el resultado + `#busquedas-guardadas` fuera de banda (`hx-swap-oob="outerHTML"`). Sin htmx: 303 a `/ui/biblioteca/busquedas?guardado=creada`, o la página de gestión con el error |
| `POST /ui/biblioteca/busquedas/{id}/nombre` | `nombre` | htmx: la fila actualizada. Sin htmx: 303 a `?guardado=renombrada` |
| `GET /ui/biblioteca/busquedas/{id}/borrar/confirmar` | — | Confirmación (parcial con `HX-Request`, página sin él) |
| `GET /ui/biblioteca/busquedas/{id}/borrar/cancelar` | — | La fila tal como estaba, con el foco en «Borrar» |
| `POST /ui/biblioteca/busquedas/{id}/borrar` | — | htmx: la fila sustituida por el aviso «Búsqueda «{nombre}» borrada.». Sin htmx: 303 a `?guardado=borrada` |

Las respuestas de error de validación son **200** con el formulario y su error (patrón de
`web/colecciones.py:155-166`), para que htmx las intercambie.

### 2.5 Textos visibles exactos

| Situación | Texto |
|---|---|
| Acción en Biblioteca | «Guardar esta búsqueda» |
| Etiqueta y ayuda del campo | «Nombre» / «Por ejemplo: «Manga sin leer de Planeta».» |
| Guardada | «Búsqueda guardada como «{nombre}». La tienes en «Búsquedas guardadas».» (`ui.aviso("ok")`) |
| Nombre vacío | «Escribe un nombre para la búsqueda.» |
| Nombre largo | «El nombre no puede pasar de 80 caracteres.» |
| Nombre con caracteres de control | «El nombre tiene caracteres no válidos.» |
| Nombre repetido (sin distinguir mayúsculas) | «Ya tienes una búsqueda guardada con ese nombre.» |
| Misma consulta ya guardada | «Esta búsqueda ya está guardada como «{nombre}».» |
| Consulta no guardable (§2.1) | «Esta búsqueda no se puede guardar. Vuelve a filtrar y prueba otra vez.» |
| Tope alcanzado | «Ya tienes 50 búsquedas guardadas. Borra alguna para guardar otra.» (enlace «Búsquedas guardadas») |
| Id inexistente (borrada en otra pestaña) | «Esa búsqueda ya no existe.» |
| Error de BD al guardar | «No se pudo guardar la búsqueda. Vuelve a intentarlo.» (`ui.aviso("warn")`) |
| Filtro que ya no existe | «Algún filtro ya no existe; se abrirá sin él.» |
| Renombrada / borrada | «Nombre cambiado.» / «Búsqueda «{nombre}» borrada.» |

Ningún texto dice «consulta», «query», «URL», «filtro canónico» ni «vista» (U20, glosario §14).

### 2.6 Casos límite

- **Nombres duplicados:** únicos sin distinguir mayúsculas (`lower(name)`, como
  `services/colecciones.py:121-125`), comprobados en el servicio y garantizados por un índice único.
  Renombrar con el mismo nombre en otra caja («manga» → «Manga») se permite.
- **Consulta duplicada:** una consulta guardable solo se guarda una vez (índice único); el error dice
  con qué nombre está (D-7).
- **Filtros vacíos:** sin filtros ni orden, «Guardar esta búsqueda» no se pinta, y un `POST` con esa
  consulta da el error de consulta no guardable (D-8).
- **Filtros que dejan de existir.** (a) La editorial, personaje, saga o autor guardado se borra: el
  UUID sigue siendo válido, la búsqueda se abre y la Biblioteca lo explica como hoy (chip
  «Editorial: desconocida» y «Sin resultados» con salida, BL-IT01 §8); no se consulta la existencia al
  pintar la lista. (b) Un parámetro o valor que una versión futura retire (p. ej. un orden): la
  `consulta_guardable` sobre la cadena guardada da `None`; entonces `reconstruir_guardable`
  descarta lo desconocido, el enlace usa la versión reconstruida y se
  pinta el aviso de §2.5. **Un GET no reescribe la fila** (BL-IT01 FR-11). Si tras reconstruir queda
  vacía, el enlace abre la Biblioteca entera con el mismo aviso. (c) Una etiqueta guardada que ya no
  existe: la Biblioteca la trata como hoy (`parse_expresion`/`resolver_etiquetas`).
- **Tope de 50** (D-2): se cuenta en la misma lectura que comprueba duplicados. Dos `POST` simultáneos
  podrían dejar 51: riesgo aceptado (un solo coleccionista; sin cerrojo nuevo).

### 2.7 Modelo y migración

`models/__init__.py`, junto a `Collection` (`:508-527`):

```python
class LibrarySavedView(Base):
    """BL-BIB5: búsqueda de la Biblioteca guardada con un nombre (consulta canónica)."""
    __tablename__ = "library_saved_views"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    query: Mapped[str] = mapped_column(String(4096), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
```

Migración `alembic/versions/2026MMDD_0053_busquedas_guardadas.py`, `revision = "0053"`,
`down_revision = "0052"` (cabeza actual: `20261118_0052_tradicion_hispanoamericana.py:14-15`; ninguna
rama remota usa 0053 a `99e550d5`). Aditiva, sin enums, sin extensiones ni datos:

- `create_table("library_saved_views", …)` con `CheckConstraint("length(btrim(name)) BETWEEN 1 AND 80",
  name="ck_library_saved_views_name")` y `CheckConstraint("query <> ''", name="ck_library_saved_views_query")`.
- `create_index("uq_library_saved_views_name_lower", …, [sa.text("lower(name)")], unique=True)`.
- `create_index("uq_library_saved_views_query", …, [sa.text("md5(query)")], unique=True)`: la prueba
  Postgres confirma que una consulta larga no cabe en un B-tree sobre la columna (fila de 4112 bytes,
  tope 2704), así que el índice único va sobre `md5(query)` (decisión de implementación).
- `downgrade()`: borra los dos índices y la tabla.

Si otra PR fusiona antes una 0053, se renumera antes de fusionar (no se reescribe nada aplicado,
CLAUDE.md §7).

## 3. Requisitos (EARS)

- **R-1** MIENTRAS la Biblioteca muestra una búsqueda guardable (§2.1) y sin error, el fragmento
  ofrecerá «Guardar esta búsqueda» con su consulta guardable.
- **R-2** CUANDO se envía un nombre válido y una consulta guardable no repetida, por debajo del tope,
  el sistema guardará la fila, confirmará con el texto de §2.5 y actualizará la lista.
- **R-3** SI la consulta enviada no es canónica, es la Biblioteca entera o pasa de 4096 caracteres,
  ENTONCES no se guardará nada y se dirá «Esta búsqueda no se puede guardar…».
- **R-4** SI el nombre está vacío, pasa de 80, tiene controles o ya existe (sin distinguir
  mayúsculas), ENTONCES no se guardará y se dirá el error concreto, conservando lo escrito.
- **R-5** SI la consulta ya está guardada, ENTONCES no se duplicará y se dirá con qué nombre.
- **R-6** SI ya hay 50, ENTONCES no se guardará y se dirá cómo liberar sitio.
- **R-7** CUANDO se pinta un enlace de apertura, su `href` será `/ui/biblioteca?` + la consulta
  **re-validada** + `&page=1`; nunca la cadena guardada sin pasar por §2.1.
- **R-8** SI la consulta guardada ya no pasa la re-validación, ENTONCES el enlace usará la versión
  reconstruida, se avisará «Algún filtro ya no existe; se abrirá sin él.» y la fila no se reescribirá.
- **R-9** CUANDO se cambia el nombre, se aplicarán las reglas de R-4 (excluyendo la propia fila).
- **R-10** CUANDO se pide borrar, se mostrará una confirmación integrada; solo «Sí, borrar» (POST)
  borrará la fila, y no se tocará ninguna serie ni archivo.
- **R-11** La página `/ui/biblioteca` seguirá costando como máximo 5 SELECT; la lista se pide aparte.
- **R-12** Ningún GET escribirá; ningún log llevará el nombre ni la consulta (solo id y tipo de error).

## 4. Criterios de aceptación

| CA | Dado | Cuando | Entonces |
|---|---|---|---|
| CA-1 | Biblioteca con `tradition=manga&leido=no` | Se pinta el fragmento | «Guardar esta búsqueda» con `consulta=tradition=manga&leido=no` (sin `page`, `vista`, `densidad`, `modo`) |
| CA-2 | Biblioteca sin filtros ni orden, o con error de BD | Se pinta | No hay «Guardar esta búsqueda» |
| CA-3 | Consulta guardable y nombre «Manga sin leer» | `POST` con htmx | Fila creada, aviso «Búsqueda guardada como «Manga sin leer»…», `#busquedas-guardadas` fuera de banda con el enlace |
| CA-4 | Lo mismo sin htmx | `POST` | 303 a `/ui/biblioteca/busquedas?guardado=creada` |
| CA-5 | Consulta `q=&tradition=manga&page=1`, `page=1`, 5000 caracteres, nombre desconocido de parámetro o `\r\n` | `POST` | Nada guardado; «Esta búsqueda no se puede guardar…» |
| CA-6 | Nombre vacío, de 81 caracteres, con `\x00`, o «MANGA SIN LEER» habiendo «Manga sin leer» | `POST` | Nada guardado; error de §2.5 correspondiente; el campo conserva lo escrito |
| CA-7 | Consulta ya guardada como «Planeta» | `POST` con otro nombre | «Esta búsqueda ya está guardada como «Planeta».» |
| CA-8 | 50 guardadas | `POST` válido | «Ya tienes 50 búsquedas guardadas…» |
| CA-9 | Fila con `query` manipulada en BD (`tradition=manga&orden=inexistente`, o `x=1`) | `GET /lista` | `href` reconstruido solo con lo válido + aviso «Algún filtro ya no existe…»; la fila no cambia; ningún `href` sale de `/ui/biblioteca?` |
| CA-10 | Una guardada | Se abre su enlace | La Biblioteca con esos filtros, `page=1`, como si se hubiera llegado filtrando |
| CA-11 | Una guardada | Renombrar a un nombre libre / a uno ocupado / al mismo en otra caja | Cambiado / error de repetido / cambiado |
| CA-12 | Una guardada | «Borrar» → «Volver sin borrar» | Nada borrado; foco en «Borrar» |
| CA-13 | Una guardada | «Borrar» → «Sí, borrar» | Fila borrada, aviso; ninguna otra tabla tocada |
| CA-14 | Id inexistente | Renombrar o borrar | «Esa búsqueda ya no existe.» |
| CA-15 | Regresión BL-IT01 | `GET /ui/biblioteca` con tres filtros | Siguen 5 SELECT exactos |
| CA-16 | Nombre `<script>`/comillas | Se pinta en lista, aviso y `aria-label` | Escapado |
| CA-17 | `POST` sin `Origin` ni `Sec-Fetch-Site` / cross-site | — | 403 del middleware (`services/auth.py:248-277`) |
| CA-18 | Migración | `upgrade head` y `downgrade 0052` en BD efímera | Tabla, restricciones e índices únicos creados y retirados |
| CA-19 | Textos | Superficie | Ningún «consulta», «URL», «vista»; la ayuda usa `.caption` (14 px) |

## 5. Pruebas

| Prueba | Fichero | Tipo | CA |
|---|---|---|---|
| `test_forma_guardable_quita_pagina_y_presentacion` | `test_busquedas_guardadas.py` | pura | CA-1 |
| `test_consulta_guardable_rechaza_lo_no_canonico_largo_o_vacio` (parametrizada) | `test_busquedas_guardadas.py` | pura | CA-5, CA-2 |
| `test_crear_valida_nombre_vacio_largo_y_con_controles` | `test_busquedas_guardadas.py` | FakeSession | CA-6 |
| `test_crear_rechaza_nombre_repetido_sin_distinguir_mayusculas` | `test_busquedas_guardadas.py` | FakeSession | CA-6 |
| `test_crear_rechaza_consulta_ya_guardada_y_dice_su_nombre` | `test_busquedas_guardadas.py` | FakeSession | CA-7 |
| `test_crear_respeta_el_tope_de_50` | `test_busquedas_guardadas.py` | FakeSession | CA-8 |
| `test_renombrar_excluye_la_propia_fila` | `test_busquedas_guardadas.py` | FakeSession | CA-11 |
| `test_fragmento_ofrece_guardar_con_la_consulta_guardable` | `test_web_library.py` | FakeSession | CA-1 |
| `test_fragmento_sin_filtros_o_con_error_no_ofrece_guardar` | `test_web_library.py` | FakeSession | CA-2 |
| `test_pagina_sigue_costando_cinco_select` (las dos existentes, sin cambios, más el marcador de carga) | `test_web_library.py` | FakeSession | CA-15 |
| `test_guardar_con_htmx_devuelve_aviso_y_lista_fuera_de_banda` | `test_web_busquedas_guardadas.py` | FakeSession | CA-3 |
| `test_guardar_sin_htmx_redirige_a_gestion` | `test_web_busquedas_guardadas.py` | FakeSession | CA-4 |
| `test_guardar_no_confia_en_la_consulta_del_formulario` | `test_web_busquedas_guardadas.py` | FakeSession | CA-5 |
| `test_lista_revalida_la_consulta_guardada_al_pintar` | `test_web_busquedas_guardadas.py` | FakeSession | CA-9 |
| `test_lista_con_error_de_bd_deja_el_enlace_de_respaldo` | `test_web_busquedas_guardadas.py` | FakeSession | §2.2 b |
| `test_el_enlace_abre_la_biblioteca_en_la_primera_pagina` | `test_web_busquedas_guardadas.py` | FakeSession | CA-10 |
| `test_borrar_pide_confirmacion_integrada_y_cancelar_no_borra` | `test_web_busquedas_guardadas.py` | FakeSession | CA-12 |
| `test_borrar_confirmado_solo_borra_la_busqueda` | `test_web_busquedas_guardadas.py` | FakeSession | CA-13 |
| `test_renombrar_o_borrar_una_inexistente_lo_dice` | `test_web_busquedas_guardadas.py` | FakeSession | CA-14 |
| `test_nombre_con_html_se_escapa_en_lista_y_avisos` | `test_web_busquedas_guardadas.py` | FakeSession | CA-16 |
| `test_post_cross_site_se_rechaza` | `test_web_busquedas_guardadas.py` | FakeSession | CA-17 |
| `test_get_no_escribe_ni_registra_nombre_o_consulta` | `test_web_busquedas_guardadas.py` | FakeSession + `structlog.testing` | R-12 |
| `test_indices_unicos_de_nombre_y_consulta` | `test_busquedas_guardadas_pg.py` | Postgres real (`TEST_DATABASE_URL`) | CA-6, CA-7 |
| `test_migracion_0053_sube_y_baja` | `test_migracion_0053_pg.py` | Postgres real, `tests._pg.bd_efimera()` | CA-18 |
| `test_cadena_de_migraciones` (existente) | `test_migraciones_cadena.py` | — | CA-18 |
| textos y contraste | `test_web_css_contraste.py` (existente) | — | CA-19 |

**Rojo esperado:** todas las nuevas fallan hoy por `ImportError`/404 (no existen el servicio, la
función, las rutas ni la tabla), y las de fragmento por no encontrar «Guardar esta búsqueda». Las de
CA-15 y la cadena de migraciones están en verde y deben seguir así (regresión). La suite se corre
también con `--basetemp` en el disco raíz (CLAUDE.md §8).

## 6. Decisiones para el PO

- **D-1 Término de superficie (propuesta: «búsqueda guardada»).** «Vista» ya nombra dos cosas: el
  control «Vista de la biblioteca» (tarjetas/lista, `_control_vista.html:1`) y las «Vistas de trabajo»
  (BL-R7, `/ui/vistas`, `web/vistas_trabajo.py:1-5`). «Lista» choca con las listas de lectura (#1080,
  `/ui/listas`) y con la vista de lista. «Búsqueda guardada» es lo que la persona hizo (buscar y
  acotar) y no colisiona. Entrada propuesta para CLAUDE.md §14.1:

  | Concepto | Qué es | Texto en la UI | NO usar | Dónde |
  |---|---|---|---|---|
  | **búsqueda guardada** | Filtros y orden de la Biblioteca guardados con un nombre (`LibrarySavedView`, BL-BIB5). Se recalcula al abrirla: no es una lista fija de series ni una colección. | «Búsqueda guardada» / «Búsquedas guardadas»; «Guardar esta búsqueda», «Cambiar nombres o borrar». | «Vista» o «vista guardada» (choca con la vista tarjetas/lista y las vistas de trabajo); «lista inteligente»; «filtro guardado»; «colección»; «consulta». | `busquedas_guardadas.html`, `_rejilla_biblioteca.html`, `services/busquedas_guardadas.py` |

  El nombre interno (`library_saved_views`, `LibrarySavedView`) sigue la tarjeta y no se ve.
- **D-2 Tope (propuesta: 50 búsquedas; nombre ≤ 80; consulta ≤ 4096).** Cabe en un desplegable, no
  hay paginación en la lista y la carga es una lectura de ≤ 50 filas.
- **D-3 Dónde se muestran (propuesta: desplegable cerrado en Biblioteca + pantalla de gestión).**
  Cerrado para no gastar presupuesto de texto (U21); cambiar nombre y borrar, en su pantalla, fuera
  del camino principal. Alternativa: chips siempre visibles bajo la barra (más rápido, más ruido).
- **D-4 Orden (propuesta: alfabético por nombre, sin distinguir mayúsculas).** Sin reordenar a mano
  en esta historia (sin columna de posición). Alternativa: por fecha de creación.
- **D-5 Búsqueda inicial (propuesta: no).** Abrir `/ui/biblioteca` filtrado sin que la URL lo diga
  rompe el contrato de BL-IT01 («la URL es el estado») y confunde («¿dónde está el resto?»). Quien la
  quiera puede marcar en el navegador el enlace de la búsqueda.
- **D-6 Qué se guarda (propuesta: filtros y orden; no página, tarjetas/lista, densidad ni modo).** La
  presentación es del dispositivo; «Lo último añadido» (orden) sí es parte de la búsqueda.
- **D-7 Duplicados (propuesta: nombre único sin distinguir mayúsculas y consulta única).** Dos
  nombres para la misma búsqueda solo confunden. Alternativa: permitir la misma consulta con otro
  nombre.
- **D-8 Biblioteca entera (propuesta: no se puede guardar).** No aporta nada que el menú no dé.
- **D-9 Actualizar los filtros de una guardada (propuesta: fuera de esta historia).** Hoy se hace
  guardando la nueva y borrando la vieja; «Sustituir por los filtros actuales» puede ser historia aparte
  si el uso lo pide (medir antes de automatizar).

## 7. Datos que toca

- **Nuevo:** tabla `library_saved_views` (migración 0053). Solo la escriben los tres `POST`.
- **Lee:** esa tabla. Nada más: abrir una búsqueda es un `GET /ui/biblioteca` normal.
- **No toca:** series, números, archivos, colecciones, disco, proveedores externos. Borrar una
  búsqueda guardada no borra nada de la biblioteca. Copias de seguridad: la tabla entra en el volcado
  de Postgres como el resto, sin cambios en `backup.sh`.

## 8. Seguridad

- **Nunca se confía en una cadena guardada ni en la del formulario.** El `consulta` del `POST` pasa
  por §2.1 (lista cerrada de parámetros derivada de la ruta, `web/library.py:1068-1077`; rechazo de
  controles, repetidos y no canónicos) y la cadena de la BD vuelve a pasar al pintar. Tope de 4096
  antes de parsear.
- **Sin redirección abierta:** el destino de apertura es siempre `/ui/biblioteca?` + query
  reconstruida con `urlencode`; los 303 van a rutas fijas (`/ui/biblioteca/busquedas?guardado=<valor
  cerrado>`). Ningún parámetro de destino (`volver`, `next`) entra en esta historia.
- **Sin inyección de cabeceras:** la consulta no viaja en cabeceras (no hay `HX-Push-Url` ni
  `Location` con ella); aun así no puede llevar CR/LF tras §2.1.
- **Escapado:** autoescape de Jinja en nombre, enlaces y `aria-label`; el nombre nunca se marca
  `|safe` ni entra en un atributo `hx-*` (los `hx-*` llevan solo el UUID).
- **Asignación masiva:** campos `Form(...)` nombrados y esquema/argumentos explícitos (§2.4); `id`,
  fechas y `query` reconstruida los pone el servidor.
- **CSRF / origen:** los `POST /ui/*` ya pasan por `_peticion_cross_site` (`services/auth.py:248-277`,
  aplicado en `:684-687` para todo `auth_mode`); no se añade excepción. Con `auth_mode=none` el `Host`
  se valida igual.
- **Logs:** `structlog` solo con `id` y tipo de excepción; ni nombre ni consulta (pueden revelar
  gustos o rutas, CLAUDE.md §5.4).
- **Presupuesto Pi:** una lectura acotada (≤ 50 filas) por carga de lista; ninguna en la página.
- **No toca** `services/seguridad.py`, `web/ajustes.py` ni `services/reautenticacion.py`: no aplica la
  pasada final obligatoria de §5.8 (la revisión SecOps ordinaria sí).

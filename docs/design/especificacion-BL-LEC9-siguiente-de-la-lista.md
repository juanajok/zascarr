# Especificación — BL-LEC9: el «siguiente» sigue la lista de lectura

> **Estado: APROBADA por el PO el 2026-12-04** con todas las propuestas de §6 (tanda 2 del benchmark de
> YACReader) y el ajuste de glosario: el término es «lista de lectura» (no «lista» a secas) y se quita
> «o lista de lectura» de la definición de «saga». Siguiente paso: pruebas en rojo (SDD + TDD).
> **Base contrastada:** `origin/main` `99e550d5` (2026-12-03), rama `feat/lec9-siguiente-lista`.
> **Tarjeta:** [#1383](https://github.com/juanajok/zascarr/issues/1383). **Origen:** idea V3 de
> [`benchmark-yacreader-2026-12-02.md`](benchmark-yacreader-2026-12-02.md) §4.2 y §6; completa
> las listas de lectura de #1080 (BL-BIB4).

## 0. Resumen

Hoy, al terminar un número, la página de fin (LEC3, #826) propone el siguiente **de la serie**
(`services/lector.py:389-433`, `siguiente_numero`). Quien lee un evento con una lista de lectura
tiene que volver a la lista tras cada número. Con esta historia, si el lector se abrió **desde una
lista**, la página de fin propone el siguiente número **de esa lista**. El contexto viaja en la URL
(`?lista=<id>`), el servidor lo comprueba y, si no vale, todo se comporta como hoy. Sin tablas ni
columnas nuevas.

### 0.1 Lo que el código cambia respecto a la tarjeta

1. **Hoy no se abre el lector desde una lista.** Cada fila de la lista enlaza a la **ficha del
   número** (`lista_detalle.html:33`), y el botón «Leer» de la ficha (`issue_detail.html:21-25`)
   no sabe de dónde vino; `volver_segura` (`web/retorno.py:123-158`) no admite `/ui/listas/…`.
   Hace falta una **entrada nueva**: un botón «Leer» por fila en la lista (§2.1, D-1).
2. **`siguiente_numero` no salta números sin archivo legible:** si el siguiente se posee pero no
   tiene archivo que se pueda leer, responde «sin siguiente» (`services/lector.py:416-429`); no
   busca el de después. En una lista, parar en el primer número sin archivo dejaría la lista a
   medias, así que se propone **saltarlo y decirlo** (D-2).
3. **No puede haber duplicados en una lista:** la clave primaria es (lista, número)
   (`models/__init__.py:1357-1366`) y `anadir` rechaza repetir (`services/listas_lectura.py:130-134`).
   La duda de la tarjeta se reduce a los **packs** que cubren varios números de la lista (D-6).
4. **El glosario (CLAUDE.md §14) no recoge «lista».** La UI ya dice «Listas» (`web/menu.py:37`)
   y «lista»; hay que añadir el término antes de usarlo en el lector (D-7).
5. El docstring de `services/listas_lectura.py:3-4` dice que las listas «no alimentan el
   "siguiente" del lector en esta historia»: se actualiza.

## 1. Alcance

**Entra:** `services/lector.py` (cálculo del siguiente de la lista y archivo por defecto por lotes),
`web/lector.py` (parámetro `lista` en `GET /ui/leer/{file_id}` y en `POST …/leido`),
`_lector_fin.html` y `lector.html` (textos y enlaces), `services/listas_lectura.py` +
`lista_detalle.html` (botón «Leer» por fila), glosario de CLAUDE.md §14, pruebas.

**No entra:** «anterior de la lista»; recordar la lista al reabrir un número desde otro sitio
(D-3); saltar números ya leídos (D-5); importar listas CBL (B2); cambios en `lector.js`
(la página de fin se pinta en el servidor y el JS solo la muestra); BD ni migraciones.

## 2. Contrato

### 2.1 Entrada desde la lista

En cada fila de `/ui/listas/{lista_id}` cuyo número tenga archivo legible, un enlace:

```html
<a class="btn sm" href="/ui/leer/{{ x.archivo_id }}?lista={{ lista.id }}">Leer<span class="sr"> {{ x.serie }} #{{ x.numero }}</span></a>
```

- `x.archivo_id` es el **archivo por defecto** del número con la regla única de hoy
  (`_por_defecto`, `services/lector.py:126-141`: preferido → archivo del progreso → primero por
  nombre), calculado **por lotes** para toda la lista (§2.4). Botón neutro (`btn sm`): se repite
  por fila, no es el principal (CLAUDE.md §6).
- Fila sin archivo legible: sin enlace; en su lugar `<span class="muted">Sin archivo para leer</span>`.
- El enlace al título de la fila (ficha del número) no cambia.

### 2.2 Parámetro `lista` en el lector

`GET /ui/leer/{file_id}?lista=<id>`. Se declara como `lista: str = Query("")` y se valida a mano:
un `UUID` mal formado **no** puede dar 422 ni romper el lector.

El contexto de lista es **válido** solo si se cumplen las tres cosas:

1. `lista` tiene como mucho 36 caracteres y se convierte a `UUID`;
2. existe una `ReadingList` con ese id;
3. el número del archivo (`File.issue_id`), o alguno de los que cubre (`File.covered_issue_ids`),
   tiene una fila en `reading_list_items` de esa lista.

Si cualquiera falla, la respuesta es **idéntica** a la de `GET /ui/leer/{file_id}` sin parámetro
(mismo HTML, mismo estado): no se informa de qué falló (§8).

### 2.3 Siguiente de la lista

Con contexto válido, `siguiente_de_la_lista(db, file_id, lista_id)` sustituye a `siguiente_numero`:

- **Posición actual** = la mayor `position` entre las filas de la lista que corresponden al número
  del archivo o a los que cubre (D-6).
- **Candidatos** = filas con `position` mayor, en orden de `position`.
- El primero con archivo legible (§2.4) es el siguiente: estado `LEER`, con `issue`, su `serie`
  (puede ser **otra serie**), `archivo`, la `lista` y `saltados` = cuántos candidatos anteriores no
  tenían archivo legible.
- Si ninguno tiene archivo legible, o no hay candidatos: estado nuevo `FIN_DE_LISTA`, con la
  `lista` y `saltados`.
- Con contexto de lista **nunca** sale el estado `FALTA` ni el botón «Añadir a Deseados» (el
  deseo es por serie y aquí no aplica, D-4).

`Siguiente` (`services/lector.py:373-379`) gana dos campos con valor por defecto: `lista`
(`ReadingList | None`) y `saltados` (`int`, 0). Sin lista, todo sigue igual.

### 2.4 Archivo por defecto por lotes

`archivos_por_defecto(db, issue_ids) -> dict[UUID, ArchivoDeLectura]`: tres consultas en total
(archivos no desaparecidos de esos números, sus `Issue` para el preferido, su `ReadingProgress`),
`_es_legible` y `_por_defecto` en Python. Mismo resultado que `archivo_por_defecto` número a
número. Lo usan la lista (§2.1) y el siguiente de la lista (§2.3).

### 2.5 Textos visibles (página de fin con contexto de lista)

Tabla de `_lector_fin.html`. `{nombre}` es el nombre de la lista; `{serie} #{n}` el del siguiente
(`issue_number` tal cual, «?» si falta).

| Caso | Texto | Botones |
|---|---|---|
| `LEER` | «Has terminado el #{actual}. Siguiente en la lista «{nombre}»: **{serie} #{n}**.» | «Leer el #{n}» (`btn primary`) |
| `LEER` con `saltados` = 1 | Lo anterior y, debajo, `.caption`: «Se salta 1 número de la lista porque no tiene archivo para leer.» | igual |
| `LEER` con `saltados` = N > 1 | `.caption`: «Se saltan N números de la lista porque no tienen archivo para leer.» | igual |
| `FIN_DE_LISTA`, `saltados` = 0 | «Es el último número de la lista «{nombre}».» | — |
| `FIN_DE_LISTA`, `saltados` ≥ 1 | «Los números que quedan en la lista «{nombre}» no tienen archivo para leer.» | — |

- En todos los casos con lista, el enlace de pie «Volver a la serie» se sustituye por
  **«Volver a la lista»** → `/ui/listas/{lista_id}` (`btn ghost`, D-4).
- «Marcar como leído» / «Deshacer» y «Quedarme en esta página» no cambian.
- La portada del siguiente (`lector.html:124-128`) usa la serie **del siguiente**
  (`siguiente.serie`), que con lista puede no ser la actual.
- Sin contexto de lista, los textos son los de hoy, literal (`test_los_textos_de_la_pagina_de_fin_son_los_especificados`).

### 2.6 Propagación

- «Leer el #{n}» enlaza a `/ui/leer/{siguiente.archivo.id}?lista={lista_id}`: la lista sigue al
  pasar de número.
- Los formularios de «Marcar como leído» y «Deshacer» llevan
  `<input type="hidden" name="lista" value="{lista_id}">`. `POST /ui/leer/{file_id}/leido` acepta
  `lista: str = Form("")`, lo valida como en §2.2 y recalcula el siguiente con él; sin HTMX
  redirige a `/ui/leer/{file_id}?lista={lista_id}` (303) si es válido, o sin parámetro si no.
- `{lista_id}` es siempre `str(UUID)` del id **validado**, nunca el texto recibido.
- «← Volver al número», «Volver al número» de la espera de RAR y la tecla Esc (`data-volver`,
  `lector.js:123` y `:866`) no cambian (D-4).
- La espera de RAR (`web/lector.py:68-82`) no recibe la lista: el sondeo de estado recarga la misma
  URL, que conserva `?lista=` sin hacer nada nuevo.

## 3. Requisitos (EARS)

- **R-1** CUANDO se abre `/ui/leer/{file_id}?lista=<id>` con contexto válido (§2.2), la página de
  fin propondrá el siguiente número de esa lista con archivo legible.
- **R-2** SI `lista` está vacío, no es un id, no existe o el número no pertenece a ella, ENTONCES
  el lector responderá igual que sin el parámetro.
- **R-3** CUANDO entre el número actual y el siguiente legible de la lista haya números sin archivo
  legible, la página de fin dirá cuántos se saltan.
- **R-4** CUANDO el número actual sea el último legible de la lista, la página de fin lo dirá y no
  propondrá ningún número de la serie.
- **R-5** MIENTRAS haya contexto de lista válido, «Leer el #{n}», «Marcar como leído» y «Deshacer»
  conservarán la lista, y el pie ofrecerá «Volver a la lista».
- **R-6** Con contexto de lista no se ofrecerá «Añadir a Deseados».
- **R-7** La lista de lectura mostrará «Leer» en cada número con archivo legible, abriendo su
  archivo por defecto con la lista en la URL, y «Sin archivo para leer» en los demás.
- **R-8** Ninguna de estas rutas escribirá en la BD por el hecho de llevar `lista` (salvo lo que
  ya escribían: progreso y «Leído»).

## 4. Criterios de aceptación

| CA | Dado | Cuando | Entonces |
|---|---|---|---|
| CA-1 | Lista «Crisis» con A #1, B #7, A #2 (todos con archivo) | Abre A #1 con `?lista` y llega al fin | «Siguiente en la lista «Crisis»: **B #7**.», «Leer el #7» enlaza a su archivo con `?lista=<id>` |
| CA-2 | La misma lista; B #7 sin archivo legible | Fin de A #1 | Siguiente A #2 y «Se salta 1 número de la lista porque no tiene archivo para leer.» |
| CA-3 | A #2 es el último | Fin de A #2 | «Es el último número de la lista «Crisis».»; sin «Leer el #…» ni «Añadir a Deseados»; «Volver a la lista» |
| CA-4 | Tras A #2 solo quedan números sin archivo | Fin de A #2 | «Los números que quedan en la lista «Crisis» no tienen archivo para leer.» |
| CA-5 | `?lista=abc`, `?lista=` con un id inexistente, o una lista que no contiene el número | Abre el lector | 200 y el mismo HTML que sin `?lista` (siguiente de la serie) |
| CA-6 | Contexto válido | Pulsa «Marcar como leído» (HTMX) | El fragmento conserva «Siguiente en la lista…», el campo oculto `lista` y «Volver a la lista» |
| CA-7 | Contexto válido, sin JavaScript | Envía «Marcar como leído» | 303 a `/ui/leer/{file_id}?lista=<id>` |
| CA-8 | `POST …/leido` con `lista` inválida | Envía | Fragmento y redirección sin lista (como hoy) |
| CA-9 | Lista con un número con archivo y otro sin él | Abre `/ui/listas/{id}` | «Leer» con `href` al archivo por defecto y `?lista=<id>`; «Sin archivo para leer» en el otro |
| CA-10 | Número con preferido guardado y otro archivo con progreso | Abre la lista | «Leer» apunta al preferido (misma regla que la ficha) |
| CA-11 | Lista llamada `<script>x</script>` | Fin con contexto | El nombre sale escapado |
| CA-12 | Pack que cubre A #1 y A #2, ambos en la lista | Fin del pack | El siguiente es el de después de A #2 (D-6) |
| CA-13 | Lista de 200 números | Abre la lista o el fin con contexto | Número de consultas constante (no crece con la lista) |
| CA-14 | Regresión | Suites del lector y de listas | Verde, textos de la página de fin sin lista sin cambios |

## 5. Pruebas

| Prueba | Fichero | CA | Rojo esperado |
|---|---|---|---|
| `test_siguiente_de_la_lista_salta_a_otra_serie` | `test_lector_siguiente_lista.py` (nuevo) | CA-1 | `AttributeError`: no existe `siguiente_de_la_lista` |
| `test_siguiente_de_la_lista_salta_los_que_no_tienen_archivo` | `test_lector_siguiente_lista.py` | CA-2 | ídem |
| `test_ultimo_de_la_lista_es_fin_de_lista` | `test_lector_siguiente_lista.py` | CA-3 | ídem (`FIN_DE_LISTA` no existe) |
| `test_lo_que_queda_sin_archivo_es_fin_de_lista_con_saltados` | `test_lector_siguiente_lista.py` | CA-4 | ídem |
| `test_un_pack_toma_la_mayor_posicion_de_la_lista` | `test_lector_siguiente_lista.py` | CA-12 | ídem |
| `test_archivos_por_defecto_por_lotes_igual_que_uno_a_uno` | `test_lector_siguiente_lista.py` | CA-10 | `AttributeError`: no existe `archivos_por_defecto` |
| `test_lector_con_lista_propone_el_siguiente_de_la_lista` | `test_lector.py` | CA-1 | el texto «Siguiente en la lista» no aparece |
| `test_lector_con_lista_invalida_responde_igual_que_sin_lista` (parametrizada: no id, inexistente, ajena) | `test_lector.py` | CA-5 | hoy pasa (el parámetro se ignora): es guarda de regresión; su par con lista válida es la prueba anterior |
| `test_fin_de_lista_no_ofrece_deseados_ni_serie` | `test_lector.py` | CA-3, R-6 | texto «Es el último número…» ausente |
| `test_marcar_leido_conserva_la_lista` | `test_lector.py` | CA-6, CA-7 | sin campo oculto `lista`; 303 sin `?lista` |
| `test_marcar_leido_con_lista_invalida_vuelve_a_la_serie` | `test_lector.py` | CA-8 | `Form` `lista` no se lee: pasa hoy; se mantiene como guarda de regresión |
| `test_nombre_de_lista_escapado_en_el_fin` | `test_lector.py` | CA-11 | texto ausente |
| `test_detalle_de_lista_tiene_leer_con_la_lista` | `test_listas_lectura_1080.py` | CA-9 | la plantilla no tiene `?lista=` |
| `test_lista_leer_y_sin_archivo_con_postgres` | `test_listas_lectura_pg.py` | CA-9, CA-10 | no hay «Leer» ni «Sin archivo para leer» |
| `test_siguiente_de_la_lista_consultas_acotadas` | `test_listas_lectura_pg.py` | CA-13 | `AttributeError` |
| Suites existentes `test_lector*.py`, `test_listas_lectura_*.py` | — | CA-14 | verde antes y después |

Las de `test_lector_siguiente_lista.py` usan `FakeSession` (patrón de
`tests/test_lector_siguiente.py:15-30`); las de `test_lector.py`, `_pantalla_con_siguiente`
(`tests/test_lector.py:438`) ampliada con un `Siguiente` con lista. El rojo de cada una se acredita
en la PR. Texto nuevo con `.caption` (14 px, `test_web_css_contraste`).

## 6. Decisiones para el PO

- **D-1 (propuesta: botón «Leer» en cada fila de la lista).** Es la única forma de entrar al lector
  con la lista sin tocar la ficha del número. Alternativa descartada: pasar `?lista` por la ficha
  del número y su botón «Leer»: toca `web/series.py`, su «volver» validado y deja la lista
  pegada a una pantalla que no es de la lista.
- **D-2 (propuesta: saltar los números sin archivo y decirlo).** Distinto de hoy en la serie, que
  se para (§0.1.2). En una lista los huecos son normales (eventos con números de otras series que
  no tienes); parar obligaría a volver a la lista. La frase de `.caption` informa; la persona
  decide volviendo a la lista si quiere.
- **D-3 (propuesta: no recordar la lista).** La lista solo viaja en la URL. Si se abre el número
  desde la serie, la ficha o Continuar, se sigue la serie. Sin estado nuevo ni preguntas.
- **D-4 (propuesta: con lista, «Volver a la lista» sustituye a «Volver a la serie» en el fin; la
  barra y Esc siguen volviendo al número).** Un solo enlace de vuelta en el fin, el del contexto.
  Sin «Añadir a Deseados»: con lista el siguiente siempre es un número que ya está en tu
  biblioteca; y al final de la lista no se cae al siguiente de la serie (mezclaría contextos).
- **D-5 (propuesta: no saltar los ya leídos).** El orden de la lista manda, como en YACReader; el
  chip «Leído» de la lista ya informa.
- **D-6 (propuesta: un pack cuenta desde el último de sus números que esté en la lista).** Ej.: un
  pack #1–#3 con #1 y #3 en la lista continúa tras #3.
- **D-7 (propuesta: añadir «lista de lectura» al glosario §14 antes de programar).** Texto en la
  UI: «Lista» / «Listas»; «la lista «{nombre}»». No usar «colección», «saga» ni «cola». Es una
  agrupación manual y ordenada de números (`ReadingList`, #1080). **Choque a resolver:** la fila
  «saga / arco» de §14.1 define hoy la saga como «Arco argumental o lista de lectura que puede
  cruzar series (`StoryArc`)»; con las listas de #1080 eso confunde dos conceptos. Propuesta:
  quitar «o lista de lectura» de esa fila y añadir la fila nueva.
- **D-8 (propuesta: P2, tamaño M).**

## 7. Datos que toca

- **Lee:** `reading_lists` (nombre), `reading_list_items` (posición), `files`, `issues`,
  `series`, `reading_progress`.
- **Escribe:** nada nuevo. Las escrituras de siempre (progreso, «Leído») no cambian.
- Sin migraciones, sin columnas, sin `localStorage` nuevo.
- Consultas: el detalle de la lista suma 3 (archivos por defecto por lotes); el fin con lista
  suma como mucho 5 (lista, sus filas, archivos por defecto por lotes, serie del siguiente),
  independientes del tamaño de la lista.

## 8. Seguridad

- **Validación del id:** texto ≤ 36 caracteres → `UUID(...)`; cualquier excepción = sin contexto.
  No se usa `UUID` como tipo de `Query`/`Form` para que un valor raro no dé 422.
- **Pertenencia:** se comprueba en la BD que el número (o uno que el pack cubre) está en esa
  lista; no se confía en el enlace.
- **Sin oráculo:** lista mal formada, inexistente o que no contiene el número dan la **misma**
  respuesta que sin parámetro (CA-5). Aunque ZascArr es de un solo operador, así no se puede
  sondear qué listas existen desde un enlace.
- **Sin reflejo:** los `href` y el campo oculto usan `str(UUID)` del id validado; el nombre de la
  lista pasa por el autoescape de Jinja (CA-11).
- **Sin mass assignment:** un único campo explícito (`lista: str = Form("")`); el resto del
  formulario no cambia. Ninguna ruta GET escribe.
- No toca §5.8 (contraseña), la puerta legal ni peticiones externas. Sin JS nuevo.

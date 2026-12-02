# Especificación — BL-LECUX7: doble página estable (portada sola, apaisada sola, sin bucle)

> **Estado: APROBADA por el PO el 2026-12-02**, con las cinco propuestas de §6 (D-1 portada sola,
> D-2 «Desplazar» por tebeo, D-3 sin historial de vistas, D-4 sin recordar formas, D-5 tarjeta
> BL-LECUX7 P1). Siguiente paso: pruebas en rojo (SDD + TDD, CLAUDE.md §9).
> **Revisión R1 (2026-12-02), aprobada por el PO el mismo día:** al escribir la prueba de CA-2
> apareció un salto de página al retroceder; se añade `objetivo` (§2.1, R-1, R-3, R-5–R-7,
> R-9–R-11, CA-2 y D-6). No cambia ninguna vista de §2.3 ni ningún texto.
> **Base contrastada:** rama `fix/lecux7-doble-pagina` sobre `origin/main` `293a68b6` (2026-12-02).
> **Insumo:** [`benchmark-yacreader-2026-12-02.md`](benchmark-yacreader-2026-12-02.md) §4.1
> (idea V1 y reproducción del bucle). Ese documento vive todavía en `feat/bl-rd1` sin commitear;
> se incorpora a esta rama en el commit `spec:`.
> **Tarjeta:** [#1364](https://github.com/juanajok/zascarr/issues/1364) (BL-LECUX7, épica BL-LECUX #1067).
> **Notación:** requisitos EARS en español (CUANDO, MIENTRAS, SI/ENTONCES); criterios
> Given/When/Then; pruebas con nombre en español.

---

## 0. Resumen

**Problema (fallo reproducido).** En modo «Doble página», una página apaisada en posición
impar (3, 5, 7…) deja la página siguiente en un **bucle sin fin**: el lector cambia entre
«Página 6» y «Páginas 5–6» unas 3.000–4.500 veces por segundo, con la CPU del navegador al
máximo, hasta que la persona pasa de página. Ocurre avanzando y retrocediendo. Además, la
portada sale emparejada con la página 2, al contrario que un tebeo impreso.

**Causa.** `lector.js` empareja por **paridad global** (`pareja()`: `(1,2), (3,4)…`) y guarda en
`paginaBVisible` un sí/no que **cada `load` vuelve a decidir**: la carga de la apaisada quita la
pareja, la de la vertical la vuelve a pedir, y ninguna de las dos recuerda lo que ya se sabe.

**Qué cambia.** El emparejado pasa a ser una **función pura de las formas conocidas** de las
páginas, con tres reglas tomadas de YACReader (adaptadas) y una garantía nueva:

1. La **portada va sola**.
2. Una **página apaisada va sola**.
3. Las verticales se emparejan **desde el inicio de su tramo**: tras la portada o tras una
   apaisada se empieza a emparejar de nuevo.
4. **Garantía de parada:** la forma de cada página se aprende una vez y no se olvida; solo un
   dato nuevo puede cambiar la vista. Por eso, como mucho, hay tantos re-pintados como páginas.

**Qué no cambia.** Endpoints, base de datos, plantillas (salvo nada), textos visibles, los modos
«Ancho» y «Pantalla», el sentido RTL, el zoom, la página de fin (LEC3) y el botón «Desplazar la
pareja una página», que sigue existiendo como corrección manual.

| Aspecto | Hoy (`293a68b6`) | Con LECUX7 |
|---|---|---|
| Portada (pág. 1) en «Doble» | Emparejada con la 2 | **Sola** |
| Apaisada en posición par (p. ej. 4) | 1+2 → 3 → 4 → 5+6 | 1 → 2+3 → 4 → 5+6 (la 3 ya no queda sola) |
| Apaisada en posición impar (p. ej. 5) | 3+4 → 5 → **6 en bucle** | 2+3 → 4 → 5 → 6+7 → 8+9 → 10 |
| Re-pintados por un dato nuevo | Sin límite | Como mucho uno por página aprendida |
| Qué decide la pareja | `paginaBVisible`, que cada `load` reescribe | Las formas aprendidas, que solo crecen |

---

## 1. Alcance

### 1.1 Entra

- `src/zascarr/static/lector.js`: sustituir `pareja()`, `paginasVisibles()`, `decidirPareja()`,
  `paginaBVisible` y el manejo de `load` en modo «Doble» por el modelo de §2; `ir`, `avanzar`,
  `retroceder`, `cambiarModo`, «Desplazar», Inicio/Fin y la precarga lo usan.
- `tests/test_lector_js.py`: pruebas nuevas de §5 y ajuste de las dos existentes de §5.3.

### 1.2 No entra

| Fuera | Por qué |
|---|---|
| Endpoints, servicios, BD, migraciones | El fallo y el arreglo son del cliente. `POST /progreso` sigue recibiendo `pagina` |
| Plantillas y textos visibles | El contador ya sabe decir «Página N» y «Páginas N–M»; el botón «Desplazar la pareja una página» conserva su texto |
| `web.css` | El RTL ya invierte la pareja con `row-reverse`; nada visual cambia |
| Recordar formas entre sesiones (BD o `localStorage`) | Se aprenden al leer; sin datos nuevos guardados (§6, D-4) |
| Recordar «Desplazar» entre sesiones | Hoy tampoco se recuerda |
| «Vistas ya vistas que no cambian» (regla 5 de YACReader) | Se cubre con la regla de parada (R-4) más la precarga que aprende la forma (R-8); sin historial de vistas (§6, D-3) |
| Sombra de pliegue, rueda que pasa página, ir a página | Otras ideas de la ficha (V5, V4, V8) |
| Dependencias nuevas | Ninguna; ADR 0021 |

---

## 2. Modelo

### 2.1 Datos

- `total`: número de páginas (como hoy).
- `formas`: mapa página → `"apaisada"` | `"vertical"`. Empieza vacío. Una página **sin forma
  conocida cuenta como vertical**. Una página es apaisada si `naturalWidth > naturalHeight`
  (mismo criterio que hoy, `esApaisada`).
- `desplazamiento`: 0 o 1 (como hoy), solo en modo «Doble».
- `objetivo` *(revisión R1, §6 D-6)*: la página que la persona **quiere ver**. Lo fija solo una
  acción suya (avanzar, retroceder, Inicio, Fin, abrir, «Desplazar», cambiar de modo), nunca un
  `load`. La vista mostrada es siempre `vistaQueContiene(objetivo)`, así que la página buscada
  sigue en pantalla aunque una forma nueva rehaga la pareja.
- `pagina`: **primera página de la vista mostrada** en modo «Doble» (lo que refleja
  `data-pagina`); en los demás modos, `pagina = objetivo`.

### 2.2 Función de maquetación

`vistaQueContiene(p)` devuelve la lista de 1 o 2 páginas que se ven juntas e incluyen la `p`.
Es **pura**: depende solo de `total`, `formas` y `desplazamiento`.

1. Si `p` es 1 → `[1]`.
2. Si `p` es apaisada → `[p]`.
3. Si no, `p` pertenece a un **tramo**: la secuencia máxima de páginas no apaisadas, ≥ 2, que
   contiene `p` (empieza tras la portada o tras una apaisada; acaba antes de una apaisada o en
   `total`). Sea `i` el inicio del tramo y `k = p − i`.
   - Con `desplazamiento = 0`: las parejas son `(i, i+1), (i+2, i+3)…`.
   - Con `desplazamiento = 1`: `i` va sola y las parejas son `(i+1, i+2), (i+3, i+4)…`.
   - Si la pareja de `p` se saldría del tramo, `p` va sola (la última de un tramo impar).

`vistaSiguiente(v)` = `vistaQueContiene(último(v) + 1)`, o «fin» si `último(v) = total`.
`vistaAnterior(v)` = `vistaQueContiene(primero(v) − 1)`, o nada si `primero(v) = 1`.

### 2.3 Ejemplos normativos (`total = 10`, `desplazamiento = 0`)

Cada línea es una prueba (§5). Se muestran las vistas al avanzar desde la página 1, con todas
las formas ya conocidas.

| Apaisadas | Vistas |
|---|---|
| ninguna | 1 · 2+3 · 4+5 · 6+7 · 8+9 · 10 |
| 4 | 1 · 2+3 · 4 · 5+6 · 7+8 · 9+10 |
| 5 | 1 · 2+3 · 4 · 5 · 6+7 · 8+9 · 10 |
| 3 | 1 · 2 · 3 · 4+5 · 6+7 · 8+9 · 10 |
| 2 | 1 · 2 · 3+4 · 5+6 · 7+8 · 9+10 |
| 10 | 1 · 2+3 · 4+5 · 6+7 · 8+9 · 10 |
| 4 y 5 | 1 · 2+3 · 4 · 5 · 6+7 · 8+9 · 10 |
| ninguna, `desplazamiento = 1` | 1 · 2 · 3+4 · 5+6 · 7+8 · 9+10 |

Casos límite: `total = 1` → `1`; `total = 2` → `1 · 2`; `total = 3` → `1 · 2+3`.

> Nota sobre la tabla de §0: con apaisada en la 4, hoy se ve «3 → 4 → 5+6»; con LECUX7,
> «2+3 → 4 → 5+6». La diferencia viene de la portada sola, no de la apaisada.

---

## 3. Requisitos (EARS)

- **R-1.** MIENTRAS el modo sea «Doble», el lector SHALL mostrar en cada momento exactamente
  `vistaQueContiene(objetivo)` según las formas conocidas en ese momento, y `pagina` SHALL ser
  su primera página.
- **R-2.** CUANDO una imagen de página termine de cargar, el lector SHALL anotar su forma en
  `formas` **solo si esa página no tenía forma**; una forma anotada no SHALL cambiar en lo que
  dure la página del lector.
- **R-3.** CUANDO se anote una forma nueva que cambie `vistaQueContiene(objetivo)`, el lector
  SHALL repintar una vez; SI la forma anotada no cambia la vista, ENTONCES no SHALL repintar ni
  pedir imágenes.
- **R-4 (parada).** Sin acción de la persona, el número de re-pintados SHALL ser como mucho el
  número de páginas con forma nueva aprendida; en particular, un `load` de una página **ya
  conocida** no SHALL cambiar la vista.
- **R-5.** CUANDO la persona avance, `objetivo` SHALL pasar a `último(vista) + 1`; SI la vista
  actual contiene `total`, ENTONCES se abre la página de fin (LEC3, sin cambios).
- **R-6.** CUANDO la persona retroceda, `objetivo` SHALL pasar a `primero(vista) − 1`; SI la
  página de fin está abierta, ENTONCES se cierra (sin cambios).
- **R-7.** CUANDO se llegue a una página `n` por Inicio (`n = 1`), Fin (`n = total`) o al abrir
  el lector (progreso guardado), `objetivo` SHALL ser `n`. CUANDO se entre en modo «Doble»,
  `objetivo` no cambia.
- **R-8.** MIENTRAS el modo sea «Doble», la precarga SHALL pedir las páginas de la vista
  siguiente (como mucho 2, como hoy) y SHALL anotar su forma cuando carguen, para que la vista
  siguiente salga ya bien maquetada.
- **R-9.** CUANDO la persona pulse «Desplazar la pareja una página», `desplazamiento` SHALL
  alternar entre 0 y 1, y `objetivo` SHALL pasar a `primero(vista)` de la vista que se veía.
- **R-10.** CUANDO la persona salga del modo «Doble», `desplazamiento` SHALL volver a 0 (como
  hoy), `objetivo` SHALL pasar a `primero(vista)` y SHALL mostrarse esa página; `formas` se
  conserva.
- **R-11.** El campo `pagina` de `POST /progreso` SHALL ser `objetivo` (siempre está en la vista
  mostrada), y se envía en cada cambio de `objetivo` hecho por la persona, nunca por un
  re-pintado de R-3.
- **R-12.** El contador SHALL decir «Página N de T» con una página y «Páginas N–M de T» con dos
  (textos de hoy); las imágenes conservan sus `alt` de hoy.

---

## 4. Criterios de aceptación

| ID | Dado / Cuando / Entonces | Requisitos |
|---|---|---|
| **CA-1** | Dado un tebeo de 10 páginas con la 5 apaisada en «Doble», cuando avanzo desde la 1, entonces veo 1 · 2+3 · 4 · 5 · 6+7 · 8+9 · 10 y, tras cada paso, la cola de cargas se vacía en ≤ 10 eventos | R-1, R-4, R-5 |
| **CA-2** | Igual que CA-1 pero abriendo directamente en la 10 (sin formas conocidas) y retrocediendo: veo 10 · 8+9 · 6+7 · 5 · 4 · 2+3 · 1, sin saltarme la 5 y sin bucle | R-6, R-1, R-4 |
| **CA-3** | Dada la apaisada en la 3, avanzando veo 1 · 2 · 3 · 4+5… sin bucle | R-1, R-4 |
| **CA-4** | Dada la apaisada en la 4, avanzando veo 1 · 2+3 · 4 · 5+6… | R-1 |
| **CA-5** | Dado «Doble» en la página 1, veo la portada sola y el contador «Página 1 de 10» | R-1, R-12 |
| **CA-6** | Dada la vista 6+7 cuando aún no se sabía que la 7 es apaisada, cuando la 7 carga apaisada, entonces la vista pasa a 6 sola **una vez** y la siguiente es la 7 sola | R-2, R-3, R-4 |
| **CA-7** | Dado cualquier estado estable, cuando vuelve a dispararse el `load` de una página ya conocida, entonces no cambia nada ni se pide nada | R-2, R-4 |
| **CA-8** | Cuando pulso «Desplazar», 2+3 pasa a 2 sola y las siguientes son 3+4, 5+6…; al volver a pulsar, regresa a 2+3 | R-9 |
| **CA-9** | Dado el progreso guardado en la página 3 sin apaisadas, cuando abro en «Doble», entonces veo 2+3 y `data-pagina` es 2 | R-7 |
| **CA-10** | Con Fin veo la vista que contiene la última página; con Inicio, la portada sola | R-7 |
| **CA-11** | En la vista que contiene la última página, avanzar abre la página de fin sin cambiar `data-pagina`; volver deja la misma vista | R-5, R-6 |
| **CA-12** | Avanzar en «Doble» con la vista 2+3 precarga la 4 y la 5; si la 4 carga apaisada antes de avanzar, al avanzar veo la 4 sola sin re-pintado intermedio | R-8 |
| **CA-13** | Durante los re-pintados de CA-6 no se envía ningún `POST /progreso`; al avanzar, sí, uno | R-11 |
| **CA-14** | Al pasar de «Doble» a «Pantalla» en la vista 6+7, veo la 6 sola; al volver a «Doble», 6+7 sin volver a pedir formas | R-10, R-7 |
| **CA-15** | Con `total` 1, 2 y 3, las vistas son las de §2.3 y avanzar desde la última abre la página de fin | R-1, R-5 |
| **CA-16** | En sentido RTL, las vistas son las mismas (el orden en pantalla lo invierte el CSS de hoy) | R-1 |

---

## 5. Pruebas

Todas en `tests/test_lector_js.py`, con Node y un DOM mínimo como las existentes
(`skipif` sin Node). **Arnés nuevo de cargas:** una imagen falsa cuyo `src` encola un evento
`load` con las dimensiones de esa página (vertical 600×900, apaisada 1200×900); una función
`drenar(tope)` despacha la cola y devuelve cuántos eventos hubo. **Un bucle se detecta porque la
cola no se vacía antes del tope (100).** Así la prueba reproduce el mecanismo del fallo sin
navegador.

### 5.1 Unitarias de la función de maquetación

La función se expone **solo para pruebas** como hoy se prueban otras piezas: ejecutando
`lector.js` en el `vm` de Node y leyendo el estado del DOM falso. No se añade ninguna API global.

| Prueba | Criterio |
|---|---|
| `test_doble_pagina_vistas_de_los_ejemplos_normativos` (parametrizada por cada fila de §2.3 y los tres casos límite) | CA-1, CA-3, CA-4, CA-5, CA-8, CA-15 |

### 5.2 Comportamiento

| Prueba | Criterio |
|---|---|
| `test_doble_pagina_apaisada_impar_no_reempareja_en_bucle` (**regresión del fallo**, nombrada por el mecanismo) | CA-1 |
| `test_doble_pagina_retroceder_por_apaisada_impar_no_entra_en_bucle` | CA-2 |
| `test_doble_pagina_apaisada_en_tercera_no_entra_en_bucle` | CA-3 |
| `test_doble_pagina_apaisada_par_va_sola` | CA-4 |
| `test_doble_pagina_portada_va_sola` | CA-5 |
| `test_doble_pagina_forma_nueva_repinta_una_sola_vez` | CA-6 |
| `test_doble_pagina_load_de_pagina_conocida_no_cambia_nada` | CA-7 |
| `test_doble_pagina_desplazar_alterna_y_vuelve` | CA-8 |
| `test_doble_pagina_abre_en_la_vista_que_contiene_el_progreso` | CA-9 |
| `test_doble_pagina_inicio_y_fin` | CA-10 |
| `test_doble_pagina_ultima_vista_abre_la_pagina_de_fin` | CA-11 |
| `test_doble_pagina_precarga_aprende_la_forma_de_la_siguiente` | CA-12 |
| `test_doble_pagina_repintar_no_guarda_progreso` | CA-13 |
| `test_doble_pagina_cambiar_de_modo_conserva_las_formas` | CA-14 |
| `test_doble_pagina_rtl_mismas_vistas` | CA-16 |

### 5.3 Pruebas existentes que cambian (y por qué)

| Prueba / clave | Hoy espera | Con LECUX7 | Motivo |
|---|---|---|---|
| `test_lector_js_fullscreen_doble_y_teclado` → `dobleActiva` | En la página 1, al entrar en «Doble», `lector-pagina-b` visible | Comprobar en la página 2 (2+3 visible); la página 1 se cubre en CA-5 | Portada sola (D-1) |
| Banco de la página de fin → `dobleUltimaParejaAbreFin` (AC-11 de LEC3) | `total 8, pagina 7` muestra 7+8 y avanzar abre el fin | `total 7, pagina 6` (6+7 es la última vista); mismo comportamiento | Con portada sola, en 8 páginas la 8 va sola |

Ninguna otra prueba de `tests/test_lector*.py` depende del emparejado (comprobado con
`grep doble|desplaz|pareja|apaisad`).

### 5.4 Rojo esperado

Con el `lector.js` de hoy: las pruebas de bucle (CA-1–CA-3) fallan **por no vaciar la cola
antes del tope**; CA-5, CA-9 y la tabla de §2.3 fallan **por emparejar la portada**; CA-6 y
CA-12 por re-pintar más de una vez. El rojo se acredita en la PR.

### 5.5 Verificación manual (después del verde)

Repetir la reproducción de la ficha (§4.1) con el arnés y, además, con la app real y un CBZ con
una doble página en posición impar, en Chromium y Firefox y en un móvil: sin parpadeo, contador
estable y CPU en reposo con la página quieta.

---

## 6. Decisiones para el PO

| ID | Decisión | Propuesta | Alternativa |
|---|---|---|---|
| **D-1** | ¿Portada sola por defecto? | **Sí**: un tebeo impreso abre con la portada a la derecha y la 2–3 enfrentadas; es lo que hace YACReader | Mantener la portada con la 2 y arreglar solo el bucle (la tabla de §2.3 cambia; CA-5 se invierte) |
| **D-2** | Alcance de «Desplazar» | Desplaza el emparejado **de todos los tramos** del tebeo (un ajuste por tebeo, como hoy) | Solo el tramo actual (más preciso, más estado y más difícil de explicar) |
| **D-3** | Regla 5 de YACReader (vistas vistas que no cambian) | **No** se implementa: la parada (R-4) y la precarga que aprende (R-8) evitan el salto visible; menos estado | Guardar un historial de vistas mostradas |
| **D-4** | Recordar formas entre sesiones | **No**: se aprenden al leer y cuestan una carga que ya se hace | Guardarlas en `localStorage` por archivo |
| **D-5** | Tarjeta | Crear **BL-LECUX7** en el Project 1 (P1 por ser un fallo que bloquea la CPU del cliente), enlazada a la épica #1067 | Reabrir #1067 |
| **D-6** *(revisión R1, aprobada el 2026-12-02)* | Qué página manda cuando una forma nueva rehace la pareja | **`objetivo`**, la página que la persona pidió (YACReader conserva igual la intención del paso de página). Con «la vista que contiene `pagina`» (texto aprobado), retroceder desde la 10 sin formas conocidas pasaba de 6+7 a 4+5 y, al saber que la 5 es apaisada, mostraba la 4: **se saltaba la 5**. Lo destapó el diseño de la prueba de CA-2 | Mantener `pagina` y aceptar el salto al retroceder |

---

## 7. Datos que toca

Ninguno en servidor. En el cliente: el estado en memoria de `lector.js` (`formas`,
`desplazamiento`, `pagina`). `localStorage` sigue guardando solo el modo y los ajustes de
imagen, como hoy.

## 8. Seguridad

Sin superficie nueva: no hay endpoints, entradas ni datos persistidos nuevos. El cambio reduce
un consumo de CPU desbocado en el cliente. No toca `services/seguridad.py`, `web/ajustes.py` ni
`services/reautenticacion.py` (§5.8 no aplica).

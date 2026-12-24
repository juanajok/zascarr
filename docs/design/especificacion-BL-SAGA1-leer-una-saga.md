# Especificación — BL-SAGA1: leer una saga de principio a fin

> **Estado: APROBADA por el PO el 2026-12-23** con las propuestas D-1 a D-7 de §5. **Implementada y desplegada** el 2026-12-24 (PR #1592, `3f93f646`).
> **Ajustada el 2026-12-24** tras la revisión de la PR 1592 (R-1 a R-5, §3.1), a petición del PO.
> **Base contrastada:** `origin/main` `bc72a1c1` (2026-12-23).
> **Origen:** idea 3 («itinerarios de lectura») de las cinco propuestas de producto, en versión sin IA.
> **Se apoya en:** BL-C4 (#151, sagas), BL-D7 (#163, pedir una saga), BL-CUR6 (#867, progreso) y
> [BL-LEC9](especificacion-BL-LEC9-siguiente-de-la-lista.md) (#1383, «Siguiente» desde una lista de lectura).

## 0. Resumen

Una saga ya tiene orden, progreso y un botón para pedir lo que falta, pero no se puede leer seguida: cada
fila lleva a la ficha del número y el lector continúa por la serie. Con esta historia:

1. la ficha de la saga ofrece **«Empezar la saga»** o **«Continuar la saga»**, y «Leer» en cada número;
2. al terminar un número, el lector propone el **siguiente de la saga** y nombra los que se salta;
3. un número recopilado en un **tomo** de tu biblioteca cuenta como disponible, se lee desde el tomo y no se pide.

Sin IA, sin red, sin tablas ni columnas nuevas y sin JavaScript nuevo.

### 0.1 Lo que el código actual condiciona

1. **El lector no conoce las sagas.** Solo admite `?lista=<id>` (`web/lector.py::leer`, `services/lector.py::siguiente_de_la_lista`).
2. **La saga ignora los tomos.** `detalle_arco` y `pedir_arco` (`services/arcos.py`) solo miran si el número tiene un
   archivo propio. La serie, en cambio, cuenta también la marca `Issue.metadata_["cubierto_por_tomo"]`
   (`services/series.py::numeros_poseidos`). Resultado: un número que tienes en un tomo sale «No disponible» y
   «Pedir los números que faltan» lo añade a Deseados.
3. **`File.covered_issue_ids` no sirve para esto.** El código actual solo lo escribe vacío. La relación real entre tomo y
   números es la marca anterior, que guarda el id del archivo del tomo (`services/especiales.py`).
4. **La marca puede quedar obsoleta.** No se ha encontrado código que la retire al desvincular el tomo. Por eso aquí se
   comprueba el archivo antes de darla por buena (§2.1).
5. **El orden de una saga admite empates.** La clave de `story_arc_issues` es (saga, número); `reading_order` no es único. El
   «siguiente» no puede ser «posición mayor que la actual», como en las listas: se saltaría los empatados.
6. **Leer un tomo guarda el progreso en el tomo**, no en los números que recopila.

## 1. Alcance

**Entra:** `services/lector.py`, `services/arcos.py`, `web/lector.py`, `web/arcos.py`, `arco.html`, `_lector_fin.html`, estilos mínimos
en `web.css` si hacen falta, la fila «saga» del glosario (CLAUDE.md §14), el backlog y las pruebas.

**No entra:**
- sugerir sagas o crearlas a partir de gustos, y cualquier uso de IA (ADR 0031);
- tomos de **otra serie** que recopilen números de esta: hoy no hay dato que los relacione, y depende del modelo de contenido parcial;
- abrir el tomo por la página donde empieza un número: no se conoce ese corte;
- «Anterior en la saga», recordar la saga al abrir el número desde otro sitio y llevarla a OPDS;
- corregir la marca obsoleta en el recuento de la serie (§7, deuda).

## 2. Contrato

### 2.1 Qué archivo corresponde a cada número

Función nueva `lecturas_por_numero(db, issue_ids) -> dict[UUID, LecturaDeNumero]` en `services/lector.py`. Es la única regla y
la usan la ficha, el pedido y el lector.

| Campo | Significado |
|---|---|
| `disponible` | Hay un archivo propio no desaparecido, o un tomo válido |
| `archivo` | Archivo que abre el lector, o `None` si ninguno es legible |
| `propio`, `tomo_id` | Si hay archivo propio no desaparecido, y el id del tomo válido si lo hay. Deciden el distintivo y validan el contexto (§2.3, §2.5) |
| `por_tomo` | `True` si `archivo` es el del tomo; si no hay archivo legible, si solo el tomo da la disponibilidad |
| `estado`, `pagina`, `ultima_lectura` | Progreso del número o, si `por_tomo`, el del tomo |
| `leido` | El número está «Leído», **o** lo está un tomo válido que lo cubre |

- **Primero el archivo propio**, con la regla de siempre (`archivos_por_defecto`: preferido, archivo del progreso, primero por nombre).
  El tomo solo se usa si no hay archivo propio legible.
- **Tomo válido:** la marca es un UUID, su `File` existe, no está desaparecido, sigue vinculado a un número y ese número es de la
  **misma serie**. Si algo falla, la marca se ignora sin error y **no se modifica**.
- `leido` se deriva al leer. **Nunca** se escribe «Leído» en los números que recopila un tomo.
- Número de consultas constante, sin crecer con el tamaño de la saga.

### 2.2 Orden

Orden único para la ficha y el lector: `reading_order`, título de la serie, `issue_number` e id del número. Los tres primeros son los
actuales; el id solo hace estable el empate. «Siguiente» significa **posterior en esa secuencia**, no con posición mayor.

### 2.3 Ficha de la saga

**Botón principal.** Reutiliza `elegir_destino_de_serie` con el orden de la saga: primero, el número a medias leído más recientemente; si no
hay, el primero sin terminar y no abandonado; si todos están terminados, el primero. Se le pasa un solo archivo por número (el de §2.1), así que no
sale de la saga para elegir edición.

| Situación | Botón | Texto secundario |
|---|---|---|
| Ningún número empezado ni terminado (uno abandonado no cuenta como empezado) | «Empezar la saga» | «{serie} #{n}» |
| Hay un número a medias | «Continuar la saga» | «{serie} #{n}, página {p}»; con tomo, «{serie} #{n}, en un tomo, página {p}» |
| Hay números terminados y queda alguno | «Continuar la saga» | «{serie} #{n}» |
| Todos los legibles están terminados | «Leer la saga de nuevo» | «{serie} #{n}» |
| Ningún número legible | Sin botón de lectura | — |

- **Un tomo a medias que aparece en varios puntos:** su progreso es uno solo y no dice por cuál ibas. Se retoma desde su primera aparición
  y se pasa a la siguiente mientras lo legible que haya en medio, de otros archivos, esté terminado o abandonado. Así «Continuar» no
  retrocede y tampoco se salta nada sin leer.
- Si antes del destino hay números no leídos sin archivo legible: «Antes va 1 número que no puedes leer aquí.» o
  «Antes van N números que no puedes leer aquí.» (`.caption`).
- **Un solo principal:** si hay botón de lectura, es el `.primary` y «Pedir los números que faltan» pasa a neutro. Si no lo hay,
  «Pedir…» sigue siendo el principal.

**Cada fila**

| Estado | Distintivo | Acción |
|---|---|---|
| Archivo propio | «En tu biblioteca» | «Leer», si es legible |
| Solo en un tomo válido | «En un tomo» | «Leer», si es legible |
| Disponible, sin archivo legible | El que corresponda | Texto «Sin archivo para leer» |
| Sin archivo ni tomo | «No disponible» | — |

- «Leer» es neutro (`btn sm`) e incluye serie y número para el lector de pantalla.
- La fila dice siempre de qué serie es: «{serie} #{n} · {título}»; sin número, «{serie} · {título}»; sin título tampoco, «{serie} · Sin número».
- Se añade el distintivo «Leído» cuando `leido` es cierto.
- El progreso «N de M» usa `leido`, también en el listado de sagas, para que ambas pantallas den la misma cifra.

### 2.4 Pedir los números que faltan

`pedir_arco` trata `disponible` como «ya en tu biblioteca»: no crea un deseo para un número que está en un tomo válido. El resto no
cambia. Los deseos que ya existieran no se tocan.

### 2.5 Contexto de saga en el lector

`GET /ui/leer/{file_id}?saga=<id>&en=<issue_id>`. `en` dice **por qué número de la saga vas**. Hace falta porque un mismo tomo puede
aparecer en varios puntos: sin él, una saga A #1 (tomo) → B #7 → A #2 (el mismo tomo) volvería siempre a B #7.

El contexto es válido solo si:
1. `saga` y `en` tienen como mucho 36 caracteres y son UUID;
2. la saga existe y contiene el número `en`;
3. el archivo abierto está vinculado a `en`, o es su tomo válido (§2.1).

Si algo falla, el lector responde **igual que sin esos parámetros**: ni 422 ni aviso. Si también llega una `lista` válida, manda la lista
y la saga se ignora.

### 2.6 Siguiente de la saga

`siguiente_de_la_saga(db, file_id, saga_id, en_id) -> Siguiente | None`; `None` es contexto no válido.

- Recorre los números posteriores a `en` (§2.2).
- Omite sin avisar los que se leen en **el mismo archivo** que acabas de terminar.
- Salta y **anota** los que no tienen archivo legible.
- El primero con otro archivo es el siguiente (`LEER`). Si no hay ninguno: `FIN_DE_SAGA`.
- No salta los ya leídos: manda el orden de la saga, como en las listas.
- Como cada paso avanza en la secuencia, no puede haber bucles.

`Siguiente` gana `saga`, `en` (el número **actual**, ya validado, para los formularios; el enlace usa el del siguiente), `en_tomo`, `nombre` y `no_legibles`
(nombres anotados), con valores por defecto. Lista y serie no cambian.

### 2.7 Textos de la página de fin con saga

`{actual}` es «el #{n}» o, si el archivo es un tomo, «el tomo «{título}»» («el tomo», si no tiene título).

| Caso | Texto | Botón principal |
|---|---|---|
| Hay siguiente | «Has terminado {actual}. Siguiente en la saga «{saga}»: **{serie} #{n}**.» | «Leer el #{n}» |
| El siguiente está en un tomo | Lo anterior y «Está en un tomo: se abrirá el tomo entero.» | «Leer el #{n}» |
| Se salta uno | Añade «Te saltas {serie} #{n}: no tiene archivo para leer.» | — |
| Se saltan varios | Añade «Te saltas N números sin archivo para leer: {lista}.» | — |
| Fin, sin anotados | «Has llegado al final de la saga «{saga}».» | — |
| Fin, con anotados | «No queda nada más que puedas leer en la saga «{saga}».» y la frase de los saltados | — |

- `{lista}` nombra como mucho **tres** y termina en «y N más».
- El pie ofrece «Volver a la saga» (`/ui/arcos/{id}`) en lugar de «Volver a la serie».
- Nunca aparece «Añadir a Deseados» ni el siguiente de la serie. Los que faltan se piden desde la ficha de la saga.
- Un número sin `issue_number` se muestra por su título; si tampoco lo tiene, «Sin número». El botón dice entonces «Leer el siguiente».

### 2.8 Propagación

- «Leer el #{n}» lleva `?saga=<id>&en=<id del siguiente>`.
- «Marcar como leído» y «Deshacer» llevan `saga` y `en` ocultos. `POST /ui/leer/{file_id}/leido` los valida igual y, sin HTMX, redirige (303) conservándolos.
- «Marcar como leído» en un tomo marca **el tomo**. La saga lo refleja por §2.1.
- En enlaces y campos se escriben los UUID validados, nunca el texto recibido.
- Un **tomo** abierto con contexto de saga válido y cuya página guardada es la última empieza en la **página 1**: se vuelve a él para leer otro
  número y su final no sirve. A medias se retoma donde estaba. Los números sueltos y el lector sin saga no cambian. Recargar en la última página del
  tomo también vuelve a la primera.
- La espera de un CBR recarga la misma URL y conserva el contexto sin cambios.

## 3. Criterios de aceptación y pruebas

Saga de ejemplo «Crisis»: A #1, B #7, A #2, C #1.

| CA | Dado / cuando | Entonces | Prueba |
|---|---|---|---|
| CA-1 | Todos con archivo; fin de A #1 | Propone B #7 con `saga` y `en` de B #7 | `test_siguiente_de_la_saga_cruza_de_serie` |
| CA-2 | B #7 y A #2 con la misma posición | Se recorren los dos, en orden estable | `test_siguiente_de_la_saga_no_pierde_posiciones_empatadas` |
| CA-3 | B #7 sin archivo; fin de A #1 | Propone A #2 y nombra B #7 | `test_siguiente_de_la_saga_nombra_lo_que_salta` |
| CA-4 | Cinco números sin archivo seguidos | Nombra tres «y 2 más» | `test_fin_de_saga_acota_los_nombres_saltados` |
| CA-5 | A #1 y A #2 en el mismo tomo, con B #7 en medio | A #1 → B #7 → A #2 → C #1, sin bucle | `test_un_tomo_intercalado_no_crea_un_bucle` |
| CA-6 | A #1 y A #2 seguidos en el mismo tomo | Tras el tomo va el primero que no está en él, sin aviso de salto | `test_los_numeros_del_mismo_tomo_no_se_repiten` |
| CA-7 | Fin de C #1; y fin con restantes sin archivo | Los dos textos de fin; sin Deseados ni siguiente de la serie | `test_fin_de_saga_no_cae_en_la_serie` |
| CA-8 | `saga` o `en` mal formados, inexistentes, ajenos o ausentes | 200 y el mismo HTML que sin parámetros | `test_lector_con_saga_invalida_responde_igual` |
| CA-9 | `lista` y `saga` válidas | Manda la lista | `test_la_lista_manda_sobre_la_saga` |
| CA-10 | «Marcar como leído» con y sin HTMX | Conserva `saga` y `en` | `test_marcar_leido_conserva_la_saga` |
| CA-11 | Número solo en un tomo válido | «En un tomo», «Leer» abre el tomo y no cuenta como que falta | `test_saga_reconoce_un_numero_en_un_tomo_pg` |
| CA-12 | Tomo inexistente, desaparecido, desvinculado, de otra serie o marca no UUID | «No disponible»; la marca no cambia | `test_marca_de_tomo_obsoleta_no_cuenta_pg` |
| CA-13 | Archivo propio legible y tomo | Se abre el propio | `test_el_archivo_propio_gana_al_tomo_pg` |
| CA-14 | Tomo marcado «Leído» | Sus números cuentan como leídos en ficha y listado; sin filas nuevas en `reading_progress` | `test_tomo_leido_cuenta_en_la_saga_sin_escribir_pg` |
| CA-15 | Pedir la saga con un número en un tomo | No crea su deseo; sí el de los que faltan | `test_pedir_saga_no_pide_lo_que_esta_en_un_tomo_pg` |
| CA-16 | Cada situación de §2.3 | Botón y texto exactos; un solo `.primary` | `test_ficha_de_saga_empezar_continuar_y_releer` |
| CA-17 | Destino precedido de números ilegibles no leídos | Dice cuántos, en singular o plural | `test_ficha_de_saga_avisa_de_lo_que_va_antes` |
| CA-18 | Saga y número con HTML en el nombre | Salen escapados | `test_nombres_de_saga_escapados_en_el_fin` |
| CA-19 | Sagas de 5 y 200 números | Mismo número de consultas en ficha y fin | `test_saga_consultas_constantes_pg` |
| CA-20 | Abrir la ficha o el lector con saga | El contexto no provoca ninguna escritura | `test_contexto_de_saga_no_escribe_pg` |
| CA-21 | Lector con lista, lector sin contexto y ficha de serie | Sin cambios | Suites actuales de lector, listas y sagas |

### 3.1 Ajustes tras la revisión de la PR 1592

| R | Dado / cuando | Entonces | Prueba |
|---|---|---|---|
| R-1 | Tomo con la última página guardada, abierto desde la saga | Empieza en la 1; a medias, sin saga o en un número suelto, como siempre | `test_un_tomo_terminado_se_abre_por_el_principio_desde_la_saga` |
| R-2 | Tomo a medias en A #1 y A #2, con B #7 en medio | Con B #7 terminado, retoma en A #2; sin terminar, en A #1 | `test_continuar_no_retrocede_a_la_primera_aparicion_del_tomo_pg` |
| R-3 | Fila sin número, con y sin título | Dice su serie | `test_fila_sin_numero_dice_su_serie` |
| R-4 | Solo un número abandonado; y uno en pausa | «Empezar la saga»; y «Continuar la saga» | `test_un_numero_abandonado_no_empieza_la_saga_pg` |
| R-5 | Listado de sagas | La búsqueda del tomo puede usar la clave primaria de `files`; una marca que no es un id no rompe la consulta | `test_leidos_en_un_tomo_puede_usar_la_clave_de_files_pg` |

**Rojo esperado:** CA-1 a CA-7, porque no existe `siguiente_de_la_saga`; CA-10 y CA-16 a CA-18, porque faltan los textos o campos; CA-11, CA-14 y
CA-15, porque hoy el tomo se ignora. CA-8, CA-9, CA-12, CA-13, CA-20 y CA-21 pueden pasar antes de programar: son guardas y así se dirá en la PR.
CA-19 falla al importar la función nueva.

**Ficheros:** `tests/test_lector_siguiente_saga.py` (nuevo), `tests/test_lector.py`, `tests/test_web_arcos.py` y `tests/test_arcos_pg.py`.
Además, comprobación en navegador del recorrido A #1 → final a 360 px y en escritorio, con teclado.

## 4. Datos, rendimiento y seguridad

- **Lee:** `story_arcs`, `story_arc_issues`, `issues`, `series`, `files` y `reading_progress`. **No escribe nada nuevo.** Sin migraciones.
- No abre archivos para pintar la ficha: usa los datos ya guardados. La excepción es la comprobación actual de firma en CBR antiguos sin formato
  registrado (`es_rar_real`), que lee 512 bytes de disco; la implementación debe evitar que bloquee el bucle asíncrono en sagas largas.
- Parámetros como texto validado a mano, sin 422 ni pistas sobre qué falló. Campos de formulario explícitos.
- No añade peticiones externas ni toca contraseñas o la puerta legal.

## 5. Decisiones para el PO

| # | Propuesta | Alternativa |
|---|---|---|
| D-1 | Un tomo «Leído» cuenta como leídos sus números **en las sagas**, sin escribirlo | No contarlo: «Continuar la saga» volvería una y otra vez al tomo |
| D-2 | Si el tomo ya no está o se desvinculó, sus números vuelven a faltar en la saga | Fiarse de la marca, como hace hoy la serie |
| D-3 | «Leer» pasa a ser el botón principal y «Pedir los que faltan», secundario | Mantener «Pedir» como principal |
| D-4 | Saltar lo que no se puede leer, **nombrándolo** | Detenerse en el primer hueco |
| D-5 | No saltar los ya leídos al pulsar «Siguiente» | Saltarlos, con riesgo de perder el hilo en una relectura |
| D-6 | Prioridad **P2**, tamaño **M**, en una sola PR | Separar la corrección de los tomos |
| D-7 | Benchmark de **nivel 1**: ficha corta de dos referencias dentro de la PR, antes de las pruebas en rojo (§6) | Nivel 2, con ficha completa previa |

## 6. Referencias (CLAUDE.md §13)

- **Construir sobre lo propio:** contexto en la URL, validación y página de fin de BL-LEC9, que ya parte del benchmark de YACReader; y la regla de
  «Continuar» de la ficha de serie.
- **Gestión de sagas:** [benchmark de BL-C4](benchmark-BL-C4-gestion-sagas.md), que no cubre la lectura seguida.
- **Ficha de esta historia:** [benchmark de nivel 1](benchmark-BL-SAGA1-leer-una-saga.md) con Kavita y Komga (D-7). Es obligatoria aun en P2 porque §2.4
  cambia qué se añade a Deseados; nivel 1 porque solo **evita** pedidos, es reversible y usa servicios existentes.

## 7. Deuda que queda a la vista

- **La serie sigue fiándose de una marca de tomo obsoleta** (D-2): hasta corregirlo, serie y saga pueden discrepar si el tomo desapareció. Es un
  arreglo aparte, porque afecta a los huecos y a las búsquedas automáticas.
- ~~`POST /ui/arcos/{id}/pedir` no exige la aceptación legal~~: el PO decidió el 2026-12-24 que la exija (§8).
- **Las listas de lectura no reconocen tomos.** Podrán reutilizar `lecturas_por_numero` en otra historia.

## 8. Enmienda: pedir una saga exige el aviso legal (2026-12-24)

**Decisión del PO:** «Pedir los números que faltan» exige haber aceptado el aviso legal, como las demás rutas que añaden a Deseados a mano.

- `POST /ui/arcos/{id}/pedir` lleva `require_legal_acknowledgment`. Sin aceptar, el formulario responde 303 a `/ui/legal`, **no crea ningún deseo** y no
  consulta la saga. Con el aviso aceptado no cambia nada.
- La ficha de la saga entra en la lista cerrada de destinos de vuelta (`services/legal.py`), sin parámetros: al aceptar se vuelve a ella, con el aviso de
  siempre («Tu acción no se ha ejecutado; vuelve a pulsarla»). El enlace dice «a la saga».
- Con una bandera de un solo uso en la URL (`?guardado=…`) se vuelve a la biblioteca, igual que en Mejoras.
- Ver la saga, leerla, editarla y ordenarla **no** piden el aviso. `LEGAL.md` no cambia, así que nadie tiene que volver a aceptarlo.

| L | Dado / cuando | Entonces | Prueba |
|---|---|---|---|
| L-1 | Pedir sin aceptar | 303 al aviso, con vuelta a la saga; no se llama a `pedir_arco` | `test_pedir_saga_sin_aviso_legal_no_pide_nada` |
| L-2 | Pedir con el aviso aceptado | Como antes | `test_pedir_saga_muestra_boton_y_redirige_con_recuento` |
| L-3 | Vuelta a la ficha de la saga | Permitida sin parámetros; con otros, no; etiqueta «a la saga» | `tests/test_legal.py` |
| L-4 | Inventario de acciones protegidas | Incluye esta ruta | `test_las_acciones_de_riesgo_protegidas_son_las_de_siempre` |

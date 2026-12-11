# Especificación BL-UX6: Colecciones y Listas, ver antes que crear

**Estado:** aprobada por el PO el 2026-12-10. D7 está aprobada por el PO desde el 2026-12-10. Origen:
hallazgo F3 y lote 8 de la [revisión UX del 2026-12-09](revision-ux-coleccionista-2026-12-09.md). Código
de referencia: `main` en `6cfe2ae0`. Se programa **después de BL-UX5**, que toca la misma plantilla de
Colecciones.

**Benchmark (§13 de CLAUDE.md):** no aplica. Es una reordenación sin comportamiento nuevo. La referencia
es Cloudscape, ya contrastada en la revisión:

- *Table view*: «Crear» va en la cabecera de la lista.
- *Empty states*: el estado vacío lleva una acción con la misma etiqueta que la de la cabecera, y el
  recuento se ve.

## Problema

En Colecciones (`colecciones.html:10-22`) y en Listas (`listas.html:10-34`), lo primero que se ve es un
formulario de alta abierto. En Colecciones, además, ese formulario lleva el botón principal. Quien ya
tiene diez colecciones entra para verlas y se encuentra primero un formulario vacío. Además, el estado
vacío de Colecciones no ofrece ninguna acción, y Listas no usa `ui.estado_vacio`, sino un `<p>`
suelto.

## R1. Orden de la pantalla

En las dos pantallas, de arriba abajo:

1. Las partes de siempre: el `h1`, la frase de entrada y los avisos. El texto de la frase no cambia.
2. La **cabecera de la lista**, con:
   - un `h2`: «Tus colecciones» o «Tus listas»;
   - el **recuento**, por ejemplo «1 colección», «12 colecciones», «1 lista» o «3 listas», con
     `tabular-nums`. Sin elementos no hay recuento: lo sustituye el estado vacío;
   - las **acciones**: «Nueva colección» en Colecciones; «Nueva lista» e «Importar una lista» en
     Listas.
3. La lista, sin cambios en sus filas, o el estado vacío (R3).

## R2. Las acciones abren su formulario en el sitio

- Cada acción es un `<details>`. Su `<summary>` tiene aspecto de botón **neutro**: `class="btn"`, sin
  `.primary` (D7). El formulario va dentro, así que al abrirse aparece entre la cabecera y la lista,
  a todo el ancho. Es el patrón que ya usan «Añadir series» (`coleccion_detalle.html:48`) y «Guardar
  esta búsqueda». Sin JS.
- Los campos, los nombres, los destinos (`POST /ui/colecciones/nueva`, `POST /ui/listas/nueva` y
  `POST /ui/listas/importar`) y los textos de los formularios no cambian.
- El `h2` que hoy encabeza cada formulario («Nueva colección», «Nueva lista», «Importar una lista»)
  desaparece: el `<summary>` ya lo nombra y repetirlo debajo sobra.
- Identificadores que se conservan o se fijan:
  - `id="nueva-coleccion"` y `id="nueva-lista"` en los `<details>` de alta.
  - `id="importar"` en el de importar. Se conserva porque hoy lo enlazan `lista_detalle.html:60` y
    `lista_importar.html:16`.
- **El servidor decide qué se pinta abierto** (`open`). Un formulario sale abierto si:

  | Formulario | Sale abierto si |
  |---|---|
  | Nueva colección | `?abrir=nueva`, o vuelve con errores tras enviarlo (`errores`) |
  | Nueva lista | `?abrir=nueva`, o vuelve con error tras enviarlo (`valores`) |
  | Importar una lista | `?abrir=importar`; o se llega con `?destino=…` («Añadir desde un fichero CBL» de una lista); o vuelve con un error de importación (`error` sin `valores`) |

  Así, quien se equivoca al rellenar ve su formulario abierto, con lo que escribió y con el aviso. El
  parámetro `abrir` solo admite `nueva` e `importar`; cualquier otro valor se ignora.
- «Volver a subir el fichero» (`lista_importar.html:16`) pasa a enlazar
  `/ui/listas?abrir=importar#importar`.
- **Botones de envío:** «Crear colección» y «Crear lista» son **principales**: son el único amarillo de
  la pantalla, y solo se ven con su formulario abierto. «Revisar el fichero» sigue siendo neutro.

## R3. Estado vacío (D7)

- Colecciones y Listas usan `ui.estado_vacio` con una **acción principal** que tiene **la misma
  etiqueta** que la de la cabecera:

  | Pantalla | Título | Texto | Acción |
  |---|---|---|---|
  | Colecciones | «Todavía no hay colecciones» | «Crea una para agrupar series y decidir su auto-búsqueda.» | «Nueva colección» → `/ui/colecciones?abrir=nueva#nueva-coleccion` |
  | Listas | «Todavía no tienes listas» | «Crea una y añade números desde su ficha, o importa un fichero CBL.» | «Nueva lista» → `/ui/listas?abrir=nueva#nueva-lista` |

- Si el formulario de alta ya está abierto, el estado vacío sale **sin acción**: así nunca hay dos
  principales a la vez.
- Si se abre a mano (sin recargar), el CSS oculta la acción del estado vacío mientras el alta está
  abierta.
- La cabecera (R1) sigue presente con la lista vacía, con sus acciones neutras y sin recuento. En
  Listas, «Importar una lista» sigue estando a mano aunque no haya listas.

## Datos que toca

Ninguno nuevo. El recuento es la longitud de lo que ya se carga (`listar_colecciones` y
`servicio.listar`), sin consultas nuevas. Cambian las plantillas, el CSS de la cabecera y del
`<details>` abierto, y los manejadores de `GET` y de error, que pasan `abrir` a la plantilla. Sin
migración y sin JS.

## Pruebas

| Regla | Prueba |
|---|---|
| R1 | `test_colecciones_lista_antes_que_formulario` · `test_listas_lista_antes_que_formularios` · `test_recuento_singular_y_plural` · `test_sin_elementos_no_hay_recuento` |
| R2 | `test_acciones_de_cabecera_son_details_neutros` · `test_formulario_cerrado_por_defecto` · `test_abrir_nueva_abre_el_alta` · `test_abrir_valor_desconocido_se_ignora` · `test_error_al_crear_coleccion_reabre_el_formulario` · `test_error_al_crear_lista_reabre_el_formulario` · `test_error_al_importar_reabre_importar` · `test_destino_abre_importar` · `test_volver_a_subir_enlaza_importar_abierto` · `test_crear_es_principal_y_revisar_neutro` |
| R3 | `test_colecciones_vacio_con_accion_principal_misma_etiqueta` · `test_listas_vacio_con_accion_principal_misma_etiqueta` · `test_vacio_sin_accion_si_el_alta_esta_abierta` · `test_css_oculta_la_accion_del_vacio_al_abrir_el_alta` · `test_un_solo_principal_en_cada_estado` (vacía, con elementos, y con el alta abierta) |

Comprobación en el navegador, a 1280 y a 375 px, con y sin elementos y con cada formulario abierto. A
375 px, las dos acciones de Listas caben sin desbordar la pantalla, y el foco del teclado entra en el
formulario al abrirlo.

Cambian pruebas ya fijadas, por R1 y R2:

- `tests/test_web_colecciones.py`, `tests/test_listas_lectura_1080.py` y `tests/test_web_listas_cbl.py`,
  si alguna comprueba el orden de las secciones, el `.primary` de «Crear colección» siempre visible o el
  `<p>` de la lista vacía. Si al implementar alguna lo hace, se anota aquí antes de cambiarla.

## Fuera de alcance

- Mover el alta a una página propia.
- Paginar, buscar u ordenar las listas o las colecciones.
- Sagas, que tienen el mismo problema (el alta está en `/ui/arcos/nuevo`, y no en la lista).
- Búsquedas guardadas.

## Decisiones del PO

- **D7 (aprobada el 2026-12-10).** La acción del estado vacío es principal, porque no compite con nada;
  la de la cabecera es neutra.

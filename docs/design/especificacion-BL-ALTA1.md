# Especificación BL-ALTA1 — Buscar la edición en las fuentes desde «Por revisar»

> **Estado:** **aprobada por el PO el 2026-12-07**, con las propuestas de D1–D5 (§7).
> **Origen:** petición del PO tras la prueba del alta por carpeta y la medición de avisos del 2026-12-06
> ([BACKLOG](../BACKLOG.md), notas de cobertura y de BL-ASIS1).
> **Código de referencia:** `main` en `3d79f9b3`.
> **Principio:** el sistema informa, la persona decide. No se elige ni se recomienda ninguna edición.
> **Benchmark (§13 de CLAUDE.md):** no aplica. No hay modelo de datos nuevo, ni ficheros, ni ciclo de
> búsqueda: se une lo que ya existe (descubrimiento, alta y vinculación) a una entrada nueva.

## 1. Problema

Muchos pendientes no se resuelven porque su serie **no está dada de alta en ZascArr**. Hoy hay dos caminos
y ninguno sirve desde la tarjeta de un archivo:

- «Elegir otra serie» (en la tarjeta) solo busca **series que ya existen**.
- El asistente de carpetas sabe buscar en las fuentes, dar de alta y vincular, pero trabaja con **toda la
  carpeta**, se abre desde «Pendientes por carpeta» y propone la consulta a partir de lo que dominan los
  nombres del grupo. Un archivo suelto, o una carpeta que mezcla obras, no encaja.

Medición agregada de solo lectura (captura del 2026-12-04, 632 archivos sin vínculo): 138 apuntan a una
serie probablemente ausente del catálogo (98 con la carpeta de acuerdo), y 336 no tienen ninguna candidata
sobre el umbral. En la prueba con dos carpetas, la serie hubo que darla de alta antes de poder vincular.

## 2. Alcance

- **Dentro:** un botón en la tarjeta de «Por revisar» que abre el asistente existente con alcance **un
  archivo**; la búsqueda en las fuentes y el alta de la serie con los mismos pasos y garantías de hoy; mostrar
  mejor qué es cada candidata (ficha de origen, editorial, año, volumen); y, tras el alta o al reutilizar,
  la revisión del vínculo de ese archivo si su número está acreditado.
- **Fuera:**
  - Un asistente nuevo o paralelo: se amplía el de carpetas con un parámetro (`archivo`).
  - Vincular varios archivos a la vez desde esta entrada (para eso está el asistente de carpetas).
  - Cambiar el matcher, el parser, el umbral o lo que hace «Elegir otra serie».
  - Consultar fuentes sin que la persona lo pida, o dar de alta una serie sin su confirmación.
  - Editar o fusionar series ya existentes.
  - Añadir a las fuentes un campo de volumen que hoy no devuelven (ver D2).
  - Migraciones: no hace falta ninguna.

## 3. Reglas

### R1. El botón

- Cada tarjeta de «Por revisar» (`_tarjeta_pendiente.html`) lleva **«Buscar edición en las fuentes»** en su pie,
  junto a «Elegir otra serie».
- Está **siempre**, tenga o no el archivo una serie sugerida o candidatas locales.
- Es un enlace de lectura: abre el asistente con `clave` (la carpeta del archivo) y `archivo` (su id). No
  consulta nada ni escribe nada.

### R2. Abrir con alcance «un archivo»

- El asistente enseña el **nombre del archivo**, lo que se ha leído de él (título y número, si los hay) y la
  consulta propuesta, editable.
- La consulta propuesta es el **título leído del nombre de ese archivo**, no el que domina el grupo ni el de
  la carpeta. Si el título leído no tiene ninguna letra, no se propone ninguna y la persona escribe.
- Abrir **no consulta ninguna fuente**. Buscar es a petición, con el mismo ritmo de cortesía y los mismos
  estados por fuente que hoy.
- Si el archivo ya no existe, está vinculado o ignorado, o no es de esa carpeta, el asistente dice «Ese archivo ya no está pendiente.» y ofrece volver a «Por revisar»: la página de abrir responde 404 y los pasos con htmx pintan el aviso, sin consultar nada.
- La búsqueda en las series propias («¿Ya la tienes en tu biblioteca?») y el alta a mano siguen disponibles.

### R3. Qué se enseña de cada candidata

Cada candidata muestra, cuando la fuente lo informa:

- **ficha de origen**: nombre de la fuente y enlace a su ficha (como hoy);
- **título y año**;
- **editorial**, si la fuente la devuelve al buscar. Comic Vine solo la devuelve si se le pide: la
  búsqueda la incluye en su `field_list`, sin peticiones de más (ajuste del 2026-12-08, tras la aceptación);
- **volumen**: solo el que declara el propio título de la candidata («Vol. N»), con la misma función que ya
  usa el matcher (D2);
- descripción corta y portada, como hoy.

Lo que la fuente no informa **no se muestra ni se inventa**; no hay un «desconocido» en su lugar. El orden
sigue siendo el fijo de las fuentes y luego el título; ninguna candidata llega marcada ni preseleccionada.

Según el estado de la candidata en tu biblioteca:

| Estado | Qué se ofrece |
|---|---|
| Mismo identificador externo en una serie tuya | «Ya tienes una serie con este identificador» (el texto de hoy) con enlace a ella y **«Usar esta serie»** (R5); no se ofrece crear |
| Serie tuya parecida, sin ese identificador | Se listan; cada una con «Usar esta serie» (R5); y **«Añadir esta serie a tu biblioteca»**, con la decisión de duplicado de hoy |
| Ninguna | **«Añadir esta serie a tu biblioteca»** |

**«Usar esta serie»** lleva a la misma pantalla de resultado que sigue a un alta (R5): no vincula nada. «Añadir esta serie a tu biblioteca» sigue el flujo de hoy: la tradición se **elige** (sin valor por defecto),
vista previa del alta, confirmación. Confirmar **crea una fila de `series`** con su procedencia y nada más.

### R4. Tokens ligados al archivo

Los tokens de elección, de alta y de vinculación firman, además de la carpeta, **el archivo**. Un token con
archivo no vale para otro archivo ni para el asistente de carpeta, y uno de carpeta no vale con `archivo`.
Caducidades, propósito y comprobaciones de hoy no cambian.

### R5. Después de elegir o crear la serie

Se decide por el archivo, con la misma regla que ya usa la revisión de vinculación:

- **Número acreditado**: sale del nombre del archivo, pasa la validación de número (`_numero_valido`) y el
  archivo no es paquete ni especial. Se ofrece **«Revisar el vínculo de este archivo»**, que abre la revisión
  de vinculación con **solo ese archivo** y la serie ya elegida. Llega **sin marcar** (D3); la persona lo marca
  y confirma como siempre. Mientras no confirme, no se vincula nada.
- **Número por confirmar** (sin número, paquete, especial, o número no válido): la serie queda añadida (o
  elegida) y se dice: *«La serie queda en tu biblioteca. El archivo sigue en «Por revisar»: falta confirmar su
  número.»*. No se ofrece vincular desde aquí. Hay enlace para volver a «Por revisar».

En ambos casos hay un enlace a la ficha de la serie.

### R6. Alcance de la revisión de un archivo

Con `archivo`, **todo se calcula con ese archivo solo**: la consulta (R2), las señales de la carpeta frente a la
candidata (título, año, volumen, calificadores) y la revisión de vinculación (lista, página, resumen). La
carpeta aporta su contexto (su título y su año), no el resto de sus archivos.

Con alcance «un archivo» **no hay borradores** (no se ofrecen «Guardar borrador» ni «Guardar y salir»): lo que se revisa es un solo archivo. Los enlaces de vuelta apuntan a «Por revisar», también los de la vista previa del alta, el resultado de la
vinculación y su resultado guardado: no se ofrece «Volver a las carpetas», ni «Seguir revisando esta carpeta»
cuando no ha quedado nada sin vincular (ajuste del 2026-12-08). La respuesta de la API (`POST /api/revision/descubrir`) **no cambia**: la editorial, el volumen y el nombre del archivo son solo para la pantalla.

La revisión incluye el selector «Formato de los números» de BL-ASIS1. Vincular conserva nombre y carpeta; no
se mueve ni se renombra nada.

### R7. Lo que no cambia

Sin el parámetro `archivo`, el asistente de carpetas, su vinculación y sus tokens se comportan **exactamente
como hoy**. «Elegir otra serie», «Vincular en su sitio» y «Organizar» de la tarjeta no cambian.

### R8. Errores

- `archivo` que no es un id válido, o de otra carpeta que `clave`: aviso y volver; sin consultas.
- Token de otro archivo o de otro alcance: el aviso de «ya no vale» de hoy.
- Fallos de fuentes, límites de cortesía y fuentes apagadas: los textos y estados de hoy. Un fallo no se
  presenta como «sin coincidencias».

## 4. Dónde se ve y qué dice

| Dónde | Texto |
|---|---|
| Botón en la tarjeta (pie) | `Buscar edición en las fuentes` (con el nombre del archivo para lectores de pantalla) |
| Cabecera del asistente | el nombre del archivo y `1 archivo` en lugar de «N pendientes en esta carpeta» |
| Acción sobre una candidata nueva | `Añadir esta serie a tu biblioteca` |
| Acción sobre una serie que ya tienes | `Usar esta serie` |
| Editorial y volumen de la candidata | `Editorial: {x}` y `Volumen {n}`, solo si constan |
| Tras crear o elegir, número acreditado | `Revisar el vínculo de este archivo` |
| Tras crear o elegir, número por confirmar | `La serie queda en tu biblioteca. El archivo sigue en «Por revisar»: falta confirmar su número.` |
| Archivo que ya no está pendiente | `Ese archivo ya no está pendiente.` con enlace a «Por revisar» |
| Garantía junto a la confirmación del alta | `Crear la serie no vincula ningún archivo.` (la de hoy) |

## 5. Datos que toca

- `series` y `alta_operaciones`: una fila cada una **solo al confirmar el alta**, con el contrato de hoy
  (`Series.metadata_["alta"]`, id externo en `locked_fields`, deshacer mientras nada dependa de ella).
- `files`, `issues`: **solo** cuando la persona confirma la vinculación, con el contrato de BL-ASIS1 (números
  nuevos con el formato elegido). Nada se mueve ni se renombra.
- Los tokens añaden el id del archivo a su contexto firmado. No se guarda nada nuevo en la base.
- No se toca ninguna fuente: se consultan como hoy, a petición y con la cortesía compartida.

## 6. Pruebas (una por criterio)

| Criterio | Prueba |
|---|---|
| R1 el botón sale con y sin sugerencia local | `test_la_tarjeta_ofrece_buscar_edicion_con_y_sin_sugerencia_local` |
| R1 es un enlace con carpeta y archivo | `test_el_boton_abre_el_asistente_con_clave_y_archivo` |
| R2 abrir no consulta fuentes | `test_abrir_con_archivo_no_consulta_ninguna_fuente` |
| R2 consulta del título del archivo | `test_la_consulta_propuesta_sale_del_titulo_del_archivo` |
| R2 título sin letras, sin propuesta | `test_titulo_sin_letras_no_propone_consulta` |
| R2 archivo inexistente, vinculado o ignorado | `test_archivo_ya_vinculado_ignorado_o_inexistente_avisa` |
| R3 ficha, editorial, año y volumen si constan | `test_la_candidata_muestra_ficha_editorial_anio_y_volumen_si_constan` |
| R3 lo que falta no se inventa | `test_sin_editorial_ni_volumen_no_se_muestra_nada` |
| R3 Comic Vine pide y entrega la editorial al buscar | `test_comic_vine_pide_y_entrega_la_editorial_al_buscar` |
| R3 serie ya tuya: se ofrece usarla, no crearla | `test_candidata_con_el_mismo_id_ofrece_usar_y_no_crear` |
| R3 serie parecida: usar o añadir | `test_candidata_parecida_ofrece_usar_o_anadir` |
| R3 candidata nueva | `test_candidata_nueva_ofrece_anadir_a_la_biblioteca` |
| R3 la tradición no tiene valor por defecto | `test_el_alta_desde_un_archivo_exige_elegir_la_tradicion` |
| R4 token de un archivo no vale para otro ni para la carpeta | `test_los_tokens_con_archivo_no_valen_para_otro_archivo_ni_para_la_carpeta` |
| R4 token de carpeta no vale con `archivo` | `test_un_token_de_carpeta_no_vale_con_archivo` |
| R5 confirmar crea solo la serie | `test_confirmar_el_alta_desde_un_archivo_crea_solo_la_serie` (Postgres) |
| R5 número acreditado ofrece revisar el vínculo | `test_numero_acreditado_ofrece_revisar_el_vinculo` |
| R5 número por confirmar deja el archivo pendiente | `test_sin_numero_acreditado_la_serie_queda_y_el_archivo_sigue_pendiente` (sin número, paquete, especial, número no válido) |
| R5 reutilizar una serie sigue la misma regla | `test_usar_una_serie_existente_sigue_la_misma_regla_de_numero` |
| R6 la revisión solo trae ese archivo, sin marcar | `test_la_revision_de_un_archivo_solo_trae_ese_archivo_sin_marcar` (Postgres) |
| R6 las señales se calculan con ese archivo solo | `test_las_senales_de_carpeta_se_calculan_con_ese_archivo` (Postgres) |
| R6 el selector de formato está | `test_la_revision_de_un_archivo_ofrece_el_selector_de_formato` |
| R6 vincular no mueve ni renombra | `test_vincular_un_archivo_no_mueve_ni_renombra` (Postgres) |
| R6 la vista previa del alta vuelve a «Por revisar» | `test_la_vista_previa_de_un_archivo_no_vuelve_a_las_carpetas` (Postgres) |
| R6 el resultado de la vinculación vuelve a «Por revisar» | `test_el_resultado_de_un_archivo_no_vuelve_a_las_carpetas` (Postgres) |
| R7 sin `archivo`, el asistente de carpeta no cambia | `test_sin_archivo_el_asistente_de_carpeta_no_cambia` |
| R8 archivo de otra carpeta o id no válido | `test_archivo_de_otra_carpeta_o_id_no_valido_avisa_sin_consultar` |
| R8 un fallo de fuente no es «sin coincidencias» | `test_un_fallo_de_fuente_no_se_presenta_como_sin_coincidencias` |

## 7. Decisiones del PO (aprobadas el 2026-12-07: las cinco propuestas)

- **D1. Dónde se abre.** Propuesta: ampliar el asistente de carpetas con `archivo`, para no tener dos
  asistentes (R1–R7). Alternativa: una pantalla propia por archivo; duplica pasos y pruebas.
- **D2. Volumen.** Propuesta: mostrar solo el que declara el título de la candidata («Vol. N»). Las fuentes no
  devuelven hoy un campo de volumen; pedirlo es otra historia (cada cliente, su prueba y su cortesía).
- **D3. Llegar a la revisión sin marcar.** Propuesta: el archivo llega **sin marcar**, como decidió la rebanada
  2 («todos empiezan sin marcar»); cuesta un clic más. Alternativa: llegar marcado, porque la persona lo pidió
  al abrir el asistente desde ese archivo.
- **D4. Número por confirmar.** Propuesta: añadir la serie y dejar el archivo pendiente, sin ofrecer vincular
  (R5). Alternativa: permitir escribir el número en el mismo paso; es lo que hace «Ver antes de organizar» y
  añadiría un camino de escritura.
- **D5. Dónde aparece el botón.** Propuesta: en toda tarjeta de «Por revisar», porque es la misma plantilla. No
  se añade a «Ignorados».

## 8. Aceptación en la instalación real

Con permiso para cada escritura, copia reciente y vista previa: un pendiente cuya serie **no** esté dada de
alta, con número en el nombre. Abrir «Buscar edición en las fuentes», comprobar la consulta y las fichas,
añadir la serie, revisar el vínculo (con el formato elegido) y vincular; y un pendiente **sin** número
acreditado, que debe quedar pendiente tras el alta. Se informa PASS / FAIL / NOT RUN con cifras agregadas.

## 9. Observado y no incluido

- Un archivo que la medición del 2026-12-06 marcaba con «título exacto sin año ni volumen» seguirá
  mostrando ese aviso en la revisión (señal de la rebanada 1); esta historia no lo cambia.
- Si las fuentes empezaran a devolver el volumen como campo, R3 lo mostraría sin más cambios de contrato.

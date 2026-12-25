# Especificación BL-UX3: añadir y vincular un tomo en tres pasos

**Estado:** aprobada por el PO el 2026-12-09, con D4 = B. Origen: lote 2 de la
[revisión UX del 2026-12-08](revision-ux-coleccionista-2026-12-08.md), hallazgos B1 y B2. Código de
referencia: `main` en `d99647f6`.

**Decisiones del PO ya tomadas (2026-12-09):** D1 buscar al pulsar, D2 tradición preseleccionada solo si
está clara y cambiable, D3 una sola confirmación con un archivo. D4 = B (orden por parecido).

**Benchmark (§13 de CLAUDE.md):** no aplica. No hay modelo de datos nuevo, ni se mueven ficheros, ni cambia
el ciclo de búsqueda: se encadenan servicios que ya existen.

## Problema

Con un archivo sin serie, hoy son unas 10 pulsaciones en 4 pantallas: buscar, volver a pulsar buscar,
añadir, elegir la tradición, vista previa, crear la serie vacía, revisar, marcar, preparar y confirmar.

Objetivo: **tres pasos** cuando todo está claro.

1. Pulsar «Buscar edición en las fuentes» y ver los resultados.
2. Elegir la edición y ver una pantalla que dice qué se va a hacer.
3. Pulsar «Crear la serie y vincular el archivo».

## R1. El botón busca (D1)

- El botón de la tarjeta abre el asistente con `buscar=1`. Al cargarse, la página lanza ella misma la
  búsqueda del título propuesto, con el mismo ritmo de cortesía y los mismos estados por fuente de hoy.
- Abrir sigue sin consultar nada **en el servidor**: la consulta es la petición que hace la página al
  cargar. Recargar la página busca otra vez; los enlaces «Elegir otra» y «Volver» no llevan `buscar=1`.
- Solo se busca si hay alguna fuente encendida y un título que proponer. Si no, la pantalla es la de hoy,
  con su aviso.
- El asistente de una carpeta (desde «Pendientes por carpeta») no cambia.
- Texto en lugar de «Abrir este asistente no consulta ninguna fuente…»: «Buscando «{título}» en las
  fuentes. Puedes cambiar el título y buscar otra vez.»

## R2. Tradición preseleccionada si está clara (D2)

Una tradición está **clara** en estos casos:

| La fuente | La carpeta | Resultado |
|---|---|---|
| La clasifica de forma explícita | Una sola tradición posible, la misma | Clara |
| La clasifica de forma explícita | Sin pista de carpeta | Clara |
| Sin clasificación explícita | Una sola tradición posible | Clara |
| Explícita, y la carpeta apunta a otra | | **No** clara |
| Más de una tradición posible en la carpeta («Comics», «Manga») y sin fuente explícita | | **No** clara |
| Solo valor por defecto, transformado o desconocido | Sin pista | **No** clara |

- Función pura `tradicion_clara(sugerida, procedencia, de_la_carpeta) -> (valor, motivo) | None`, con
  motivo `fuente`, `carpeta` o `ambas`. Explícita y la carpeta no la contradice (sin pista, o la incluye):
  clara (`ambas` si la carpeta tiene solo esa; si no, `fuente`). No explícita y la carpeta tiene una sola:
  clara por `carpeta`. Todo lo demás, no clara.
- Si es clara, al elegir una edición se salta el paso de elegir la tradición y se llega a la vista previa
  con ella aplicada. La vista previa dice por qué («La fuente la clasifica como X.», «La carpeta «C» solo
  guarda X.» o «La fuente y la carpeta coinciden en X.») y ya tiene «Cambiar y revisar».
- Si no es clara, el paso de elegir se queda **como hoy**: nada preseleccionado, con las pistas.
- Vale para el asistente de un archivo y para el de una carpeta (es la misma pantalla).

## R3. Una confirmación para crear y vincular (D3)

Cuando se trabaja con **un archivo**, la serie **no existe todavía**, la vista previa no pide decidir entre
series parecidas, y el nombre del archivo trae un **número válido** (no es un paquete ni un especial), la
vista previa dice:

> Se creará la serie «{título}» ({año}) en «{tradición}» y se vinculará el archivo «{nombre}» como número
> {n}. El archivo se queda en su sitio y conserva su nombre.

- Botón principal: **«Crear la serie y vincular el archivo»**. Botón neutro: **«Solo crear la serie»**
  (el recorrido de hoy).
- **Ajuste en la implementación (2026-12-09):** la frase no dice el formato ni hay selector de formato aquí. El
  formato lo decide el nombre del archivo, como en la revisión de vinculación; quien quiera elegirlo usa
  «Solo crear la serie» y la revisión de siempre (BL-ASIS1). Así la frase no promete un dato que aún no se ha calculado.
- El número no se edita aquí. Si es otro, «Solo crear la serie» y el recorrido de siempre.
- En cualquier otro caso (sin número, paquete, especial, parecidas que decidir, serie ya existente o
  carpeta entera) la pantalla es la de hoy.

**Qué hace la confirmación**, en este orden y con los servicios de hoy:

1. Crea la serie (`AltaDeSerie.confirmar`, con su comprobante).
2. Prepara la vinculación de ese archivo, marcado, en la serie nueva.
3. La confirma (`VinculacionDeArchivos.confirmar`).

Son **dos operaciones seguidas, no una transacción**. Si la segunda falla, la serie queda creada y vacía
(como tras «Solo crear la serie») y se dice: «Se creó la serie «{título}», pero el archivo no se ha
vinculado: {motivo}. Sigue en «Por revisar».» con «Revisar el vínculo de este archivo» y «Deshacer la
creación de la serie».

- Repetir la confirmación no duplica nada: la serie es la misma y, si el archivo ya está vinculado, se
  muestra el resultado («Ya estaba vinculado.»).
- El archivo que se vincula es el que firma el alta; uno distinto no vale.
- Resultado: «Hecho. Se creó la serie «{título}» y se vinculó «{nombre}» como número {n}. No se ha movido
  ni renombrado nada.» con «Desvincular», «Ver la ficha de la serie» y «Volver a «Por revisar»».

## Datos que toca

Solo al confirmar: `series` y `alta_operaciones`, y `issues`, `files` y `vinculacion_operaciones` con los
contratos de hoy. Sin migración y sin tocar el disco.

## Pruebas

| Regla | Prueba |
|---|---|
| R1 | `test_el_boton_busca_al_pulsar` · `test_abrir_sigue_sin_consultar_en_el_servidor` · `test_sin_fuentes_o_sin_titulo_no_busca_solo` · `test_el_asistente_de_carpeta_no_busca_solo` |
| R2 | `test_tradicion_clara_se_aplica_y_dice_por_que` (una por fila de la tabla) · `test_tradicion_no_clara_se_sigue_eligiendo` · `test_la_vista_previa_permite_cambiar_la_tradicion` |
| R3 | `test_la_vista_previa_dice_las_dos_cosas_y_la_garantia` · `test_otros_casos_siguen_con_la_pantalla_de_hoy` · `test_crear_y_vincular_deja_serie_y_vinculo_sin_mover` (Postgres) · `test_si_la_vinculacion_falla_queda_la_serie_y_se_dice` · `test_repetir_la_confirmacion_no_duplica` · `test_un_alta_de_otro_archivo_no_vale` · `test_solo_crear_la_serie_no_vincula` |

Cambian pruebas ya fijadas, solo donde ahora hay tradición clara: las que dicen «nada preseleccionado» en
`test_asistente_carpetas_pg.py`, `test_u19_continuidad_pg.py`, `test_web_discovery.py` y
`test_descubrir_estados_web.py`; se conservan como guardas para los casos no claros. También
`test_el_boton_abre_el_asistente_con_clave_y_archivo` (BL-ALTA1), que ahora lleva `buscar=1`.

## Corrección de textos de la vista previa (2026-12-10, vista en la Pi; aprobada por el PO)

Dos frases de la pantalla de siempre contradecían lo que BL-UX3 añadió:

1. **Con «Crear la serie y vincular el archivo» a la vista** no se dice «Crear la serie no vincula ningún
   archivo» ni «Se creará una serie vacía…». Queda «Parte de la carpeta «{carpeta}».» y, junto a los botones,
   ««Solo crear la serie» no vincula ningún archivo.» Sin ese botón, la pantalla no cambia.
2. **Con la tradición aplicada sola** (R2) no se dice «La tradición aplicada es la que elegiste.»; la frase
   sigue cuando la persona la elige. Límite conocido: al reabrir por «enlace a esta vista previa», la
   tradición viaja en la dirección y se trata como elegida.

Pruebas: `test_con_crear_y_vincular_no_se_dice_que_no_vincula` · `test_la_tradicion_aplicada_sola_no_dice_que_la_elegiste`.

## Fuera de alcance

- **Los textos de la revisión de vinculación con un archivo** («carpeta», «esta página», «archivos 1–1»,
  «Marcar todos»; hallazgo C4): esa pantalla la rediseña la
  [PR 1359](https://github.com/juanajok/zascarr/pull/1359) de otra sesión, que sigue abierta, con la CI
  fallida y conflictos. Se hace sobre ella cuando se fusione.
- «Usar esta serie» (serie ya existente) sigue con la revisión de siempre.
- Que «Elegir otra» conserve los resultados de la búsqueda.

**Solape con la PR 1359:** esta historia toca `_asistente_resultados.html`, `_asistente_macros.html`,
`_alta_resultado.html` y `asistente_alta_resultado.html`, que esa PR también modifica (una o dos líneas
cada una). Si la 1359 se fusiona antes, se resuelve al actualizar la rama.

## R4. Candidatas ordenadas por parecido (D4 = B)

Decisión del PO (2026-12-09): **cambia la decisión #276** («orden fijo por fuente y título») solo en esta
lista de candidatas.

- Se ordenan con `ordenar_candidatos` (#526: título, año y editorial; sin datos, no suman). Los empates
  conservan el orden fijo de hoy (fuente, título), de modo que el resultado es determinista.
- Se ven **tres**; el resto va dentro de `<details>` «Ver las N restantes». Con tres o menos no hay desplegable.
- Cada candidata dice por qué sale ahí con una línea: «Coincide el título», «Coincide el título y el año»,
  «Se parece al título», o nada si no hay coincidencia. No se marca ninguna como «mejor» ni se preselecciona.
- **Nunca se descarta** una candidata: las plegadas siguen siendo elegibles.
- Se corrige el aviso repetido (B2). El «— hay un conflicto» salía en todas porque la señal
  `titulo_exacto_sin_corroboracion` cuenta como conflicto cuando no hay nada más que la respalde (con un solo
  archivo, siempre). Esa señal **no** se llama ya «conflicto» en el resumen: sale como «sin nada más que lo
  confirme». «Hay un conflicto» queda para las demás señales en conflicto (p. ej. el año no coincide). El
  contrato de señales de la rebanada 1 no cambia. La nota «La carpeta «C» suele guardar…» sale una vez por
  lista, no por tarjeta.
- Aplica a los dos asistentes (archivo y carpeta).

Pruebas: `test_las_candidatas_salen_por_parecido` · `test_se_ven_tres_y_el_resto_se_pliega` ·
`test_con_tres_o_menos_no_hay_desplegable` · `test_ninguna_candidata_se_descarta` ·
`test_cada_candidata_dice_por_que_sale_arriba` · `test_el_empate_conserva_el_orden_fijo` ·
`test_sin_corroboracion_no_se_llama_conflicto` · `test_un_conflicto_real_sigue_diciendose` · `test_la_nota_de_tradicion_sale_una_vez`.
Cambia la prueba de orden fijo de `tests/test_descubrimiento_grupo_pg.py` (#276), que pasa a comprobar el
orden por parecido.

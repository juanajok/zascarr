# BL-INT9 — El número que pediste entra en su serie

> **Estado:** iniciativa **aprobada por el PO el 2026-12-27**, con D-1 a D-5 según las recomendaciones y cuatro enmiendas (E1 a E4), incorporadas aquí.
> **Pendiente de revisar este contrato** y de decidir D-6 a D-8. Sin código. Contrastada con `7df8cecc`.
> **Antes:** [benchmark](benchmark-BL-INT9-numeros-que-faltan.md), con los ensayos, las cifras y el estudio de `download_ref`. Los nombres son inventados.
> **Cambia lo previsto:** [BL-MATCH3](especificacion-BL-MATCH3.md) anunciaba aquí una acción de «completar catálogo». No se hace (D-5).

## 1. Historia

*Como coleccionista, quiero que un número que he pedido entre en su serie cuando llega, y que el asistente me avise si un número no figura en la lista de la
serie, para completarla sin vigilarla y sin crear números inventados.*

**Hoy**, si a «Zorvak» le falta el 11 y lo pides, `Zorvak #11.cbz` se descarga, va a «Por revisar» y el deseo sigue abierto hasta que lo organizas a mano. Pasa
siempre que la serie ya tiene otros números, con el ajuste «Crear el número al importar» encendido o apagado.

## 2. Qué se reutiliza

| Pieza que ya existe | Para qué |
|---|---|
| `Wishlist.series_id`, `numero` y `download_backend` | Saber qué se pidió y por qué cliente se envió |
| `es_seguro` y `Orchestrator._objetivo_de` | Primera comprobación del nombre |
| `Importer._crear_issue_de_serie_vacia` | Crear el número después de mover el archivo, con su vuelta atrás |
| `empieza_despues` (BL-MATCH3) | Descartar un año anterior a la serie |
| `lista_vigente` y `contar` (BL-NUM1) | Saber si el número figura en la lista de la fuente |
| `Senal` y las tres selecciones del asistente | Dejar fuera un archivo dudoso sin escribir otra regla |

Sin tablas, migraciones, ajustes ni dependencias nuevas, y sin peticiones de red.

## 3. Lo que se sabe de un archivo que llega (E1)

Que haya un deseo descargándose no prueba que el archivo recibido sea el de esa descarga. Son tres cosas distintas:

| Pregunta | Prueba | ¿La tiene hoy el importador? |
|---|---|---|
| ¿Se esperaba este número? | El deseo en «Descargando…» | Sí |
| ¿Llega por el cliente al que se envió? | `download_backend` y la carpeta en la que aparece | Sí |
| ¿Es exactamente esa descarga? | `download_ref` | Solo con aMule, y calculándolo |

**Estudio de `download_ref`** (detalle en el [benchmark](benchmark-BL-INT9-numeros-que-faltan.md)):

- **aMule: viable.** La referencia es la huella del contenido del archivo y se puede calcular en local, sin preguntar a nadie.
- **Transmission: no, con lo que recibe el importador.** La referencia identifica el torrent, no el archivo. Habría que preguntar a Transmission al importar o
  guardar un dato nuevo al enviar.
- **En los dos casos, que no coincida no descarta nada.** Si envías un segundo candidato para el mismo deseo, solo queda guardada la referencia del primero.

Por eso se propone usar ya la **carpeta de llegada** (R19) y dejar la referencia para otra historia (D-6).

**Limitación aceptada.** Un archivo que dejes a mano en la carpeta de ese cliente, con el nombre del número pedido, se trata como si fuera la descarga: crea el
número y cierra el deseo. Si la descarga llega después, entra como otra copia de ese número, igual que hoy.

## 4. Parte A: importar un número pedido

El número se crea y el archivo se vincula solo si se cumple **todo**:

| Regla | Condición |
|---|---|
| **R1** | El lector ha decidido una serie por título exacto y esa serie no tiene ese número en ningún formato |
| **R2** | Hay un deseo en «Descargando…» de **esa** serie y **ese** número. Un deseo por la serie entera no vale (D-3) |
| **R19** | El archivo aparece en la carpeta del cliente al que se envió el deseo. Para aMule, la suya. Para Transmission, la de descargas, sin contar la de aMule |
| **R3** | `es_seguro` acepta el nombre **y además** se cumplen las cuatro restricciones de abajo |
| **R4** | Ni el año del nombre ni el de `ComicInfo.xml` son anteriores a la serie, según `empieza_despues` |
| **R5** | Si hay lista fiable (§6), el número figura en ella. Sin lista fiable, no se exige |
| **R6** | `ComicInfo.xml`, si lo hay, no contradice la serie, el volumen ni el número |

**Restricciones de R3 (E2).** `es_seguro` decide qué se descarga, y ahí basta. Para crear un número se exige más:

| Restricción | Por qué no basta `es_seguro` |
|---|---|
| El número es un entero, igual al pedido, y el nombre no dice que sea tomo, integral, paquete ni especial | Ya lo comprueba. Aquí queda escrito y con prueba propia |
| **Ningún anual**, aunque la serie pedida sea la de anuales | Los admite si la serie es de anuales, y su número puede ser un año |
| Si el nombre o la carpeta dicen un volumen, tiene que ser el de la serie. **Si la serie no lo tiene anotado, no se crea** | Solo compara cuando conoce los dos: hoy acepta `Zorvak Vol. 2 011` para una serie sin volumen |
| Si el volumen es un año (`v1998`), no se aleja más de 1 del comienzo de la serie. Si el comienzo no se sabe, no se crea | No considera que un año sea un volumen y lo deja pasar |

**Qué es una contradicción de `ComicInfo.xml` en R6.** Cada campo se mira por separado, aunque falten los demás:

- **Serie:** no es el título de la serie ni uno de sus alias confirmados.
- **Número:** no es el pedido.
- **Volumen:** es distinto del de la serie, si se conoce. Si es un año, se aleja más de 1 de su comienzo.

Qué pasa entonces:

| Regla | Efecto |
|---|---|
| **R7** | El número se crea como grapa y con origen «importador», igual que hoy en una serie vacía. El archivo va a la carpeta de la serie |
| **R20** | Justo antes de crearlo se vuelve a leer el deseo. Si ya no está en «Descargando…», no se crea y el archivo va a «Por revisar». Si lo cancelas después, el archivo ya está en su serie y se queda |
| **R9** | Si alguien crea el número mientras tanto, se usa solo si es **una** grapa con ese número y pasa las comprobaciones del lector. Si es de otro formato, «Por revisar»: un ómnibus 11 no es la grapa 11. El importador usa el mismo cerrojo por número que el asistente; hoy cada uno tiene el suyo |
| **R8** | El deseo se cierra al terminar la importación, con `check_completions`, que no cambia |
| **R10** | Si no se puede crear, el archivo acaba en «Por revisar», como hoy |
| **R11** | Si falla cualquier condición, todo sigue como hoy: «Por revisar» y deseo abierto |
| **R22** | Con el número ya creado, el siguiente archivo del mismo número sigue la regla de hoy: si es idéntico, se descarta; si no, entra como otra copia. Vale para dos archivos del mismo deseo y para una llegada tardía. El deseo no se reabre |

No depende del ajuste «Crear el número al importar» (D-2), que sigue sirviendo solo para series sin números.

### Dos ediciones con el mismo título

| Caso | Hoy (ensayado) | Propuesta |
|---|---|---|
| Pides el 11 de «Zorvak» (2011). «Zorvak» (2018) ya tiene un 11 | El archivo **se vincula a la de 2018** porque es la única con ese número. El deseo sigue abierto | **R21:** «Por revisar», con las dos series como candidatas (D-7) |
| Ninguna de las dos tiene el 11 | «Por revisar» | Igual. El deseo no decide entre ediciones |

**R21** solo actúa cuando el número fue lo **único** que decidió entre las dos series, y hay un deseo en «Descargando…» de ese número para la otra que cumple R19. Si
el año, el volumen o la carpeta señalan una edición, manda esa señal, como hoy.

## 5. Qué queda si algo falla (E4)

Ensayado con el código actual y una serie sin números, que recorre el mismo camino:

| Fallo | El archivo queda en | ¿Número huérfano? | ¿Deseo cerrado? | Cómo se recupera |
|---|---|---|---|---|
| Al mover | Descargas | No | No | Solo, en el siguiente ciclo |
| Al crear el número | `_Unsorted`, en «Por revisar» | No | No | A mano |
| Al guardar el ciclo en la base de datos | La carpeta de la serie, **sin registrar** | No | No | Al «Actualizar la biblioteca», una vez al día o a mano |

El tercer caso ya existe para cualquier importación, porque el importador guarda todo el ciclo de una vez. Tiene un defecto: al recuperarse, el archivo sale en
«Pendientes por carpeta» con su serie sugerida, pero no en «Por revisar» (D-8).

## 6. Parte B: el asistente dice si el número figura en la lista

Al elegir la serie de una carpeta, cada archivo con un número **entero** que la serie aún no tiene se compara con la lista guardada:

| Regla | Situación | Texto en la fila | Selección |
|---|---|---|---|
| **R12** | Figura | «El número figura en la lista de Comic Vine de esta serie.» | Sin cambios (D-4) |
| **R13** | No figura | «El número no figura en la lista de Comic Vine. Comprueba la edición y la numeración.» | No entra en la propuesta, en «Marcar todos» ni en «Marcar los N archivos de «T»» |
| **R14** | Sin lista fiable | Sin aviso | Sin cambios |

- **R15.** El archivo de R13 se puede marcar a mano. Si la persona **escribe** el número, manda ella, como hoy.
- **R16.** Si queda fuera al marcar por título, se dice por qué: «Su número no figura en la lista de Comic Vine.»
- **R17.** R13 es una señal más, `numero_fuera_de_la_fuente`, de severidad «conflicto». Se firma con la selección, como las demás.
- **R18.** Un número con letra o decimal no recibe ningún texto: la fuente los escribe de muchas formas.

### Qué prueba la lista y qué no (E3)

- **Lista fiable** es la que devuelve `lista_vigente`, salvo que la mayoría de tus números estén fuera de ella: entonces la serie enlazada puede ser otra.
- **Que un número no figure no demuestra que no exista.** Basta para no crear nada solo (R5) y para no marcarlo (R13). Los textos hablan de la lista, no de la edición.
- **`lista_vigente` no mira la fecha.** Comprueba que la lista es de la serie enlazada y que no has fijado el total a mano. La antigüedad la limita otra pieza, que vuelve
  a pedir la lista a los 7 días. Si Comic Vine está apagado o falla, la lista se queda como estaba, sin límite. Un número reciente puede no figurar: se marca a mano.

## 7. Pruebas

Primero en rojo. Ficheros nuevos: `test_int9_importar_pedido_pg.py`, `test_int9_ciclo_pg.py` y `test_int9_asistente_pg.py`. Todo con datos inventados y Postgres real.

| Regla | Prueba |
|---|---|
| R1, R7, R8 | `test_numero_pedido_entra_en_su_serie_y_cierra_el_deseo` (con el ajuste encendido y apagado) |
| R1 | `test_titulo_parecido_no_crea_numero` · `test_un_omnibus_11_no_vale_por_la_grapa_11` |
| R2 | `test_sin_deseo_va_a_por_revisar` · `test_deseo_de_la_serie_entera_no_basta` · `test_deseo_de_otra_serie_o_numero_no_basta` · `test_deseo_que_no_se_esta_descargando_no_basta` |
| R19 | `test_archivo_de_la_carpeta_de_otro_cliente_no_basta` · `test_archivo_dejado_a_mano_en_la_carpeta_del_cliente_se_acepta` (fija la limitación de §3) |
| R3 | `test_nombre_dudoso_no_crea_numero` (paquete, tomo, integral, especial, letra, otro título, otro volumen) · `test_anual_no_crea_numero_aunque_la_serie_sea_de_anuales` · `test_volumen_declarado_y_serie_sin_volumen_no_crea` · `test_volumen_que_es_un_anio_y_no_cuadra_no_crea` |
| R4 | `test_anio_anterior_a_la_serie_no_crea_numero` (en el nombre y en `ComicInfo.xml`) |
| R5 | `test_numero_que_no_figura_no_se_crea` · `test_sin_lista_fiable_basta_el_resto` |
| R6 | `test_comicinfo_que_contradice_no_crea` (serie, volumen, año como volumen, número) · `test_comicinfo_coherente_o_incompleto_no_impide` |
| R20 | `test_deseo_cancelado_antes_de_crear_va_a_por_revisar` |
| R9 | `test_se_usa_la_grapa_creada_mientras_tanto` · `test_numero_creado_con_otro_formato_va_a_por_revisar` · `test_asistente_e_importador_a_la_vez_no_duplican` |
| R22 | `test_dos_archivos_para_el_mismo_deseo_crean_un_solo_numero` · `test_llegada_tardia_no_reabre_el_deseo` |
| R21 | `test_homonima_con_ese_numero_no_se_queda_lo_pedido` · `test_homonimas_sin_el_numero_van_a_por_revisar` · `test_el_anio_del_nombre_manda_sobre_el_deseo` |
| R11 | Las de `test_b23_flujo_pg.py`, sin cambios |
| R12, R14 | `test_dice_si_el_numero_figura` · `test_sin_lista_fiable_no_dice_nada` (sin lista y con la mayoría fuera) |
| R12 | `test_que_figure_no_marca_mas_que_hoy` |
| R13, R17 | `test_si_no_figura_no_entra_en_ninguna_seleccion` · `test_la_senal_se_firma` |
| R15 | `test_si_no_figura_se_marca_a_mano` · `test_numero_escrito_por_la_persona_manda` |
| R16 | `test_explica_por_que_queda_fuera` |
| R18 | `test_numero_con_letra_no_recibe_texto` |

**Ciclo completo (E4)**, en `test_int9_ciclo_pg.py`, con buscador y clientes de descarga falsos:

- `test_del_deseo_al_cierre_sin_repetir_la_descarga`: deseo de un número ausente → envío → «Descargando…» → llega el archivo → se identifica → se crea el número →
  se vincula → `check_completions` → «En tu biblioteca» → otro ciclo de búsqueda **sin un segundo envío**.
- `test_fallo_al_mover`, `test_fallo_al_crear` (R10) y `test_fallo_al_guardar`: en los tres, deseo abierto, ningún número creado y archivo intacto en el sitio que dice §5.
  Los dos que se recuperan sin la persona se recuperan de verdad dentro de la prueba.

## 8. Aceptación

1. Las pruebas en verde, tras acreditar el rojo, y las suites afectadas también. Una sola PR, con **commits y pruebas independientes** para la parte A y la parte B (D-1).
2. **Antes de fusionar, una medición de solo lectura en la Pi, con autorización aparte.** Se desglosa así:

| Desglose | Para qué |
|---|---|
| Archivos y series, contados por separado | Que una serie grande no decida sola |
| Vínculos hechos a mano y automáticos | Si la lista contradice un vínculo automático, el error puede ser del vínculo |
| Series con lista fiable, con lista no fiable y sin lista | Saber sobre cuántas se mide |
| Numeración ordinaria e irregular (ceros, saltos, renumeraciones, letras) | Ver si los avisos se concentran en las irregulares |
| Deseos en «Descargando…» cuyo número no está en la biblioteca | Tamaño de la parte A |
| Archivos ya pendientes que podrían responder a un deseo abierto | Decidir si merece la pena recuperarlos |

   Si la lista contradice más del 1 % de los vínculos de series con lista fiable (umbral provisional), se revisa R13 con el PO.
3. Después de desplegar, el PO pide un número que le falte y comprueba que entra en su serie y que el deseo se cierra.

## 9. Fuera de alcance

- Usar `download_ref` para acreditar el archivo exacto (D-6).
- Guardar cada archivo importado por separado (D-8).
- Recuperar los archivos pedidos que ya estén en «Por revisar». La medición dirá si merece la pena.
- Cerrar un deseo que aún se está buscando cuando dejas tú el archivo. Hoy tampoco se cierra.
- Los 42 archivos con serie y sin número que no salen en «Por revisar». Siguen en «Pendientes por carpeta», donde la serie aparece sugerida.
- Enlazar series con Comic Vine o pedir la lista de las que no tienen total (D4 de BL-NUM1).
- Números con letra, anuales y especiales; crear series; cambiar vínculos existentes.
- Que `Vol. 2` restrinja las ediciones compatibles (M5 del [corpus](especificacion-corpus-regresion-parser.md)). Lo cubre en parte BL-MATCH1; el resto queda pendiente.

**Orientación del PO (2026-12-27).** El lector debería ir conectando las pruebas que ZascArr ya tiene y sus contradicciones. Esta historia usa el nombre, la serie decidida,
la lista de la fuente, el deseo, el cliente de descarga y `ComicInfo.xml`. Quedan para después la referencia de descarga y la lectura semántica de los números (BL-INT7).

## 10. Decisiones del PO

**Aprobadas el 2026-12-27:**

| Id | Decisión | Resolución |
|---|---|---|
| **D-1** | Alcance | Las dos partes en una PR, con commits y pruebas independientes |
| **D-2** | ¿La parte A depende del ajuste «Crear el número al importar»? | No, pero solo para un deseo acreditado |
| **D-3** | ¿Qué deseos valen? | Solo los que están en «Descargando…» |
| **D-4** | ¿Se marca solo un archivo porque su número figure en Comic Vine? | No |
| **D-5** | ¿Se hace la pantalla «completar catálogo»? | No, por ahora |

**Nuevas, pendientes:**

| Id | Decisión | Recomendación |
|---|---|---|
| **D-6** | ¿Cómo se acredita que el archivo es el de la descarga? | **Con la carpeta del cliente (R19) y sin `download_ref` por ahora.** Hoy no cambiaría ninguna decisión: si coincide, el nombre ya bastaba; si no, no descarta nada. Su valor está en vincular lo que eliges a mano con un nombre dudoso, y merece su historia. Alternativa: añadir ya la comprobación de aMule |
| **D-7** | ¿Se corrige que un archivo pedido acabe en la otra edición (R21)? | **Sí.** Es un vínculo equivocado y además deja el deseo abierto. Solo afecta a importaciones nuevas. Alternativa: dejarlo como está y anotarlo |
| **D-8** | ¿Se arregla aquí que un fallo al guardar deje el archivo sin registrar? | **No, en otra historia.** Afecta a todas las importaciones y cambia cómo guarda el importador. Aquí se prueba que no se pierde. Alternativa: guardar cada archivo pedido nada más moverlo |

# BL-INT9 — El número que pediste entra en su serie

> **Estado:** **contrato aprobado por el PO el 2026-12-28** sobre `959b0490`, con D-1 a D-8, las enmiendas E1 a E4 y tres precisiones (R19, R20 y R21), ya incorporadas.
> **Programada en local el 2026-12-28**, en la PR 1644, con Postgres real y clientes simulados. **Medida en la Pi, en solo lectura,
> ese mismo día** (§8): la lista contradice el 0,16 % de los vínculos, por debajo del umbral. Sin fusionar y sin desplegar: cada paso pide autorización aparte.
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

Por eso se usa ya la **carpeta de llegada** (R19) y la referencia queda para otra historia (D-6).

**Limitación aceptada.** Un archivo que dejes a mano en la carpeta de ese cliente, con el nombre del número pedido, se trata como si fuera la descarga: crea el
número y cierra el deseo. Si la descarga llega después, entra como otra copia de ese número, igual que hoy.

## 4. Parte A: importar un número pedido

El número se crea y el archivo se vincula solo si se cumple **todo**:

| Regla | Condición |
|---|---|
| **R1** | El lector ha decidido una serie por título exacto y esa serie no tiene ese número en ningún formato |
| **R2** | Hay un deseo en «Descargando…» de **esa** serie y **ese** número. Un deseo por la serie entera no vale (D-3) |
| **R19** | El archivo está en la carpeta del cliente al que se envió el deseo, o en una subcarpeta, y no en la del otro cliente. Detalle abajo |
| **R3** | `es_seguro` acepta el nombre **y además** se cumplen las cuatro restricciones de abajo |
| **R4** | Ni el año del nombre ni el de `ComicInfo.xml` son anteriores a la serie, según `empieza_despues` |
| **R5** | Si hay lista fiable (§6), el número figura en ella. Sin lista fiable, no se exige |
| **R6** | `ComicInfo.xml`, si lo hay, no contradice la serie, el volumen ni el número |

**Qué carpeta acredita a cada cliente (R19):**

| Caso | Qué pasa |
|---|---|
| Carpeta de aMule | La de `amule_incoming_dir` |
| Carpeta de Transmission | La que devuelve `carpeta_transmission_local()`, con su traducción de rutas |
| El archivo está en las dos, porque son la misma o una contiene a la otra | No acredita a ninguno. Se comparan las carpetas reales: dos montajes del mismo directorio son el mismo |
| La carpeta general de descargas (`downloads_path`) | No acredita a nadie, salvo que sea la carpeta configurada de Transmission |
| El deseo no tiene `download_backend`, o una carpeta no se puede leer | Como hoy |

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
| **R20** | Justo antes de crearlo se vuelve a leer el deseo, **con su fila bloqueada hasta que se guarda el ciclo**. Si ya no está en «Descargando…», no se crea y el archivo va a «Por revisar». Si lo cancelas después, el archivo ya está en su serie y se queda |
| **R9** | Si alguien crea el número mientras tanto, se usa solo si es **una** grapa con ese número y pasa las comprobaciones del lector. Si es de otro formato, «Por revisar»: un ómnibus 11 no es la grapa 11. El importador usa el mismo cerrojo por número que el asistente; hoy cada uno tiene el suyo |
| **R8** | El deseo se cierra al terminar la importación, con `check_completions`, que no cambia |
| **R10** | Si no se puede crear, el archivo acaba en «Por revisar», como hoy, y **conserva su nombre original**. Hoy se queda con el nombre de biblioteca y pierde el año o la edición que dijera |
| **R11** | Si falla cualquier condición, todo sigue como hoy: «Por revisar» y deseo abierto |
| **R22** | Con el número ya creado, el siguiente archivo del mismo número sigue la regla de hoy: si es idéntico, se descarta; si no, entra como otra copia. Vale para dos archivos del mismo deseo y para una llegada tardía. El deseo no se reabre |

No depende del ajuste «Crear el número al importar» (D-2), que sigue sirviendo solo para series sin números.

### Si lo cancelas mientras se importa (R20)

Comprobar y crear van en la misma transacción, así que una cancelación simultánea solo puede acabar de dos formas:

| Quién llega antes | Resultado |
|---|---|
| La cancelación | El importador la espera, ve que el deseo ya no está y no crea nada |
| El importador | La cancelación espera a que se guarde el ciclo. Queda el número con su archivo, y el deseo se quita |

**Orden de los cerrojos:** serie → deseo → número → crear. Es el orden que ya siguen las operaciones que retiran una serie.

- **El importador nunca se queda esperando dentro de Postgres por ellos.** Lo intenta varias veces durante 5 segundos como mucho y, si no puede, «Por revisar». Un
  interbloqueo le haría perder el ciclo entero.
- **El asistente tampoco**, para el cerrojo del número: hoy espera sin límite. Pasa a intentarlo 10 segundos y, si no puede, pide repetir la confirmación con el aviso que ya existe.
- **Coste aceptado:** quitar ese deseo mientras entra su archivo tarda lo que quede de ciclo.

### Dos o más ediciones con el mismo título

| Caso | Hoy (ensayado) | Propuesta |
|---|---|---|
| Pides el 11 de «Zorvak» (2011). «Zorvak» (2018) ya tiene un 11 | El archivo **se vincula a la de 2018** porque es la única con ese número. El deseo sigue abierto | **R21:** «Por revisar», con las dos series como candidatas (D-7) |
| Ninguna tiene el 11 | «Por revisar» | Igual. El deseo no decide entre ediciones |

**R21** solo actúa cuando el número fue lo **único** que decidió entre las series empatadas, y hay un deseo en «Descargando…» de ese número para cualquiera de las otras que
cumple R19. Vale igual con dos ediciones que con más. Si el año, el volumen o la carpeta señalan una edición, manda esa señal, como hoy.

El lector devuelve las series empatadas como un dato propio del resultado (`empatadas_por_numero`). El importador no lee el texto de las notas. **El deseo solo sirve para
frenar:** nunca elige una edición. En «Por revisar» se ve por qué: «Pediste el número 11 de otra edición de «Zorvak». Comprueba la serie antes de organizar.»

## 5. Qué queda si algo falla (E4)

Ensayado con el código actual y una serie sin números, que recorre el mismo camino:

| Fallo | El archivo queda en | ¿Número huérfano? | ¿Deseo cerrado? | Cómo se recupera |
|---|---|---|---|---|
| Al mover | Descargas | No | No | Solo, en el siguiente ciclo |
| Al crear el número | `_Unsorted`, en «Por revisar» | No | No | A mano |
| Al guardar el ciclo en la base de datos | La carpeta de la serie, **sin registrar** | No | No | Al «Actualizar la biblioteca», una vez al día o a mano |

El tercer caso ya existe para cualquier importación, porque el importador guarda todo el ciclo de una vez. Tiene un defecto: al recuperarse, el archivo sale en
«Pendientes por carpeta» con su serie sugerida, pero no en «Por revisar». Se arregla en **BL-REC1** (D-8; [programado](especificacion-BL-REC1.md) el 2026-12-28: desde entonces el archivo sigue en descargas y entra solo en el siguiente ciclo). Aquí se acredita que esta historia **no lo agrava**: tras el fallo y la
recuperación, un archivo pedido queda registrado igual que hoy.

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
- **R18.** Un número con letra o decimal no recibe ningún texto: la fuente los escribe de muchas formas. Tampoco un tomo, un paquete ni un anual (salvo en una serie de anuales):
  su número no es el de una grapa de la lista.

### Qué prueba la lista y qué no (E3)

- **Lista fiable** es la que devuelve `lista_vigente`, salvo que la mayoría de tus números estén fuera de ella: entonces la serie enlazada puede ser otra.
- **Que un número no figure no demuestra que no exista.** Basta para no crear nada solo (R5) y para no marcarlo (R13). Los textos hablan de la lista, no de la edición.
- **`lista_vigente` no mira la fecha.** Comprueba que la lista es de la serie enlazada y que no has fijado el total a mano. La antigüedad la limita otra pieza, que vuelve
  a pedir la lista a los 7 días. Si Comic Vine está apagado o falla, la lista se queda como estaba, sin límite. Un número reciente puede no figurar: se marca a mano.

## 7. Pruebas

Primero en rojo. Ficheros nuevos: `test_int9_importar_pedido_pg.py`, `test_int9_concurrencia_pg.py`, `test_int9_ciclo_pg.py` y `test_int9_asistente_pg.py`. Todo con datos inventados y Postgres real.

| Regla | Prueba |
|---|---|
| R1, R7, R8 | `test_numero_pedido_entra_en_su_serie_y_cierra_el_deseo` (con el ajuste encendido y apagado) |
| R1 | `test_un_numero_desmesurado_no_rompe_el_ciclo` · `test_un_alias_confirmado_vale_como_titulo` · `test_titulo_parecido_no_crea_numero` · `test_un_omnibus_11_no_vale_por_la_grapa_11` |
| R2 | `test_sin_deseo_va_a_por_revisar` · `test_deseo_de_la_serie_entera_no_basta` · `test_deseo_de_otra_serie_o_numero_no_basta` · `test_deseo_que_no_se_esta_descargando_no_basta` |
| R19 | `test_archivo_de_la_carpeta_de_otro_cliente_no_basta` · `test_subcarpeta_del_cliente_vale` · `test_carpeta_de_transmission_traducida_vale` · `test_carpeta_general_de_descargas_no_acredita` · `test_carpetas_que_coinciden_o_se_contienen_no_acreditan` · `test_una_carpeta_que_no_se_puede_leer_no_acredita_a_nadie` · `test_fuera_de_la_carpeta_interior_acredita_la_exterior` · `test_deseo_sin_cliente_no_basta` · `test_archivo_dejado_a_mano_en_la_carpeta_del_cliente_se_acepta` (fija la limitación de §3) |
| R3 | `test_nombre_dudoso_no_crea_numero` (paquete, tomo, integral, especial, letra, otro título, otro volumen) · `test_anual_no_crea_numero_aunque_la_serie_sea_de_anuales` · `test_un_anual_se_descarga_pero_no_crea_el_numero` · `test_volumen_declarado_y_serie_sin_volumen_no_crea` · `test_volumen_que_es_un_anio_y_no_cuadra_no_crea` · `test_volumen_declarado_que_cuadra_crea` |
| R4 | `test_anio_anterior_a_la_serie_no_crea_numero` (en el nombre y en `ComicInfo.xml`) |
| R5 | `test_numero_que_no_figura_no_se_crea` · `test_numero_que_figura_se_crea` · `test_sin_lista_fiable_basta_el_resto` |
| R6 | `test_comicinfo_que_contradice_no_crea` (serie, volumen, año como volumen, número) · `test_comicinfo_coherente_o_incompleto_no_impide` |
| R20 | Con dos sesiones de Postgres a la vez: `test_cancelacion_en_curso` (se confirma y se deshace) · `test_cancelar_despues_de_comprobar_espera_al_ciclo` · `test_deseo_ocupado_demasiado_tiempo_va_a_por_revisar` · `test_retirar_la_serie_a_la_vez_no_se_interbloquea` (en los dos órdenes). Sin concurrencia: `test_deseo_cancelado_antes_de_crear_va_a_por_revisar` |
| R9 | `test_se_usa_la_grapa_creada_mientras_tanto` · `test_si_al_crear_ya_seria_de_otra_serie_va_a_por_revisar` · `test_numero_creado_con_otro_formato_va_a_por_revisar` · `test_asistente_e_importador_a_la_vez_no_duplican` · `test_importador_espera_al_asistente_y_usa_su_numero` · `test_asistente_e_importador_no_se_interbloquean` · `test_el_asistente_no_espera_sin_limite_por_el_numero` |
| R22 | `test_dos_archivos_para_el_mismo_deseo_crean_un_solo_numero` · `test_llegada_tardia_no_reabre_el_deseo` |
| R21 | `test_homonima_con_ese_numero_no_se_queda_lo_pedido` (con dos y con tres ediciones) · `test_homonima_sin_deseo_en_la_otra_sigue_como_hoy` · `test_homonimas_sin_el_numero_van_a_por_revisar` · `test_el_anio_del_nombre_manda_sobre_el_deseo` |
| R11 | Las de `test_b23_flujo_pg.py`, sin cambios |
| R12, R14 | `test_dice_si_el_numero_figura` · `test_sin_lista_fiable_no_dice_nada` (sin lista y con la mayoría fuera) |
| R12 | `test_que_figure_no_marca_mas_que_hoy` |
| R13 | `test_si_no_figura_no_entra_en_ninguna_seleccion` |
| R15, R17 | `test_si_no_figura_se_marca_a_mano_y_la_senal_se_firma` · `test_numero_escrito_por_la_persona_manda` |
| R16 | `test_explica_por_que_queda_fuera` |
| R12, R18 | `test_sin_texto_si_no_es_una_grapa_que_falte` (con letra, tomo, anual, y un número que ya tienes) |

**Ciclo completo (E4)**, en `test_int9_ciclo_pg.py`, con buscador y clientes de descarga falsos:

- `test_del_deseo_al_cierre_sin_repetir_la_descarga`: deseo de un número ausente → envío → «Descargando…» → llega el archivo → se identifica → se crea el número →
  se vincula → `check_completions` → «En tu biblioteca» → otro ciclo de búsqueda **sin un segundo envío**.
- `test_fallo_al_mover`, `test_fallo_al_crear` (R10) y `test_fallo_al_guardar_no_es_peor_que_hoy`: en los tres, deseo abierto, ningún número creado y archivo intacto en el sitio que dice §5.
  Los dos que se recuperan sin la persona se recuperan de verdad dentro de la prueba, y el del guardado queda igual que un archivo sin deseo (D-8).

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

### Resultado de la medición (2026-12-28)

En la Pi, con `main` en `1bce469e`, en solo lectura. La huella de la base de datos era la misma antes y después.

| Qué | Resultado |
|---|---|
| Vínculos que la lista contradice | **2 de 1.265 (0,16 %)**, en 2 de 53 series. No llega al 1 %: R13 se queda como está |
| Automáticos y a mano | 1 de 654 automáticos y 1 de 611 hechos a mano |
| Numeración ordinaria e irregular | 1 de 486 en series ordinarias y 1 de 779 en irregulares |
| Series con lista fiable, no fiable y sin lista | 57, 1 y 233, de 291 |
| Archivos vinculados sin lista con que compararlos | 3.530 de 4.848 |
| Deseos en «Descargando…» cuyo número falta | 3. Otros 87 se están buscando |
| Archivos pendientes que responden a un deseo abierto | Ninguno: no hace falta recuperarlos |

- **Los dos contradichos son el número 0.** La aplicación guarda y compara bien el 0: es que esas dos listas no lo traen. No se ha contado cuántos otros números 0 sí figuran, así que
  la muestra no dice si el aviso falla más con ellos. Se pueden marcar a mano (R15).
- **La parte B se notará poco por ahora.** De los 63 archivos de «Por revisar» con serie y número reconocidos, 48 son de series sin lista y 13 ya están en la biblioteca;
  los otros 2 figuran. Entre los 41 que no salen ahí, 25 figuran y 1 no.
- **Qué no prueba.** La medición supone que los vínculos de hoy son correctos. Para los pendientes solo cuenta los que ZascArr asigna a una serie por el nombre.

## 9. Fuera de alcance

- Usar `download_ref` para acreditar el archivo exacto (D-6).
- Recuperar una importación a medias: **BL-REC1** (D-8).
- Recuperar los archivos pedidos que ya estén en «Por revisar». La medición no encontró ninguno.
- Cerrar un deseo que aún se está buscando cuando dejas tú el archivo. Hoy tampoco se cierra.
- Los 42 archivos con serie y sin número que no salen en «Por revisar». Siguen en «Pendientes por carpeta», donde la serie aparece sugerida.
- Enlazar series con Comic Vine o pedir la lista de las que no tienen total (D4 de BL-NUM1).
- Números con letra, anuales y especiales; crear series; cambiar vínculos existentes.
- Que `Vol. 2` restrinja las ediciones compatibles (M5 del [corpus](especificacion-corpus-regresion-parser.md)). Lo cubre en parte BL-MATCH1; el resto queda pendiente.

**Orientación del PO (2026-12-27).** El lector debería ir conectando las pruebas que ZascArr ya tiene y sus contradicciones. Esta historia usa el nombre, la serie decidida,
la lista de la fuente, el deseo, el cliente de descarga y `ComicInfo.xml`. Orden fijado el 2026-12-28 para lo siguiente: recuperación de importaciones (BL-REC1), identidad de
descarga, con todos los intentos de un mismo deseo, y compatibilidad bibliográfica para lo que llega sin deseo. La lectura semántica de los números sigue en BL-INT7.

## 10. Decisiones del PO

**Aprobadas el 2026-12-27:**

| Id | Decisión | Resolución |
|---|---|---|
| **D-1** | Alcance | Las dos partes en una PR, con commits y pruebas independientes |
| **D-2** | ¿La parte A depende del ajuste «Crear el número al importar»? | No, pero solo para un deseo acreditado |
| **D-3** | ¿Qué deseos valen? | Solo los que están en «Descargando…» |
| **D-4** | ¿Se marca solo un archivo porque su número figure en Comic Vine? | No |
| **D-5** | ¿Se hace la pantalla «completar catálogo»? | No, por ahora |

**Aprobadas el 2026-12-28:**

| Id | Decisión | Resolución |
|---|---|---|
| **D-6** | ¿Cómo se acredita que el archivo es el de la descarga? | Con la carpeta del cliente (R19), en las condiciones de §4. `download_ref` se aplaza: hoy no cambiaría ninguna decisión y su valor está en registrar varios intentos de un mismo deseo |
| **D-7** | ¿Se corrige que un archivo pedido acabe en otra edición (R21)? | Sí, y es prioritario. Con dos o más ediciones, con una señal estructurada y sin que el deseo elija |
| **D-8** | ¿Se arregla aquí que un fallo al guardar deje el archivo sin registrar? | No: historia propia, **BL-REC1**, P1. Aquí se acredita que no se agrava |

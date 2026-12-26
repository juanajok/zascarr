# Especificación BL-QUIERO1: «Lo quiero», pedir un tebeo desde Descubrir

**Estado:** aprobada por el PO el 2026-12-23, con D1–D4 según lo recomendado. No hay código. Referencia: `main` en `bc72a1c1`.
Lote 1 del [benchmark «Lo quiero»](benchmark-recorrido-lo-quiero-2026-12-23.md) (§2, P4; §6; §8), que sirve de ficha de §13.
Se apoya en [BL-CICLO1](especificacion-BL-CICLO1.md): turnos y envío solo de lo seguro.

## Historia

Como coleccionista, quiero pedir un tebeo con un botón y decir qué quiero de él, para que ZascArr empiece a
buscarlo sin pasar por tres pantallas.

## Problema

- Conseguir un tebeo que no está en la biblioteca cuesta 9 acciones en dos pantallas (benchmark, §3).
- «Añadir a deseados» una serie se cumple con **cualquier** archivo suyo y, mientras dura, impide completarla
  (`politica.py::querer_de_serie`, `orchestrator.py::_is_fulfilled`): es P4.

## Decisiones ya tomadas

El PO aceptó el 2026-12-23 las recomendaciones 1, 2 y 3 de §9 del benchmark:

1. **«Lo quiero» busca al confirmarlo.** *Revisa* la decisión del 2026-11-11 (#647, «no se implementa búsqueda
   automática al añadir»): aquí el botón lo dice y exige el aviso legal. «Añadir» a secas sigue sin buscar.
2. **Tradición preseleccionada solo si es clara**, con la regla de BL-UX3 (D2) y siempre visible y cambiable.
   Conserva los ADR 0009 y 0010: si no es clara, la elige la persona.
3. **Desear una serie es lo que se elija al confirmar.** *Revisa* D8 (un deseo de serie era «cualquier archivo»). Si
   no se sabe cuántos números tiene, se dice y se ofrecen los encontrados.

**No decidida:** la 4, la cadencia. Esta historia no cambia cuántas búsquedas se hacen por hora ni cada cuánto.

## R1. El botón

1. Cada resultado de Descubrir tiene dos botones: **«Lo quiero»** y **«Solo añadir a la biblioteca»** (el
   «Revisar» de hoy, con su mismo recorrido). Ninguno es principal, porque se repiten.
2. La tradición sale preseleccionada si `tradicion_clara(sugerida, procedencia, [])` la da por clara. Si no, hay que
   elegirla antes de cualquiera de los dos.
3. «Lo quiero» abre la confirmación en la propia tarjeta. No escribe ni consulta ninguna fuente.
4. Si hay series parecidas, primero se decide como hoy («Es esta» / «Es distinta») y después sale la confirmación.
5. Solo en Descubrir sin carpeta. El asistente de «Por revisar» y el alta a mano no cambian.

**No serán 3 acciones, como decía el benchmark.** Hoy solo AniList da una tradición explícita; Comic Vine y Tebeosfera
la dan «por defecto» y GCD, deducida (`discovery.py`), así que ahí hay que elegirla. Y solo Comic Vine da un total
fiable. Contado desde Descubrir:

| Fuente | Pasos | Acciones |
|---|---|---:|
| Comic Vine | Descubrir, tradición, «Lo quiero», «Sí, lo quiero» | **4** |
| AniList | Descubrir, «Lo quiero», «Sí, lo quiero», marcar, «Pedir los marcados» | **5** o más |
| Tebeosfera, GCD | Lo mismo que AniList y elegir la tradición | **6** o más |

Hoy son 9.

## R2. La confirmación

> **Saga (2012)** · Grapa americana
> ¿Qué quieres?
> ◉ Todos los números (54) y los que salgan
> ○ Solo los que salgan desde ahora
> ○ Un número: [ ]
> ○ Es un solo tomo
> Se añadirá a tu biblioteca y se buscará ahora. Si aparece sin dudas, se descargará.
> **[Sí, lo quiero]**

| Opción | Cuándo sale | Preseleccionada |
|---|---|---|
| «Todos los números (N) y los que salgan» | El total es fiable: Comic Vine y N ≥ 1 | Sí |
| «Los que haya ahora: los eliges en el paso siguiente» | El total no es fiable | Sí |
| «Solo los que salgan desde ahora» | Siempre | No |
| «Un número» | Siempre; entero de 0 a 9999 | No |
| «Es un solo tomo» | Serie nueva, o con una publicación como mucho | No |

1. Con total no fiable se dice: «No sabemos cuántos números tiene esta serie.» «Fiable» es la regla actual
   (`razon_de_no_calculable`): AniList cuenta capítulos, y Tebeosfera y GCD no acreditan la unidad.
2. «Es un solo tomo» lo dice la persona; un total de 1 no lo da por hecho (ADR 0022). Una serie ya marcada así no
   pregunta nada.
3. Si la serie ya está en la biblioteca, la primera frase es «Ya la tienes en tu biblioteca.» y se ofrece lo mismo.
4. Avisos, encima del botón y solo si se dan:

| Caso | Texto |
|---|---|
| Aviso legal sin aceptar | «Antes de buscar tienes que aceptar el aviso legal.», con enlace, **en lugar** del botón |
| Ninguna fuente de descarga encendida | «No hay ninguna fuente de descarga encendida. Se guardará y se buscará cuando enciendas una.», con enlace a Ajustes |
| `politica_busquedas_por_hora = 0` y «Todos» | «La búsqueda automática de números que faltan está desactivada en la configuración.» |
| Una colección veta la búsqueda y «Todos» | El texto actual de la ficha («La colección «X» veta la búsqueda automática.») |
| Ya hay un deseo de toda la serie | «Sustituye al deseo de toda la serie que ya tenías.» |

5. Con «Solo los que salgan desde ahora» no hay nada que buscar ya: el texto pasa a «Se añadirá a tu biblioteca y
   se pedirá cada número nuevo cuando salga.» El cambio de texto se hace en CSS, sin JavaScript propio.

## R3. Qué se guarda

| Opción | Efecto |
|---|---|
| Todos | `wishlist_policy = faltantes` y `follow_new_issues = true` |
| Los que haya ahora | Nada hasta elegirlos (R5) |
| Desde ahora | `follow_new_issues = true`; la política no cambia |
| Un número | Un deseo a mano con `numero` |
| Un solo tomo | `kind = one_shot`, sin seguimiento, y un deseo a mano de la obra |

1. Con «Todos» en una serie nueva de Comic Vine se guarda también `total_issues`. El total viaja **firmado** en la
   candidata y en el alta (campo opcional: los permisos ya emitidos siguen valiendo). Sin él, «Todos» no buscaría
   nada hasta que pasara el enriquecedor.
   **Excepción a C17 de [BL-IA08](especificacion-BL-IA08.md)** (aprobada por el PO el 2026-12-26): el alta lee
   `numeros_declarados`, **solo de Comic Vine**, el mismo recuento que el enriquecedor ya usa como total.
2. `follow_new_issues_since` se fija solo al pasar de apagado a encendido, como hoy.
3. Un deseo de toda la serie que siga «Por buscar» o «Sin resultados» se quita al elegir cualquier opción menos «Es un solo
   tomo», porque frena el completar y el seguimiento. Si ya se está buscando o descargando, no se toca y se dice.
4. Pedir dos veces lo mismo no duplica: si ya hay un deseo vivo de ese número, se usa. Si el número ya está en la
   biblioteca, no se crea y se dice «Ya tienes el número N.»
5. Son **dos operaciones seguidas**: el alta (con su comprobante) y lo pedido. Si falla la segunda, la serie queda
   añadida y se dice, con «Volver a intentarlo».

## R4. La búsqueda inmediata

1. Empieza al confirmar, **en segundo plano**: la respuesta no espera a las fuentes.
2. No añade cupo. De los deseos a mano, como mucho `max_concurrent_downloads` (2); de «Todos», los que queden
   libres en la hora según `politica_busquedas_por_hora`. El resto sigue los turnos de BL-CICLO1.
3. Usa el camino del ciclo: solo envía lo **seguro**; lo dudoso queda en «Necesita que elijas».
4. Un **cerrojo único** en el proceso impide que el ciclo y la búsqueda inmediata trabajen a la vez y envíen dos
   veces lo mismo. Si el ciclo está en marcha, espera; después vuelve a comprobar qué deseos siguen pudiéndose buscar.
5. Si la app se reinicia a medias, nada se pierde: los deseos ya están guardados y los busca el ciclo.
6. La respuesta dice lo que pasa de verdad:

| Caso | Texto |
|---|---|
| Todos, con cupo | «Pedidos N números. Se buscan ahora los M primeros y el resto por turnos, unos R cada hora.» |
| Todos, sin cupo | «Pedidos N números. Se buscarán por turnos, unos R cada hora.» |
| Un número o un solo tomo | «Pedido. Se está buscando ahora.» |
| Desde ahora | «Hecho. Se pedirá cada número nuevo cuando salga.» |

Siempre con **«Ver en Deseados»** y «Ver la ficha». Sin sondeo: el resultado se ve en Deseados.

## R5. Elegir entre los números encontrados

1. Tras confirmar, la tarjeta busca el **título** en las fuentes de descarga y enseña los números hallados, cada uno
   una vez y con casilla, sin nada marcado. Es una petición visible, con «Buscando…» y «Cancelar».
2. Un número sale solo si su nombre es seguro para la serie (`es_seguro`) y no lo tienes ni lo has pedido. Máximo 100;
   si hay más, se dice.
3. «Pedir los marcados» crea un deseo por número y sigue R4.
4. Lo demás se cuenta: «También hay N paquetes, tomos o nombres dudosos que no se piden solos.»
5. Sin resultados: «No hemos encontrado números sueltos ahora.», con «Pedir los que salgan» y «Pedir un
   número». Si el foro pide esperar o una fuente falla, se dice eso y no «no hay».
6. Buscar aquí no crea deseos ni envía nada. Usa el mismo cerrojo y las esperas de cortesía de hoy.

## R6. «Añadir a deseados» pregunta lo mismo

En Deseados y tras «Solo añadir a la biblioteca», «Añadir a deseados» abre la misma pregunta de R2 y guarda lo mismo
de R3, pero **no busca**: el botón dice «Añadir a deseados» y el texto, «Se buscará en los próximos turnos.» Si se elige
«Los que haya ahora», sí se consulta (R5), porque la persona lo pide.

Los deseos de toda la serie que ya existen y la API JSON (`POST /api/wishlist`) **no cambian**.

## R7. Deshacer

1. Si «Lo quiero» creó la serie, se ofrece **«Deshacer»**: borra la serie y lo pedido, en una transacción.
2. Solo si la creó esa operación y no hay números, archivos ni nada buscándose, descargándose o conseguido. Si no:
   «Ya se está buscando o descargando: quítalo desde Deseados.» El estado «buscando» no se confirma en la BD mientras
   dura la consulta, así que se mira también qué series tiene en marcha la búsqueda inmediata.
3. El «Deshacer» del alta normal no cambia: con deseos sigue sin permitirse.
4. Si la serie ya existía no hay «Deshacer»; la respuesta enlaza a la ficha, donde se cambia.

## R8. Volver a Descubrir

La búsqueda se guarda en la dirección (`HX-Replace-Url`, como en Deseados), para no perderla al volver del aviso legal.

## Contrato

| Ruta | Qué hace | Aviso legal |
|---|---|---|
| `POST /ui/descubrir/revisar` con `intencion=quiero` | Confirmación; no escribe | No |
| `POST /ui/descubrir/lo-quiero` (`token`, `alcance`, `numero`) | Alta, guardar y buscar | Sí |
| `GET /ui/wishlist/pedir?series_id=` | La pregunta para una serie existente | No |
| `POST /ui/wishlist/pedir` (`series_id`, `alcance`, `numero`) | Guardar sin buscar | Sí |
| `POST /ui/wishlist/numeros-encontrados` (`series_id`) | Buscar números; no guarda | Sí |
| `POST /ui/wishlist/pedir-numeros` (`series_id`, `numeros`, `buscar`) | Un deseo por número | Sí |
| `POST /ui/descubrir/deshacer` con `con_deseos=1` | R7 | No |

- `alcance`: `todos`, `encontrados`, `nuevos`, `numero`, `tomo`. Un valor desconocido, o `todos` con total no fiable, se
  rechaza sin escribir. El formulario nunca aporta título ni total.
- Reglas en `services/quiero.py` (nuevo); los routers solo traducen. Se reutilizan `AltaDeSerie`, `politica.py`,
  `es_seguro` y el orquestador, del que se separa la consulta a las fuentes para no necesitar un deseo.
- **Datos:** `series` (`wishlist_policy`, `follow_new_issues`, `follow_new_issues_since`, `total_issues`, `kind`) y
  `wishlist`. **Sin migración**, dependencias ni ajustes nuevos.
- **Seguridad:** las rutas que buscan o piden exigen el aviso legal; clientes apagados por defecto; registros sin
  títulos, enlaces ni rutas. Los límites de tamaño de los permisos se recalculan solos con el campo nuevo.

## Decisiones del PO (2026-12-23)

El PO aprobó las cuatro recomendaciones.

- **D1. Los deseos de toda la serie que ya existen.** *Recomendación:* no tocarlos. Convertirlos exige adivinar qué
  querías en cada uno; al volver a pedir la serie, se sustituyen (R3.3).
- **D2. «Añadir a deseados» también pregunta (R6).** Añade una acción a quien ya lo usaba. *Recomendación:* sí; si no,
  P4 seguiría vivo por esa puerta.
- **D3. «Todos» incluye los que salgan.** *Recomendación:* sí, y se apaga en la ficha. Es lo que dice el texto.
- **D4. Recordar la última opción.** El benchmark lo proponía. *Recomendación:* dejarlo fuera; la opción
  preseleccionada ya cubre el caso común y evita un ajuste nuevo.

## Fuera

- Cadencia de búsqueda (decisión 4 del benchmark), hasta medir qué admiten el foro y Prowlarr.
- Pulsar los números de «Te faltan»: lote 2. Etiquetas y próximo intento en Deseados: lote 3. Paquetes: lote 6.
- Series con el volumen en el título («Batman Vol. 1»): su fallo sigue abierto y también afecta a lo pedido aquí.

## Límites conocidos

- Comic Vine titula en inglés: si las descargas usan el nombre español y no hay alias, no habrá nada seguro y
  Deseados dirá «con otro nombre de serie».
- **Manga por tomos:** «One Piece v05» no es seguro para el envío automático (BL-CICLO1, D2). Con AniList, R5 contará
  muchos como «tomos» y ofrecerá pocos números. Pedir tomos con comodidad es otra historia (lote 6).
- «Todos» con 54 números y 2 por hora tarda más de un día en buscarlos una vez. La respuesta lo dice.
- El total de Comic Vine es el del día del alta; lo posterior llega por el seguimiento, no por el total.

## Pruebas

En `tests/test_quiero.py` (reglas y pantallas) y `tests/test_quiero_pg.py` (Postgres real). Primero en rojo.

| Regla | Prueba |
|---|---|
| R1.1, R1.5 | `test_cada_resultado_ofrece_lo_quiero_y_solo_anadir` · `test_el_asistente_de_carpeta_no_ofrece_lo_quiero` |
| R1.2 | `test_tradicion_explicita_sale_preseleccionada` · `test_tradicion_por_defecto_hay_que_elegirla` |
| R1.3 | `test_la_confirmacion_no_escribe_ni_consulta_fuentes` |
| R1.4 | `test_con_parecidas_se_decide_antes_de_confirmar` |
| R2 | `test_opciones_con_total_fiable` · `test_opciones_sin_total_fiable_lo_dicen` · `test_anilist_no_ofrece_todos` · `test_total_uno_no_se_da_por_tomo_unico` · `test_obra_unica_no_pregunta` · `test_serie_existente_ofrece_lo_mismo` |
| R2.4 | `test_avisos_de_la_confirmacion` (uno por fila) |
| R2.5 | `test_desde_ahora_no_promete_buscar` |
| R3 | `test_todos_activa_completar_y_seguimiento` · `test_desde_ahora_no_cambia_la_politica` · `test_un_numero_crea_un_deseo_con_numero` · `test_un_solo_tomo_marca_la_obra` |
| R3.1 | `test_el_total_de_comic_vine_llega_firmado_a_la_serie` · `test_un_permiso_sin_total_sigue_valiendo` |
| R3.2 | `test_seguir_otra_vez_no_mueve_la_fecha` |
| R3.3 | `test_pedir_quita_el_deseo_de_serie_que_lo_frenaba` (una por opción) · `test_un_deseo_de_serie_descargando_no_se_toca` |
| R3.4 | `test_doble_envio_no_duplica` · `test_numero_que_ya_tienes_no_se_pide` |
| R3.5 | `test_si_falla_lo_pedido_la_serie_queda_y_se_dice` |
| R4.1, R4.5 | `test_la_respuesta_no_espera_a_las_fuentes` · `test_los_deseos_se_guardan_antes_de_buscar` |
| R4.2 | `test_la_busqueda_inmediata_respeta_el_cupo_por_hora` · `test_como_mucho_dos_a_mano` |
| R4.3 | `test_lo_dudoso_no_se_envia_al_pedirlo` |
| R4.4 | `test_ciclo_y_busqueda_inmediata_no_envian_dos_veces` |
| R4.6 | `test_textos_de_la_respuesta` |
| R5 | `test_numeros_encontrados_seguros_y_sin_repetir` · `test_no_ofrece_los_que_ya_tienes_o_pediste` · `test_cuenta_paquetes_y_dudosos` · `test_espera_del_foro_no_dice_que_no_hay` · `test_buscar_numeros_no_guarda_ni_envia` · `test_pedir_los_marcados` |
| R6 | `test_anadir_a_deseados_pregunta_y_no_busca` · `test_la_api_json_no_cambia` |
| R7 | `test_deshacer_borra_serie_y_deseos` · `test_deshacer_se_niega_si_ya_se_busca_o_descarga` · `test_deshacer_del_alta_normal_no_cambia` |
| R8 | `test_descubrir_guarda_la_busqueda_en_la_direccion` |
| Contrato | `test_las_rutas_que_buscan_exigen_el_aviso_legal` · `test_alcance_desconocido_no_escribe` · `test_todos_sin_total_fiable_se_rechaza` |

Cambian por decisión, y se dirá en la PR: `test_descubrir_dos_pasos_pg.py` y `test_web_wishlist.py`, donde fijan el
botón «Añadir a deseados». Si choca otra, se para y se consulta.

**En el navegador:** 1280, 375 y 320 px, los dos temas y solo con teclado. **Orden:** programar después del recuento de
BL-CICLO1 del 2026-12-25, para confirmar antes que el ciclo busca de verdad.

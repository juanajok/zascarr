# Especificación BL-ASIG1: organizar en un tomo único no pierde el número

**Estado:** **hecha y aceptada en la Pi el 2026-12-26** (se recuperaron 30 números, no 25: ver [`BACKLOG.md`](../BACKLOG.md)). Aprobada por el PO ese día («Aprobada tal cual»), con D1 a D3 según lo recomendado y sin casillas para apartar
archivos. Código revisado en `origin/main` `70c50042`.

**Historia.** Como coleccionista, quiero que ZascArr guarde el número que elijo aunque la serie esté marcada como tomo único, y
que me deje arreglar lo que ya guardó mal, para no perder datos ni tener tebeos repetidos en el disco.

## Problema

Al organizar un archivo en una serie marcada como tomo único (`kind = one_shot`):

1. `services/obra_unica.py::numero_y_formato_de_alta` descarta el número aunque la persona lo haya escrito, y la publicación se
   crea sin número.
2. `AsignacionService._bd_apunta_al_destino` compara ese número vacío con el de la operación («672»). Nunca coinciden, así que
   el original no se retira y la operación queda abierta: se reintenta en cada arranque, siempre con `reparacion_pendiente`.
3. Mientras la operación siga abierta, el archivo cuenta como «en curso»: no se puede desvincular ni retirar la serie.

El primer punto viene de #1188, que quería evitar un `#1` **inventado**. ADR 0022 dice que el número va vacío solo si nadie lo da.

### Lo que hay en la Pi (leído el 2026-12-25, sin escribir nada)

| Dato | Valor |
|---|---|
| Series afectadas | 1: «SUPERMAN», tomo único, alta a mano, sin fuente |
| Operaciones abiertas | 25, todas `confirmada` y con el archivo de la biblioteca bien apuntado |
| Números que se pueden recuperar | **25**, sin repetidos |
| Publicaciones de la serie | 26. La que sobra es «SUPERMAN - DOOMSDAY», el tomo con el que se creó la serie: **no lleva número a propósito y no se toca** |
| Originales | Los 25 siguen en su carpeta, sin registro propio y sin enlaces duros: 303 MB (317.499.224 bytes) repetidos |
| Lecturas, deseos o sagas que dependan de esos números | 0 |
| Otras operaciones con el número mal guardado | 0 de las 63 ya cerradas |

Tres de los 25 no parecen de la misma serie que el resto: `Superman - Mundo de Nuevo Kryptón #11` y `#12`, y `Superman #40a` (de la
carpeta «Superman Vol. 3»). La vista previa los enseña con su nombre original; decide la persona.

**Referencias (§13 de CLAUDE.md):** no se ha consultado ninguna. Es un defecto de un mecanismo propio (ADR 0006 y ADR 0022).

## Contrato

### 1. Organizar en un tomo único (decisión D1)

1. Si la serie es tomo único y el número elegido **no existe** en ella, no se organiza sin una confirmación expresa. Si ya existe
   (otra copia de la misma publicación), todo sigue como hoy.
2. **La vista previa lo dice** antes de mover nada. Mantiene serie, número, carpeta y nombre final, y añade:

   > **«SUPERMAN» está marcada como tomo único**
   > Un tomo único no lleva números. Si organizas aquí el nº 672, pasará a ser una serie normal. Lo que ya tiene no cambia.

   Botón: «Pasar a serie normal y organizar». Al lado, «Cancelar», como hoy.
3. **Sin esa confirmación, el servidor no hace nada**: ni operación, ni copia, ni publicación. Resultado nuevo `obra_unica`,
   respuesta 409 con la tarjeta delante y este texto: «Esta serie está marcada como tomo único y no lleva números. No se ha
   tocado nada: pulsa «Ver antes de organizar» para decidir.»
4. **Con la confirmación**, la serie pasa a `regular` en la misma transacción que crea la operación. Si la operación no se crea, la
   serie no cambia. No se tocan la política de búsqueda ni el seguimiento de novedades.
5. **La publicación se crea siempre con el número y el formato de la operación.** Desaparece `numero_y_formato_de_alta`: era el
   único sitio donde se perdían. `ReviewService.assign_to_series` (heredado, sin rutas) rechaza un número nuevo en un tomo único.

### 2. La comprobación antes de borrar el original (decisión D2)

6. `_bd_apunta_al_destino` **no se relaja**. Con el punto 5, el número creado y el de la operación son el mismo por construcción, así
   que la comparación exacta vuelve a ser cierta. Las cuatro condiciones de ADR 0006 para retirar un original siguen igual.
7. **Desplegar esta versión no borra nada.** Las 25 operaciones siguen abiertas, con su original, hasta que la persona confirme.

### 3. Recuperar lo ya guardado mal (decisión D3)

8. **Qué se considera afectado:** una operación `confirmada` cuyo archivo sigue en el destino de la operación, vinculado a una
   publicación **sin número** de la misma serie. Se detecta con una consulta; no hay migración.
9. **Aviso en la ficha de la serie**, solo si hay afectados: «25 archivos se organizaron sin guardar su número, y su original sigue
   ocupando sitio.», con el enlace «Recuperar los números». Con uno: «1 archivo se organizó sin guardar su número, y su original
   sigue ocupando sitio.»
10. **Vista previa** en `/ui/series/{id}/recuperar-numeros`. Solo lee. Dice:
    - «25 números vuelven a su sitio.»
    - «SUPERMAN» deja de ser tomo único y pasa a serie normal.
    - «Se borran 25 archivos originales (303 MB), cada uno solo si su copia en la biblioteca es idéntica.»
    - «1 publicación sin número se queda como está.» (si la hay)
    - Desplegable «Ver los 25 archivos»: carpeta y nombre original → número → nombre en la biblioteca.
    - «Si alguno no es de esta serie, recupéralo igual y usa después «Desvincular» en la ficha.»

    Botón: «Recuperar 25 números y borrar los originales». Al lado, «Volver a la serie».
11. **Confirmación.** Recibe un token firmado, de 15 minutos, con la huella de lo que se vio. En una transacción, con las filas
    bloqueadas, se vuelve a comprobar todo; si algo cambió, no se escribe nada y se pide revisar otra vez. Escribe:
    - el número de la operación en cada publicación;
    - el formato de la operación, solo si sigue el que puso el defecto (`graphic_novel`) y nadie lo ha fijado a mano;
    - la serie, a `regular`.

    El resultado es el mismo que si el número se hubiera guardado bien el primer día.
12. **Los originales se retiran después, por el camino de siempre** (`_limpiar`, ADR 0006): relee copia y original, compara
    tamaño y sha256, borra solo si coinciden y cierra la operación. Va en segundo plano, como tarea visible, y solo con las
    operaciones confirmadas. Si se corta, continúa en el siguiente arranque.
13. **Resultado:** «25 números recuperados.» y «ZascArr comprueba cada copia antes de borrar su original.» Al volver a la página:
    «Quedan N originales por retirar. ZascArr lo vuelve a intentar cada vez que arranca.», o «No hay nada que recuperar en esta
    serie.»
14. **Lo que no se puede recuperar se dice y no se toca:** si la serie ya tiene otra publicación con ese número, o dos archivos
    afectados comparten número, esos quedan fuera con el motivo «ya hay otro nº N en esta serie». En la Pi no hay ninguno.
15. **Repetir es inocuo:** una segunda confirmación contesta que ya no hay nada que recuperar.

*Precisado al escribir las pruebas (2026-12-25), sin cambiar el contrato:* los textos llevan su singular; si ningún original sigue en
el disco, la página no habla de borrar; y los avisos de fallo son «Esta página ha caducado o no es válida. No se ha cambiado nada:
ábrela de nuevo.», «Algo ha cambiado desde que abriste esta página. No se ha cambiado nada: revísalo otra vez.» y «No se pudo
comprobar si se guardó. Vuelve a abrir esta página para ver cómo está.»

### 4. Lo que no cambia

El esquema de la base de datos, el alta de tomos únicos sin número (ADR 0022, BL-UX2), «Vincular en su sitio», las sugerencias de
«Por revisar», `LEGAL.md` y los ficheros de seguridad de la regla 8 del §5 de CLAUDE.md. Los registros no llevan rutas ni nombres.

## Decisiones del PO

| # | Pregunta | Recomendación | Alternativa y su coste |
|---|---|---|---|
| D1 | ¿Qué pasa al organizar un número nuevo en un tomo único? | **Avisar y ofrecer pasarla a serie normal**, en la misma confirmación | Guardar el número y dejarla como tomo único: un paso menos, pero la ficha diría «Tomo único · completo» con 25 números, y contradice ADR 0022 (una sola publicación) |
| D2 | ¿Se relaja la comprobación previa al borrado? | **No.** Se corrige la causa y la comparación vuelve a cuadrar | Aceptar una publicación sin número: las 25 operaciones se cerrarían solas en el siguiente arranque, **borrando los 25 originales sin preguntar** y sin recuperar ningún número |
| D3 | ¿Cómo se recupera lo afectado? | **Todo junto, con una confirmación**: números, serie normal y retirada de los originales | Recuperar solo los números y conservar los originales: 303 MB repetidos que luego habría que borrar a mano |

## Fuera de esta historia

- Devolver un archivo a su carpeta y nombre de antes. Para los tres dudosos de la Pi: recuperar, «Desvincular» y volver a organizar.
  La ruta original queda guardada en la operación.
- Que «Por revisar» deje de sugerir un tomo único para un archivo con número: la vista previa ya avisa.
- Unir publicaciones repetidas (punto 14).

## Pruebas

Se escriben antes que el código y tienen que fallar por su motivo. «PG» = Postgres y ficheros reales.

| Contrato | Prueba |
|---|---|
| 1, 3 | `test_obra_unica_numero_pg.py::test_numero_nuevo_en_tomo_unico_sin_confirmar_no_toca_nada` (PG), `::test_segunda_copia_de_un_numero_que_ya_existe_no_pide_nada` (PG) |
| 2 | `test_obra_unica_numero_pg.py::test_la_previa_avisa_de_que_pasara_a_serie_normal` (PG), `test_obra_unica_numero.py::test_la_previa_normal_no_cambia` |
| 3 | `test_obra_unica_numero.py::test_el_409_de_tomo_unico_conserva_la_tarjeta_y_dice_que_hacer` |
| 4 | `test_obra_unica_numero_pg.py::test_confirmado_guarda_el_numero_pasa_a_serie_normal_y_cierra_la_operacion` (PG), `::test_si_la_operacion_no_se_crea_la_serie_sigue_siendo_tomo_unico` (PG) |
| 5 | `test_obra_unica_numero_pg.py::test_el_numero_creado_es_siempre_el_de_la_operacion_aunque_la_serie_sea_tomo_unico` (PG; operación ya preparada antes de actualizar), `::test_el_camino_heredado_no_descarta_el_numero` (PG) |
| 6, 7 | `test_recuperar_numeros_pg.py::test_reiniciar_no_borra_originales_con_el_numero_perdido` (PG) |
| 8 | `::test_detecta_solo_operaciones_confirmadas_con_publicacion_sin_numero` (PG): fuera las cerradas, las que apuntan a otra ruta, las de otra serie y el tomo sin operación |
| 9 | `test_recuperar_numeros_web.py::test_la_ficha_avisa_solo_si_hay_afectados` (cero, uno y varios) |
| 10 | `::test_la_vista_previa_dice_numeros_originales_y_lo_que_no_se_toca`, `test_recuperar_numeros_pg.py::test_la_vista_previa_no_escribe` (PG) |
| 11 | `::test_confirmar_pone_numero_formato_y_serie_normal` (PG), `::test_un_formato_fijado_a_mano_se_respeta` (PG), `::test_si_algo_cambio_desde_la_vista_previa_no_escribe` (PG), `test_recuperar_numeros_web.py::test_token_falso_o_caducado_no_escribe` |
| 12 | `::test_tras_confirmar_se_retiran_los_originales_y_se_cierran_las_operaciones` (PG), `::test_con_la_copia_danada_el_original_se_conserva` (PG), `::test_si_se_corta_lo_termina_el_siguiente_arranque` (PG) |
| 13 | `test_recuperar_numeros_web.py::test_el_resultado_dice_cuantos_originales_quedan` |
| 14 | `test_recuperar_numeros_pg.py::test_un_numero_repetido_queda_fuera_con_su_motivo` (PG) |
| 15 | `::test_confirmar_dos_veces_no_cambia_nada` (PG) |

**Prueba actual que cambia a propósito:** `test_prevencion_1188.py::test_obra_unica_no_crea_single_issue_ni_numero_inventado` fija el
defecto: exige que un «1» elegido se convierta en vacío. Lo que #1188 protegía (un tomo único nunca nace con `#1` ni con grapa
inventados) lo pasan a cubrir la prueba «sin confirmar no toca nada» y las del alta de tomos únicos, que no cambian.

La suite se pasa también con el directorio temporal en el disco raíz (§8 de CLAUDE.md). En el navegador, a 1280 y 375 px y en los
dos temas: la vista previa con aviso, el aviso de la ficha y la página de recuperación con 25 archivos.

## Documentación

`docs/BACKLOG.md` (BL-ASIG1), una nota en ADR 0022 (el número también puede darlo la persona, y entonces deja de ser tomo único) y
otra en ADR 0006 (por qué no se relaja la comprobación).

## Aceptación en la Pi

1. Tras desplegar: las 25 operaciones siguen abiertas y los 25 originales, en su sitio (solo lectura).
2. **La recuperación la confirma el PO desde la ficha de «SUPERMAN»**; nadie la lanza por él. Antes, una copia de seguridad.
3. Después (solo lectura): 25 números con su valor, «SUPERMAN - DOOMSDAY» sin número, 0 operaciones abiertas, 25 archivos en la
   carpeta «SUPERMAN» y ninguna línea `reparacion_pendiente` en el siguiente arranque.

**Vuelta atrás:** revertir la PR no deshace nada en los datos. Los números y el tipo de la serie se pueden editar a mano; los originales
borrados no se recuperan, pero queda su copia idéntica en la biblioteca.

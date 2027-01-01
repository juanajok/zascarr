# Especificación BL-CICLO1: el ciclo de Deseados cumple lo que promete

**Estado:** aprobada por el PO el 2026-12-23, con D1, D2 y D3 como se recomendaban. Referencia: `main` en `b3d3dec2`.
Lote 0 del [benchmark «Lo quiero»](benchmark-recorrido-lo-quiero-2026-12-23.md) (§2, P1–P3; §8), que sirve de ficha de §13.

## Historia

Como coleccionista, quiero que ZascArr busque todos mis deseos, cierre los que ya han llegado y no descargue
nada dudoso, para fiarme de la lista sin vigilarla.

## Problema

| # | Hoy | Causa (`services/orchestrator.py`) |
|---|---|---|
| P1 | Con 82 deseos a mano sin resultado, en 30 días se buscan 12; los otros 70, nunca | Orden por prioridad y antigüedad (`:338`) y lote de 2 (`:344`): a las 6 h los primeros vuelven a colarse |
| P2 | Dos descargas atascadas impiden cerrar las que ya están en la biblioteca | `check_completions` mira solo 2, sin orden (`:1293`, `main.py:295`) |
| P3 | Para «Batman» puede enviarse sola «Superman Batman 12» | El filtro de serie y número solo se aplica si el deseo lleva `numero` (`:598`) |

Un deseo de saga tiene además el fallo contrario: para «Batman 12» se descartan «Batman 012» y «Batman 12.cbz»
antes de mirar el número, porque la relevancia compara con el texto «Batman 12».

## R1. Todos los deseos tienen turno

1. Entre los deseos que ya pueden buscarse, va primero **el que lleva más tiempo sin buscarse**; los nunca
   buscados, delante de todos. A igualdad: prioridad y después antigüedad.
2. Vale para los deseos a mano y para los de «completar». Cada grupo conserva su límite: 2 por ciclo y
   `politica_busquedas_por_hora`.
3. No cambia **cuándo** puede buscarse un deseo: espera de 6 h, o la de envío fallido (10 min, 30 min, 2 h, 6 h).
   Un envío fallido ya vencido espera su turno como los demás.
4. «Reintentar» sigue poniendo el deseo entre los primeros.
5. Un deseo del que no se puede construir la búsqueda también gasta su turno, para no quedarse en cabeza.

Resultado con 82 deseos: todos buscados en 41 ciclos (unas 41 h) y ninguno repetido antes.

## R2. Lo que ha llegado se cierra

1. Cada pasada revisa **todos** los deseos en «Descargando…», sin límite. Es consulta local, sin red.
2. La revisión se hace en cada ciclo de búsqueda, como hoy, y además **al terminar una importación** que haya
   importado o recuperado algún archivo, sea automática o a mano. La espera máxima baja de unos 75 min a unos 15.
3. No cambia **qué** cuenta como conseguido (`_is_fulfilled`).
4. El cierre solo escribe si el deseo sigue en «Descargando…». Si la persona lo quita a la vez, no falla nada.
5. Lo hecho con cada deseo se guarda al terminar con él. Un error posterior no borra que se buscó ni que se envió.
6. Si la revisión tras importar falla, se registra; la importación y su aviso no se ven afectados.

## R3. Solo se descarga solo lo que coincide sin duda

El ciclo envía únicamente candidatos **seguros**. Un candidato es seguro si cumple todo:

- Su serie es igual a la pedida (título normalizado) o a un alias confirmado a mano.
- No es un pack, un especial ni una edición recopilada (ómnibus, integral, tomo). Un anual solo vale si la serie
  pedida es la de los anuales («Batman Annual»).
- No lleva un subtítulo delante del número («Batman - Hush 01»).
- Si se conocen su volumen y el de la serie, coinciden.
- Su número encaja con el deseo:

| Deseo | Número que se acepta |
|---|---|
| Con número, o de una grapa numerada de una saga | Ese número («012» vale por 12) |
| De toda la serie | Cualquier número entero |
| De una obra autoconclusiva | Ninguno o el 1; aquí sí vale una edición recopilada |
| De un número no entero (anual, 1.5, sin número) | Ninguno es seguro: elige la persona |

| Nombre de la descarga | Deseo de «Batman» | Deseo de «Batman» 12 |
|---|---|---|
| `Batman 012 (2012) (Digital).cbz` | Seguro | Seguro |
| `Batman 012 - El origen.cbz` | Seguro | Seguro |
| `Superman Batman 12.cbz`, `Batman Beyond 012.cbz` | No | No |
| `Batman Annual 01.cbz`, `Batman Especial 1.cbz` | No | No |
| `Batman 01-12.cbz`, `Batman Omnibus 1.cbz`, `Batman Tomo 1.cbz` | No | No |
| `Batman Vol 2 012.cbz`, con la serie en el volumen 1 | No | No |

Si falla el envío de un candidato seguro, se prueba el siguiente **seguro**, nunca uno dudoso.

**Deseos de saga:** la serie, sus alias y su volumen se toman del número pedido. Una grapa numerada se filtra
igual que un deseo con número, también en «Buscar ahora».

**«Buscar ahora»** sigue enseñando las opciones dudosas, y la persona puede enviar cualquiera.

## R4. Deseados dice qué ha pasado

Estado «Por buscar» y uno de estos motivos nuevos. El deseo conserva su turno para la próxima vez.

| Caso | Motivo | Etiqueta | Qué hacer |
|---|---|---|---|
| Hay opciones, ninguna segura | «Hay opciones, pero ninguna coincide sin duda con lo que pediste» | «Necesita que elijas» | «No se ha descargado nada. Pulsa «Buscar ahora» y elige la que quieres.» |
| Hubo resultados, todos de otro nombre | «Se encontraron resultados, pero con otro nombre de serie» | La actual de «sin resultados» | La actual de «ninguno coincide con este número» (asignar un archivo suyo en «Por revisar») |

Orden cuando se dan varios: cliente apagado, ninguna segura, número distinto, fuente caída, otro nombre, sin
resultados. Los demás motivos no cambian.

El benchmark (§10, caso 5) pedía «Necesita que elijas» para «X-Men» frente a «La Patrulla-X». Se cambia: ahí
«Buscar ahora» no enseñaría nada que elegir, y el segundo motivo dice la verdad.

## Decisiones para el PO

- **D1. Quitar el límite de 2 al cierre.** Contradice una decisión de C6 (AC-09, fijada en
  `test_ac09_check_completions_sigue_usando_max_concurrent_downloads`). *Recomendación:* quitarlo, porque ese
  límite es la causa de P2 y cerrar no usa la red. La prueba pasa a exigir lo contrario para el cierre y conserva
  el límite de las búsquedas.
- **D2. Menos descargas automáticas en «toda la serie».** Packs, tomos y volúmenes de manga («One Piece v05»)
  pasan a «Necesita que elijas»; hoy podían enviarse solos. *Recomendación:* aceptarlo. Qué significa desear una
  serie entera se decide en el lote 1.
- **D3. Mantener 2 búsquedas por ciclo.** Con 82 deseos, cada uno se busca cada 41 h. *Recomendación:* no subirlo
  hasta medir cuánto admiten el foro y Prowlarr.

## Datos que toca

`wishlist`: `status`, `last_error`, `last_searched_at`, `downloaded_at` y los campos de envío que ya existen.
Sin migración, dependencias, ajustes ni rutas nuevas. Código: `core/identidad_descarga.py` (nuevo,
la regla de R3 como función pura), `orchestrator.py`, `causa_deseo.py`, `ciclo_importador.py`, `main.py` y el comentario de `config.py` que cita el límite del cierre.

Sin cambios de seguridad: siguen el aviso legal previo, los clientes apagados por defecto y los registros sin
enlaces ni rutas.

## Fuera

- **Series con el volumen en el título** («Batman Vol. 1»). Hoy «Batman 012» se descarta siempre, también al
  completar la serie. Es otro fallo, comprobado al escribir esto; necesita medir cuántas series afecta y decidir
  qué se busca. Este lote no lo empeora.
- El deseo de serie que frena el completar (P4) y pedir desde Descubrir: lote 1.
- Fecha del próximo intento, insignia del menú para «Necesita que elijas» y retirar lo conseguido: lote 3.
- Descargas muertas: lote 5. Packs y límite de 500 MB: lote 6.

## Límites conocidos

- Si el foro pide esperar, el deseo recupera su turno anterior (SCR4) y vuelve a ir delante. Si lo pidiera en
  todos los ciclos, los de cabeza podrían repetirse.
- Una tanda grande de deseos nuevos pasa delante de los ya buscados.
- Dos series con el mismo título y sin volumen conocido no se distinguen por el nombre de la descarga.

## Pruebas

En `tests/test_ciclo_deseados.py` (reglas puras) y `tests/test_ciclo_deseados_pg.py` (Postgres real). Primero en rojo.

| Regla | Prueba |
|---|---|
| R1.1 | `test_82_deseos_se_buscan_todos_antes_de_repetir_ninguno` · `test_entre_los_nunca_buscados_manda_la_prioridad` |
| R1.2 | `test_los_de_completar_tambien_rotan_y_respetan_su_techo` |
| R1.3 | `test_un_envio_fallido_vencido_espera_su_turno` · `test_no_se_busca_antes_de_las_seis_horas` |
| R1.4 | `test_reintentar_pone_el_deseo_delante` |
| R1.5 | `test_un_deseo_sin_consulta_gasta_su_turno` |
| R2.1 | `test_dos_descargas_atascadas_no_impiden_cerrar_las_demas` |
| R2.2 | `test_importar_cierra_el_deseo_sin_esperar_al_ciclo` · `test_comprobar_el_disco_a_mano_tambien_cierra` · `test_importar_nada_no_revisa` |
| R2.3 | Las actuales de `_is_fulfilled`, sin cambios |
| R2.4 | `test_quitar_un_deseo_durante_el_cierre_no_falla` |
| R2.5 | `test_un_error_posterior_no_borra_lo_enviado` |
| R2.6 | `test_si_falla_el_cierre_la_importacion_y_el_aviso_siguen` |
| R3 | `test_candidato_seguro` y `test_candidato_dudoso` (cada celda de la tabla de nombres) · `test_obra_autoconclusiva` · `test_un_numero_no_entero_lo_elige_la_persona` · `test_el_volumen_de_la_serie_cuenta` · `test_alias_confirmado_es_seguro` · `test_anual_vale_para_la_serie_de_anuales` · `test_batman_nunca_envia_superman_batman` · `test_si_falla_el_seguro_no_se_envia_uno_dudoso` |
| R3, sagas | `test_deseo_de_saga_acepta_el_numero_con_ceros` · `test_deseo_de_saga_usa_los_alias_de_su_serie` · `test_deseo_de_anual_nunca_se_envia_solo` |
| R3, a mano | `test_buscar_ahora_ensena_las_dudosas` · `test_la_persona_puede_enviar_una_dudosa` |
| R4 | `test_motivo_necesita_que_elijas` · `test_motivo_otro_nombre_de_serie` · `test_orden_de_los_motivos` · `test_causa_y_accion_de_los_motivos_nuevos` |

Se adaptan `test_ac09_…` (D1) y, si cuentan sesiones, las de `test_notifier.py`. Las demás de C6, D8, T-62 y SCR4
deben seguir en verde sin tocarlas; si alguna choca, se para y se consulta.

## Comprobación tras desplegar

En la Pi, solo lectura: cuántos deseos no se han buscado nunca, antes y 48 h después, y cuántos en
«Descargando…» tienen ya su archivo en la biblioteca.


## Addendum BL-CAD1 (2026-12-29)

La espera fija de 6 h se sustituye por una cadencia según la antigüedad del deseo: 6 h los dos
primeros días, diaria hasta dos semanas y semanal después. El backoff de un fallo de envío y el
resto de reglas de turno no cambian. Deseados enseña último paso, próximo intento y cupo.

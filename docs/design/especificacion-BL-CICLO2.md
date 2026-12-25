# Especificación BL-CICLO2: lo que descarga Transmission llega a la biblioteca

**Estado:** aprobada por el PO el 2026-12-25, con D1, D2 y D3 como se recomendaban. Referencia: `main` en `70c50042`.
Sale del recuento de [BL-CICLO1](especificacion-BL-CICLO1.md) y va **antes** de
[BL-QUIERO1](especificacion-BL-QUIERO1.md), que envía por el mismo camino.

## Historia

Como coleccionista, quiero que lo que ZascArr manda descargar acabe en mi biblioteca, para no tener que ir a buscarlo a
la carpeta temporal de Transmission.

## Problema

Visto en la Pi el 2026-12-25 (solo lectura; Transmission 4.1.0-beta.2):

- *Absolute Wonder Woman* 19 se descargó entero el día 23 en 9 minutos y sigue en la carpeta temporal. Error de
  Transmission: «Couldn't move '/media/Descargas/torrents/temp' to '/media/downloads/comics': Permission denied».
- *Swamp Thing Annual* 3 está entero desde el 28 de noviembre, también en la temporal y con el mismo destino. No
  muestra error; se supone la misma causa.
- Deseados dice «Completado, pendiente de importar» en los dos, y así seguiría siempre.

**Causa.** La misma carpeta tiene dos nombres, y a Transmission se le da el que no conoce:

| Quién | Cómo la llama |
|---|---|
| ZascArr, dentro del contenedor | `/media/downloads/comics` |
| Transmission, en la Pi | `/media/Descargas/torrents/completos/comics` |

- `transmission_download_dir` nace como `/media/downloads/comics` (`config.py`), una ruta del contenedor, y
  `add_torrent` la envía tal cual. Pero su campo en Ajustes pide «la ruta tal como la ve Transmission en la Pi (no la
  del contenedor)»: el valor de fábrica incumple lo que dice la pantalla.
- La red de seguridad del 2026-11-16 (reintentar sin carpeta si Transmission rechaza la ruta) no salta: esta versión
  **acepta** el envío y falla al terminar.
- «Probar conexión» avisa si las dos carpetas son distintas, pero hay que pulsarlo, y también avisa cuando está bien
  (una subcarpeta de la de Transmission).

## R1. A qué carpeta se envía

1. Si la carpeta configurada está dentro de `downloads_path` y se conoce `host_downloads_dir`, se cambia un prefijo por
   el otro: `/media/downloads/comics` pasa a `/media/Descargas/torrents/completos/comics`. Por carpetas enteras, no
   por texto: `/media/downloads2` no se traduce. Si una de las dos carpetas contiene a la otra, manda la más concreta: una
   ruta que ya es de la Pi no se traduce dos veces.
2. Cualquier otra ruta se usa como está: la escribió la persona, tal como la ve Transmission.
3. Antes de enviar se pregunta a Transmission si la carpeta existe (`free-space`: `size-bytes` negativo significa que
   no). Se prueba la traducida y, si no existe, la configurada: así sigue funcionando un Transmission en otro contenedor
   que use los mismos nombres. Se envía a la primera que exista.
4. Una subcarpeta que falta vale si existe la carpeta de descargas que la contiene (`host_downloads_dir` o
   `downloads_path`): Transmission la crea.
5. Si no existe ninguna, se envía **sin carpeta** y Transmission usa la suya, como ya se decidió el 2026-11-16. Se
   registra `transmission.download_dir_invalido`, sin rutas.
6. Si no se puede preguntar (versión sin `free-space`, respuesta rara o fallo), se envía a la traducida. La pregunta
   nunca impide un envío, y todas juntas tienen 10 s: si se agotan, cuenta como «no se puede preguntar». El reintento actual ante un rechazo se conserva.
7. Vale para todos los envíos, porque pasan por `add_torrent`: el ciclo, «Buscar ahora» y las mejoras.

## R2. Ajustes dice la verdad

1. El campo «Carpeta de descargas (en la Pi)» enseña la ruta traducida. Lo guardado no cambia hasta que la persona guarda.
   La ayuda del campo deja de decir que el envío falla si no existe: Transmission usará la suya (R1.5).
2. «Probar conexión» comprueba la carpeta de verdad, en lugar de compararla con la de Transmission:

| Caso | Texto |
|---|---|
| Existe y ZascArr la ve | «Conexión correcta.» |
| No existe | «Conexión correcta, pero Transmission no encuentra la carpeta «X». Pon una que exista en la Pi, por ejemplo la suya: «Y».» |
| Existe, pero fuera de la carpeta de descargas de ZascArr | «Conexión correcta, pero ZascArr no ve la carpeta «X»: lo que se descargue ahí no llegará a la biblioteca. Usa una que esté dentro de «Z».» |
| No se puede comprobar | El aviso de hoy |

«Existe» sigue R1.3 y R1.4. «Z» es `host_downloads_dir`; si no se conoce, el tercer aviso no sale. Tampoco sale con la
carpeta de aMule, que ZascArr también ve.

## R3. Dentro de ZascArr, la ruta del contenedor

`importer.py`, `paquetes.py`, `paquetes_extraccion.py` y `paquetes_publicacion.py` usan el mismo dato como carpeta propia.
Con una ruta de la Pi, el importador no pierde nada, porque también mira `downloads_path`; pero la publicación de paquetes
se iría a la carpeta de aMule. Los cuatro la traducen a `downloads_path`, nunca a la biblioteca aunque la contenga; si no se puede,
usan `downloads_path` antes que la de aMule.

## R4. Lo que ya se envió mal

El código **no** mueve nada de lo ya enviado. En la Pi se arregla una vez, a mano, tras desplegar y con el «sí» del PO a
la lista exacta:

1. Se pide a Transmission que cambie la ubicación a `/media/Descargas/torrents/completos/comics`, moviendo los datos
   (`torrent-set-location`, el «Mover» de su pantalla). En su código, mueve desde la carpeta actual, también si es la
   temporal; aquí **no se ha probado**. Primero, uno solo: *Absolute Wonder Woman* 19.
2. Hoy son 6 torrents con ese destino: los 5 de Deseados (2 completos y 3 al 0 %) y otro sin terminar que no es de un
   deseo abierto. Ese se identifica antes de tocarlo.
3. El importador los recoge en su ciclo (15 min). Si alguno no se reconoce, queda en «Por revisar».

## Benchmark (§13)

Nivel 1 propuesto: arreglo reversible de un envío que ya existe, sin modelo de datos. El PO puede subirlo. Leído el
código, sin ejecutarlo:

| Idea | Referencia | Resultado |
|---|---|---|
| Traducir la ruta entre el cliente y la aplicación, por prefijo de carpeta | Sonarr `f8e9c8e6` (`RemotePathMappingService`), Kapowarr `c191dda6` (`remote_mapping.py`) | **Adaptar**: aquí la pareja ya se conoce por el instalador; no se pide a la persona |
| Pantalla para declarar parejas de rutas | Las dos | **Descartar**: pide entender contenedores. Escribir la ruta en Ajustes ya cubre el caso raro |
| Sin carpeta configurada, dejar que el cliente use la suya | Sonarr (`TransmissionBase.GetDownloadDirectory`) | **Adoptar** como último recurso (R1.5) |
| Avisar de que la aplicación no ve la carpeta | Sonarr (`RemotePathMappingCheck`) | **Adaptar**: en «Probar conexión», no en el estado general |
| Preguntar al cliente si la carpeta existe antes de enviar | No se ha visto en lo leído | **Construir sobre lo propio** |

## Contrato

- Código: `services/transmission.py` (R1), una función pura de traducción junto a `traducir_a_contenedor`,
  `web/ajustes.py` (R2) y los cuatro módulos de R3.
- **Sin** migración, dependencias, rutas ni ajustes nuevos. El valor de fábrica no cambia.
- Coste: una o dos consultas locales más por envío; hasta cuatro si falta la subcarpeta.
- **Seguridad:** no se envían credenciales nuevas ni se registran rutas o enlaces. Toca `web/ajustes.py`, así que la fusión
  **espera el dictamen de SecOps sobre el SHA final** (CLAUDE.md §5.8).

## Decisiones del PO (2026-12-25)

El PO aprobó las tres recomendaciones.

- **D1. Traducir sola la ruta, sin pedir nada.** La alternativa es solo corregirla en Ajustes de la Pi: se arregla hoy,
  pero cualquier instalación nueva nace con el fallo. *Recomendación:* traducirla.
- **D2. Recuperar a mano lo ya enviado (R4).** La alternativa es que ZascArr recoloque solo sus torrents: más código, y
  actuaría sobre tu Transmission sin que lo pidas. *Recomendación:* a mano, una vez.
- **D3. Cambiar el aviso de «Probar conexión».** *Revisa* el del 2026-11-17, que salta siempre que las carpetas son
  distintas. *Recomendación:* sí; si no, seguiría avisando con la carpeta ya bien puesta.

## Fuera

- **Descargas que no empiezan o se atascan** (tres llevan entre 1 y 32 días al 0 %) y decirlo en Deseados: lote 5 del
  [benchmark «Lo quiero»](benchmark-recorrido-lo-quiero-2026-12-23.md).
- aMule: elige él su carpeta y ZascArr no le envía ninguna.
- Seguir compartiendo tras importar: no cambia; el importador mueve el archivo, como hoy.

## Límites conocidos

- `free-space` dice que la carpeta existe, no que Transmission pueda escribir en ella. Un fallo de permisos seguiría
  viéndose solo en Transmission.
- Si no existe ninguna carpeta y la de Transmission está fuera de la de ZascArr, la descarga termina, pero no se importa.
  «Probar conexión» lo avisa.
- La respuesta negativa de `free-space` se ha visto en 4.1.0-beta.2; su documentación no la describe. En otra versión que
  conteste distinto se aplica R1.6.

## Pruebas

En `tests/test_transmission_carpeta.py`, primero en rojo. Transmission, simulado.

| Regla | Prueba |
|---|---|
| R1.1 | `test_la_ruta_del_contenedor_se_envia_como_la_ve_la_pi` · `test_un_prefijo_parecido_no_se_traduce` |
| R1.1, anidadas | `test_traducir_dos_veces_no_cambia_nada` · `test_la_carpeta_de_la_pi_puede_contener_la_del_contenedor` |
| R1.2 | `test_una_ruta_de_la_pi_se_envia_como_esta` · `test_sin_carpeta_del_host_no_se_traduce` |
| R1.3 | `test_si_la_traducida_no_existe_se_usa_la_configurada` |
| R1.4 | `test_una_subcarpeta_que_falta_vale_si_existe_la_de_descargas` |
| R1.5 | `test_si_no_existe_ninguna_se_envia_sin_carpeta` · `test_el_registro_no_lleva_rutas` |
| R1.6 | `test_sin_respuesta_de_free_space_se_envia_igual` (método desconocido, respuesta rara y fallo de red) |
| R1.6, plazo | `test_un_transmission_lento_no_alarga_el_envio` |
| R1.7 | `test_ciclo_buscar_ahora_y_mejoras_usan_la_misma_carpeta` |
| R2.1 | `test_ajustes_ensena_la_ruta_de_la_pi` · `test_ver_ajustes_no_cambia_lo_guardado` |
| R2.1, ayuda | `test_la_ayuda_del_campo_dice_que_pasa_si_no_existe` |
| R2.2 | `test_probar_conexion_dice_que_pasa_con_la_carpeta` (uno por fila) |
| R2.2, límites | `test_probar_conexion_sin_poder_comprobar_da_el_aviso_de_siempre` · `test_sin_carpeta_del_host_no_se_afirma_que_no_se_ve` |
| R3 | `test_publicar_un_paquete_no_se_va_a_la_carpeta_de_amule` · `test_el_importador_mira_la_ruta_del_contenedor` · `test_la_ruta_local_no_pasa_por_la_biblioteca` |

Deben seguir en verde `test_transmission_add.py` y `test_compartidos.py`. La primera simula respuestas en orden y habrá que
añadirle la de `free-space`, sin tocar lo que exige. `test_avisa_si_la_carpeta_no_es_la_de_transmission` sigue igual: ese aviso
queda para cuando no se puede comprobar. Si choca alguna, se para y se consulta.

**En el navegador:** la tarjeta de Transmission a 1280, 375 y 320 px, en los dos temas.

## Comprobación tras desplegar

En la Pi: «Probar conexión» no avisa; *Absolute Wonder Woman* 19 llega a la biblioteca y su deseo se cierra solo; y el
siguiente torrent que envíe el ciclo lleva la carpeta de la Pi.

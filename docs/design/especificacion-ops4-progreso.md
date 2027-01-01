# Especificación — «Actualizar ZascArr» en Estado: revisión de UI/UX y progreso visible (#443)

> **Estado: aprobada por el PO el 2026-12-05** («Sí, apruébala»). Nace de la primera
> actualización real desde la interfaz en la Pi (2026-12-05, dos intentos `hecha`)
> y de la petición del PO: «dale una vuelta seria de UI/UX a cómo queda Estado y
> algo que indique el progreso de la actualización».
>
> Base revisada: `main` en `fe6317e2`. Se recorrió en local la página `/estado`
> con el fichero de estado en cada valor posible (ninguno, `aceptada`, `en_curso`
> en `build` y en `migracion`, `hecha` sin cambios y con cambio, `fallida`,
> `incierta` y `sin_noticias`), a 1440 px y a 375 px. También se miró la página de
> resultado tras pulsar.

## 1. Revisión: lo que ve hoy el coleccionista

| ID | Gravedad | Hallazgo | Evidencia |
|---|---|---|---|
| UX-1 | Alta | **Durante una actualización normal el formulario sigue activo y el aviso alarma.** Con el estado `en_curso` aparecen a la vez el botón «Actualizar ZascArr», listo para otra pulsación, y un aviso ámbar que dice «Última noticia de la actualización, …: reconstruyendo la imagen. No confirma que el trabajo siga vivo; si tarda, revisa el equipo donde corre ZascArr». El caso normal se lee como un problema y la página invita a pulsar otra vez. | `estado.html`, bloque `#actualizacion`; `web/estado.py::_texto_actualizacion` |
| UX-2 | Alta | **El bloque no se refresca, aunque la página diga que sí.** El subtítulo promete «Se actualiza sola cada 10 segundos», pero solo se refrescan los semáforos y el aviso de versión, que van por JavaScript. El estado de la actualización se pinta una vez en el servidor y se queda fijo hasta recargar a mano. | `estado.html`: `poll()` y `pollVersion()` no tocan `#actualizacion` |
| UX-3 | Alta | **El reinicio, que es parte normal de la actualización, parece una avería.** En la fase `arranque`, `update.sh` recrea el contenedor de la app. Durante esos segundos `/api/health` no contesta y el resumen pasa a «ZascArr no responde». Si se recarga, la página da un error del navegador. | `update.sh` paso «Reiniciando ZascArr»; `SUMMARY_META.unreachable` |
| UX-4 | Alta | **Tras pulsar, el coleccionista se queda en una página muerta.** La respuesta es otra página con «Solicitud aceptada…» y «La actualización está en curso.». Ese texto es una foto del momento (deuda H-2): no avanza ni dice cuándo ha terminado. Para saberlo hay que volver a Estado y recargar. La captura del PO del 2026-12-05 muestra esa página varios segundos después de que la actualización hubiera terminado. | `actualizacion_resultado.html`; captura del PO |
| UX-5 | Media | **Los textos de resultado hablan como el código.** Ejemplo: «Última actualización terminada el 05/12/2026 11:07: de fe6317e a fe6317e.». Los SHA son códigos internos (§6, U21), y «de X a X» no dice que **ya estaba al día**. | `_texto_actualizacion` |
| UX-6 | Media | **El formulario se ofrece aunque no haya nada que instalar.** «Versión de ZascArr» y «Actualizar ZascArr» cuentan una sola historia en dos secciones. Con «Tienes la versión más reciente», el formulario sigue abierto y sin matiz. La actualización del 05/12 no cambió nada, pero rehízo la imagen y reinició la app dos veces. | `estado.html`, `_aviso_version.html` |
| UX-7 | Media | **La acción más delicada va antes que el diagnóstico.** Estado sirve para ver si todo va bien, pero lo primero que aparece es un formulario de contraseña y la confirmación «modificará el código y la base de datos». El resumen «Todo bien / Atención» queda debajo. | orden de secciones en `estado.html` |
| UX-8 | Media | **El formulario está apretado en una fila.** A 1440 px, etiqueta, campo, casilla y botón van en una sola línea. A 375 px, la frase de la casilla se parte alrededor del botón, y la casilla con la confirmación de efectos queda pegada al botón que los provoca. | captura a 375 px |
| UX-9 | Media | **«Revisa el equipo» aparece hasta cuando no pasó nada.** El caso «fallida: el equipo estaba ocupado con otra operación» (código 75) significa que no se tocó nada y se puede reintentar. Aun así dice «Revisa el equipo donde corre ZascArr antes de actuar», como si fuera un incierto. | `_texto_actualizacion`, rama `FALLIDA` |
| UX-10 | Baja | **Ningún texto dice cuánto tarda ni qué es lo lento.** En la Pi, sin cambios, son unos 15 s; con imagen nueva serán varios minutos, casi todos en `build`. Nada lo anticipa, y ver «reconstruyendo la imagen» quieto durante minutos se interpreta como un cuelgue. | evidencia VM: `build` 39 s de 52 s en total |

Qué funciona y se conserva:
- la contraseña y la casilla obligatorias;
- los textos cerrados, sin `id` ni rutas;
- un «incierto» nunca se presenta como éxito;
- el aviso de «Ya hay una actualización en marcha» (H-3);
- los tres textos de `operacion_en_curso`.

## 2. Propuesta

### 2.1 Una sola sección «Versión y actualización»

| ID | Regla |
|---|---|
| P-1 | `#version` y `#actualizacion` pasan a ser **un solo bloque visual** (`.bloque-version`) bajo el título «Versión de ZascArr», que va **después** del resumen de semáforos (UX-7). Se conservan como dos `section`, la segunda con subtítulo `h3` «Actualizar ZascArr». Así las pruebas de la puerta de #443 A siguen comprobando que el aviso de versión no lleva acciones. |
| P-2 | Con `aviso_version == "disponible"`: el aviso dice «Hay una versión nueva de ZascArr.» y debajo va el formulario abierto. Su botón dice «Actualizar a la versión nueva». |
| P-3 | Con `actualizada`, `comprobando` o `desconocida`: el formulario va plegado en `<details>`, con el resumen «Actualizar de todos modos» y una línea dentro: «No hay nada nuevo que instalar: se rehará y reiniciará ZascArr igualmente.» (UX-6). |
| P-4 | El formulario va apilado: el campo de contraseña de ancho completo (máx. 24 rem), la casilla en su propia línea y el botón debajo, separado de la casilla (UX-8). El botón **no** es `.primary`: en Estado la tarea principal no es actualizar. |
| P-5 | Con un intento `aceptada` o `en_curso` (sin `sin_noticias`) **no se pinta el formulario**: en su lugar va el panel de progreso (§2.2). Es la defensa visual contra la segunda pulsación; la del servidor (`operacion_en_curso`) no cambia. |

### 2.2 Panel de progreso

| ID | Regla |
|---|---|
| PR-1 | **Fuente única**: el fichero de estado durable que ya escribe el host (`actualizar-status.json`, esquema v2), leído con `leer_ultimo_intento`. No hay canal nuevo, ni permiso nuevo, ni estado en la memoria de la app, que se reinicia a mitad de la actualización. |
| PR-2 | **Pasos**, de la fase del fichero a un texto llano (el orden es el de `update.sh`). `aceptada`/`reservada`/`preparacion` → «Preparando»; `copia` → «Copia de seguridad»; `git` → «Descargando la versión»; `build` → «Preparando la versión nueva»; `migracion` → «Actualizando la base de datos»; `arranque` → «Reiniciando ZascArr»; `fin` → «Listo». Se pintan como lista ordenada (`<ol>`): los pasos hechos con ✓, el actual resaltado y los pendientes en gris. **Sin porcentaje ni barra:** no conocemos la duración y una barra inventada mentiría. |
| PR-3 | **Tiempo**: «Empezó a las HH:MM · lleva N min». Junto al paso `build`, una nota fija: «Es el paso más largo: en una Pi puede tardar varios minutos.» (UX-10). |
| PR-4 | **Refresco**: un fragmento `GET /ui/actualizar/progreso` (HTML, `Cache-Control: no-store`, misma autenticación que `/estado`). Mientras el intento esté `aceptada`/`en_curso`, el fragmento lleva su propio `hx-get` con `hx-trigger="every 3s"` y `hx-swap="outerHTML"`. En estado terminal se devuelve **sin** disparador, y el sondeo se detiene solo. El disparador no lleva filtro entre corchetes (`every 3s[...]`), que en htmx 4 sondea sin pausa. La ruta entra en `RUTAS_FRAGMENTO_SILENCIOSO` (`services/auth.py`), como los contadores del menú: sin sesión o con la app en arranque degradado responde `204` vacío, que htmx no pinta. Sigue exigiendo sesión y no es ruta de diagnóstico. Así nunca aparece la página de acceso o un 503 dentro del panel tras el reinicio. |
| PR-5 | **Reinicio** (UX-3): si una petición del sondeo falla (`htmx:error`, o una respuesta 4xx/5xx que htmx 4 pintaría: se cancela en `htmx:before:swap`) y el último paso pintado era `migracion` o `arranque`, el panel muestra «ZascArr se está reiniciando. Esta página volverá sola en unos segundos.» y sigue reintentando cada 3 s. No aparece ningún error. Mientras haya un intento activo, el resumen de semáforos dice «Actualizando…» en gris, no «ZascArr no responde». |
| PR-6 | **Fin**. Con `hecha` y `success:exited:0`: si `head0 == sha_actual`, «Ya tenías la versión más reciente. Se ha revisado y reiniciado ZascArr el DD/MM/AAAA a las HH:MM.»; si son distintos, «ZascArr se ha actualizado a la versión más reciente el DD/MM/AAAA a las HH:MM.». Cuando el panel llega a este estado por el sondeo (no al cargar Estado más tarde), va debajo un botón «Recargar la página» (`.primary`) para ver la interfaz nueva. Los SHA van solo en `<details>` «Detalle técnico» (UX-5). *Desde BL-UX32 (2026-12-25), pasadas 24 horas deja el verde y dice solo la fecha.* |
| PR-7 | **Fallos**. `fallida` con código 75: «No se ha actualizado: el equipo estaba ocupado con otra tarea, como una copia de seguridad. No se ha tocado nada; puedes volver a intentarlo cuando termine.», sin «revisa el equipo» (UX-9). El resto de `fallida`, `incierta` y `sin_noticias` conservan los textos actuales, que no invitan a reintentar. |
| PR-8 | **Después de pulsar** (UX-4). Con `ACEPTADA`, `POST /ui/actualizar` responde con **303 a `/estado#actualizacion`**, y la persona ve el panel de progreso en su sitio. El resto de resultados (`rechazada`, `incierta`, `respuesta_invalida`, `operacion_en_curso`…) sigue en la página de resultado con sus textos actuales. Esto cierra la deuda H-2 del botón visible tras pulsar. |
| PR-8b | **Doble pulsación** (#1420 punto 3, 2027-01-01). Si la respuesta es `operacion_en_curso` y el último intento está `aceptada` o `en_curso`, el resultado es el mismo **303 a `/estado#actualizacion`** que en PR-8. Un doble clic envía dos peticiones y el navegador enseña la respuesta de la segunda: antes era un aviso rojo que tapaba el progreso de una actualización que iba bien. Sustituye solo el caso a) de OC-2 (`especificacion-ops4-h3-h4.md`); el de «sin noticias» y el de «otra tarea» conservan su página y su texto. No se desactiva el botón con JavaScript: la ADR 0033 §4 pide no ampliar los scripts de Estado, y quien impide la segunda actualización es el servidor. |
| PR-9 | **Accesibilidad**. El panel es `role="status"` y `aria-live="polite"`, pero solo se anuncia el **cambio de paso**, no cada sondeo: el nodo vivo no se reescribe si el texto no cambia, el mismo patrón que `pollVersion`. Con `prefers-reduced-motion` no hay animación. Los textos son de 14 px como mínimo. |
| PR-10 | **Seguridad**. El fragmento es de solo lectura y nunca pinta `id`, `unidad`, rutas, códigos ni salida de comandos; los SHA, solo en el detalle plegado. La lectura del fichero va en `asyncio.to_thread`, y un error de lectura pinta «No se puede comprobar el estado de la última actualización.» sin tumbar la página. El sondeo existe solo mientras la página está abierta y el intento sigue activo. No cambia el protocolo v4, ni el auxiliar, ni los permisos del host. |

### 2.3 Fuera de alcance

- **El chip global de tareas** («1 tarea», `services/tareas.py`): vive en la memoria de la app y se pierde en el reinicio. Integrarlo es otra historia, si hace falta.
- **Notificar cuando termina** con la pestaña cerrada.
- **Un porcentaje o una estimación de duración:** no hay datos fiables hasta medir varias actualizaciones reales en la Pi.
- **Cambios en `update.sh` o en las fases:** las fases actuales bastan.

## 3. Pruebas (una por criterio)

| ID | Prueba |
|---|---|
| P-1 | `test_estado_version_y_actualizacion_en_una_seccion_tras_el_resumen` |
| P-2, P-3 | `test_formulario_abierto_solo_con_version_nueva`, `test_formulario_plegado_si_ya_esta_al_dia` |
| P-5 | `test_sin_formulario_con_intento_activo` (aceptada, en_curso) y `test_formulario_vuelve_con_sin_noticias` |
| PR-2 | `test_progreso_pinta_pasos_hechos_actual_y_pendientes` (una fase por caso, parametrizada) |
| PR-3 | `test_progreso_dice_cuando_empezo_y_avisa_del_build` |
| PR-4 | `test_fragmento_activo_lleva_disparador_sin_filtro`, `test_fragmento_terminal_sin_disparador`, `test_fragmento_no_store_y_autenticado` |
| PR-5 | `test_reinicio_no_pinta_no_responde` (script real con Node, como `test_estado_copia_fallida.py`) |
| PR-6 | `test_hecha_sin_cambios_dice_que_ya_estaba_al_dia`, `test_hecha_con_cambios_sin_sha_visible` |
| PR-7 | `test_fallida_75_invita_a_reintentar_sin_alarma`, `test_incierta_y_sin_noticias_conservan_texto` |
| PR-8 | `test_aceptada_redirige_303_a_estado`, `test_otros_resultados_siguen_en_pagina_de_resultado` |
| PR-8b | `test_doble_pulsacion_lleva_al_progreso` (aceptada, en_curso) |
| PR-9 | `test_progreso_role_status_y_no_reescribe_sin_cambio` |
| PR-10 | `test_fragmento_sin_id_unidad_rutas_ni_codigos`, `test_error_de_lectura_no_tumba_el_fragmento` |

Además, recorrido en el navegador con el fichero de estado simulado a 1440 y a
375 px; y la siguiente actualización real en la Pi con `main` por delante, que
debe enseñar `build` y el reinicio.

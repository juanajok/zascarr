# Especificación — mensaje con una operación en curso (H-3) y auxiliares tras el rollback (H-4) (#443)

> **Estado: aprobada por el PO para implementar el 2026-12-04** («Sí, corrígelos»),
> sobre los hallazgos de la [evidencia en VM](ops4-evidencia-vm-dod-2026-12-04.md)
> y el dictamen SecOps de la PR #1413, que recomienda corregir ambos antes de
> habilitar. No habilita OPS4 ni cambia el protocolo v4.

## 1. H-3: «Hay otra comprobación en curso» con una reserva colgada

Hoy el resultado `OCUPADA` mezcla dos causas con un mismo texto, «Hay otra
comprobación en curso; espera un momento.»:

- la app está comprobando otra contraseña a la vez (`ResultadoAutorizacion.OCUPADA`);
- el equipo responde `rechazada / operacion_en_curso` (`CodigoTransporteV4.OCUPADA`):
  hay una reserva activa o el cerrojo de operaciones está tomado.

En el segundo caso, si la reserva quedó colgada (corte de luz), esperar no lo
resuelve y el texto contradice CLAUDE.md §6 (causa → acción).

| ID | Regla |
|---|---|
| OC-1 | `solicitar_actualizacion_v4` traduce `CodigoTransporteV4.OCUPADA` a un resultado nuevo, `ResultadoSolicitudV4.OPERACION_EN_CURSO`, con el `id` de la petición. El `OCUPADA` de la preparación (otra comprobación de contraseña) no cambia. El protocolo v4 y los códigos del equipo no cambian. |
| OC-2 | Con `OPERACION_EN_CURSO`, `POST /ui/actualizar` lee el último intento con `leer_ultimo_intento` (`asyncio.to_thread`; un fallo de lectura no tumba la respuesta) y responde 200, tipo `warn`, con **uno** de estos textos cerrados. `{fecha}` es `inicio_epoch` del intento en `dd/mm/aaaa hh:mm`: |
| | a) Intento `aceptada` o `en_curso` sin `sin_noticias`: «Ya hay una actualización en marcha desde el {fecha}; no vuelvas a pulsar. Si el equipo se apagó mientras tanto, no terminará sola: revisa el equipo donde corre ZascArr.» |
| | b) Intento `incierta` con `sin_noticias`: «Hay una actualización anterior sin cerrar desde el {fecha}. No vuelvas a intentarlo: revisa el equipo donde corre ZascArr antes de actuar.» |
| | c) Cualquier otro caso (intento terminal, ausente, ilegible o error): «El equipo está haciendo otra tarea de mantenimiento, como una copia de seguridad. Prueba de nuevo cuando termine.» |
| OC-3 | Ningún texto de OC-2 lleva `id`, rutas, códigos internos ni salida de comandos, y ninguno dice «espera un momento». La respuesta no lleva la línea de estado (`estado_texto`). |
| OC-4 | El `OCUPADA` de la preparación conserva su texto: «Hay otra comprobación en curso; espera un momento.» |

> **Enmienda (2027-01-01, #1420):** con una actualización viva, el caso a) ya no pinta su texto: responde 303 al panel
> de progreso. Ver PR-8b en `especificacion-ops4-progreso.md`. Los casos b) y c) no cambian.

## 2. H-4: `rollback.sh` no realinea los auxiliares

| ID | Regla |
|---|---|
| RB-1 | Cuando el healthcheck del rollback pasa, `rollback.sh` ejecuta, desde el checkout ya restaurado (`${REPO_DIR}/scripts`), `instalar_ops.sh --refrescar` y después `instalar_actualizacion_ops4.sh --refrescar`, en el mismo orden que los pasos 9 y 10 de `update.sh`. Cada uno lleva `|| warn` con un texto que dice qué ejecutar a mano y que el rollback sigue válido: **un fallo no aborta el rollback**. Si el commit restaurado es anterior a `--refrescar`, el script sale con error y solo se avisa. Heredan el cerrojo de operaciones que `rollback.sh` ya tiene tomado. Con `--dry-run` no se ejecutan (el plan termina antes). |

## 3. Pruebas

| ID | Prueba |
|---|---|
| OC-1 | `test_transporte_ocupada_es_operacion_en_curso`, `test_preparacion_ocupada_sigue_siendo_ocupada` (`tests/test_ops4_solicitud_v4.py`) |
| OC-2 a) | `test_doble_pulsacion_lleva_al_progreso` (`tests/test_ops4_ui_actualizacion.py`) |
| OC-2 b) | `test_operacion_en_curso_sin_noticias` |
| OC-2 c), OC-3 | `test_operacion_en_curso_sin_actualizacion_activa` (intento terminal y fichero ausente) |
| OC-4 | `test_ocupada_no_se_convierte_en_incierta_por_leer_estado` (la que ya existe) |
| RB-1 | `test_rollback_refresca_los_auxiliares_tras_el_healthcheck` (`tests/test_rollback_script.py`) |

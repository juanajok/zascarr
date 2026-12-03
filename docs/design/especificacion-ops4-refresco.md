# Especificación — refresco de OPS4 desde `update.sh` (#443)

> **Estado: propuesta para aprobación del PO y revisión de SecOps.** Implementa el
> [ADR 0029](../adr/0029-ops4-se-refresca-con-update.md). Sigue el precedente de
> BL-OPS1 FR-27 (`instalar_ops.sh --refrescar`). No habilita OPS4.

## 1. `instalar_actualizacion_ops4.sh --refrescar`

| ID | Regla |
|---|---|
| RF-1 | **No instalado** (no existe el auxiliar en su destino): escribe una línea informativa («Puedes activar la actualización desde la interfaz: sudo bash scripts/instalar_actualizacion_ops4.sh») y sale con 0. No crea directorios, no escribe ficheros y no llama a `systemctl`. |
| RF-2 | **Instalado:** para cada artefacto (auxiliar, entrada, finalizador, reconciliador, módulos, cuatro unidades renderizadas y el `tmpfiles`), copia **solo si su contenido difiere** del instalado. El resto no se toca (mismo inodo). |
| RF-3 | **Sin guarda de unidades vivas:** puede ejecutarse mientras corre el propio trabajo de actualización. La exclusión la da el cerrojo de operaciones que ya tiene `update.sh`. |
| RF-4 | No crea ni cambia la clave, no crea directorios de datos, no habilita ni arranca el socket. |
| RF-5 | **Si algo cambió:** `systemctl daemon-reload` y `systemctl try-restart zascarr-actualizar.socket` (reinicia solo si ya estaba activo). Mensaje «OPS4 actualizado». **Si nada cambió:** «Sin cambios», sin llamar a `systemctl`. |
| RF-6 | `--refrescar` no se combina con `--quitar`, `--activar`, `--borrar-clave` ni `--dry-run`: código 2. |

## 2. `update.sh`

| ID | Regla |
|---|---|
| UP-1 | Tras el refresco de OPS1 (paso 9), un paso 10 ejecuta `bash "${SCRIPT_DIR}/instalar_actualizacion_ops4.sh" --refrescar`. Si falla, `warn` («No se pudo refrescar la actualización desde la interfaz (la actualización sigue válida).») y la actualización termina igualmente. |

## 3. Pruebas

| ID | Prueba |
|---|---|
| RF-1 | `test_refrescar_sin_instalar_solo_informa` |
| RF-2 | `test_refrescar_copia_solo_lo_que_cambia` |
| RF-3 | `test_refrescar_no_se_detiene_con_unidad_viva` |
| RF-4 | `test_refrescar_no_toca_clave_ni_activa` |
| RF-5 | `test_refrescar_recarga_y_reinicia_solo_si_cambia` |
| RF-6 | `test_refrescar_no_se_combina` |
| UP-1 | `test_update_refresca_ops4_sin_tumbar_la_actualizacion` |

Todas con destinos temporales (`ZASCARR_PRUEBAS=1`) y un `systemctl` falso que
registra las llamadas; no tocan systemd ni la Pi.

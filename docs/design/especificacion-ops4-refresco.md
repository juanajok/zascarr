# Especificación — refresco de OPS4 desde `update.sh` (#443)

> **Estado: propuesta para aprobación del PO y revisión de SecOps.** Implementa el
> [ADR 0030](../adr/0030-ops4-se-refresca-con-update.md). Sigue el precedente de
> BL-OPS1 FR-27 (`instalar_ops.sh --refrescar`). No habilita OPS4.

## 1. `instalar_actualizacion_ops4.sh --refrescar`

| ID | Regla |
|---|---|
| RF-1 | **No instalado** (no existe el auxiliar en su destino): escribe una línea informativa («Puedes activar la actualización desde la interfaz: sudo bash scripts/instalar_actualizacion_ops4.sh») y sale con 0. No crea directorios, no escribe ficheros y no llama a `systemctl`. |
| RF-2 | **Instalado:** para cada artefacto (auxiliar, entrada, finalizador, reconciliador, módulos, cuatro unidades renderizadas y el `tmpfiles`), copia **solo si su contenido difiere** del instalado. El resto no se toca (mismo inodo). |
| RF-3 | **Sin guarda de unidades vivas:** puede ejecutarse mientras corre el propio trabajo de actualización. La exclusión la da el cerrojo de operaciones que ya tiene `update.sh`. |
| RF-4 | No crea ni cambia la clave, no crea directorios de datos, no habilita ni arranca el socket. |
| RF-5 | **Sincronizar systemd solo cuando hace falta** (revisado el 2026-12-04): `systemctl daemon-reload` y `systemctl try-restart zascarr-actualizar.socket` (reinicia solo si ya estaba activo) se ejecutan si en esta pasada se sustituyó algún fichero **o** si quedó pendiente una sincronización de una pasada anterior. Lo pendiente se recuerda con la marca `${DEST_LIB}/ops4-sincronizacion-pendiente`: se crea después de la preparación (RF-7) y **antes** de sustituir el primer fichero, y solo se borra cuando las dos llamadas a `systemctl` terminan bien. Si la marca no se puede crear, sale con **código 1** («No se refresca nada: …») sin sustituir nada. Si falla una llamada a `systemctl`, sale con código 1 y la marca se queda; la siguiente pasada repite las dos. Sin cambios y sin marca: «Sin cambios…», sin llamar a `systemctl` (un `update.sh` normal no reinicia el socket). Sin cambios con marca: «Sin cambios en los ficheros; se completó la recarga de systemd pendiente.». Con `--sin-systemd` la marca se queda. **Si la marca es un enlace simbólico** (nota N1 de SecOps sobre `5d3dcee4`), sale con código 1 («No se refresca nada: …») sin sustituir nada ni llamar a `systemctl`. |
| RF-6 | `--refrescar` no se combina con `--quitar`, `--activar`, `--borrar-clave` ni `--dry-run`: código 2. |
| RF-7 | **Preparación previa** (dictamen SecOps `d31a4c39`, H1/C1): antes de sustituir nada, cada origen debe ser un fichero regular y se renderiza en un directorio temporal. Si falta alguno, no es regular o queda un marcador `@…@`, sale con **código 1** («No se refresca nada: …»), sin escribir en ningún destino y sin llamar a `systemctl`. |
| RF-8 | **Sustitución atómica** (H3): cada destino que difiere se escribe en un temporal del mismo directorio, con su modo, y se renombra encima (`mv -f`). No se usa `install`, que borra y recrea el destino y deja una ventana sin fichero. No quedan temporales en los destinos. |
| RF-10 | **Fallo al escribir un destino** (dictamen SecOps `de9f72d1`, H5/C3; p. ej. disco lleno tras `docker build`): cada paso de la sustitución (`mktemp`, copia, comprobación de que el temporal es idéntico al preparado, `chmod`, `mv`) se comprueba de forma explícita, porque dentro de un `if` `set -e` no actúa. Si falla uno: se borra el temporal, ese destino no se toca, **no se sigue con los demás**, no se llama a `systemctl` y se sale con **código 1** («El refresco se detuvo: no se pudo escribir …»). Los destinos ya sustituidos antes del fallo quedan con la versión nueva; la siguiente ejecución completa el resto. |
| RF-9 | **Cerrojo** (H4): `--refrescar` no toma el cerrojo de operaciones; lo hereda de `update.sh`. Ejecutado a mano, la persona responde de que no haya operaciones en curso (se dice en la ayuda del script). |

## 2. Retirada con el socket activo (`--quitar`)

| ID | Regla |
|---|---|
| RT-1 | Si de OPS4 solo está activo el socket (`zascarr-actualizar.socket`), `--quitar` lo para (`systemctl stop`) **antes** de comprobar las demás unidades (así no entra una conexión nueva entre la comprobación y la retirada) y después retira como siempre (`disable --now`, ficheros y `daemon-reload`). Código 0. También borra la marca de RF-5. |
| RT-2 | Si, con el socket ya parado, queda viva otra unidad de OPS4 (una conexión `zascarr-actualizar@…`, un trabajo `zascarr-actualizar-trabajo@…` o `zascarr-actualizar.service`) o hay trabajos de systemd encolados, no se toca nada: si el socket estaba activo se vuelve a arrancar (`systemctl start`), y se sale con código 1 («Hay una unidad OPS4 viva…»). Si el socket no vuelve a arrancar (nota N2 de SecOps), queda parado (falla cerrado) y se avisa por la salida de error: «No se pudo volver a arrancar el socket de OPS4: queda parado. Arráncalo con: sudo systemctl start zascarr-actualizar.socket». El código sigue siendo 1. |
| RT-3 | La instalación (sin `--quitar`) mantiene la guarda completa: con el socket activo se niega; para actualizar una instalación existente está `--refrescar`. |
| RT-4 | **La retirada no deja el fichero de socket** (hallazgo en la Pi, 2026-12-04): la unidad `zascarr-actualizar.socket` lleva `RemoveOnStop=yes`, así que systemd borra `${OPS_DIR}/actualizar.sock` al pararla. Para las instalaciones anteriores, que lo dejaban, `--quitar` borra ese fichero **solo si es un socket** (`-S`); nunca un fichero normal, un directorio ni un enlace con ese nombre. |

## 3. `update.sh`

| ID | Regla |
|---|---|
| UP-1 | Tras el refresco de OPS1 (paso 9), un paso 10 ejecuta `bash "${SCRIPT_DIR}/instalar_actualizacion_ops4.sh" --refrescar`. Si falla, `warn` («No se pudo refrescar la actualización desde la interfaz (la actualización sigue válida).») y la actualización termina igualmente. |

## 4. Pruebas

| ID | Prueba |
|---|---|
| RF-1 | `test_refrescar_sin_instalar_solo_informa` |
| RF-2 | `test_refrescar_copia_solo_lo_que_cambia` |
| RF-3 | `test_refrescar_no_se_detiene_con_unidad_viva` |
| RF-4 | `test_refrescar_no_toca_clave_ni_activa` |
| RF-5 | `test_refrescar_sincroniza_solo_si_cambia_o_queda_pendiente`, `test_refrescar_reintenta_sincronizacion_systemd`, `test_refrescar_marca_no_creable_no_instala_nada`, `test_refrescar_marca_enlace_no_instala_nada` |
| RT-1 | `test_quitar_con_solo_el_socket_activo_lo_para_y_retira` |
| RT-2 | `test_quitar_con_otra_unidad_viva_no_toca_nada_y_rearranca_el_socket`, `test_quitar_avisa_si_el_socket_no_rearranca` |
| RT-3 | `test_no_instala_con_unidad_o_job_ops4_vivo` (sin cambios) |
| RT-4 | `test_unidad_socket_borra_el_fichero_al_parar`, `test_quitar_borra_el_fichero_de_socket`, `test_quitar_no_borra_lo_que_no_es_un_socket` |
| RF-6 | `test_refrescar_no_se_combina` |
| UP-1 | `test_update_refresca_ops4_sin_tumbar_la_actualizacion` |
| RF-7 | `test_refrescar_origen_ausente_no_instala_nada`, `test_refrescar_marcador_sin_sustituir_no_instala_nada` |
| RF-8 | `test_refrescar_sustituye_con_rename_sin_install`, `test_refrescar_no_deja_temporales` |
| RF-9 | `test_ayuda_avisa_del_cerrojo` |
| RF-10 | `test_refrescar_fallo_de_escritura_no_instala_vacio` |
| ADR | `test_numeros_de_adr_unicos` (H2/C2: dos ADR no comparten número) |

Todas con destinos temporales (`ZASCARR_PRUEBAS=1`) y un `systemctl` falso que
registra las llamadas; no tocan systemd ni la Pi.

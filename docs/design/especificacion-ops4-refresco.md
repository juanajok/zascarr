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
| RF-5 | Tras preparar y comprobar los archivos, incluso si ya coinciden, ejecutar `systemctl daemon-reload` y `systemctl try-restart zascarr-actualizar.socket` (reinicia solo si ya estaba activo). Un fallo devuelve error; el siguiente intento repite ambas operaciones. |
| RF-6 | `--refrescar` no se combina con `--quitar`, `--activar`, `--borrar-clave` ni `--dry-run`: código 2. |
| RF-7 | **Preparación previa** (dictamen SecOps `d31a4c39`, H1/C1): antes de sustituir nada, cada origen debe ser un fichero regular y se renderiza en un directorio temporal. Si falta alguno, no es regular o queda un marcador `@…@`, sale con **código 1** («No se refresca nada: …»), sin escribir en ningún destino y sin llamar a `systemctl`. |
| RF-8 | **Sustitución atómica** (H3): cada destino que difiere se escribe en un temporal del mismo directorio, con su modo, y se renombra encima (`mv -f`). No se usa `install`, que borra y recrea el destino y deja una ventana sin fichero. No quedan temporales en los destinos. |
| RF-10 | **Fallo al escribir un destino** (dictamen SecOps `de9f72d1`, H5/C3; p. ej. disco lleno tras `docker build`): cada paso de la sustitución (`mktemp`, copia, comprobación de que el temporal es idéntico al preparado, `chmod`, `mv`) se comprueba de forma explícita, porque dentro de un `if` `set -e` no actúa. Si falla uno: se borra el temporal, ese destino no se toca, **no se sigue con los demás**, no se llama a `systemctl` y se sale con **código 1** («El refresco se detuvo: no se pudo escribir …»). Los destinos ya sustituidos antes del fallo quedan con la versión nueva; la siguiente ejecución completa el resto. |
| RF-9 | **Cerrojo** (H4): `--refrescar` no toma el cerrojo de operaciones; lo hereda de `update.sh`. Ejecutado a mano, la persona responde de que no haya operaciones en curso (se dice en la ayuda del script). |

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
| RF-5 | `test_refrescar_recarga_y_reinicia_aunque_no_cambie`, `test_refrescar_reintenta_sincronizacion_systemd` |
| RF-6 | `test_refrescar_no_se_combina` |
| UP-1 | `test_update_refresca_ops4_sin_tumbar_la_actualizacion` |
| RF-7 | `test_refrescar_origen_ausente_no_instala_nada`, `test_refrescar_marcador_sin_sustituir_no_instala_nada` |
| RF-8 | `test_refrescar_sustituye_con_rename_sin_install`, `test_refrescar_no_deja_temporales` |
| RF-9 | `test_ayuda_avisa_del_cerrojo` |
| RF-10 | `test_refrescar_fallo_de_escritura_no_instala_vacio` |
| ADR | `test_numeros_de_adr_unicos` (H2/C2: dos ADR no comparten número) |

Todas con destinos temporales (`ZASCARR_PRUEBAS=1`) y un `systemctl` falso que
registra las llamadas; no tocan systemd ni la Pi.

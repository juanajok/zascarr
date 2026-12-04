# Evidencia en VM — refresco de OPS4 con systemd real (2026-12-04)

> Máquina virtual desechable (QEMU/KVM, Debian 13 *genericcloud* amd64), con
> systemd 257.13-1~deb13u1, bash 5.2.37 y Python 3.13.5, las mismas versiones
> que la Pi. Se ejecutó como root. Código probado: `main` en `271b95ec` (fusión de
> la PR #1394), copiado con `git archive` a `/opt/zascarr/zascarr`. Cubre los
> NOT RUN de la [evidencia en la Pi](ops4-evidencia-pi-refresco-2026-12-03.md)
> y del dictamen de SecOps, salvo el `update.sh` completo.
> [Especificación](especificacion-ops4-refresco.md).

## Preparación

- Instalación limpia con `instalar_actualizacion_ops4.sh --yes --activar`, con
  el grupo de servicio de GID 1000. El socket queda activo y escuchando en
  `/var/lib/zascarr/ops/actualizar.sock`.
- `docker.service` es ficticio (oneshot): las unidades de trabajo lo exigen
  (`Requires=`). Docker no interviene en estas pruebas.
- «Conexión» quiere decir abrir el socket, enviar un JSON inválido y recibir la
  respuesta del auxiliar (70 bytes).

## Resultados

| ID | Prueba | Resultado |
|---|---|---|
| RF-5 | `--refrescar` sin cambios | **PASS**: «Sin cambios…», código 0; ningún inodo cambia; el socket se reinicia (`try-restart`), sigue activo y acepta conexiones |
| RF-2, RF-8 | Cambian un módulo (`admision_ops4.py`) y una unidad (`zascarr-actualizar@.service`) | **PASS**: «OPS4 actualizado…», código 0; solo cambian esos dos inodos, el contenido es el nuevo y no quedan temporales en los destinos; el socket sigue activo y acepta conexiones |
| RF-5 | `daemon-reload` falla después de copiar la unidad del socket (con un `systemctl` falso delante en `PATH`) | **PASS**: código 1, el fichero ya está copiado y `NeedDaemonReload=yes`. El siguiente `--refrescar` da «Sin cambios», código 0, y `NeedDaemonReload=no` |
| RF-5 | `try-restart` falla | **PASS**: código 1 y el socket no se reinicia; el siguiente `--refrescar` lo reinicia |
| RF-3 | `--refrescar` **dentro** de `zascarr-actualizar-trabajo@prueba.service`, con su sandbox real (`ProtectSystem=strict`, `ReadWritePaths`, capacidades); solo se sustituye `ExecStart` | **PASS**: código 0 dentro de la unidad; `daemon-reload` y `try-restart` funcionan desde el sandbox; se copia la propia unidad del trabajo y el trabajo sigue vivo |
| RF-3 | `--refrescar` desde fuera, con ese trabajo vivo y su unidad cambiada | **PASS**: código 0; el trabajo sigue activo con el mismo PID; el socket acepta conexiones |
| UP-1 | Pasos 9 y 10 de `update.sh`, extraídos tal cual con `set -euo pipefail` y `warn` | **PASS**: sin cambios y con cambios llega a «Actualización completada». Si falta un origen: «No se refresca nada…», luego el aviso «No se pudo refrescar la actualización desde la interfaz (la actualización sigue válida).», y termina con código 0 |
| RF-1 | `--quitar` (con el socket parado) y `--refrescar` | **PASS**: «Puedes activar la actualización desde la interfaz…», código 0; no queda ninguna unidad `zascarr-actualizar*` cargada |

## Observaciones

- Desde `64ba8b72`, `--refrescar` reinicia el socket **en cada** ejecución,
  aunque no haya cambios. Es lo que pide RF-5 y SecOps lo aceptó: el socket es
  `Accept=yes` y el trabajo es otra unidad.
- `--quitar` se niega mientras el socket está activo (guarda de unidades vivas).
  Antes hay que parar el socket. No forma parte de esta historia.

## NOT RUN

- `update.sh` completo (Git, copia de seguridad, `docker compose build` y
  migraciones) con el paso 10 al final.
- Un trabajo real lanzado desde la interfaz con autorización.
- La Pi (arm64): hace falta `sudo` y la autorización del PO.

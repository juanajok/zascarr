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

## Segunda ronda: código de la PR #1402 e instalación real

> El código es `93af6742`: RF-5 revisado (systemd se sincroniza solo con cambios o
> si quedó pendiente) y RT-1/RT-2 (`--quitar` con el socket activo). La misma VM
> tenía 4 GB de RAM y 4 CPU. ZascArr se instaló de verdad con `bootstrap.sh` de
> `main` (`271b95ec`): Docker, Postgres y la imagen. Valores por defecto: solo
> localhost, usuario `media`. Para que los trabajos tuvieran algo que traer, el
> `origin` del checkout apunta a un repositorio local de la VM con commits de
> prueba encima de `main`.

| ID | Prueba | Resultado |
|---|---|---|
| — | Trabajo real **lanzado desde la interfaz**: contraseña de acceso, `OPS4_ACTUALIZACION_HABILITADA=true`, inicio de sesión y `POST /ui/actualizar` | **PASS**: auxiliar → reserva → `zascarr-actualizar-trabajo@<id>` → `update.sh --rama main` completo (copia, Git, imagen, migraciones, arranque). Resultado `success`; estado `hecha / fin / success:exited:0`; desplegado el commit de prueba `de301ffc`; healthcheck 200 |
| RF-3, UP-1 | Paso 10 **dentro** de ese trabajo, con un cambio en `admision_ops4.py` | **PASS**: «OPS4 actualizado…»; el módulo instalado lleva el cambio; el socket se reinicia y sigue activo |
| RT-2 | `--quitar` (código nuevo) con ese trabajo vivo | **PASS**: «Hay una unidad OPS4 viva…», código 1; el socket sigue activo, no se retira nada y el trabajo termina bien |
| RF-5, UP-1 | `update.sh --rama ops4-prueba` completo por consola (U1): rama de la PR sin cambios en ficheros de OPS4 | **PASS**: código 0; «Sin cambios…»; el socket **no** se reinicia; sin marca |
| RF-5, UP-1 | U2: un commit que cambia `zascarr-actualizar@.service` | **PASS**: «OPS4 actualizado…»; el socket se reinicia; la unidad instalada lleva el cambio; `NeedDaemonReload=no`; sin marca |
| RF-5, UP-1 | U3: `update.sh` otra vez, sin nada nuevo | **PASS**: «Sin cambios…»; el socket **no** se reinicia |
| RT-1 | `--quitar` con el socket activo y sin trabajos | **PASS**: código 0; socket inactivo, ficheros retirados, ninguna unidad `zascarr-actualizar*` cargada y sin marca |

## Observaciones

- **Corregido en la PR #1402:** en la primera ronda (`271b95ec`), `--refrescar`
  reiniciaba el socket en cada `update.sh`, aunque no hubiera cambios. Ahora se
  sincroniza solo si hubo cambios o si quedó pendiente un fallo anterior (RF-5
  revisado: marca `ops4-sincronizacion-pendiente`).
- **Corregido en la PR #1402:** `--quitar` se negaba con el socket activo. Ahora
  lo para antes de comprobar y retira; si queda otra unidad viva, lo vuelve a
  arrancar y se niega (RT-1/RT-2).
- **Hallazgo aparte (no es de esta historia):** `bootstrap.sh` no instala `jq`,
  pero `update.sh` lo exige (`scripts/_comun.sh:103`). En una instalación nueva,
  la primera actualización falla con «No encuentro jq». Si se lanza desde la
  interfaz, el trabajo sale con código 1 y el estado queda `incierta`. La Pi lo
  tiene instalado.

## NOT RUN

- La Pi (arm64): hace falta `sudo` y la autorización del PO.

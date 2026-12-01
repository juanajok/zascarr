# OPS4 N3 — prototipo aislado, no desplegable

El auxiliar construye la instancia `zascarr-actualizar-trabajo@<id>.service` a partir del ID validado del protocolo y llama a systemctl con argv, sin shell. La plantilla de trabajo es distinta de `zascarr-actualizar@.service`, que atiende el socket. La entrada exige un argumento de 32 hexadecimales minúsculos y compara ese ID con la reserva antes de marcar la invocación, consultar git o ejecutar la actualización. Las transiciones vuelven a comparar el ID bajo el cerrojo de publicación. El finalizador existente usa la marca de invocación y compara su ID con el estado al publicar.

**No instalar ni activar este prototipo.** El instalador ya copia la plantilla nueva y aborta si hay unidades activas o trabajos OPS4, pero **sigue instalando la unidad antigua** (deprecada e inservible con la entrada nueva) y no demuestra quiescencia de trabajos que arranquen tras la consulta. Mezclar versiones o sustituir unidades con trabajos encolados no es seguro. Falta diseñar y probar una migración fail-closed completa, retirar la unidad antigua y drenar de forma verificable. El auxiliar usa una publicación inicial CAS frente a la instantánea observada; solo coordina a escritores que respetan el cerrojo y no demuestra quiescencia. Las fases también exigen la marca de invocación y ya se llaman desde `update.sh`; falta probarlas con una actualización real. La quiescencia, el ciclo completo de systemd y la revisión de seguridad siguen pendientes. La vigencia temporal tampoco demuestra que un trabajo antiguo haya terminado. El nombre `unidad` del esquema v2 permanece como identificador lógico legado, no como nombre de instancia real; cambiarlo exige coordinar lectores y compatibilidad.

No se ha ejecutado systemctl del host ni una actualización real; la VM aislada usó systemd real con un fixture. No se ha desplegado, habilitado ni publicado el prototipo. Esto no constituye cierre N3.

## Reconciliador manual de reservas activas

En la misma rama local se añadió un prototipo de operador para cerrar una
reserva activa huérfana: comando fijo `zascarr-reconciliar-reserva-ops4`, solo
root, un `--id`, y `--seco` (simula) o `--si` (escribe). Toma el cerrojo de
admisión y el de operaciones —este último se mantiene hasta publicar—, consulta
systemd dos veces sin shell (unidades OPS4 y trabajos OPS4; el socket activo no
bloquea), lee el estado estricto, exige edad >300 s solo a una reserva
`aceptada` (no a `en_curso`, que no la necesita; ver
`deploy/ops/reconciliador_reserva_ops4.py:640-647`) y marcas durables
(`intentos/<id>` vacía, `0600`, root; `inv-...` con el id en `en_curso`),
consume la autorización **antes** del terminal y publica por CAS exacto
`fallida`/`reconciliada` o `incierta`/`reconciliada`, nunca `hecha`. La salida
es un JSON cerrado; códigos `0/64/65/69/70/75/77`, flujo y límites en
[`ops4-n3-reconciliador-reserva.md`](ops4-n3-reconciliador-reserva.md).

La evidencia documentada del reconciliador describe una VM aislada con systemd real sin socket sobre un estado aceptada sintético: se probaron --seco, --si y el rechazo con una unidad OPS4 viva. No demuestra una recuperación operativa, quiescencia futura, una actualización real, Docker/PostgreSQL, rollback ni pruebas en la Pi. La ejecución consta en [Evidencia VM del reconciliador](ops4-n3-reconciliador-reserva.md#L219-L231) (2026-11-26); esa sección conserva una afirmación contradictoria en sus límites (líneas 180-182), pendiente de corrección, que aquí no se resuelve.

## Evidencia VM del prototipo (2026-11-26)

VM Debian 13 aislada, sin NIC, material en CD-ROM, instalador real con
`--sin-systemd` (la guarda de drenaje no se ejecuta), plantilla de trabajo
instalada, socket y systemd reales y un `update.sh` **fixture** que toma el
cerrojo y duerme 3 s. Petición A aceptada; replay y petición B rechazados
como `operacion_en_curso` mientras A estaba activa; estado final A `hecha`
con `success:exited:0`; `B2B_CLIENTE=PASS`. El marcador final de consola se
truncó durante el apagado, así que no se cita como PASS completo.

No se probaron: guarda de drenaje con systemd real, migración desde la unidad
antigua, trabajos ya encolados, actualización real, Docker/PostgreSQL,
recuperación de reservas huérfanas con systemd real ni rollback.

## Evidencia VM de fases B6 (2026-11-26)

VM Debian 13 aislada, instalación `--sin-systemd`, estado `aceptada` con su
marca `inv-…` y finalizador real instalado. Se ejecutaron `preparacion`,
`copia`, `git`, `build`, `migracion` y `arranque` mediante `_fase.sh`; el
estado quedó en `arranque` con `sha_destino` y `sha_actual` de 40 hex. La
consola mostró `fases=PASS arranque`; el marcador final se truncó al apagar.

No se ejecutó `update.sh` completo, ni Docker/PostgreSQL, ni una unidad
systemd; las fases se llamaron de forma controlada. Sigue siendo parcial.

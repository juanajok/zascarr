# OPS4 N3 — prototipo aislado, no desplegable

El auxiliar construye la instancia `zascarr-actualizar-trabajo@<id>.service` a partir del ID validado del protocolo y llama a systemctl con argv, sin shell. La plantilla de trabajo es distinta de `zascarr-actualizar@.service`, que atiende el socket. La entrada exige un argumento de 32 hexadecimales minúsculos y compara ese ID con la reserva antes de marcar la invocación, consultar git o ejecutar la actualización. Las transiciones vuelven a comparar el ID bajo el cerrojo de publicación. El finalizador existente usa la marca de invocación y compara su ID con el estado al publicar.

**No instalar ni activar este prototipo.** El instalador ya copia la plantilla nueva y aborta si hay unidades activas o trabajos OPS4, pero **sigue instalando la unidad antigua** (deprecada e inservible con la entrada nueva) y no demuestra quiescencia de trabajos que arranquen tras la consulta. Mezclar versiones o sustituir unidades con trabajos encolados no es seguro. Falta diseñar y probar una migración fail-closed completa, retirar la unidad antigua y drenar de forma verificable. El auxiliar usa una publicación inicial CAS frente a la instantánea observada; solo coordina a escritores que respetan el cerrojo y no demuestra quiescencia. Las fases también exigen la marca de invocación, pero aún no están conectadas a `update.sh`. La quiescencia, el ciclo completo de systemd y la revisión de seguridad siguen pendientes. La vigencia temporal tampoco demuestra que un trabajo antiguo haya terminado. El nombre `unidad` del esquema v2 permanece como identificador lógico legado, no como nombre de instancia real; cambiarlo exige coordinar lectores y compatibilidad.

No se ha ejecutado systemctl del host, desplegado, habilitado ni publicado el prototipo. Esto no constituye cierre N3.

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
recuperación de reservas huérfanas ni rollback.

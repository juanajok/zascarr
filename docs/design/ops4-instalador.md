# OPS4 — instalador de clave, módulos y unidades

> **Prototipo no aprobado para operar ni desplegar.** No ejecutar el instalador
> en producción ni activar OPS4; la validación histórica no aprueba el diff actual.

[instalar_actualizacion_ops4.sh](../../scripts/instalar_actualizacion_ops4.sh)
provisiona OPS4 **sin habilitar la UI ni activar el socket por defecto**.

## Comportamiento

- Crea `ops/actualizar.key` (32 bytes hex + LF, `0440 root:<grupo>`) solo si
  no existe; no la imprime ni la rota. Si encuentra una clave o enlace previo,
  detiene el bootstrap sin modificarlo; no existe aún un procedimiento aprobado
  para acreditar y reutilizar una clave existente.
- Crea `ops4/consumidos` e `ops4/intentos` en `0700` y copia el auxiliar,
  protocolo, verificador, registro durable, admisión y la entrada de la
  unidad a `/usr/local/lib/zascarr`.
- Sustituye `@ZASCARR_DATA_DIR@`/`@GRUPO@` e instala el socket y las unidades.
  Rechaza rutas no absolutas, no normalizadas o con caracteres fuera de una
  lista conservadora; esto excluye también rutas legítimas con espacios o
  caracteres no ASCII y aún requiere validación del contrato de configuración.
- `--activar` está **bloqueado**, también en simulación; el instalador no
  arranca el socket ni cambia `OPS4_ACTUALIZACION_HABILITADA`. Una instalación
  manual no está aprobada para producción.
- `--sin-systemd` solo se admite en modo explícito de pruebas o en simulación;
  `--dry-run` no escribe.
- `--quitar` con efectos está **desactivado**: no retira unidades ni módulos.
  Tampoco elimina la clave si se combina con `--borrar-clave`. No existe aún
  un procedimiento de retirada aprobado.
- `--solo-migrador` también está desactivado; la migración nueva está bloqueada
  en la CLI hasta acreditar la barrera systemd.

## Pruebas

[test_instalar_ops4.py](../../tests/test_instalar_ops4.py): casos con
directorios temporales y `--sin-systemd`, sin tocar systemd, la Pi ni
producción. Verifican clave/modo, directorios, módulos, unidades, rechazo de
reinstalación sobre una generación existente, simulación y bloqueo de retirada.
Estas pruebas no acreditan un procedimiento de retirada ni activación seguro.

## Validación real en la VM (2026-11-21)

Se ejecutó el instalador en un overlay desechable sin NIC, con 9p de solo
lectura para el repo y una clave precreada conocida. `--yes --activar`
conservó la clave, instaló módulos/unidades, activó el socket y mostró que la
UI seguía deshabilitada por defecto.

- Socket `LISTEN` en `/var/lib/zascarr/ops/actualizar.sock`.
- Clave existente conservada; modo/propietario comprobados.
- Petición v4: `{"resultado":"aceptada","codigo":"aceptada"}`.
- Unidad fija con `update.sh` falso: `Result=success`, `ExecMainStatus=0`,
  `inactive/dead`; marcador escrito.
- Segunda petición: `repetida`.
- QEMU terminó con código 0.

Evidencia privada: `instalador-ops4/run-01`. **No** se ejecutó `update.sh` real,
no se usó la Pi y no se activó la bandera de UI.

## Límites

- El instalador no se ha ejecutado en la Pi. La VM validó archivos, socket,
  auxiliar y unidad con script falso, no el actualizador real.
- No implementa rotación de clave, cuota/retención del registro ni
  configuración de la UI; no enciende `OPS4_ACTUALIZACION_HABILITADA`.
- Un fallo antes o después de publicar la clave puede dejar directorios y, en
  el segundo caso, clave sin los componentes restantes. El siguiente bootstrap
  rechaza esos restos. La limpieza de temporales no es un rollback y no existe
  recuperación aprobada.
- El prechequeo conservador rechaza `zascarr-ops.conf` preexistente, incluso
  cuando pertenece a OPS1. La convivencia con una instalación OPS1 no está
  resuelta; no borrar ni sustituir ese archivo para forzar el bootstrap. El
  instalador OPS1 también puede actualizarlo o retirarlo sin coordinarse con
  OPS4; su ciclo de vida compartido requiere diseño y revisión conjuntos.
- El prechequeo no es atómico ni acredita todos los padres: quedan abiertas las
  carreras y la validación de los directorios de operaciones y copias.
- La unidad de actualización ejecuta `update.sh` real si se activa; instalar
  y activar requieren la revisión SecOps y una ventana autorizada.
- Sin despliegue.

### Diseño pendiente para el recurso tmpfiles compartido

Antes de cambiar ninguno de los dos instaladores, acordar cómo acreditar un
archivo compartido existente sin seguir enlaces, comprobar dueño, modo y bytes,
publicar uno ausente sin reemplazar otro y coordinar su uso y retirada. Una
comprobación por ruta seguida de `systemd-tmpfiles` no elimina carreras frente a
un reemplazo. El contrato debe incluir permisos de padres, revalidación y el
alcance frente a cambios privilegiados concurrentes; no considerar seguros ni
un `cmp` aislado ni una comprobación previa por sí solos.

La matriz debe cubrir ambos órdenes OPS1→OPS4 y OPS4→OPS1, archivo compatible e
incompatible, enlaces, tipos y metadatos inesperados, aparición concurrente,
`--refrescar`, `--quitar`, simulación y ausencia de efectos ante rechazo.
No se han implementado ni aprobado estos cambios.

La reserva B2 está cableada y validada en VM con `update.sh` inofensivo; ver
[`ops4-b2b-reserva.md`](ops4-b2b-reserva.md). Sigue sin autorizar la
habilitación ni el despliegue.

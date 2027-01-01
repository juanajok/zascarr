# Especificación: grupo propio para las claves de mantenimiento (issue #1420, punto 1)

> v1 (2027-01-01). Resuelve la mitigación pendiente de la adenda del ADR 0026.

## Problema

`ops.key` y `actualizar.key` son `0440 root:<grupo del PGID>`. Ese grupo suele ser `media`, compartido con Transmission,
aMule, los *arr, Plex y Kavita. Con OPS4 activo, cualquiera de ellos puede firmar una petición y lanzar `update.sh` como root.

## Decisión

Un grupo `zascarr-ops` **sin miembros** en el equipo es el dueño de la carpeta `ops`, las dos claves, los estados y los dos
sockets. Solo root y el proceso de ZascArr en su contenedor lo tienen. La app conserva el `PGID` para la biblioteca.

La propuesta inicial era `group_add` en Compose. **No sirve:** `docker-entrypoint.sh` arranca la app con `setpriv --init-groups`,
que descarta los grupos que da Docker. Por eso lo resuelve el entrypoint, sin variables ni cambios en Compose.

El cambio lo lanza una persona con un guion aparte. `update.sh` no lo hace solo: rota las claves y reinicia la app, y podría estar
ejecutándose desde la propia actualización que usa esas claves.

## Requisitos

- **GR-1 (la app adopta el grupo).** Al arrancar, SI `/run/zascarr-ops` es una carpeta (no un enlace) de root y su grupo no es root
  ni el `PGID`, el entrypoint DEBERÁ añadir el usuario `zascarr` a un grupo `zascarr-ops` con ese número. Si no puede, avisa y la app
  arranca igual. En otro caso no cambia nada. Repetirlo no da error.
- **GR-2 (los instaladores conservan el grupo).** `instalar_ops.sh` e `instalar_actualizacion_ops4.sh`, también con `--refrescar`,
  DEBERÁN usar `zascarr-ops` SI la carpeta `ops` ya es de ese grupo. `OPS_GROUP`/`OPS4_GROUP` siguen mandando. Sin migrar, todo sigue igual.
- **GR-3 (guion).** `scripts/separar_grupo_ops.sh`, solo root, con `--dry-run` y `--yes`, DEBERÁ, en este orden:
  1. comprobar, sin cambiar nada: hay algo instalado, la app está en marcha y su versión cumple GR-1, y el grupo `zascarr-ops`, si
     existe, no tiene miembros ni es el principal de ninguna cuenta;
  2. tomar el cerrojo de operaciones; si está ocupado, salir con 75;
  3. parar los sockets; si queda una petición o un trabajo vivo, volver a arrancarlos y salir con 1;
  4. crear el grupo, dar la carpeta y los estados al grupo y **crear claves nuevas** (`0440 root:zascarr-ops`, sustitución atómica);
  5. refrescar las unidades con los instaladores;
  6. reiniciar la app, esperar a que esté sana y comprobar que **su proceso** tiene el grupo;
  7. volver a arrancar los sockets que estaban activos, también si algo falla antes.
- **GR-4 (claves).** Las claves anteriores dejan de valer. Ninguna clave nueva es legible por el grupo anterior en ningún momento. NUNCA se imprimen.
- **GR-5 (fallo y repetición).** Ante un fallo termina con código distinto de 0 y dice que se repita. Mientras tanto los botones de
  mantenimiento fallan cerrado. Con todo hecho, repetirlo no rota claves ni reinicia nada.

## Vuelta atrás

`rollback.sh` a una versión anterior a GR-1 devuelve la carpeta y los sockets al `PGID`, pero las claves siguen en `zascarr-ops`:
los botones de copia y actualización quedan no disponibles (falla cerrado). Para recuperarlos: volver a actualizar y **repetir el guion**. La biblioteca y las copias
programadas no dependen de este grupo.

## Riesgo que queda

Quien ejecute código dentro del proceso de ZascArr, root o el grupo `docker` del equipo siguen pudiendo usar las claves.

## Pruebas

| Requisito | Prueba |
|---|---|
| GR-1 | `tests/test_entrypoint_grupo_ops.py` |
| GR-2 | `tests/test_separar_grupo_ops.py`, instaladores |
| GR-3 a GR-5 | `tests/test_separar_grupo_ops.py`, con órdenes falsas |
| Todos | VM con ZascArr instalado: systemd, Docker y permisos reales, con un usuario del grupo `media` que deja de leer las claves |

# Evidencia de VM desechable — OPS4 (2026-12-01)

> Ejecución local en QEMU con emulación TCG (sin KVM), sobre una imagen Debian
> 13 cloud. **No es la Pi ni una VM de producción.** No se activó OPS4.

## Entorno

- Host: x86_64, 8 vCPU, 30 GiB RAM; QEMU `systemd 259`, imagen
  `debian-13-genericcloud-amd64` (3 GiB virtuales, disco 10 GiB).
- VM: `ops4-test`, Debian 13 (trixie), `systemd is-system-running=running`,
  2 GiB RAM, cloud-init con usuario `ops4` y clave SSH temporal.
- Instalación: `scripts/instalar_actualizacion_ops4.sh --yes --sin-systemd`
  con `OPS4_GROUP=root` y `OPS4_DATA_DIR=/var/lib/zascarr`; unidades
  instaladas e **inactivas**, sin socket ni activación.
- Repo fixture: `/srv/zascarr` (git local) con `deploy/` y `scripts/`.

## Resultados ejecutados

| Prueba | Comando | Resultado |
|---|---|---|
| P1 seco | `zascarr-migrar-ops4 --seco` | `codigo=0`, `resultado=seco`, `identidad=831dd7bb…f918`; sin marcador ni registro |
| P2 sin root | mismo comando como `ops4` | `codigo=77`, `motivo=root` |
| P7 migración | `zascarr-migrar-ops4 --si` | `codigo=0`, `resultado=hecho`, `fase=migrada`, `id=faebd592…3508` |
| P3 B1 activo | `actualizar-status.json` en `aceptada` + `--seco` | `codigo=75`, `motivo=b1`; sin marcador ni registro |
| P4 cerrojo ocupado | `flock /run/zascarr-ops.lock` + `--si` | `codigo=75`, `motivo=cerrojo`; sin marcador ni registro |
| P5 árbol sucio | modificar un artefacto tracked + `--si` | `codigo=64`, `motivo=arbol`; después, árbol limpio y reentrada 0 |
| P6 shim alterado | modificar la unidad fija instalada + `--si` | `codigo=70`, `fase=incierta`, `motivo=identidad`; marcador presente |
| B4 recuperación | D3b `--seco`/`--si` y `--archivar` | marcador retirado; registro archivado como `migracion-<id>.json` |
| P8 caída en `cerrando` | `--si` + `kill -9` | `rc=137`, marcador presente, fase `cerrando`; D3b y archivo recuperan |
| P9 caída en `sustituyendo` | `--si` + `kill -9` | `rc=137`, marcador presente, fase `sustituyendo`; D3b y archivo recuperan |
| P10 `fsync` | `strace -e inject=fsync:error=EIO` | `70/incierta`, motivo `cierre`, sin marcador ni registro |
| P11 socket | socket activo + `--seco`/`--si` | `--seco` 0; `--si` `migrada`, socket parado, sin marcador |
| P12 reentrada | `--si` de nuevo | `codigo=0`, `motivo=migrada`; registro con el mismo SHA-256; marcador ausente |

**Repetición con D5 v2 (2026-12-02):** el arnés P1/P7/P12 se ejecutó de
nuevo con la CLI que escribe v2. P7 dejó `version=2`, `esquema_identidad`,
identidad de generación `ad844c62…48d4`; P12 devolvió `0/sin_cambios` sin
tocar el registro ni el marcador. Evidencia: `/root/ops4-evidencia-1796202003`
en la VM. Tampoco se repitieron P2/P5/P8–P11 con esta versión.

En la misma versión se repitieron también P2 (`77/root`), P3 (`75/b1`),
P4 (`75/cerrojo`), P5 (`64/arbol`), P6 (`70/incierta/identidad`), P8 (caída
en `cerrando`, luego D3b y archivo), P9 (caída en `sustituyendo`, luego D3b y
archivo), P10 (`70/incierta/cierre`) y P11 (socket activo → `0`, socket
parado). Con eso P1–P12 quedan repetidas con D5 v2; P11 sigue cubriendo solo
el socket.

**Instalador real:** se copiaron `deploy/` y `scripts/` al repo fixture y se
ejecutó `instalar_actualizacion_ops4.sh --yes --sin-systemd` (código 0). El
arnés posterior dio P1 `0`, P7 `0` con identidad `970ba3b1…5fb6` y registro v2,
y P12 `0/sin_cambios`. Evidencia: `/root/ops4-evidencia-1796202375`.

**Alcance de P12:** el `0/migrada` de la tabla es un resultado histórico,
no una acreditación de la instalación efectiva. El [plan de VM actual](ops4-pruebas-vm.md#L65)
espera `70/reentrada` sin cambios para un registro no acreditado. En la VM,
una copia temporal de la CLI con `--seco` y un registro sintético devolvió
`70/reentrada`: el SHA-256 del registro no cambió y no se creó el marcador.
También se comprobó `--si` con el mismo registro sintético y un checkout
Git limpio, temporal y propiedad de root. Dio el mismo `70/reentrada`, sin
alterar el registro ni crear el marcador. No se ejecutó la secuencia completa
P7→P12 con esta versión.

Tras P7: `migracion.json` (root 0600) en `fase=migrada`,
`sha_origen=78ff3b28…0bd`, `identidad=831dd7bb…f918`; no existe
`admision-cerrada.json`; `zascarr-actualizar.service` y `.socket` están
`inactive`; la unidad fija sigue `static` (shim sin `[Install]`).

## Fallo encontrado y corregido

Fallos encontrados por la VM:

- `git` como root rechazaba el repo por *dubious ownership*; se añadió
  `safe.directory` acotado (`8d6bf5c4`).
- Un árbol sucio con el mismo HEAD pasaba; se exige árbol limpio (`edfc6528`).
- `daemon-reload` tarda 5–7 s en la VM y el plazo era de 5 s; ahora tiene
  plazo propio de 90 s (`acfcba10`).
- M0/M3 exigían el socket inactivo y M6 lo mezclaba con una instancia activa;
  ahora M0/M3 lo permiten y M6 lo exige inactivo (`cb2b2f7c`, `2e46db20`).

Pruebas de regresión en `tests/test_ops4_cli.py`, `test_ops4_verificacion.py`
y `test_ops4_servicios.py`.

## Límites de esta evidencia

- **P11 es parcial**: valida socket activo/parado, pero no una conexión
  pendiente, la app, Docker/PostgreSQL ni un `update.sh` real.
- **P10** inyecta un solo `fsync` (el del marcador); no cubre el `fsync` del
  directorio ni todos los artefactos.
- No se usó un `update.sh` real, ni Docker, ni la app; la VM solo valida
  systemd, ficheros, cerrojos, marcador y registro.
- La VM es x86_64; la Pi es aarch64. En la Pi ya se ejecutaron 133 pruebas
  unitarias del subconjunto OPS4, pero no la migración.
- La VM sigue siendo desechable; su estado no se usa como evidencia de la Pi.
- No se ha activado `OPS4_ACTUALIZACION_HABILITADA` ni se ha desplegado nada.

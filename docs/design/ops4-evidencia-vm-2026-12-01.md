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
| P12 reentrada | `--si` de nuevo | `codigo=0`, `motivo=migrada`; registro con el mismo SHA-256; marcador ausente |

Tras P7: `migracion.json` (root 0600) en `fase=migrada`,
`sha_origen=78ff3b28…0bd`, `identidad=831dd7bb…f918`; no existe
`admision-cerrada.json`; `zascarr-actualizar.service` y `.socket` están
`inactive`; la unidad fija sigue `static` (shim sin `[Install]`).

## Fallo encontrado y corregido

La primera ejecución de `--si` devolvió `64/sha`: `git` ejecutado como root
rechazaba `/srv/zascarr` por *dubious ownership*. Se añadió
`-c safe.directory=<repo>` acotado a esa ruta (`8d6bf5c4`) y se repitió P7 con
éxito. Además, P5 mostró que un árbol sucio con el mismo HEAD pasaba; se exige
árbol limpio (`edfc6528`). Pruebas de regresión en `tests/test_ops4_cli.py`.

## Límites de esta evidencia

- **P8–P11 no se ejecutaron**: inyección de caída, fallo de `fsync`, socket con
  conexión pendiente y app/Docker/PostgreSQL reales.
- No se usó un `update.sh` real, ni Docker, ni la app; la VM solo valida
  systemd, ficheros, cerrojos, marcador y registro.
- La VM es x86_64; la Pi es aarch64. En la Pi ya se ejecutaron 133 pruebas
  unitarias del subconjunto OPS4, pero no la migración.
- La VM sigue siendo desechable; su estado no se usa como evidencia de la Pi.
- No se ha activado `OPS4_ACTUALIZACION_HABILITADA` ni se ha desplegado nada.

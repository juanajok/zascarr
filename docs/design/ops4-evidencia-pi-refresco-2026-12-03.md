# Evidencia en la Pi — refresco de OPS4 (2026-12-03)

> Prueba aislada en la Raspberry Pi 5 de producción, con autorización expresa
> del PO para esta tanda. **Sin `sudo`**: solo se escribió en un directorio
> temporal (`/tmp/ops4-refresco-20261203184717`), borrado al terminar. No se
> tocaron el repositorio de la Pi, `/etc`, `/usr/local`, `/var/lib/zascarr` ni
> systemd. Código probado: rama `ops4-simplificado` en `fcad196f`
> ([especificación](especificacion-ops4-refresco.md)).

## Entorno observado (solo lectura)

| Dato | Valor |
|---|---|
| Checkout de la Pi | `/opt/zascarr/zascarr` en `36256a93` (`main` del 2026-12-03 18:07) |
| systemd | 257 (257.13-1~deb13u1), el mismo que la VM de la barrera |
| bash / Python | 5.2.37 (aarch64) / 3.13.5 |
| OPS1 | instalado (`zascarr-ops.socket` habilitado; `/usr/local/lib/zascarr/zascarr-ops`) |
| OPS4 | **no instalado** |

## Resultados

| ID | Prueba | Resultado |
|---|---|---|
| RF-1 | `--refrescar` contra las rutas reales (`ZASCARR_PRUEBAS=1`, sin `OPS4_DEST_*`), con OPS4 sin instalar | **PASS**: «Puedes activar la actualización desde la interfaz: sudo bash scripts/instalar_actualizacion_ops4.sh», código 0; huella idéntica de `/usr/local/lib/zascarr`, `/etc/systemd/system` y `/var/lib/zascarr` antes y después |
| — | Instalación en destinos temporales (`--yes --sin-systemd`) | **PASS**: código 0, 14 ficheros |
| RF-5 | `--refrescar` sin cambios | **PASS**: «Sin cambios…», código 0, ningún inodo cambió |
| RF-2 | Módulo alterado (`admision_ops4.py`) y `--refrescar` | **PASS**: «OPS4 actualizado…»; solo cambió el inodo de ese módulo; contenido igual al del repositorio |
| RF-4 | Clave tras los refrescos | **PASS**: mismo inodo y tamaño |
| RF-2 | Unidad renderizada alterada (`zascarr-actualizar-trabajo@.service`) | **PASS**: vuelve a renderizarse, sin marcadores `@…@` |
| RF-6 | `--refrescar --quitar` | **PASS**: código 2 |

## NOT RUN

- `systemctl daemon-reload` y `try-restart zascarr-actualizar.socket` con el
  systemd real de la Pi (exige `sudo` y OPS4 instalado).
- Un `update.sh` real con el paso 10.
- `--refrescar` dentro de un trabajo de actualización en marcha (RF-3 solo está
  cubierto por la prueba automática con `systemctl` falso).

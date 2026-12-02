# Plan de pruebas en VM desechable — migración OPS4 (M0–M8)

> **Estado: plan histórico, no ejecutable sobre el diff actual.** Se realizaron
> pruebas parciales en VM con SHAs anteriores y 238 pruebas del motor en Pi
> aarch64; no existe evidencia completa para el diff actual. La migración nueva,
> `--archivar` y la reapertura con efectos están bloqueados. Este plan no autoriza
> habilitar OPS4, fusionar ni desplegar.

## 1. Entorno

- VM desechable (Debian/Ubuntu con systemd), **sin** datos reales ni claves de
  producción. Se puede destruir y recrear.
- Repo en el SHA candidato, con `deploy/`, `scripts/` y el árbol de la app.
- Docker y PostgreSQL solo si la prueba incluye la app; para M4–M6 basta
  systemd y un `update.sh` fixture.
- Ejecutar como root desde una unidad **fuera** del prefijo
  `zascarr-actualizar*`; una sesión SSH con `systemd-run --scope` sirve.
- Guardar en `evidencia/` la salida JSON, `migracion.json`, el marcador, los
  hashes y `systemctl show`. Sin secretos ni datos personales.

## 2. Preparación del fixture

**Instrucciones históricas; no ejecutar.** El modo de instalación y las
precondiciones han cambiado, y aún no hay fixture actualizado y aprobado.

```bash
# En la VM, no en la Pi.
export ZASCARR_REPO=/srv/zascarr
export ZASCARR_SHA_ORIGEN=$(git -C "$ZASCARR_REPO" rev-parse HEAD)
export ZASCARR_OPS_DIR=/var/lib/zascarr/ops
export ZASCARR_OPS4_DIR=/var/lib/zascarr/ops4
export ZASCARR_DATA_DIR=/var/lib/zascarr
export ZASCARR_BACKUP_DIR=/var/backups/zascarr/postgres
export ZASCARR_GRUPO=zascarr
install -d -m 0700 "$ZASCARR_OPS_DIR" "$ZASCARR_OPS4_DIR"
# Instalar las unidades y módulos del SHA candidato SIN activar el socket.
sudo scripts/instalar_actualizacion_ops4.sh --yes --sin-systemd
```

El instalador debe dejar `zascarr-actualizar.service` como shim inactivo y el
socket sin arrancar. Comprobar:

```bash
systemctl is-active zascarr-actualizar.service   # inactive (3)
systemctl is-active zascarr-actualizar.socket    # inactive (3)
```

## 2.1 Arnés automático

`scripts/pruebas_vm_ops4.sh` automatiza P1, P7 y P12 (con guarda
`ZASCARR_VM=1`; aborta fuera de una VM) y guarda salida y códigos en
`$EVIDENCIA`. Los casos destructivos (P2–P6, P8–P11) siguen siendo manuales y
guiados por la matriz.

## 3. Matriz

Los resultados de migración y reapertura de esta tabla son objetivos históricos
para un protocolo futuro, **no resultados esperables de los comandos actuales**.
No se deben ejecutar ni reabrir los bloqueos para satisfacer la tabla.

Estos `P1`–`P12` no son los del contrato: allí la matriz se llama `MS1`–`MS12`
([ops4-migracion-segura.md](ops4-migracion-segura.md) §8).

| ID | Escenario | Acción | Resultado esperado |
|---|---|---|---|
| P1 | Seco correcto | `zascarr-migrar-ops4 --seco` | JSON `seco`, código 0; no crea marcador ni registro; unidades siguen inactivas |
| P2 | Sin root | ejecutar como usuario no root | 77; no toca nada |
| P3 | B1 activo | dejar `actualizar-status.json` en `aceptada` | 75; no migra; no cierra B1 |
| P4 | Cerrojo ocupado | `flock /run/zascarr-ops.lock sleep 60` y lanzar | 75; sin marcador |
| P5 | Árbol distinto del commit | cambiar un byte de un artefacto en el árbol de trabajo | 64 `arbol`; sin marcador ni registro. Los bytes que se instalan salen del commit, no del árbol ([H3-bis](especificacion-ops4-h3-lectura-sin-filtros.md)) |
| P6 | Shim distinto | alterar la unidad fija instalada | 65 `origen_no_admitido` (el origen deja de coincidir); sin marcador ni registro |
| P7 | Éxito completo | `--si` con SHA e identidad correctos | **Bloqueada en la CLI actual:** `70 barrera_no_acreditada`, sin efectos. Objetivo futuro: 0; registro `migrada`; marcador retirado; hashes de M6 correctos; socket y unidad inactivos |
| P8 | Caída tras M2 | matar el proceso al ver `cerrando` en el registro | conservar y examinar marcador y registro; no reabrir ni reintentar sin procedimiento aprobado |
| P9 | Caída en M5 | matar al ver `sustituyendo` | conservar y examinar el estado; `kill -9` no publica por sí mismo `incierta`; puede existir instalación mixta y no hay recuperación aprobada |
| P10 | `fsync`/verificación falla | inyectar fallo en cada frontera del directorio o hash | resultado incierto; conservar evidencia y comprobar D3/D5: tras retirar D3 no se garantiza que el marcador siga presente |
| P11 | Socket con conexión pendiente | abrir conexión y migrar | el socket se detiene; el auxiliar no crea intento nuevo; el cerrojo de admisión rechaza |
| P12 | Reentrada verificada | repetir `--si` tras P7 con D5 v2 (**depende de P7, bloqueada**) | 0 `sin_cambios`; no reescribe el registro ni recrea el marcador. La deriva y el D5 v1 se prueban aparte con 70. |

## 4. Inyección de caídas

**Pendiente de rediseño; no ejecutar.** La migración con efectos está bloqueada
porque la barrera systemd no está acreditada. El procedimiento histórico fue:

No hay un `--falla-en` en el código; para P8/P9:

1. Lanzar `--si` en una consola.
2. En otra, seguir `ops4/migracion.json` con `inotifywait` o un bucle de 50 ms.
3. Al aparecer la fase, `kill -9` al PID del migrador.
4. No borrar, archivar ni editar el marcador o registro; conservar evidencia y
   escalar. D3b con efectos y el archivo están bloqueados.

La caída debe dejar el sistema en un estado **detectable**: o admisión cerrada
con marcador, o admisión abierta con registro no `migrada`. Nunca un `migrada`
con el marcador presente (M7 retira primero el marcador).

### 4.1 Fixture propuesto: condición anulada por otro drop-in

**Diseño pendiente, no ejecutado ni aprobado.** En una VM desechable y aislada,
crear una unidad `oneshot` con nombre exclusivo y un ejecutable fixture que solo
cree una marca dentro del directorio de pruebas. Instalar una guarda negativa
ligada a un marcador también exclusivo y recargar systemd. Con el marcador
presente, comprobar que no aparece la marca; sin marcador, comprobar un control
positivo que sí la crea. Después añadir un drop-in de nombre posterior con una
asignación `ConditionPathExists=` vacía, recargar y comprobar con la marca si
el arranque queda permitido pese a la ruta de guarda presente.

Registrar versión de systemd, fragmentos y drop-ins, salidas de `show`/`cat`,
recarga, arranque, journal y marca; no inferir bloqueo por el código de salida.
Cada caso debe partir de un estado conocido y la limpieza limitarse a nombres y
rutas del fixture previamente verificados. No usar unidades, rutas, claves ni
servicios reales de ZascArr. Esta prueba aislada **no** cubre instancias,
carreras, reinicios ni el resto de la matriz adversarial.

## 5. Recuperación

**No hay un procedimiento aprobado de recuperación de instalación mixta.**
No borrar, mover, archivar ni editar `admision-cerrada.json` o `migracion.json`,
ni reabrir la admisión como forma de recuperación. `--si` de D3b y `--archivar`
están bloqueados en las CLI. Conservar evidencia y escalar; diseñar y probar el
procedimiento en aislamiento antes de considerar su uso.

## 6. Evidencia mínima por prueba

- JSON de salida y código real (`echo $?`).
- `cat "$ZASCARR_OPS4_DIR/migracion.json"` (o ausencia).
- `ls -l "$ZASCARR_OPS4_DIR"` y `stat` del marcador si existe.
- `systemctl is-active`/`is-enabled` de unidad y socket.
- `sha256sum` de los artefactos instalados comparado con `identidad_ops4`.
- Para P8/P9, la fase observada y el PID matado.

## 7. Criterios de salida

- P1–P12 ejecutadas y con evidencia; cualquier `incierta` investigada.
- Dos ejecuciones completas consecutivas en una VM recreada desde cero.
- Ninguna prueba deja un servicio activo, un socket escuchando o una admisión
  cerrada sin marcador coherente.
- El resultado se adjunta al SHA candidato; si el SHA cambia, se repite.
- **Sin este plan ejecutado, M0–M8 no se usa en la Pi.** Este documento no
  sustituye el dictamen formal de SecOps.

# Especificación propuesta — sustitución atómica de un archivo (M5)

> **Estado: borrador, pendiente de SecOps y aprobación humana. No cablea la
> migración, no recarga systemd y no despliega.** Es el bloque M5 del
> [contrato de migración segura](ops4-migracion-segura.md). Las pruebas usan
> directorios temporales; la VM con systemd real sigue **NOT RUN**.

## 1. Problema

La migración debe sustituir unidades, entrada y módulos sin dejar un archivo a
medias ni declarar éxito si la escritura no se puede verificar. El instalador
actual usa `install -D` desde un temporal en otro directorio, sin `fsync`, sin
`rename` en el mismo sistema de archivos y sin comprobar el hash. Eso no cumple
M5.

## 2. Contrato

`sustituir_fichero(directorio, nombre, contenido, *, modo=0o644, uid=0, gid=0,
fsync=os.fsync, replace=os.replace) -> Resultado`:

1. Valida que `nombre` sea un nombre simple (sin `/`, ni `.`/`..`) y que
   `contenido` sean bytes. Abre `directorio` con `O_DIRECTORY | O_NOFOLLOW`.
2. Crea un temporal `O_EXCL | O_NOFOLLOW` en el mismo directorio, escribe todo,
   aplica `fchmod(modo)` y `fchown(uid, gid)` si difiere del proceso, y hace
   `fsync` del fichero.
3. `replace` del temporal al nombre final, en el mismo directorio, y `fsync`
   del directorio.
4. Verifica reabriendo el nombre final: bytes idénticos, modo y dueño
   esperados, y SHA-256 igual. Solo entonces devuelve `OK`.
5. Devuelve `INVALIDO` si falla antes del `replace` (no hay archivo nuevo) o si
   el temporal no se puede limpiar; `INCIERTO` si el `replace` ocurrió pero el
   `fsync` del directorio o la verificación fallan. Nunca declara éxito sin la
   verificación.

No recarga systemd, no enmascara unidades, no toca la admisión, no escribe
estado y no acepta rutas o contenido de una petición web. El `rename` es
atómico para un nombre, no para un conjunto; la coherencia del conjunto la
garantizan los activadores detenidos y los cerrojos, no esta función.

## 3. Pruebas propuestas

| ID | Escenario | Resultado |
|---|---|---|
| M5-1 | Sustitución correcta | `OK`; bytes, modo y SHA-256 verificados; temporal ausente |
| M5-2 | `fsync` del fichero falla | `INVALIDO`; el destino anterior intacto; temporal limpio |
| M5-3 | `replace` falla | `INVALIDO`; sin archivo nuevo; temporal limpio |
| M5-4 | `fsync` del directorio falla tras `replace` | `INCIERTO`; el archivo nuevo existe |
| M5-5 | La verificación encuentra otro contenido | `INCIERTO` |
| M5-6 | Nombre con `/`, `.` o `..`, o contenido no bytes | `ValueError` |
| M5-7 | Directorio con enlace | error; no escribe fuera |
| M5-8 | Modo y dueño esperados | se aplican y se verifican; una diferencia da `INCIERTO` o `INVALIDO` |

## 4. Criterios de aceptación

- **AC-1.** Las ocho pruebas pasan en directorios temporales; no se ejecuta
  systemd, Docker ni red.
- **AC-2.** Un fallo antes del `replace` no deja archivo nuevo ni temporal; uno
  posterior devuelve `INCIERTO` y no se presenta como éxito.
- **AC-3.** El cambio se limita al módulo y sus pruebas; no cablea M5 ni toca
  unidades, instalador o migración.
- **AC-4.** La prueba en VM con systemd real y una sustitución real queda
  **NOT RUN**.

## 5. Límites

`fsync` correcto no demuestra que el hardware conserve el dato; por eso el
resultado posterior al `replace` es `INCIERTO` si el `fsync` del directorio
falla. La atomicidad es por archivo; no hay transacción de conjunto. Un
escritor externo que ignore los cerrojos queda fuera del modelo.

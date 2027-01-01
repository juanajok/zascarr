# Logs persistidos: rotación, consulta y descarga

> **Estado:** implementado en `main`; no cambia datos de usuario ni la política de saneo #369.
> Complementa `benchmark-logs-zascarr.md`.

## Por qué

Hasta ahora los logs solo estaban en stdout (Docker, `10 MB × 3`) y en un búfer de
memoria de 500 eventos. Al reiniciar, el búfer se perdía y desde el contenedor no se podían
leer los ficheros de Docker. El coleccionista no podía consultar una incidencia de ayer ni
filtrar por hora/evento.

## Política de rotación

- Directorio: **`LOG_DIR=/config/logs`**, montado desde
  `${ZASCARR_DATA_DIR}/logs` en Compose. Si no existe o no es escribible, la app sigue
  arrancando: stdout y el búfer actual son el respaldo.
- Un fichero **por día UTC**: `zascarr-AAAA-MM-DD.jsonl`.
- Al superar **`LOG_MAX_BYTES` (5 MiB)**, el fichero del día se desplaza a `.1`, `.2`…
  y se conservan **`LOG_BACKUPS` (3)**; el siguiente fichero empieza de cero.
- Se eliminan los días anteriores a **`LOG_RETENTION_DAYS` (30)**.
- Entre todos no pasan de **`LOG_MAX_TOTAL_BYTES` (200 MiB)**: se borran primero los más antiguos (BL-OBS1).
- Permisos: directorio `0700`, fichero `0600`.
- Una línea JSON por evento, escrito ya saneado por #369 (`sanear_evento` va antes del
  sumidero).
- El sumidero es **best-effort**: un fallo de disco no tumba la petición; el evento sigue en
  stdout, se cuenta como perdido y se avisa una vez por racha (`registro.fichero_fallo`).

Variables nuevas (opcionales): `LOG_DIR`, `LOG_MAX_BYTES`, `LOG_BACKUPS`,
`LOG_RETENTION_DAYS`, `LOG_MAX_TOTAL_BYTES`. Se pasan en `.env.example` y Compose.

## Consulta

- `GET /ui/logs/visor`: selector de **fecha** (días con fichero), **hora** (`HH` o `HH:MM`),
  **evento**, **gravedad** y **código** (`request_id` o `ciclo_id`); lo más reciente primero. Muestra hasta 300 eventos y enlaza a la descarga con los mismos filtros.
- `GET /ui/logs?fecha=&hora=&evento=&nivel=&codigo=&limite=`: descarga **JSONL** filtrado, en orden cronológico; `limite` máximo
  1.000. Sin filtros y sin ficheros, conserva el contrato BL-E5 del búfer en memoria.
- La descarga no expone rutas ni nombres: los eventos llegan saneados por la cadena #369.

## Diagnosticar desde una terminal

`D` es `${ZASCARR_DATA_DIR}/logs` (por defecto `/var/lib/zascarr/logs`). Campos y eventos:
`especificacion-BL-OBS1-registros.md`.

```bash
# Todo lo que pasó con el código que enseña la página de error
jq -c 'select(.request_id=="CODIGO" or .ciclo_id=="CODIGO")' $D/zascarr-*.jsonl
# Qué falla más
jq -r 'select(.level=="error") | .event' $D/zascarr-*.jsonl | sort | uniq -c | sort -rn
# Salud: latencia, errores, memoria y trabajos periódicos, cada 15 min
jq -c 'select(.event=="zascarr.latido")' $D/zascarr-*.jsonl | tail -n 4
```

| Lo que se ve en `zascarr.latido` | Qué significa |
|---|---|
| No hay ninguno en más de 15 min | El proceso está parado o bloqueado |
| `tareas.X.fallos_seguidos` > 0 | Ese trabajo falla ahora; la traza está en el primer fallo de la racha |
| `tareas.X.en_curso_s` crece en cada latido | Ese trabajo está colgado |
| `retraso_bucle_ms` alto | Algo bloqueante retiene el bucle (CLAUDE.md §4) |
| `memoria_mb` sube sin bajar | Fuga; el contenedor tiene 512 MiB |
| `eventos_perdidos` > 0 | El disco de los registros está lleno o no deja escribir |

## Límites

- **Antes de esta versión** los logs siguen en Docker (stdout); el visor no puede
  recuperarlos sin acceso al socket/host. A partir del despliegue, los nuevos eventos sí se
  consultan y descargan.
- La app no crea el volumen del host: el despliegue debe crear
  `${ZASCARR_DATA_DIR}/logs` con el UID/GID del servicio (o dejar que Docker lo cree y
  corregir permisos una vez).
- No hay índice de eventos: el visor lee los ficheros del día seleccionado, acotado a 1.000.
- No se midió el coste en la Pi; el volumen es pequeño y las escrituras son O_APPEND.

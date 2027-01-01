# Especificación BL-OBS1: registros fiables para diagnosticar

> **Estado:** aprobada por delegación del PO (2027-01-01: «sé autónomo y no preguntes»). Continúa
> `benchmark-logs-zascarr.md` y `logs-persistencia-rotacion.md`; la política de saneo #369 y la de la query (#361)
> no se relajan. Sin dependencias nuevas, sin migración, sin telemetría: nada sale de la máquina.

## 1. Problema, reproducido sobre `33eb7159`

| # | Fallo | Comprobación |
|---|---|---|
| F1 | El visor y la descarga dan **lo más antiguo** del día | Con 2.000 eventos y `limite=300`, el último que se ve es el 298 |
| F2 | Las trazas largas pierden **el final**, donde está la causa | 40 niveles de pila: «CAUSA REAL» no aparece en el fichero |
| F3 | Un 500 no controlado **no llega** al JSON, al fichero ni al visor | `RuntimeError` en una ruta: solo sale como texto de uvicorn |
| F4 | Lo de `logging` (uvicorn, asyncio, SQLAlchemy, `cortesia`) tampoco | «Task exception was never retrieved» no está en el fichero |
| F5 | `path` sale **siempre** como `[ruta]` | El saneador confunde la ruta HTTP con una del disco |
| F6 | `X-Request-ID` se acepta tal cual | `a b<script> …` se devuelve y se registra |
| F7 | El texto del búfer marca **todo como INFO** | Lee `log_level`; el campo es `level` |
| F8 | El acceso no lleva duración ni `request_id`, y no está en el fichero ni en el visor | Salida real de uvicorn |
| F9 | Un trabajo periódico sin nada que hacer no escribe: no se distingue de uno **parado** | `_import_loop` y los demás |
| F10 | Si el disco falla se pierden eventos **sin decirlo**; el tope real es 5 MiB × 4 × 30 días = 600 MiB | `registro_archivo.py` |
| F11 | Con la base caída, la sonda de Docker repite la traza completa cada 30 s | `health.db_unreachable` |

## 2. Contrato

### 2.1 Campos de cada línea

`timestamp` (ISO 8601 UTC), `level`, `event` (`dominio.accion`) y `version`, siempre. Además:

- En una petición: `request_id`, `method`, `path`. **`path` es la plantilla de la ruta** (`/ui/series/{series_id}`), no
  la URL: agrupa y no puede llevar nombres. Sin ruta que case, o cortada antes de
  enrutar (contraseña, base caída): `/ui/(sin ruta)`, `/api/(sin ruta)` o `(sin ruta)`; estáticos: `/static`.
- En un trabajo periódico: `tarea` y `ciclo_id`, iguales en todas las líneas de la misma vuelta.
- De una biblioteca: `event=lib.<logger>` y `mensaje`. Las ajenas, desde WARNING; uvicorn, desde INFO.

`X-Request-ID` del cliente se respeta solo si cumple `[A-Za-z0-9._-]{1,64}`; si no, se genera otro.

### 2.2 Eventos nuevos

| Evento | Nivel | Campos |
|---|---|---|
| `http.peticion` | ERROR si 5xx (503: WARNING); INFO si 4xx, si no es GET/HEAD o si tarda ≥ 2 s; DEBUG el resto | `status`, `duracion_ms`, `lenta` (solo si lo es) |
| `http.error_no_controlado` | ERROR, con traza; una sola vez por fallo | `duracion_ms` |
| `zascarr.latido` | INFO cada 15 min; WARNING si hay tareas fallando o eventos perdidos | ver abajo |
| `registro.fichero_fallo` / `_recuperado` | WARNING / INFO; una vez por racha, solo stdout y búfer | `perdidos`, `error` (tipo) |

Un 503 es una respuesta controlada (base caída): WARNING, no ERROR. Lento no es aviso: «Buscar ahora» espera a fuentes
externas y avisaría siempre. La línea de acceso de uvicorn **no cambia** (contrato #361, con su filtro y sus pruebas):
sigue solo en stdout, en texto. Una lectura correcta y rápida no se escribe con `LOG_LEVEL=INFO` (rejillas de portadas, sonda cada
30 s, refrescos HTMX), pero **sí se cuenta** en el latido; `LOG_LEVEL=DEBUG` las muestra. Las respuestas de duración
libre (descargas, lector) cuentan hasta las cabeceras, no hasta el último byte: si no, una red lenta parecería una app
lenta.

El latido resume las cuatro señales (latencia, tráfico, errores, saturación) desde el anterior: `peticiones`,
`errores_4xx`, `errores_5xx`, `p50_ms`, `p95_ms`, `memoria_mb`, `retraso_bucle_ms`, `activo_s`, `eventos_perdidos` y
`tareas` (`{nombre: {ok, fallos, fallos_seguidos, hace_s}}`). Percentiles por cubetas fijas: memoria constante.

### 2.3 Trazas

Se sanea y se conserva principio y **final** (8.000 caracteres). El corte cae siempre en un salto de línea: cortar a
mitad de una línea podría separar un secreto de la clave que permite reconocerlo.

Como ahora se conserva el final, los errores de la base pierden los **valores** (`[parameters: …]`, `Key (…)=(…)`,
`Failing row contains (…)`), que llevan títulos; quedan la consulta y las columnas.

### 2.4 Disco

`LOG_MAX_TOTAL_BYTES` (200 MiB): al cambiar de día y al rotar se borran primero los ficheros más antiguos; el que se
está escribiendo, nunca.

### 2.5 Pantallas

- Visor: lo más reciente primero. Filtros nuevos «Gravedad» (`nivel`: todas / avisos y errores / solo errores) y
  «Código» (`codigo`: `request_id` o `ciclo_id` exacto). Cada incidencia
  muestra sus campos como `clave=valor` y la traza plegada. La descarga acepta los mismos y va en orden cronológico.
- Página 500: «Código del error: …», que es el `request_id`; también en la cabecera.

### 2.6 Trabajos periódicos

Un fallo se registra con el evento de siempre (`importer.cycle_failed`…) y no sale del bucle. La traza va en el primero
de una racha y luego como mucho una vez por hora; los demás llevan `error` (tipo) y `fallos_seguidos`. Al volver a ir
bien, `tarea.recuperada`. Lo mismo para la base caída en `/api/health`: traza al caer, `health.db_recuperada` al volver.

### 2.7 Lo que pidió SecOps (dictamen sobre `7e548dfd`)

- **H1, valores en errores de la base:** se tapan hasta el final del mensaje, aunque lleven saltos de línea, y también en
  `invalid input…`, en los literales de `[SQL: …]` y en los avisos en español. Se conservan la consulta y las columnas.
- **H2, bloqueo:** los cerrojos del fichero, del visor y de stdout son reentrantes. El recolector de basura puede hacer que
  asyncio registre algo en mitad de otro registro, en el mismo hilo.
- **H3, coste:** los patrones de archivo tienen tope de 255 por segmento y solo miran trozos con extensión de cómic.
- **H4, rutas entre comillas:** se tapan hasta la comilla de cierre, con apóstrofos, paréntesis y espacios.
- **H5, recorte:** credenciales y valores de la base se tapan antes de cortar la traza.
- **H6, disco:** una escritura a medias se deshace, no se siguen enlaces y el tope total reserva sitio al fichero en uso.
- **Límite conocido:** un título suelto en el mensaje de una biblioteca, sin nada que lo delate, no se puede reconocer.

## 3. Descartado

- **Prometheus, OpenTelemetry, Loki**: otro servicio en una Pi con 512 MiB por contenedor. El JSON ya lo puede leer
  cualquier colector; si algún día hace falta, se decide aparte.
- **IP y agente de usuario** en `http.peticion`: dato personal sin uso en una instalación doméstica.
- **Reescribir las ~430 llamadas** a `logger`: mucho riesgo para poco; los fallos estaban en la cadena común.

## 4. Pruebas (`tests/test_observabilidad.py`)

Una por fallo: F1 `test_el_visor_da_lo_mas_reciente`; F2 `test_la_traza_conserva_la_causa` y
`test_el_recorte_no_destapa_un_secreto`, más
`test_la_traza_de_la_base_no_lleva_los_valores`; F3 `test_un_500_se_registra_una_vez_con_su_codigo`; F4
`test_lo_de_las_bibliotecas_llega_a_la_cadena`; F5 `test_path_es_la_plantilla`; F6
`test_un_request_id_invalido_se_sustituye`; F7 `test_el_bufer_conserva_el_nivel`; F8 `test_nivel_de_cada_peticion`; F9
`test_un_ciclo_fallido_se_cuenta_y_no_sale` y `test_el_latido_resume`; F10 `test_el_disco_lleno_se_dice_una_vez` y
`test_tope_total`; F11 `test_la_base_caida_no_repite_la_traza`. Filtros: `test_filtros_de_gravedad_y_codigo`.
Dictamen de SecOps: `test_h1_…` a `test_h6_…`.

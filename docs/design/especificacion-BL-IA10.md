# Especificación BL-IA10 — Herramientas de solo lectura sobre la biblioteca (`tools/`)

- **Tarjeta:** [#1301](https://github.com/juanajok/zascarr/issues/1301) · **Épica:** [#1297](https://github.com/juanajok/zascarr/issues/1297)
- **Estado:** **aprobada por el PO el 2026-12-28**, con D1, D2 y D3 (§5).
- **Base:** `origin/main` `b1867462` (2026-12-28).
- **Marco:** [ADR 0031](../adr/0031-asistente-ia-opcional.md), puntos 4, 6 y 10; [benchmark BL-IA00](benchmark-BL-IA00-referencias-ia-mcp.md).

## 1. Objetivo y límites

Un paquete `src/zascarr/tools/` con cinco herramientas y un recurso, de solo lectura, sobre los servicios de hoy. Lo usará
el MCP (BL-IA11). En esta historia **no hay transporte, ruta HTTP, ajuste, migración, texto en pantalla ni dependencia
nueva**: instalado esto, la aplicación se comporta igual.

Fuera: escritura, lista de deseados, rutas, URL, magnets, notas, sinopsis, `ComicInfo.xml`, portadas e inferencia.

## 2. Contrato común

```python
class ToolSpec(BaseModel):     # frozen
    name: str; version: int
    input_model: type[BaseModel]; output_model: type[BaseModel]   # entrada con extra="forbid"
    scopes: frozenset[str]; max_results: int = 20; timeout_s: float = 5.0
    handler: async (db, entrada, avisos) -> dict   # la función; nunca sale del servidor

class ToolContext(BaseModel):  # frozen; lo construye el servidor, nunca el cliente
    principal_id: str; channel: Literal["mcp", "ui"]; scopes: frozenset[str]
    request_id: UUID; deadline: float                             # reloj de time.monotonic()

class ToolResult(BaseModel):
    schema_version: Literal["1.0"] = "1.0"; request_id: UUID
    status: Literal["ok", "invalid_arguments", "not_found", "forbidden", "rate_limited",
                    "unavailable", "timeout", "internal_error"]
    data: dict | None = None; truncated: bool = False; warnings: list[str] = []
```

El registro es una tabla inmutable en código. Se quita `execution_kind` de la tarjeta: solo tenía un valor.

`ejecutar(nombre, argumentos, contexto, *, sesiones, cuota) -> ToolResult`, siempre en este orden:

| Paso | Falla con |
|---|---|
| 1. Resolver el nombre | `not_found` |
| 2. Ámbitos: `spec.scopes <= contexto.scopes` | `forbidden` |
| 3. Cuota (`cuota.permitir(principal_id)`, inyectada; los límites los fija BL-IA11) | `rate_limited` |
| 4. Validar la entrada | `invalid_arguments` |
| 5. Sesión corta, `SET TRANSACTION READ ONLY`, servicio, proyección con `output_model`, `rollback` y cierre | ver abajo |
| 6. Evento structlog `mcp.herramienta`: `herramienta`, `status`, `ms`, `request_id`. Sin argumentos ni salida | — |

- Plazo: el menor entre `timeout_s` y lo que quede hasta `deadline`. Vencido → `timeout`.
- BD inaccesible (`OperationalError`, `InterfaceError`, `OSError`) → `unavailable`. Cualquier otra excepción →
  `internal_error`, registrando **solo el tipo**. Con `status != "ok"`, `data` es `None` y no hay mensaje de la excepción.
- `truncated = True` cuando quedan más resultados.

## 3. Herramientas

Todos los `limit` van de 1 a `max_results` (20); fuera de rango → `invalid_arguments`. Un cursor es opaco para el
cliente, ≤ 100 caracteres; mal formado (incluida una clave de pendientes sin grupo o con una fecha imposible) →
`invalid_arguments`. `siguiente` es `null` en la última página.

| Herramienta (ámbito) | Entrada | Salida (lista completa de campos) | Fuente |
|---|---|---|---|
| `buscar_series` (`library:read`) | `q` 1–200; `tradicion?` (`ComicTradition`); `editorial_id?`; `limit`; `cursor?` | `series[]: {id, titulo, anio, volumen, tradicion, editorial}`, `total`, `siguiente` | `SeriesService` (subcadena sobre `title_norm`, orden con desempate por `id`) |
| `detalle_serie` (`library:read`) | `series_id`; `cursor?` (huecos) | `id, titulo, anio, volumen, tradicion, editorial, numeros_registrados, estado` (`completa`, `faltan`, `no_calculable`, `no_completar`), `faltan[]` (≤ 100 por página), `total_faltan`, `siguiente` | `services/coleccion.estado_de_coleccion` |
| `estadisticas_biblioteca` (`library:read`) | — | `series, series_con_archivos, archivos_registrados, por_revisar, ignorados, numeros: {tienes, de, series} \| null` | `resumen_biblioteca` y `desglose_registrados`, las mismas del Inicio |
| `listar_pendientes` (`pending:read`) | `limit`; `cursor?` | `pendientes[]: {id, nombre, senales: {serie, numero, anio, volumen}, candidatas[≤5]: {series_id, titulo, anio}}`, `total`, `siguiente` | `ReviewService.pagina_de_pendientes`, `parse_comic_filename`, `metadata.candidates` |
| `estado_sistema` (`system:read`) | — | `estado` (`healthy`, `degraded`, `unhealthy`, `desconocido`), `comprobaciones: {nombre: estado}`, `antiguedad_s` | lo último que dejó `GET /api/health` (§5, D1) |
| recurso `taxonomia` (`library:read`) | `limit`, `cursor?` (editoriales) | `tradiciones[]`, `formatos[]` (valores de los enums), `editoriales[]: {id, nombre}`, `siguiente` | `models` |

`numeros_registrados` son los números de la serie con algún archivo disponible. `detalle_serie` de un id inexistente → `not_found`. `q` que queda vacía al normalizar → `invalid_arguments` (hoy el
servicio devolvería toda la biblioteca). `buscar_series` incluye los tomos únicos. Una candidata con forma ilegible en
`metadata` se omite, sin fallar.

## 4. Saneado

**Todo** texto que sale (`titulo`, `editorial`, `nombre`, `senales.serie`, `numero`) pasa por la función única que ya existe,
`services/ia_saneado` (`sanear_campo`, con `valores_de_la_instalacion()`), como pide el ADR 0031 («función única»):

- `nombre`: solo el último componente (también tras `\`), NFC, sin controles ni bidireccionales, ≤ 160.
- Títulos y editorial: ≤ 160. `numero`: ≤ 20.
- Si no se puede sanear, el campo es `null` y se añade el aviso `campo_omitido`. Falla cerrado.
- Las señales se leen del nombre final ya saneado, no de la ruta.
- **Endurecimiento de `ia_saneado.parece_ruta`** (revisión de seguridad, 2026-12-28): también reconoce, en mitad del
  texto, una unidad de Windows (`D:\\`), `~/`, una ruta de un solo tramo (`/srv`, `backup=/root`) y barras de ancho
  completo. «Batman / Superman» y «1/2» siguen saliendo.
  Delante de la ruta vale un espacio o un signo de puntuación (`:`, `,`, `;`, comillas, llaves, `|`, `<`). Falla
  cerrado: «Batman /Superman» (barra pegada solo por la derecha) se omite. Riesgo que queda: `../x` y `\\servidor`
  con una sola barra invertida. Afecta igual a lo que se envía a la IA: solo puede omitir más.

**Riesgo residual (ADR 0031, punto 10).** Títulos, editorial y nombre de archivo son texto de terceros: el saneado no
reconoce todos los datos sensibles y el nombre puede decir quién escaneó el tebeo o de dónde salió. El texto se entrega
como dato (campos tipados, nunca mezclado con instrucciones). **La PR necesita dictamen de SecOps sobre su SHA final**
antes de fusionarse, y BL-IA11 no puede exponerlo sin él.

## 5. Diferencias con la tarjeta (aprobadas)

- **D1 — estado del sistema.** La tarjeta pide «estados ya calculados de `/api/health`, sin sondas», pero hoy solo se
  guarda el veredicto global (`services/salud_resumen`). Propuesta: que `health_check` guarde además los **códigos** de
  `checks` (valores cerrados, sin detalle ni rutas). La respuesta de `/api/health` y el menú no cambian. Sin resumen o
  con más de 120 s: `desconocido` y `comprobaciones` vacío.
- **D2 — «`tools` no importa `ai`».** No existe un paquete `ai`: la IA vive en `services/ia_*`, `investigar_pendiente` y
  `boton_variantes`. La prueba estática prohíbe esos módulos, con **una excepción**: `services/ia_saneado`, que es puro
  (no llama a nadie).
- **D3 — son cinco herramientas y un recurso** (la tarjeta dice «seis herramientas» y su tabla marca `taxonomia` como recurso).

## 6. Ficheros

`tools/__init__.py`, `tools/contrato.py`, `tools/ejecutor.py`, `tools/saneado.py` (envoltura de `ia_saneado`),
`tools/biblioteca.py`, `tools/pendientes.py`, `tools/sistema.py`; cambio mínimo en `services/salud_resumen.py` y
`api/health.py` (D1).

## 7. Pruebas

En `tests/test_tools_biblioteca.py` (FakeSession) salvo las marcadas **PG** (`tests/test_tools_biblioteca_pg.py`).

| Criterio | Prueba |
|---|---|
| 1 | `test_buscar_series_devuelve_solo_los_campos_declarados` · `test_detalle_serie_con_huecos_paginados` · `test_detalle_serie_inexistente_es_not_found` · `test_estadisticas_devuelve_las_cifras_del_inicio` · `test_listar_pendientes_con_senales_y_candidatas` · `test_estado_sistema_no_sondea_y_dice_desconocido_sin_resumen` · `test_taxonomia_expone_los_enums_y_editoriales` |
| 1 (paginación, **PG**) | `test_buscar_series_pagina_estable_con_titulos_iguales` · `test_listar_pendientes_no_repite_ni_salta_con_la_misma_fecha` |
| 2 | `test_limit_fuera_de_rango_es_invalid_arguments` · `test_cursor_manipulado_es_invalid_arguments` · `test_q_vacia_al_normalizar_no_lista_la_biblioteca` · `test_argumento_no_declarado_se_rechaza` · `test_plazo_vencido_es_timeout` · `test_error_del_servicio_no_expone_traza_ni_texto` |
| 2 (orden del ejecutor) | `test_sin_ambito_no_abre_sesion` · `test_cuota_agotada_no_abre_sesion` · `test_el_evento_no_lleva_argumentos` |
| 3 (**PG**) | `test_estadisticas_cuadran_con_el_inicio` |
| 4 | `test_tools_no_importa_ia_y_core_no_importa_tools` (con `ast`, también `mcp`) |
| 5 | `test_ninguna_salida_contiene_rutas` (carpetas profundas, `\`, IP, URL, raíces y nombre de la máquina en nombre, título y editorial) · `test_una_ruta_en_mitad_del_texto_se_omite` · `test_una_barra_de_titulo_no_es_una_ruta` |
| Solo lectura (**PG**) | `test_la_sesion_de_una_herramienta_rechaza_escribir` |
| D1 | `test_health_guarda_los_codigos_sin_detalle` |

## 8. Definition of Done

Rojo acreditado antes del código; suite completa en verde, también con `--basetemp` en el disco raíz; SecOps sobre el SHA
final (§4); nota en `docs/BACKLOG.md`. «Fusionado» y «desplegado» se anotan por separado.

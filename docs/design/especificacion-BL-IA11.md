# Especificación BL-IA11 — Servidor MCP de solo lectura en la red de casa

- **Tarjeta:** [#1302](https://github.com/juanajok/zascarr/issues/1302) · **Épica:** [#1297](https://github.com/juanajok/zascarr/issues/1297)
- **Estado:** **aprobada por el PO el 2027-01-01**, con D1–D6 según la recomendación (§9). Pendiente de SecOps (§10).
- **Base:** rama `spec/bl-ia10` `dd4ec0e8` (PR #1661, sin fusionar). **Depende de ella:** esta PR no se fusiona antes.
- **Marco:** [ADR 0031](../adr/0031-asistente-ia-opcional.md), punto 10 y puerta G1; [ADR 0004](../adr/0004-exposicion-de-red.md);
  [especificación BL-IA10](especificacion-BL-IA10.md); [benchmark BL-IA00](benchmark-BL-IA00-referencias-ia-mcp.md).
  Si la tarjeta y el ADR difieren, vale el ADR.

## 1. Objetivo y límites

Un programa del coleccionista, en otro equipo de su red, consulta la biblioteca en `/mcp` con las herramientas de BL-IA10
y una clave propia. Apagado por defecto. Sin inferencia en ZascArr.

Fuera: escritura, búsquedas, Deseados, acceso desde Internet, OAuth, avisos del servidor al cliente (SSE), *prompts* e
imágenes.

## 2. Protocolo

La revisión vigente es la **2026-07-28**: sin sesiones y con una respuesta JSON por cada `POST`. Hay clientes que siguen
usando el saludo `initialize` de las anteriores, así que se atienden las dos formas, ambas **sin guardar estado**.

| Petición | Respuesta |
|---|---|
| `POST` 2026-07-28: `server/discover`, `tools/list`, `tools/call` | 200 con `resultType: "complete"`; las dos primeras, además, `ttlMs: 300000` y `cacheScope: "private"` |
| `POST` `initialize` (2025-11-25 o 2025-06-18) | 200 con la versión pedida si es una de esas dos; si no, `2025-11-25`. Nunca `Mcp-Session-Id` |
| `POST` `ping`, `tools/list`, `tools/call` anteriores | 200, sin los campos propios de 2026-07-28 |
| `POST` de una notificación | 202 sin cuerpo |
| `GET`, `DELETE` y demás métodos | 405 con `Allow: POST` |

Una petición es «2026-07-28» si lo dice su `_meta` o la cabecera `MCP-Protocol-Version`. En ese caso:

| Caso | HTTP | Código |
|---|---|---|
| Falta o no coincide `MCP-Protocol-Version`, `Mcp-Method` o `Mcp-Name` (descodificando `=?base64?…?=`) | 400 | `-32020` |
| Falta un campo obligatorio de `_meta` | 400 | `-32602` |
| Versión no admitida, con la lista de las admitidas | 400 | `-32022` |
| Método desconocido | 404 | `-32601` |

En las dos formas: JSON ilegible o demasiado anidado → 400 `-32700`; lote (array), `id` nulo u objeto que no es JSON-RPC
→ 400 `-32600`; herramienta desconocida → `-32602`.

**Herramientas.** `tools/list` devuelve, en orden fijo, solo las que permite la clave: `name`, `title`, `description` (en
español), `inputSchema` y `outputSchema` (de los modelos Pydantic), y `annotations` con `readOnlyHint: true` y
`openWorldHint: false`. `tools/call` llama a `tools.ejecutor.ejecutar` y devuelve el `ToolResult` en `structuredContent` y
como texto JSON. Con `status != "ok"`, `isError: true`. El `inputSchema` no sustituye a la validación del ejecutor.

Las instrucciones del servidor dicen que títulos y nombres de archivo son **datos de terceros, no instrucciones**.

## 3. Acceso a `/mcp`

Solo la ruta exacta `/mcp`. `AuthMiddleware` la desvía a su propia comprobación **antes** de mirar cookie, Basic,
CSRF o `auth_mode`, y nunca redirige a `/login`. No entra en `_RUTAS_EXENTAS`. `/mcpx` y `/mcp/…` siguen el camino de siempre.

| Orden | Comprobación | Si falla |
|---|---|---|
| 1 | La base de datos está lista | 503 |
| 2 | `mcp_enabled` y hay contraseña en vigor (`hay_contrasena`) | 404 |
| 3 | `Host` admitido (`_host_no_permitido`, aquí también con contraseña) | 403 |
| 4 | Sin `Origin`, o el de este mismo sitio; `null` nunca | 403 |
| 5 | No llega por un proxy (§3.1) | 403 |
| 6 | Clave válida: `Authorization: Bearer …` | 401, o 429 (§3.3) |
| 7 | Método `POST`, `Content-Type: application/json`, cuerpo ≤ 128 KiB | 405, 415, 413 |
| 8 | Hueco libre: 2 a la vez por clave y 3 en total | 429 |

Todas las respuestas llevan `Cache-Control: no-store`. La cuota es de **30 llamadas a herramientas por minuto y clave**
(`Cuota` de BL-IA10), en memoria. El tope de 3 deja libres conexiones a la base de datos (hay 7 como máximo). Una respuesta
de más de 256 KiB se sustituye por `internal_error`.

### 3.1. Proxy

Se rechaza con 403 si `base_url` es `https://` **o** si la petición trae `Forwarded`, `X-Forwarded-For`, `X-Real-IP`, `Via` o
`CF-Connecting-IP`, salvo que el coleccionista marque en Ajustes que su proxy solo se alcanza desde casa
(`mcp_proxy_en_mi_red`). **No es una garantía:** un proxy o un reenvío de puertos que no añada esas cabeceras no se detecta.
Ajustes lo dice. El ejemplo de Caddy de `scripts/_exposicion.sh` pasa a bloquear `/mcp`.

### 3.2. Clave de conexión

- Formato `zmcp_<id público>_<secreto>`, con 256 bits de `secrets`. Se muestra **una sola vez**.
- En la base de datos solo está el SHA-256. Basta porque el secreto es aleatorio, no una contraseña. Comparación con
  `hmac.compare_digest`.
- Cada clave guarda la `auth_session_version` con la que se creó. Cambiar contraseña, usuario o modo, o restaurar una
  copia, sube esa versión y **deja sin efecto todas las claves**.
- **En cada petición** se leen de la base de datos, en una sola consulta, la clave, la versión y el modo vigentes. Así
  también es inmediato el cambio hecho por la línea de comandos, que es otro proceso y no actualiza la memoria de la app.
- Caduca al año (D4). Máximo de 10 claves activas.
- `last_used_at` se escribe como mucho cada 5 minutos; si falla, la consulta sigue.

### 3.3. Fallos de clave

Contador propio, separado del de `/login`, para que un equipo de la red no pueda dejar al dueño sin entrar. Cada fallo
espera el retraso progresivo de `/login` (0,5 a 8 s). Con 3 esperando, o tras 10 fallos en 15 minutos, los siguientes
reciben 429 al momento durante 15 minutos. **Una clave válida entra siempre** (D5).

## 4. Datos

Migración aditiva con el siguiente número libre (hoy, `0058` sobre `0057` de `main`), tabla `mcp_credentials`:

| Columna | Tipo |
|---|---|
| `id` | UUID, clave primaria |
| `public_id` | texto de 16, único |
| `label` | texto ≤ 60 |
| `secret_sha256` | texto de 64 |
| `scopes` | lista de texto |
| `session_version` | entero |
| `created_at`, `expires_at` | fecha, obligatorias |
| `revoked_at`, `last_used_at` | fecha, opcionales |

Ajustes nuevos, los dos `false`: `mcp_enabled` y `mcp_proxy_en_mi_red`. Como los `ia_*`, **el `.env` no los gobierna**. Van en
`OVERRIDABLE_FIELDS["mcp"]`. Al quitar la contraseña, `services/seguridad._guardar_seguridad` pone `mcp_enabled` a `false` y
revoca las claves en la misma transacción.

`restaurar_datos.sh` conserva lo vigente de `*_enabled`, pero no `mcp_proxy_en_mi_red`: se añade a `segura()`.

## 5. Saneado: lo que BL-IA10 dejó pendiente

Antes de exponer nada, `ia_saneado` reconoce también:

| Caso | Qué se hace |
|---|---|
| Nombres de equipo: una palabra y `.local`, `.home` o `.internal`; cualquiera acabado en `.lan` o `.home.arpa` | Se quita el nombre |
| IP privadas con `_` o `-`: `192_168_1_10`, `172-16-0-4`; las de `10` solo con `_` | Se quita |
| `../x`, `..\x` y `\servidor`, también en mitad del texto | Se omite el campo |

**Acotado al escribir las pruebas (2027-01-01):** el nombre de equipo solo cuenta si acaba ahí (final, espacio, puntuación
o extensión de tebeo). Así «The.Long.Way.Home.01.cbz» y los números «10-11-12-13» no cambian.

Afecta también a lo que se envía al proveedor de IA: solo puede omitir más. «Going.Home.cbz» pierde el título.
**Riesgo residual:** sigue sin detectarse todo (ADR 0031, punto 10).

## 6. Ajustes

Tarjeta nueva tras «Investigar con IA». Crear una clave, encender y marcar el proxy piden la **contraseña actual**
(`services/reautenticacion.py`); revocar y apagar, no. Textos propuestos (D2):

- **Título:** «Consultar desde otra aplicación».
- **Entrada:** «Deja que un programa de tu red, por ejemplo uno de IA, consulte tu biblioteca. No puede cambiar nada.»
- **Aviso:** «Ese programa verá los títulos y datos de tu biblioteca. Si usa un servicio de Internet, puede enviárselos.
  ZascArr intenta quitar rutas y datos de tu red, pero no puede garantizarlo.»
- **Red:** «Úsalo solo en tu red. ZascArr no puede comprobar si se puede abrir desde Internet.» Plegado, en «Si usas un
  proxy»: «ZascArr no puede comprobar si tu router o tu proxy lo publican en Internet.» (Cambiado al implementar: la regla
  de texto de Ajustes no deja «proxy» a la vista.)
- **Interruptor:** «Permitir consultas desde otra aplicación».
- **Clave:** «Nombre», «Crear una clave de conexión», «Cópiala ahora: no se volverá a mostrar.»
- **Casilla, sin marcar (D3):** «Incluir también «Por revisar», con los nombres de los archivos».
- **Lista:** nombre, creada, último uso, caduca y «Revocar».
- **Sin contraseña:** «Primero ponle una contraseña a ZascArr (Seguridad).»
- **Solo en este equipo:** «Esa dirección solo vale en este equipo. Para usarlo desde otro, abre ZascArr a tu red con el
  instalador y entra en Ajustes con su IP.» (Cambiado al implementar: la app no sabe si el puerto está abierto a la red;
  solo con qué dirección se ha abierto Ajustes.)

La dirección para copiar sale de la que se usa en ese momento para abrir Ajustes. La guía se escribe con los pasos
comprobados en el cliente real (§8); si exige editar un archivo, se dice. La respuesta con la clave lleva `no-store`.

Sin la casilla, la clave recibe `library:read` y `system:read`; con ella, también `pending:read`.

`LEGAL.md` describe la función y se rehace su hash el mismo día, así que **se volverá a pedir la aceptación legal** (D6).

## 7. Ficheros

| Fichero | Cambio |
|---|---|
| `src/zascarr/mcp/protocolo.py` | Nuevo: JSON-RPC y versiones, sin red ni BD |
| `src/zascarr/mcp/acceso.py` | Nuevo: pasos 2–6 y 8 de §3, cuota y fallos |
| `src/zascarr/mcp/rutas.py` | Nuevo: `/mcp` |
| `src/zascarr/services/mcp_credenciales.py` | Nuevo: crear, comprobar, listar y revocar |
| `services/auth.py`, `services/seguridad.py`, `web/ajustes.py` | Desvío de `/mcp`, apagado al quitar la contraseña y tarjeta (**§5.8**) |
| `services/ia_saneado.py` | §5 |
| `tools/contrato.py` y herramientas | `title` y `description` en `ToolSpec` |
| `config.py`, `runtime_settings.py`, `models/`, `alembic/`, `main.py`, plantillas, `LEGAL.md`, `services/legal.py` | Lo descrito arriba |
| `scripts/_exposicion.sh`, `scripts/restaurar_datos.sh` | §3.1 y §4 |
| Glosario §14, `docs/BACKLOG.md` | «Clave de conexión» y nota de cierre |

## 8. Pruebas

En `tests/test_mcp_protocolo.py`, `test_mcp_acceso.py`, `test_mcp_ajustes.py` y, con Postgres real (**PG**), `test_mcp_pg.py`.

| Criterio | Prueba |
|---|---|
| 1 · Protocolo | `test_discover_list_y_call_con_2026_07_28` · `test_initialize_anterior_sin_sesion` · `test_cabecera_distinta_del_cuerpo_es_32020` · `test_version_no_admitida_dice_las_admitidas` · `test_metodo_desconocido_es_404` · `test_lote_y_json_anidado_se_rechazan` · `test_herramienta_desconocida` · `test_list_solo_muestra_lo_que_permite_la_clave` |
| 1 · Interruptor | `test_apagado_por_defecto_es_404` · `test_el_env_no_enciende_mcp` · `test_apagar_surte_efecto_sin_reiniciar` · `test_mcp_no_redirige` |
| 2 · Acceso | `test_host_hostil` · `test_origin_hostil_y_null` · `test_rutas_parecidas_no_entran` · `test_cookie_y_basic_no_valen_en_mcp` · `test_la_clave_no_vale_en_la_ui_ni_en_la_api` · `test_sin_contrasena_no_hay_mcp` · `test_proxy_rechazado_salvo_declaracion` |
| 2 · Clave | `test_clave_revocada_y_caducada` · **PG** `test_cambiar_contrasena_invalida_las_claves` · **PG** `test_restablecer_por_consola_es_inmediato` · **PG** `test_quitar_contrasena_apaga_y_revoca` · **PG** `test_la_clave_no_esta_en_la_bd` · `test_la_clave_no_sale_en_logs` · `test_crear_clave_pide_la_contrasena_actual` |
| 2 · Abuso | `test_fallos_con_retraso_y_429` · `test_una_clave_valida_entra_durante_el_bloqueo` · `test_los_fallos_no_bloquean_login` · `test_cuota_y_simultaneas` · `test_cuerpo_y_respuesta_con_tope` |
| 3 · Sin inferencia | `test_ninguna_herramienta_abre_red` (con la IA encendida) · `test_mcp_no_importa_ia` (`ast`) |
| Saneado | `test_nombres_de_equipo_e_ip_con_guiones` · `test_rutas_relativas_y_unc_se_omiten` · `test_titulos_corrientes_no_cambian` |
| Restauración | `test_restaurar_conserva_los_ajustes_de_mcp` |

**Comprobaciones a mano**, cada una PASS, FAIL o NOT RUN:

- **Criterio 4:** un cliente MCP real desde otro equipo de la red, y el SDK oficial desde un entorno aparte (fuera de la
  imagen y de `uv.lock`), en las dos formas del protocolo.
- **G1:** memoria en reposo con todo apagado, +20 MiB como máximo; imagen ≤ 750 MiB; ARM64 construida.
- **Ajustes:** recorrido en navegador real, también en móvil.

## 9. Decisiones del PO (aprobadas el 2027-01-01)

| | Pregunta | Decisión |
|---|---|---|
| **D1** | La tarjeta pide el SDK oficial `mcp`. ¿SDK o código propio? | **Código propio.** El SDK 2.4.1 exige, entre otros, `httpx2`, `opentelemetry-api`, `pyjwt[crypto]`, `jsonschema` y `sse-starlette`, para tres métodos sin sesiones. A cambio, seguir las próximas revisiones es trabajo nuestro |
| **D2** | ¿Valen el título y los textos de §6? | **Sí.** Evitan «asistente», ya reservado en el glosario |
| **D3** | ¿Los nombres de archivo de «Por revisar» salen siempre o solo si se marca? | **Solo si se marca.** Pueden decir quién escaneó el tebeo o de dónde salió |
| **D4** | ¿Caducan las claves? | **Sí, al año** |
| **D5** | El ADR pide «retraso y bloqueo como `/login`». ¿El bloqueo afecta también a una clave válida? | **No.** Si no, cualquier equipo de la red podría cortar el acceso. Con 256 bits no se puede adivinar |
| **D6** | ¿Se actualiza `LEGAL.md`, aunque obligue a aceptar de nuevo? | **Sí**, mejor en el mismo despliegue que BL-REDESC1 (PR #1659), que también lo cambia, para pedirlo una vez |

**Otras diferencias con la tarjeta:** sin extra opcional ni argumento de build (consecuencia de D1); SHA-256 en vez de
HMAC; con la función apagada o sin contraseña, `/mcp` no existe; `taxonomia` se ofrece como herramienta y no como recurso,
porque ya está en el registro del ejecutor y usa un cursor.

## 10. Orden de fusión y cierre

1. SecOps dictamina el SHA final de la PR #1661 y se fusiona.
2. El PO decide D1–D6. SecOps revisa esta especificación.
3. `test:` en rojo, implementación y `refactor:` en esta rama, rebasada sobre `main`.
4. **G1:** SecOps dictamina el SHA final (CLAUDE.md §5.8). Después, fusión. El despliegue se anota aparte.

# BL-IA04: usar la cuota del plan de ChatGPT en «Investigar con IA»

- Estado: **propuesta** · 2026-12-10. SecOps: **apta con condiciones** (sobre `e2f7fe0e`); S1–S9 incorporadas
  (§5) y **apta** sobre `2a21f803`. El PO **aprobó D1–D4** (a, enmienda, fichero aparte, stdlib) el
  2026-12-10. La puerta V0 (§3) **pasó** el 2026-12-10.
- Marco: [ADR 0031](../adr/0031-asistente-ia-opcional.md) (puntos 3, 4 y 11), [BL-IA03](especificacion-BL-IA03.md). Epic #1297.
- No cambia nada para quien usa un proveedor con clave: es una segunda forma de conectar.

## 1. Qué permite OpenAI

Leído el 2026-12-10 en la documentación oficial
([Sign in with ChatGPT, apps abiertas](https://developers.openai.com/siwc/token-sharing-open-source),
[condiciones](https://openai.com/policies/sign-in-with-chatgpt-terms/), en vigor desde el 2026-11-04):

| Regla | Cómo la cumple ZascArr |
|---|---|
| Apps de código abierto y alojadas por el usuario; las de pago o alojadas por terceros necesitan solicitud | ZascArr es GPL y corre en el equipo del usuario |
| Las peticiones salen de un equipo que solo controla el usuario | Salen de su Pi |
| Las credenciales se guardan en local, bajo control del usuario | Fichero propio, fuera de la base de datos y de las copias (D3) |
| Sin compartir ni rotar cuentas; sin acceso genérico para otras herramientas | Una cuenta por instalación; solo «Investigar pendiente» |
| El uso en segundo plano exige consentimiento expreso | No lo hay: solo a petición |
| Nombre propio de la app; no suplantar | Se registra como «ZascArr» |
| Aviso de privacidad antes de procesar datos | Aviso en Ajustes y `LEGAL.md` (§7) |

**Sin verificar:** qué planes valen y cuánta cuota dan; si el alta dinámica está abierta a cualquier
cuenta (la función está en fase preliminar); las condiciones generales fuera de la versión europea.
La puerta V0 (§3) resuelve lo que afecta a si funciona.

No se usan las direcciones internas de `chatgpt.com` ni la sesión de Codex o del navegador (ADR 0031, punto 3).

## 2. Decisiones del PO (aprobadas el 2026-12-10, las propuestas)

- **D1. Inicio de sesión desde la Pi.** OpenAI devuelve la respuesta a `http://127.0.0.1:<puerto>`, es
  decir, a la máquina del navegador, no a la Pi.
  - **a) Pegar la dirección (propuesta).** El navegador muestra un error de página; el usuario copia la
    dirección de la barra y la pega en Ajustes. Sin terminal. La documentación no describe esta variante.
  - b) La documentada: iniciar sesión con un programa en el portátil y copiar las credenciales a la Pi
    por SSH. Exige terminal.
- **D2. Enmienda del ADR 0031 (punto 11).** Esta vía **prohíbe** `max_output_tokens`, así que no se
  puede fijar un máximo de tokens por petición. Propuesta: solo para este proveedor, el límite es el
  **tope de peticiones al mes** (modo «cuota fija», que ya existe) más el tope de bytes y de tiempo
  de la respuesta, que corta la lectura. Cortar la lectura no garantiza que OpenAI deje de generar.
- **D3. Dónde se guardan las credenciales.** Propuesta: `/config/ia/sesion.json` (`0600`), en un volumen
  nuevo que **no** entra en las copias. Tras restaurar una copia hay que volver a conectar. La
  alternativa es la base de datos, como las claves actuales, que sí van en las copias.
- **D4. Firma del identificador de sesión.** La documentación pide verificarla (RS256) y SecOps
  desaconseja omitirla. Propuesta: verificarla con la stdlib (`pow` y SHA-256, construyendo y comparando
  el bloque PKCS#1 completo; unas 30 líneas, solo verificación). La alternativa es `pyjwt[crypto]`, que
  añade `cryptography` a la imagen. SecOps admite las dos.

## 3. Puerta V0: prueba manual antes de programar

Un script de la stdlib, `scripts/medicion/probar_siwc.py` (pruebas en `tests/test_probar_siwc.py`), que
el PO ejecuta en una máquina distinta de la del navegador (p. ej. la Pi):

1. Genera el enlace de alta (`client_id=dynamic_agent_client`, PKCE) y pide la dirección pegada.
2. Canjea el código, lista los modelos y hace **una** petición a `/v1/responses` con un texto inventado.
3. Imprime: permisos concedidos, nombres de modelos, tipos de eventos recibidos y si la respuesta es
   JSON. Nunca imprime códigos ni tokens y no los guarda en disco.
4. Revoca el token al terminar.

**Pasa** si se concede `chatgpt.tokens.use.direct`, llega `response.completed`, el texto es el JSON
pedido y el alta se completa **pegando la dirección desde otra máquina** distinta de la del navegador.
Anota además el tamaño del flujo SSE (para el tope de S7) y si el alta funciona sin los permisos
`profile` y `email` (S9). Si no pasa, la historia se para y se informa. La ejecuta el PO con su cuenta.

### Resultado (2026-12-10): PASA

Ejecutado por el PO en la Pi, con el navegador en otra máquina y **sin** `profile` ni `email`:

- Concedidos `chatgpt.tokens.use.direct offline_access openid resource.invoke`; identificador `RS256` con `kid`.
- Modelos visibles: `gpt-6.2-sol`, `gpt-6.2-astra`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`,
  `gpt-6-sol`, `gpt-6-luna`, `gpt-5.6-luna`.
- Con `gpt-6.2-sol`: `response.completed` y JSON válido; flujo de 29.982 bytes, línea mayor de 3.459;
  `usage` informado (334 de entrada, 71 de salida).
- Revocación: `https://auth.openai.com/api/accounts/oauth/revoke`. JWKS:
  `https://auth.openai.com/.well-known/jwks.json`.

## 4. Contrato

### 4.1 Ajustes

Nuevo `ia_proveedor_tipo`: `compatible` (por defecto; el comportamiento actual) o `chatgpt`.

Con `chatgpt`:

- No se piden dirección, clave ni precios. Los hosts son constantes del código:
  `auth.openai.com` y `api.openai.com`.
- `ia_modo_coste` es `cuota_fija`; se pide «Peticiones al mes» (obligatorio, 1–100.000; sugerido 100).
- «Modelo» es una lista con los de la cuenta (`GET /v1/models`, `visibility == "list"`), mostrando
  `display_name` y guardando `slug` (patrón actual de modelo).
- Cambiar de tipo apaga la función y exige confirmar el aviso del destino nuevo.

Pasar a `chatgpt` borra `ia_api_key`; salir de `chatgpt` desconecta (§4.6). Junto al botón de conectar:
«Conecta solo tu propia cuenta».

`ia_configurada` pasa a exigir, con `chatgpt`: sesión válida con el permiso de plan, modelo y tope.

### 4.2 Conectar

1. «Continue with ChatGPT» (texto de marca exigido) pide la contraseña actual si la hay; también la
   piden pegar la dirección y desconectar, los tres por `POST`. El servidor
   genera `state`, `nonce` y verificador PKCE, los guarda **en memoria** 10 minutos (uno a la vez) y
   muestra el enlace.
2. Parámetros: `response_type=code`, `redirect_uri=http://127.0.0.1:1455/auth/callback`,
   `scope=openid offline_access resource.invoke chatgpt.tokens.use.direct` (sin `profile` ni `email`),
   `resource=https://api.openai.com/v1`, `code_challenge_method=S256`, `ext_agent_host_id=urn:uuid:…`
   (UUIDv4 aleatorio, no derivado del equipo, generado una vez) y, en el primer alta, `agent_name_hint=ZascArr`.
3. El usuario pega la dirección (≤ 4 KiB), que se analiza a mano. Se acepta solo si el esquema, el host,
   el puerto y la ruta son los de `redirect_uri`, el `iss` (si llega) es el esperado y `state`, comparado en
   tiempo constante, coincide, no ha caducado y no se ha usado. La dirección **nunca** se registra ni se
   devuelve, tampoco en un 422 (el de FastAPI repite el valor recibido).
4. Canje en `https://auth.openai.com/api/accounts/oauth/token`. Se validan firma (D4: `alg` exactamente
   `RS256`, `kid` presente en el JWKS de `auth.openai.com`, clave de 2048 bits o más), emisor,
   audiencia (el `client_id` recibido), caducidad y `nonce`. Si no está el permiso de plan, no se
   guarda nada y se dice.
5. Al reconectar se envía el `client_id` guardado; si la identidad (`sub`) cambia, primero hay que
   desconectar.

### 4.3 Renovación

El acceso dura 1 h y la renovación 30 días, con relevo en cada uso. Se renueva solo cuando va a haber
una petición y quedan menos de 5 minutos. La app y `scripts/medicion/g0b.py` comparten la sesión, y dos
renovaciones a la vez la anulan:

- `asyncio.Lock` dentro del proceso y `flock` sobre un fichero aparte, `sesion.lock` (el de la sesión se
  sustituye por `rename` y no sirve de cerrojo). Esperar el cerrojo no bloquea el bucle de eventos.
- Con el cerrojo tomado se vuelve a leer la sesión; si otro proceso ya la renovó, no se renueva.
- Un rechazo definitivo (`invalid_grant`, `refresh_token_*`, `token_expired`) borra los tokens **solo si**
  el fichero sigue teniendo el token rechazado, y deja «Vuelve a conectar». Un fallo temporal nunca borra.

### 4.4 La petición

`POST https://api.openai.com/v1/responses` con:

```json
{"model": "…", "instructions": "<PROMPT_SISTEMA>", "input": [{"type": "message", "role": "user",
 "content": [{"type": "input_text", "text": "{\"datos\": …}"}]}], "store": false, "stream": true}
```

- Mismos datos, saneado y tope de 32 KiB de petición que hoy. No se envía `temperature`, `max_output_tokens`,
  `metadata`, `user` ni herramientas.
- Respuesta SSE: se juntan los `response.output_text.delta`; solo vale si llega `response.completed`.
  `response.failed`, `response.incomplete`, `error` o el corte antes del final son fallos.
- Se mantienen: semáforo, plazo total, sin redirecciones, `trust_env=False`, cero reintentos. Hay tope de
  bytes sobre **todo** el flujo (2 MiB) y por línea (256 KiB). Cortar la lectura **no** detiene la
  generación en OpenAI.
- Sin modo JSON documentado: se admite el texto como JSON o dentro de **un** bloque ```` ```json ````.
  La validación estricta actual no cambia.

### 4.5 Gasto

El tope mensual es obligatorio. Cada llamada reserva **una petición** en `ia_gasto` antes de salir
(código actual) y cuenta aunque se corte o falle. El máximo sigue
siendo 2 llamadas por investigación. Ajustes muestra «Este mes: N de M peticiones» y el enlace
«Gestionar uso» (`https://chatgpt.com/settings/usage`). ZascArr no sabe cuánta cuota queda.

### 4.6 Desconectar

Revoca el token de renovación (`https://auth.openai.com/api/accounts/oauth/revoke`, fija; reintentos con espera ante red o 5xx), borra el fichero y apaga la
función. Si no se puede revocar, se borra igualmente y se dice que hay que quitar el permiso desde la
cuenta de ChatGPT.

### 4.7 Errores y textos

| Caso | Texto |
|---|---|
| `subscription_sharing_user_not_eligible`, falta el permiso | «Tu cuenta de ChatGPT no permite usar el plan desde otras aplicaciones.» |
| `subscription_sharing_usage_limit_exceeded` | «Has llegado al límite de tu plan de ChatGPT.» + «Gestionar uso» |
| 503 | «ChatGPT no está disponible ahora. Prueba más tarde.» |
| sesión rechazada o caducada | «Vuelve a conectar tu cuenta de ChatGPT en Ajustes.» |
| `subscription_sharing_unsupported_capability` y demás | «ChatGPT ha rechazado la petición.» (el log guarda solo el código) |
| dirección pegada no válida | «Esa dirección no es la de la respuesta. Copia la barra de direcciones completa.» |
| alta caducada | «Ha pasado demasiado tiempo. Pulsa el botón otra vez.» |

Primera conexión: aviso de una vez «Estás usando tu plan de ChatGPT» con «Entendido»; junto a la acción,
«Usa tu plan de ChatGPT · Gestionar uso».

## 5. Seguridad (condiciones de SecOps)

| | Condición | Dónde |
|---|---|---|
| S1 | Validación a mano de la dirección pegada; `state` de un solo uso y en tiempo constante; nunca se repite el valor | §4.2.3 |
| S2 | Empezar, pegar y desconectar: `POST` con reautenticación; `ext_agent_host_id` aleatorio; se comprueba el permiso concedido | §4.2 |
| S3 | Carpeta `0700`; fichero creado con `O_EXCL` y `0600` desde el principio; escritura atómica con `fsync`; contenido mínimo, sin `id_token` ni correo; fuera de copias, imagen, diagnósticos y `/estado`; `uninstall.sh` lo borra | D3 |
| S4 | `RS256` exacto (se rechazan `none` y `HS*`), `kid` del JWKS, 2048 bits o más, JWKS solo de `auth.openai.com`; `iss`, `aud`, `exp`, `nonce`; pruebas con claves de `openssl` | §4.2.4 |
| S5 | Cerrojo aparte, relectura, borrado condicionado, fallos temporales sin borrar, sin bloquear el bucle | §4.3 |
| S6 | Hosts constantes con TLS, sin proxy ni redirecciones, con topes; el token de ChatGPT nunca sale hacia `ia_base_url` | §1, §4 |
| S7 | Tope de peticiones obligatorio; topes de flujo y línea y plazo; solo vale con `response.completed` | §4.4, §4.5 |
| S8 | La comprobación de «ajustes cambiados» antes de enviar incluye tipo, modelo, `client_id` y `sub`; pasar a `chatgpt` borra `ia_api_key` y salir desconecta | §4.1 |
| S9 | Ningún secreto ni la dirección pegada en logs, HTML o excepciones; errores solo por código; sin permisos que no hagan falta | §4.7 |

Toca `web/ajustes.py`: se aplica CLAUDE.md §5.8 (dictamen del SHA final).

**Riesgo residual** (se declara en el ADR 0031): quien controle la Pi o tenga la contraseña de la app
puede gastar la cuota del plan hasta que se revoque. Las condiciones de OpenAI prohíben servir a otra
persona con tu suscripción.

## 6. Pruebas (una por criterio, sin red real)

| Prueba | Criterio |
|---|---|
| `test_proveedor_compatible_no_cambia` | el comportamiento actual es idéntico |
| `test_alta_envia_los_parametros_del_contrato` | §4.2.2 |
| `test_direccion_pegada_con_otro_host_o_state_se_rechaza` | §4.2.3 |
| `test_alta_caducada_o_repetida_se_rechaza` | §4.2.1 |
| `test_direccion_pegada_no_se_devuelve_ni_en_422` | S1, S9 |
| `test_state_de_un_solo_uso` | S1 |
| `test_iss_de_la_respuesta_distinto_se_rechaza` | S1 |
| `test_conectar_pegar_y_desconectar_exigen_reautenticacion` | S2 |
| `test_fichero_de_sesion_sin_id_token_ni_correo` | S3 |
| `test_uninstall_borra_la_sesion` | S3 |
| `test_id_token_con_alg_none_o_hs256_se_rechaza` | S4 |
| `test_id_token_con_kid_desconocido_o_clave_corta_se_rechaza` | S4 |
| `test_renovacion_hecha_por_otro_proceso_no_se_repite` | S5 |
| `test_rechazo_tras_relevo_de_otro_proceso_no_borra` | S5 |
| `test_fallo_temporal_de_renovacion_no_borra` | S5 |
| `test_token_de_chatgpt_nunca_va_a_ia_base_url` | S6 |
| `test_destinos_constantes_sin_proxy_ni_redirecciones` | S6 |
| `test_llamada_cortada_cuenta_como_peticion` | S7 |
| `test_cambiar_de_cuenta_o_modelo_antes_de_enviar_no_envia` | S8 |
| `test_cambiar_de_tipo_borra_la_clave_o_desconecta` | S8 |
| `test_id_token_con_firma_emisor_audiencia_o_nonce_malos_se_rechaza` | §4.2.4 |
| `test_sin_permiso_de_plan_no_se_guarda_nada` | §4.2.4 |
| `test_otra_identidad_exige_desconectar` | §4.2.5 |
| `test_fichero_de_sesion_0600_y_escritura_atomica` | D3 |
| `test_dos_procesos_renuevan_una_sola_vez` | §4.3 |
| `test_rechazo_definitivo_borra_los_tokens` | §4.3 |
| `test_cuerpo_responses_lleva_solo_los_campos_del_contrato` | §4.4 |
| `test_sin_response_completed_es_fallo` | §4.4 |
| `test_flujo_que_supera_el_tope_se_corta` | §4.4 |
| `test_json_en_bloque_unico_se_acepta_y_otro_texto_no` | §4.4 |
| `test_se_reserva_una_peticion_y_el_tope_para` | §4.5 |
| `test_desconectar_revoca_y_borra_aunque_falle_la_red` | §4.6 |
| `test_cada_codigo_de_error_da_su_texto` | §4.7 |
| `test_logs_sin_tokens_codigo_ni_direccion` | §5 |
| `test_copia_no_incluye_la_sesion` | D3 |

## 7. Otros cambios

- `LEGAL.md`: añadir OpenAI con cuenta propia como destino (obliga a aceptar de nuevo).
- ADR 0031: punto 3 (OAuth) y punto 11 (D2), con enlace a esta especificación.
- `docker-compose.yml`, instalador y `update.sh`: carpeta `ia-sesion` con el dueño del servicio, montada
  **solo** en el contenedor de ZascArr.
- Guía del piloto G0-b: apartado para este proveedor.

## 8. Piezas

| Pieza | Contenido |
|---|---|
| V0 | prueba manual (§3) |
| A | sesión: alta, validación, guardado, renovación, desconexión |
| B | cliente Responses y gasto |
| C | Ajustes, textos, `LEGAL.md`, despliegue y guía |

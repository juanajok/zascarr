# BL-IA04: usar la cuota del plan de ChatGPT en «Investigar con IA»

- Estado: **propuesta** · 2026-12-10. Pendiente de las decisiones del PO (§2) y del dictamen de SecOps (ADR 0031, C8).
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

## 2. Decisiones del PO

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
- **D4. Firma del identificador de sesión.** La documentación pide verificarla (RS256). Propuesta:
  añadir `pyjwt[crypto]`, única dependencia nueva. La alternativa es no verificar la firma, admisible
  en OpenID Connect cuando el dato llega directamente por TLS, pero distinto de lo que pide OpenAI.

## 3. Puerta V0: prueba manual antes de programar

Un script de la stdlib, `scripts/medicion/probar_siwc.py`, que se ejecuta en el portátil del PO:

1. Genera el enlace de alta (`client_id=dynamic_agent_client`, PKCE) y pide la dirección pegada.
2. Canjea el código, lista los modelos y hace **una** petición a `/v1/responses` con un texto inventado.
3. Imprime: permisos concedidos, nombres de modelos, tipos de eventos recibidos y si la respuesta es
   JSON. Nunca imprime códigos ni tokens y no los guarda en disco.
4. Revoca el token al terminar.

**Pasa** si se concede `chatgpt.tokens.use.direct`, llega `response.completed` y el texto es el JSON
pedido. Si no pasa, la historia se para y se informa. La ejecuta el PO con su cuenta.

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

`ia_configurada` pasa a exigir, con `chatgpt`: sesión válida con el permiso de plan, modelo y tope.

### 4.2 Conectar

1. «Continue with ChatGPT» (texto de marca exigido) pide la contraseña actual si la hay. El servidor
   genera `state`, `nonce` y verificador PKCE, los guarda **en memoria** 10 minutos (uno a la vez) y
   muestra el enlace.
2. Parámetros: `response_type=code`, `redirect_uri=http://127.0.0.1:1455/auth/callback`,
   `scope=openid profile email offline_access resource.invoke chatgpt.tokens.use.direct`,
   `resource=https://api.openai.com/v1`, `code_challenge_method=S256`, `ext_agent_host_id=urn:uuid:…`
   (generado una vez) y, en el primer alta, `agent_name_hint=ZascArr`.
3. El usuario pega la dirección. Se acepta solo si el esquema, el host, el puerto y la ruta son los de
   `redirect_uri`, `state` coincide y no ha caducado. La dirección **nunca** se registra ni se devuelve.
4. Canje en `https://auth.openai.com/api/accounts/oauth/token`. Se validan firma (D4), emisor,
   audiencia (el `client_id` recibido), caducidad y `nonce`. Si no está el permiso de plan, no se
   guarda nada y se dice.
5. Al reconectar se envía el `client_id` guardado; si la identidad (`sub`) cambia, primero hay que
   desconectar.

### 4.3 Renovación

El acceso dura 1 h y la renovación 30 días, con relevo en cada uso. Se renueva solo cuando va a haber
una petición y quedan menos de 5 minutos. Un cerrojo de fichero (`flock`) cubre a la app y a
`scripts/medicion/g0b.py`, que corre en el mismo contenedor: dos renovaciones a la vez anulan la sesión.
Escritura atómica. Un rechazo definitivo (`invalid_grant`, `refresh_token_*`, `token_expired`) borra
los tokens y deja «Vuelve a conectar».

### 4.4 La petición

`POST https://api.openai.com/v1/responses` con:

```json
{"model": "…", "instructions": "<PROMPT_SISTEMA>", "input": [{"type": "message", "role": "user",
 "content": [{"type": "input_text", "text": "{\"datos\": …}"}]}], "store": false, "stream": true}
```

- Mismos datos, saneado y tope de 32 KiB que hoy. No se envía `temperature`, `max_output_tokens`,
  `metadata`, `user` ni herramientas.
- Respuesta SSE: se juntan los `response.output_text.delta`; solo vale si llega `response.completed`.
  `response.failed`, `response.incomplete`, `error` o el corte antes del final son fallos.
- Se mantienen: semáforo, plazo total, tope de bytes sobre **todo** el flujo, sin redirecciones,
  `trust_env=False`, cero reintentos.
- Sin modo JSON documentado: se admite el texto como JSON o dentro de **un** bloque ```` ```json ````.
  La validación estricta actual no cambia.

### 4.5 Gasto

Cada llamada reserva **una petición** en `ia_gasto` antes de salir (código actual). El máximo sigue
siendo 2 llamadas por investigación. Ajustes muestra «Este mes: N de M peticiones» y el enlace
«Gestionar uso» (`https://chatgpt.com/settings/usage`). ZascArr no sabe cuánta cuota queda.

### 4.6 Desconectar

Revoca el token de renovación (dirección de revocación del documento de descubrimiento de
`auth.openai.com`, fijada tras V0; reintentos con espera ante red o 5xx), borra el fichero y apaga la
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

## 5. Seguridad (condiciones propuestas para SecOps)

- Tokens, código, verificador y dirección pegada: nunca en logs, HTML, errores ni excepciones.
- Fichero `0600`, carpeta `0700`, fuera de copias y de la imagen.
- Conectar y desconectar son `POST` con la protección actual y reautenticación. Toca
  `web/ajustes.py`: se aplica CLAUDE.md §5.8 (dictamen del SHA final).
- Destinos fijos con TLS verificado; no pasan por `utils/url_portada.py` al no venir de datos.
- Riesgo residual: quien controle la Pi puede gastar la cuota del plan hasta que se revoque.

## 6. Pruebas (una por criterio, sin red real)

| Prueba | Criterio |
|---|---|
| `test_proveedor_compatible_no_cambia` | el comportamiento actual es idéntico |
| `test_alta_envia_los_parametros_del_contrato` | §4.2.2 |
| `test_direccion_pegada_con_otro_host_o_state_se_rechaza` | §4.2.3 |
| `test_alta_caducada_o_repetida_se_rechaza` | §4.2.1 |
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
- `docker-compose.yml`, instalador y `update.sh`: carpeta `ia-sesion` con el dueño del servicio.
- Guía del piloto G0-b: apartado para este proveedor.

## 8. Piezas

| Pieza | Contenido |
|---|---|
| V0 | prueba manual (§3) |
| A | sesión: alta, validación, guardado, renovación, desconexión |
| B | cliente Responses y gasto |
| C | Ajustes, textos, `LEGAL.md`, despliegue y guía |

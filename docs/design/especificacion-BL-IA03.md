# Especificación BL-IA03 — Agente «Investigar pendiente» (servicio, sin pantalla en «Por revisar»)

- **Historia:** BL-IA03 (épica #1297; tarjeta por crear). Es la historia del agente prevista en BL-IA02 §4.2 y §6.
- **Estado:** **aprobada por el PO** el 2026-12-07 (D1, D2 y D4–D6 tal como se propusieron; D3 y D7 cambiadas por el PO, §11). SecOps dictaminó `e3d2fbf9` **apto con condiciones** (R1–R7, incorporadas; R3 y R7 decididas por el PO). **Pendiente del dictamen sobre el SHA final**: no se programa nada hasta tenerlo.
- **Base:** `origin/main` `ca2e5a98` (ADR 0032 fusionado, dictamen de SecOps sobre `b82cfd9a`).
- **Marco:** [ADR 0031](../adr/0031-asistente-ia-opcional.md) (en vigor salvo lo que enmienda el 0032) y [ADR 0032](../adr/0032-agente-investigar-pendiente.md). Diseño: `docs/design/diseno-agente-investigar-pendiente.md` (PR #1438). Evaluación: [BL-IA02](especificacion-BL-IA02.md).
- **Observaciones de SecOps incorporadas:** O1 (§6.3), O2 (§6.1) y O3 (§4.2) del ADR 0032; R1 (§6.1), R2 y R3 (§3), R4 (§4.2), R5 (§5), R6 (§7) y R7 (§8) del dictamen sobre `e3d2fbf9`.

## 1. Qué entrega y qué no

**Entrega** el agente como **servicio de producción** y lo conecta a la evaluación G0-b:

| Pieza | Módulo | Qué hace |
|---|---|---|
| A | `web/ajustes.py` + plantilla | Tarjeta de Ajustes: activar, proveedor, clave, modelo, tarifas y presupuesto (§3) |
| B | `services/ia_proveedor.py` | Cliente del proveedor: dirección validada (C2), clave ligada al origen, una petición sin redirecciones (§5) |
| C | `services/ia_saneado.py` | Saneado saliente **único** (punto 4 del 0031, F1–F4) |
| D | `services/ia_mensaje.py` | Constructor del mensaje: **solo** la lista cerrada de §3.2 del 0032, con topes (§4) |
| E | `services/ia_coste.py` | Estimación y **reserva** del coste antes de cada llamada (§7) |
| F | `services/investigar_pendiente.py` | La investigación: recorrido, topes, validación, referencias locales, cerrojo, cancelación (§6) |
| G | `scripts/medicion/g0b.py` | `evaluar --estrategia agente` llama a F **por la misma ruta** (§8) |

**No entrega:**
- La **pantalla** en «Por revisar» (botón «Investigar», tarjeta de propuesta, formulario de aplicar). Es otra historia, **después de G0-b** y solo para las tareas aprobadas (0032 §6), con los términos que fije antes el glosario (0032 §9).
- La prueba 10 de 0032 §7 («el formulario de aplicar…») se cumple aquí **en el servicio** (§6.4, I18). La prueba del formulario va en la historia de pantalla.
- El MCP (punto 10 del 0031), el texto libre, las imágenes y la carpeta hacia el proveedor.

## 2. Interfaz del servicio

```python
@dataclass(frozen=True)
class EntradaInvestigacion:          # lo ÚNICO que recibe el servicio (S1)
    tarea: Literal["elegir_edicion", "encontrar_edicion", "identificar_numero"]
    nombre: str                      # nombre final del archivo, SIN sanear todavía
    carpeta: str | None              # carpeta inmediata: solo para la variante 5 de búsqueda
    analisis: Analisis               # título, número, año y volumen que da hoy el analizador
    catalogo: tuple[SerieCatalogo, ...]   # candidatas y coincidencias del catálogo

@dataclass(frozen=True)
class SerieCatalogo:
    edicion: str                     # "catalogo:<series_id>" (nunca sale; se traduce a r…)
    titulo: str; anio: int | None; volumen: int | None; editorial: str | None
    numeros: tuple[str, ...]         # números registrados
    ids_externos: Mapping[str, str]  # fuente → identificador (para la equivalencia)

async def investigar(entrada: EntradaInvestigacion, *, contexto: ContextoIA) -> Resultado
```

- **No hay campo** para ruta, `notes`, `ScanInformation`, `candidates` en bruto, `match_score` ni identificadores de archivo: el tipo no los admite. En producción, `entrada_desde_pendiente(db, file_id, tarea)` construye la entrada (§6.7). En G0-b, `entrada_desde_foto(foto)` hace lo mismo desde la foto congelada (§8).
- `ContextoIA` agrupa lo que el servicio necesita del entorno, con implementaciones de producción y dobles de prueba: ajustes de IA, cliente del proveedor, `buscar_en`, libro de coste, cerrojo y reloj.
- `Resultado`:
  - `edicion`: `catalogo:<id>`, `<fuente>:<id>` (alta) o `None`;
  - `numero`: un número o `None` («por confirmar»);
  - `estado`: `propuesta`, `abstencion`, `parcial` o `no_disponible`;
  - `motivo`: un código de §6.5;
  - `evidencia`: la construye el código, campo a campo (§6.4);
  - `consultas`: tuplas `Consulta` del botón, con el campo nuevo `origen` = `codigo` o `modelo`;
  - `sin_comprobar`: fuentes o consultas que no se pudieron hacer;
  - `llamadas`, `coste_reservado` y `texto_modelo` (texto plano, ≤ 300 caracteres, §6.4);
  - `investigacion_id`, opaco, para el mapa de referencias del servidor (§6.4).

## 3. Activación en Ajustes (pieza A)

Tarjeta nueva en Ajustes. Toca `web/ajustes.py`, así que **CLAUDE.md §5.8**: no se fusiona sin el dictamen de SecOps del SHA final.

| Campo | Tipo y validación | Por defecto |
|---|---|---|
| `ia_enabled` | booleano; solo se puede encender si se ha **mostrado** el aviso del punto 4 del 0031 en esa misma página (marca de formulario) | `false` (también tras actualizar: la migración no lo enciende) |
| `ia_base_url` | C2: `https://`, o `http://` solo si resuelve a la LAN privada; sin credenciales, query ni fragmento; rechaza loopback, enlace local, multidifusión y no especificadas. Se guarda la **clase** (pública o privada) | vacío |
| `ia_api_key` | secreto (`SECRET_FIELDS`): nunca vuelve al navegador ni a logs; **se borra si cambia el origen** (esquema, host normalizado, puerto efectivo) | vacío |
| `ia_modelo` | texto ≤ 100, `[A-Za-z0-9._:/-]` | vacío |
| `ia_modo_coste` | `por_uso` o `cuota_fija` | `por_uso` |
| `ia_tarifa_entrada_eur_mtok`, `ia_tarifa_salida_eur_mtok` | decimal **> 0**, ≤ 1000; **obligatorias** en `por_uso`, con la fecha en que se fijaron. Una tarifa 0 se rechaza: el presupuesto dejaría de limitar (A1, C7). Un proveedor gratuito o local se configura en `cuota_fija` (R2) | vacío ⇒ la función no se ofrece (A1) |
| `ia_presupuesto_mensual_eur` | decimal > 0, ≤ 1000 | **5** |
| `ia_peticiones_mes` | entero 1–100 000, solo en `cuota_fija` | vacío |

- **Contraseña actual** (R3, decisión del PO): con `auth_mode` distinto de `none`, **activar** la IA, **cambiar `ia_base_url`** y **guardar `ia_api_key`** exigen la contraseña actual (`services/reautenticacion.py`). Apagarla no la exige. Sin contraseña configurada no se puede pedir, y Ajustes lo dice junto a la tarjeta.
- Sin proveedor, modelo, clave o tarifas válidas, la función **no se ofrece**: `investigar` devuelve `no_disponible` sin tráfico.
- Ningún proveedor viene preconfigurado, y DeepSeek no aparece en la interfaz.
- Textos visibles: el aviso literal del punto 4 del 0031, el del presupuesto del punto 11 («no es una garantía del importe facturado… fija también un límite en tu proveedor») y, con `http://`, el aviso de datos sin cifrar. El nombre de la tarjeta lo fija antes el glosario (§11, D5).
- `LEGAL.md` describe la integración, y su hash nuevo pide otra vez la aceptación (punto 4 del 0031).

### 3.1 Interfaz de la pieza A (concretada al empezar las pruebas, 2026-12-08)

- **Campos en `config.py`**, todos con el valor por defecto de la tabla. Se añaden también `ia_base_url_clase` (`""`, `publica` o `privada`, interno, no editable) e `ia_tarifas_fecha` (fecha ISO del último cambio de tarifas). Las tarifas y el presupuesto se guardan como texto decimal (`"0.27"`), no como coma flotante.
- **El `.env` no gobierna la IA** (como las fuentes, ADR 0013): un validador de `Settings` devuelve todos los `ia_*` a su valor por defecto al construirse. Solo Ajustes (override en caliente de `runtime_settings`) los cambia. Así, ni `IA_ENABLED=true` ni una clave en el `.env` se saltan el aviso, la contraseña o el vínculo de la clave con el origen.
- `ia_api_key` entra en `SECRET_FIELDS`. Para borrarla al cambiar el origen, `RuntimeSettingsService.borrar_secreto(campo)` (solo admite `ia_api_key`): `save()` trata un secreto vacío como «no cambiar».
- **Servicio** `services/ia_ajustes.py` (la regla vive aquí; el router solo la llama):
  - `FormularioIA`: los campos del formulario como texto, más `aviso_mostrado` y `contrasena_actual`.
  - `async guardar_ia(db, form, *, settings, resolutor) -> ResultadoIA(error, campo, cambios, clave_borrada)`. Orden (K4 de SecOps sobre `9bb05cc3`): (1) forma de cada campo (sin red ni secretos), también la de la clave (K5: ASCII visible, sin espacios, ≤ 500, mensaje fijo); (2) contraseña actual si se activa, cambia la URL o llega una clave, **antes de resolver** el nombre (así no se puede sondear la red interna sin la contraseña); (3) dirección: sintaxis y clase (`ia_proveedor.clasificar`); si la URL es la misma y solo cambia la clase, la contraseña se pide aquí; (4) si cambia el origen sin clave nueva, **se borra la clave antes** de guardar la dirección (K2: nunca conviven en memoria el origen nuevo y la clave vieja); (5) un único `save` con un diccionario literal. Un rechazo no guarda nada.
  - `exige_contrasena(settings, form, url_normalizada) -> bool`: `hay_contrasena(settings)` y además activar (`False → True`), cambiar la dirección normalizada o escribir una clave. Apagar o cambiar solo modelo, tarifas o presupuesto no la pide.
  - `ia_configurada(settings) -> bool`: activada, dirección con clase, clave, modelo y, en `por_uso`, las dos tarifas; en `cuota_fija`, `ia_peticiones_mes ≥ 1`. Es la condición de «la función se ofrece» (§3); la usará F.
- **Reglas de forma** (texto fijo por error, nunca el valor escrito):
  - Decimales: admiten coma o punto; tarifas `0 < x ≤ 1000`; presupuesto `0 < x ≤ 1000`. Una tarifa `0` se rechaza siempre (R2).
  - Activar en `por_uso` exige las dos tarifas; en `cuota_fija`, `ia_peticiones_mes`. Activar exige también dirección, modelo y una clave (escrita ahora o ya guardada para ese mismo origen).
- **Marca del aviso ligada al destino** (decisión del PO de 2026-12-08, observación (a) de SecOps sobre `9bb05cc3`): antes de activar, la persona ve a qué destino irán los datos.
  - `aviso_mostrado` = `marca_aviso(settings, origen)`: HMAC-SHA256, con `secret_key`, de `ia-aviso|<esquema>|<host>|<puerto efectivo>` del origen que nombra el aviso pintado. Sin `secret_key` no hay marca válida (falla cerrado).
  - Si tras guardar la IA quedaría **activada** (al activarla o con ella ya activa) y la marca no es la del origen **normalizado** enviado (falta, no es válida o es de otro origen), **no se rechaza ni se activa**: se guarda todo lo demás con `ia_enabled = false` y la respuesta pinta, fuera de banda, el aviso del **nuevo destino** con su marca, y los textos «Investigar con IA: guardado, todavía sin activar.» y «Revisa a quién se enviarán los datos: <host>. Si estás de acuerdo, pulsa «Guardar» otra vez.» (nunca «ya activo»). El segundo envío, con esa marca, la activa.
  - Escribir el mismo origen de otra forma (mayúsculas, punto final, puerto por defecto explícito, otra ruta) no pide repetir la confirmación.
  - Cambiar las tarifas fija `ia_tarifas_fecha` a la fecha del servidor.
  - Con la IA apagada se puede guardar una configuración incompleta: lo escrito se valida igual.
- **Origen** = (esquema, host en minúsculas sin punto final, puerto efectivo). Si cambia y no llega clave nueva, la clave guardada se borra y se avisa: «Has cambiado la dirección: vuelve a escribir la clave».
- **Router** `POST /ui/ajustes/guardar/ia`: todos los parámetros `str = Form(default="")`, sin restricciones (un 422 devolvería la clave, como en Seguridad). La respuesta nunca lleva la clave ni la contraseña; el campo de la clave siempre se pinta vacío («ya guardada — deja en blanco para no cambiarla»).
- **Tarjeta** `id="ajustes-ia"` en «Tu ZascArr», con el nombre del glosario (D5): **«Investigar con IA»**. Sin «tokens», «agente» ni «LLM» en superficie (punto 13 del 0031): las tarifas se piden como «€ por millón, como las publica tu proveedor» de lo que se envía y de lo que responde. Ningún proveedor sugerido y ningún `placeholder` con un dominio real.

| Texto | Cuándo |
|---|---|
| Aviso del punto 4 del 0031, con `<proveedor>` = el host de la dirección (o «tu proveedor» si no hay) | Siempre, antes de la casilla de activar; lleva la marca `aviso_mostrado` de ese origen. Tras un cambio de destino, se repinta con el nuevo |
| «El presupuesto es una estimación de ZascArr y no es una garantía del importe facturado: fija también un límite en tu proveedor.» | Siempre, junto al presupuesto |
| «Con http:// los datos viajan sin cifrar por tu red.» | Dirección `http://` guardada |
| «Para pedir tu contraseña al activar o cambiar la dirección o la clave, primero ponle una contraseña a ZascArr (Seguridad).» | Sin contraseña configurada |

## 4. El mensaje al proveedor (piezas C y D)

### 4.1 Forma

Cada llamada es un `POST {ia_base_url}/chat/completions` con un cuerpo **JSON** (decisión D2):
- `model`;
- `messages`: un `system` fijo y versionado en el código, más un `user` con **un único objeto JSON** `{"datos": …}`;
- `response_format: {"type": "json_object"}`;
- `max_tokens: 4000` (decisión del PO, 2026-12-10; antes 800). DeepSeek razona por defecto y ese
  razonamiento consume el mismo límite: en una prueba real gastó 785 de 800 tokens en un caso fácil.
  Se conserva el razonamiento; un caso muy difícil aún puede cortarse y quedar como salida no válida;
- `temperature: 0`;
- `thinking: {"type": "disabled"}`, **solo** si el host de `ia_base_url` es exactamente `api.deepseek.com`
  (decisión del PO, 2026-12-11). En el piloto de G0-b, con el razonamiento por defecto, cerca de una de
  cada cinco llamadas agotó los 4.000 tokens y la salida quedó no válida. El parámetro es propio de
  DeepSeek: a ningún otro proveedor se le envía. Si la repetición del piloto sale peor, se retira.
  Pruebas: `test_el_mensaje_para_deepseek_desactiva_el_razonamiento`,
  `test_a_otro_proveedor_no_se_le_envia_thinking` y
  `test_investigar_con_deepseek_envia_el_razonamiento_desactivado`.

El `system` dice que todo lo que hay en `datos` es dato de terceros no fiable, describe la salida (§6.2) y prohíbe citar lo que no sea una referencia `r…`. No lleva ningún dato de la instalación.

### 4.2 Lista cerrada, con tope por campo (O3)

Solo estos campos, en este orden. Un campo que el saneado no puede dejar limpio se **omite**, y un valor fuera de rango también. Esta tabla **es** la lista; la prueba I1 compara las claves del mensaje con ella.

| Bloque | Campo | Tipo | Tope |
|---|---|---|---|
| `pendiente` | `nombre` | texto (F1–F4: último componente, cortado en `\`, NFC, sin control/salto/bidi, sin IP/URL/valores de la instalación; se omite si sigue pareciendo ruta) | 200 caracteres |
| | `titulo` | texto saneado | 200 |
| | `numero` | texto saneado | 16 |
| | `anio` | entero | 1800–2100 |
| | `volumen` | entero | 0–999 |
| `tarea` | — | enum | 3 valores |
| `fichas[]` | `ref` | `r` + 1–3 cifras | — |
| | `fuente` | enum `comic_vine`, `anilist`, `tebeosfera`, `gcd` | — |
| | `titulo` | texto saneado | 200 |
| | `anio_inicio`, `anio_fin` | entero | 1800–2100 |
| | `editorial` | texto saneado | 100 |
| | `volumen` | entero | 0–999 |
| | `numeros_declarados` | entero | 0–100 000 |
| | `pais`, `idioma` | texto saneado | 40 cada uno |
| | `tipo` | enum `coleccion`, `saga`, `otro` | — |
| `catalogo[]` | `ref` | `r` + 1–3 cifras | — |
| | `titulo`, `editorial` | texto saneado | 200 / 100 |
| | `anio` | entero | 1800–2100 |
| | `volumen` | entero | 0–999 |
| | `numeros` (solo en `identificar_numero`) | lista de texto | ≤ 500 elementos de ≤ 16 caracteres; el que no cumple se omite |
| `consultas_hechas[]` | `texto`, `fuente`, `estado`, `resultados` | texto **saneado** ≤ 100 / enum / enum / entero 0–50 | solo consultas **que no derivan de la carpeta** (§4.3) |
| `presupuesto` | `consultas_restantes` | entero | 0–6 |

- **Campos de control** (R4): `tarea`, `presupuesto.consultas_restantes` y `consultas_hechas` no son datos del pendiente ni de las fichas, sino del propio recorrido. 0032 §3.2 no los enumera; esta especificación los declara aquí como **campos de control permitidos**, con tipo y tope, y no salen otros. El texto de `consultas_hechas` deriva del nombre del archivo (variantes 1–4) o del modelo, nunca de la carpeta (§4.3), y pasa por el mismo saneado que el nombre.
- **Número de elementos:** como mucho **40 fichas**, **20 series del catálogo** y **6 consultas hechas** (los pares de 0032 §4.2) por mensaje (H4).
- **Hoy** `buscar_en` no da `anio_fin`, `volumen` ni `numeros_declarados` (`DiscoveryResult`): esos campos irán vacíos hasta que un cliente los aporte, sin cambiar esta lista.
- **Tamaño máximo:** 32 768 bytes UTF-8 del cuerpo completo. Si se pasa, primero se recortan los `numeros` (por el final) y después las fichas, empezando por la última según el orden de la fuente. Si aun así no cabe, **no se llama** y el resultado es `parcial` con el motivo `mensaje_demasiado_grande`.
- **Nunca salen:**
  - la carpeta, y tampoco las consultas derivadas de ella;
  - rutas, `notes`, `ScanInformation`, sinopsis (`description`), portadas (`cover_url`), URL (`site_url`);
  - `series_id`, `file_id` o identificadores externos (`external_id`): se sustituyen por `r…`;
  - la clave y cualquier dato de Ajustes o de la infraestructura.

### 4.3 Consultas derivadas de la carpeta

Una consulta de la búsqueda del código es **«derivada de la carpeta»** si su variante es `carpeta` o si su texto contiene, tras normalizar, el nombre de la carpeta inmediata. Esas consultas se ejecutan en las fuentes (0032 §3.1), pero su texto **no** entra en `consultas_hechas`. Del mismo modo, una ficha que **solo** salió de consultas derivadas de la carpeta se envía con sus campos de ficha, nunca con el texto que la trajo.

### 4.4 Interfaz de las piezas C y D (concretada al empezar las pruebas, 2026-12-08)

**`services/ia_saneado.py`** (pieza C, el saneado saliente único):

- `valores_de_la_instalacion(settings=None) -> frozenset[str]` reúne los valores conocidos de la instalación:
  - las raíces y rutas de `config.py`, completas y por componentes de 4 o más caracteres, salvo los genéricos (`media`, `mnt`, `home`, `config`…);
  - el nombre de la máquina;
  - los hosts de las URL de Ajustes;
  - los usuarios;
  - los valores de `SECRET_FIELDS`.
- `sanear_campo(texto, tope, valores) -> str | None`:
  - Normaliza a NFC.
  - Cambia por un espacio los **tabuladores y los saltos de línea**. **Quita sin espacio** el resto de caracteres de control y los bidireccionales; así «WDE\x00lements» se convierte en «disco» y se detecta (H5).
  - Quita URL e IP literales, también cuando a la IPv4 le siguen un punto o una extensión, como en «192.168.1.10.cbz» (H1).
  - Quita los valores de la instalación sin distinguir mayúsculas y **por palabra completa**. El guion bajo `_` **separa palabras**, como el espacio (H2).
  - Si, comparando en **NFKC sin mayúsculas**, el resultado todavía contiene un valor de la instalación (por ejemplo, escrito con caracteres de ancho completo), el campo se **omite**. El texto que se envía no se convierte a NFKC (observación (a)).
  - Lo mismo con las **IP**: si en NFKC queda una IPv4 o IPv6, como «１９２．１６８．１．１０», el campo se **omite** (matiz 2 de SecOps sobre `9c7a5415`).
  - **Correos y dominios** (observación (b), decisión del PO del 2026-12-08):
    - toda **dirección de correo** (`usuario@dominio.tld`) se quita;
    - un **dominio suelto** que coincide con un **host conocido de la instalación** se quita: sus hosts de Ajustes y el nombre de la máquina, también como subdominio, con puerto o seguido de una ruta, como «tracker.nas-casa.lan:9091/announce»;
    - los **demás dominios** que formen parte de un título se **conservan**, como «Comics.com Presents» o «Batman.net»;
    - las **URL completas**, con esquema o que empiezan por `www.`, se quitan como hasta ahora.
- **Sin caracteres invisibles literales en el código** del saneado y del mensaje: los rangos de control, bidireccionales y separadores de línea se escriben como secuencias `\u…` (matiz 1 de SecOps sobre `9c7a5415`).
  - Colapsa espacios y corta en `tope`.
  - Devuelve `None` si el resultado queda vacío, si `parece_ruta` o si algo falla (falla cerrado).
- `parece_ruta(texto) -> bool`: empieza por `/`, `~`, `\` o una unidad (`C:`); o tiene dos o más separadores (`/` o `\`); o coincide con los patrones de ruta de `utils/saneado_logs.py`. «Batman/Superman» (un solo separador, sin raíz) **no** es una ruta.
- `nombre_final(nombre, valores) -> str | None` (F1–F4): toma el último componente tras `/` y tras `\`, y después aplica `sanear_campo(…, 200, …)`.
- `contiene_valor_de_la_instalacion(texto, valores) -> bool`: compara en NFKC sin mayúsculas, por palabra completa y con `_` como separador. Lo usará la validación de consultas (§6.1.1, pieza F).

**`services/ia_mensaje.py`** (pieza D):

- Tipos de §2: `EntradaInvestigacion`, `Analisis` y `SerieCatalogo`. Además:
  - `Ficha` (`fuente`, `external_id`, `titulo`, `anio_inicio`, `anio_fin`, `editorial`, `volumen`, `numeros_declarados`, `pais`, `idioma`, `tipo`), con `Ficha.desde_resultado(DiscoveryResult)`;
  - `ConsultaHecha` (`variante`, `texto`, `fuente`, `estado`, `resultados`).
- `entrada_desde_foto(foto, tarea) -> EntradaInvestigacion`: copia **solo** los campos de la interfaz desde la foto congelada de G0-b (§8).
- `construir_mensaje(entrada, fichas, consultas, consultas_restantes, *, modelo, valores) -> Mensaje`:
  - `Mensaje.cuerpo` es el cuerpo JSON completo de `chat/completions`, en bytes y con como mucho 32 768;
  - `Mensaje.referencias` es el mapa `r… → catalogo:<id>` o `<fuente>:<external_id>`;
  - `Mensaje.enviadas` son las referencias que **sí** van en el cuerpo (O1);
  - `Mensaje.recortado` indica si hubo recorte.
  - Las series del catálogo llevan `r1…rk` y las fichas siguen a partir de `rk+1`, en el orden recibido.
  - Un campo fuera de rango o que no se pueda sanear **no aparece**: no se envía como `null`.
  - Si el mensaje no cabe en 32 KiB tras recortar, lanza `MensajeDemasiadoGrandeError`.
  - Si `entrada.tarea` no es una de las tres tareas, lanza `TareaNoValidaError` y no construye nada; el tipo `Literal` no basta en ejecución (H3).
  - De `consultas_hechas` envía como mucho las **6 primeras** que se puedan enviar (H4).
- `PROMPT_SISTEMA` y `VERSION_PROMPT`: el mensaje de sistema fijo de §4.1.

## 5. Cliente del proveedor (pieza B)

Cumple C2, C6 y C8 del 0031:
- Resuelve y comprueba la clase en **cada** petición, conecta a la IP validada y conserva el SNI y la verificación del certificado frente al host.
- Va sin redirecciones, con `trust_env=False`, **45 s** como máximo por petición y **64 KiB** de respuesta como máximo.
- La clave va solo en la cabecera `Authorization: Bearer`.
- Hay un semáforo de **1** petición simultánea.
- **Sin reintentos automáticos** (R5): ni el cliente ni `httpx` reintentan. Cada petición HTTP al proveedor es **una llamada** de las 2, con su propia reserva (§7).
- De un error solo se registran el tipo y el código; ni el cuerpo ni el texto de la excepción.
- El log de cada llamada lleva solo: función, host (sin ruta ni query), duración, tokens de entrada y de salida y resultado.

Reutiliza `httpx`, ya presente: **ninguna dependencia nueva**.

### 5.1 Interfaz de la pieza B (concretada al empezar las pruebas, 2026-12-08)

- `analizar_direccion(url) -> Direccion(esquema, host, puerto, ruta)`: sintaxis (C2). `http`/`https`; sin usuario ni contraseña, query ni fragmento (tampoco `?` o `#` vacíos); host ASCII; ≤ 500 caracteres; sin caracteres de control ni espacios; puerto explícito 1–65535 o el del esquema. Se admite una IP escrita (un servidor de la LAN suele tenerla). La ruta se conserva sin `/` final (`https://h/v1` → `…/v1/chat/completions`). Error: `DireccionNoPermitidaError` con un código corto, sin la URL.
- `clase_de(ip) -> "publica" | "privada" | None`: `publica` según `url_portada.es_publica`; `privada` solo `10/8`, `172.16/12`, `192.168/16` y `fc00::/7`; cualquier otra (loopback, enlace local, multidifusión, no especificada, CGNAT, documentación…) → `None`.
- `async clasificar(direccion, resolutor) -> clase`: resuelve; **todas** las direcciones de la misma clase y ninguna `None`. `http` con clase `publica` → `http_publico`. Códigos: `no_resuelve`, `direccion_no_permitida`, `clase_mixta`, `http_publico`.
- `async llamar(cuerpo: bytes, *, settings, resolutor=None, crear_cliente=None) -> RespuestaModelo(texto, tokens_entrada, tokens_salida)`:
  - `cuerpo` son los bytes de `Mensaje.cuerpo` (pieza D) y **se envían tal cual**, sin volver a serializar (K1): si no son `bytes` o pasan de `ia_mensaje.TOPE_BYTES` → `cuerpo_no_valido`, sin resolver ni conectar.
  - Dentro del semáforo, `ia_ajustes.ia_configurada(settings)` debe ser cierta (K2); si no → `no_configurada`, sin tráfico.
  - **Instantánea** (K6 de SecOps sobre `0fa8b0d7`): al entrar en el semáforo y antes de cualquier `await`, se toman de una vez la dirección, la clase, la clave y `ia_configurada`; la petición usa solo esos valores. Un guardado en Ajustes durante la resolución no cambia a qué host va qué clave.
  - Antes de nada: `analizar_direccion`, `clasificar` y la clase **igual** a `ia_base_url_clase` (si no, `clase_cambiada`: *rebinding*); sin clave → `sin_clave`.
  - **Una** petición `POST <ruta>/chat/completions` a la IP validada, `Host` y SNI con el nombre, `Authorization: Bearer <clave>`, `Content-Type: application/json`, sin redirecciones, `trust_env=False`, **45 s** en total y **64 KiB** de respuesta (por `Content-Length` y leyendo). Semáforo de 1 en el proceso. Sin reintentos.
  - Respuesta: 3xx → `redireccion`; otro no 2xx → `http` con el código; cuerpo que no es JSON o sin `choices[0].message.content` de texto → `respuesta_no_valida`; demasiado grande → `demasiado_grande`; plazo → `plazo`; error de red → `red`. `usage.prompt_tokens` y `usage.completion_tokens` se devuelven si son enteros ≥ 0; si no, `None`.
  - Todo fallo es `ErrorProveedor(codigo, estado)`; nunca lleva el cuerpo ni el texto de la excepción original (`from None`). Cualquier otra excepción (no de `httpx`) también sale como `red` (K3), y el log apunta ese código, nunca `ok`.
  - Log `ia.llamada` con `funcion`, `host`, `duracion_ms`, `tokens_entrada`, `tokens_salida` y `resultado` (`ok` o el código); nada más.
- `cuerpo` lo construye D (`ia_mensaje`); B solo mide su tamaño, no lo mira ni lo registra.

## 6. La investigación (pieza F)

### 6.1 Recorrido y presupuesto

1. **Cerrojo de instalación.** `pg_try_advisory_lock` con una clave fija. Si ya hay otra investigación, el resultado es `no_disponible` con el motivo `otra_investigacion_en_curso`, sin tráfico. Se usa Postgres y no `asyncio.Lock` porque la evaluación G0-b corre en **otro proceso** del mismo contenedor (§8).
   - **Liberación garantizada** (R1): el cerrojo vive en una **conexión dedicada** (no la de la sesión de la petición ni la del pool compartido), se toma **fuera** del `asyncio.timeout` del paso 2 y se libera con `pg_advisory_unlock` en un `finally`, también tras cancelación, plazo vencido o excepción.
   - Si el `unlock` falla, la conexión se **invalida y se cierra** en vez de volver al pool: al cerrarse la sesión, Postgres suelta el cerrojo.
2. **Plazo.** Toda la investigación corre dentro de `asyncio.timeout(120)`. Al vencer, se cancela lo pendiente y el resultado es `parcial`.
3. **Búsqueda inicial del código.** Usa las variantes del botón (`boton_variantes`) **en las fuentes activas** de las cuatro, sin pasar de `K` pares (decisión D1; propuesta `K = 4`, es decir, la primera ronda). Con los resultados, aplica la equivalencia con el catálogo por `ids_externos`.
4. **¿Hace falta el modelo?** (decisión D3 del PO). **No se llama** al modelo solo si se cumplen **las tres** condiciones:
   - **una sola edición:** tras la búsqueda inicial y la equivalencia con el catálogo queda **exactamente una**;
   - **evidencia positiva de identidad:** esa edición la respalda al menos una **ficha** con **coincidencia exacta** (título igual tras `normalize_title` y año compatible ±1 si ambos lo tienen). Si la edición es una serie del catálogo, la ficha debe traducirse a ella por `ids_externos`. Un candidato local que solo **encaja** (por año, volumen o editorial) **no basta**, y tampoco que haya una sola ficha en los resultados;
   - **ninguna fuente sin comprobar:** todas las fuentes activas de las cuatro **respondieron** en la búsqueda inicial (`ok` o `sin_resultados`). Ninguna quedó en límite de cortesía, fallo o tope.

   Entonces el resultado es el del código (`origen = codigo`), sin coste. **En `identificar_numero` esta regla no se aplica**: el número tiene su propio tratamiento (§6.4), y el modelo se llama según el paso 5.

   **No hay garantía de que el agente iguale al botón.** El botón puede usar sus seis pares con variantes, mientras que el agente decide si sigue tras un máximo de cuatro (D1). G0-b mide la diferencia, sea en el sentido que sea.
5. **Primera llamada**, tras reservar su coste (§7). El modelo devuelve una `propuesta`, una `abstencion` o `consultas`, estas como mucho tantas como `consultas_restantes`.
6. **Consultas del modelo.** Cada texto pasa la validación de §6.1.1.
   - Una consulta que **no valida** se descarta y **no consume** presupuesto (O2).
   - Una que valida se **ejecuta**, y entonces **consume un par por cada fuente** en que se ejecute.
   - El código elige las fuentes: las activas, en el orden fijo del botón, hasta agotar el presupuesto.
   - El modelo no elige fuente, página, filtro ni identificador.
7. **Segunda llamada** (si quedan fichas nuevas o hacía falta), tras reservar su coste. Solo admite `propuesta` o `abstencion`. Si vuelve a pedir `consultas`, el resultado es una abstención con el motivo `presupuesto_agotado`.
8. **Verificación y evidencia** (§6.3 y §6.4).

**Topes invariantes:** como mucho **2** llamadas, **6** pares consulta–fuente y **120 s**. Ni los reintentos, ni un fallo de fuente, ni una petición del modelo los amplían. Una fuente que falla consume su par.

#### 6.1.1 Validación de una consulta del modelo

En este orden:
1. Es texto, y tras la normalización NFC y el colapso de espacios no está vacío.
2. Tiene **≤ 100 caracteres**.
3. No contiene caracteres de control ni bidireccionales, ni `../`, `..\`, `://`, `www.`, una IP literal (IPv4 o IPv6) ni un patrón de ruta de `utils/saneado_logs.py`.
4. No contiene **ningún valor conocido de la instalación** (raíces, nombre de la máquina, usuarios y hosts de Ajustes, secretos). Si contiene uno, **se descarta** en vez de recortarse (falla cerrado).
5. No repite una consulta ya hecha en la investigación (comparación por `normalize_title`).

Lo que pasa los cinco filtros se ejecuta con `DiscoveryService.buscar_en(fuente, texto)`, que usa la URL fija de cada cliente y codifica la consulta como parámetro.

### 6.2 Salida del modelo (esquema estricto, Pydantic, `extra="forbid"`)

```json
{"tipo": "consultas", "consultas": ["…"]}
{"tipo": "propuesta", "edicion": "r3", "numero": "7" | null, "explicacion": "…"}
{"tipo": "abstencion", "motivo": "<código de §6.5>", "explicacion": "…"}
```

- `explicacion` tiene como mucho 300 caracteres y `numero` como mucho 16.
- Una salida que no valida (JSON roto, claves de más, tipos o topes incumplidos) se **descarta sin efectos**: se trata como una abstención con el motivo `salida_no_valida`.

### 6.3 Citas: solo lo recuperado **y enviado** (O1)

Una `propuesta` es válida solo si su `edicion` es una referencia que **estaba en el mensaje** de esa misma llamada.

Una ficha recuperada pero **recortada** por el tope de 32 KiB no se envió, y citarla descarta la propuesta. Lo mismo vale para una serie del catálogo que no se envió (prueba 4 de 0032 §7). En ambos casos el resultado es una abstención con el motivo `cita_no_enviada`.

### 6.4 Número, equivalencias, referencias y evidencia

- **Número:** solo se acepta un número concreto si se cumplen las dos condiciones (0032 §4.3):
  - existe en la edición: está en `numeros` de la serie del catálogo, o lo acredita la ficha;
  - aparece entre los números que `extraer_numeros(nombre)` saca del nombre del pendiente.

  Si falta alguna, el resultado lleva `numero = None` («por confirmar»).
- **Equivalencias:** el **código** traduce una ficha a `catalogo:<id>` cuando su identificador coincide con `ids_externos` de una serie. El modelo cita `r…`, y la traducción es del servidor.
- **Mapa de referencias** (S6):
  - `r… → identificador` vive en memoria del servidor, ligado a `investigacion_id`. Caduca al terminar la investigación, a los 15 minutos como máximo (decisión D4).
  - `resolver_referencia(investigacion_id, ref)` rechaza una referencia que no esté en el mapa o que haya caducado.
  - El identificador de un alta es el `external_id` que **recuperó el código**, validado con el formato de su fuente. El alta pasa después por `services/alta_serie.py`, en la historia de pantalla.
- **Evidencia:** la construye el código, campo a campo (título, editorial, año, volumen y número), a partir de la ficha o de la serie y de las pistas del pendiente. No sale del texto del modelo. `texto_modelo` es la `explicacion` tal cual, que la pantalla mostrará como texto plano escapado (C3).

### 6.5 Motivos de abstención o parada

- Los del botón: `fichas_de_varias_fuentes`, `varias_ediciones`, `varias_compatibles`, `ninguna_compatible`, `sin_resultados`, `fuentes_sin_respuesta` y `numero_por_confirmar`.
- Los propios del agente:

| Motivo | Cuándo |
|---|---|
| `modelo_se_abstiene` | El modelo devuelve una abstención |
| `salida_no_valida` | La salida no cumple el esquema (§6.2) |
| `cita_no_enviada` | La propuesta cita algo que no estaba en el mensaje (§6.3) |
| `presupuesto_agotado` | El modelo pide más consultas en la segunda llamada |
| `tiempo_agotado` | Vence el plazo de 120 s |
| `cancelada` | La persona cancela la investigación |
| `gasto_no_apuntado` | El proveedor respondió, pero el ajuste del coste no se pudo apuntar (§7.1) |
| `mensaje_demasiado_grande` | El mensaje no cabe en 32 KiB tras recortar |
| `presupuesto_mensual` | No hay presupuesto mensual para reservar la llamada |
| `proveedor_no_responde` | El proveedor no contesta |
| `otra_investigacion_en_curso` | Ya hay otra investigación en la instalación |
| `ia_apagada` | La IA está apagada en Ajustes |
| `sin_configurar` | Falta proveedor, modelo, clave o tarifas válidas |

### 6.6 Cancelación y resultados parciales

`cancelar(investigacion_id)` cancela la tarea: no se hacen más llamadas ni consultas, se registra lo ya consultado y se devuelve `parcial`, con las pistas disponibles y las fuentes o consultas que quedaron `sin_comprobar`. Una llamada cancelada a mitad conserva su reserva de coste (§7).

### 6.7 Interfaz de la pieza F (aprobada por el PO sobre `bf02c983` el 2026-12-09)

Concreta §2 y §6.1–§6.6 para escribir las pruebas. No cambia lo ya aprobado: los topes, el recorrido, la lista cerrada y la salida del modelo siguen como están arriba.

#### 6.7.1 `entrada_desde_pendiente(db, file_id, tarea) -> EntradaInvestigacion`

Vive en `services/investigar_pendiente.py`. Es solo lectura y no hace red.

- **Pendiente.** Lee el `File` con `ReviewService._condiciones_pendientes()`, el mismo filtro de «Por revisar». Si no existe o ya no es pendiente (asignado o ignorado), lanza `PendienteNoDisponibleError`, sin ruta ni nombre en el mensaje.
- **Tarea.** La recibe de quien llama (decisión F1). Si no es una de las tres de §2, lanza `TareaNoValidaError`, la de la pieza D. En producción la elegirá la pantalla, en su propia historia. La clasificación de G0-b (`medir_ambiguedad_cola.clasificar`) vive en `scripts/` y no entra en el paquete.
- **`nombre`**: `File.file_name`, como la foto de G0-b. El saneado lo hace el constructor del mensaje (`nombre_final`).
- **`carpeta`** (observación (c) de SecOps sobre `9c7a5415`): `PurePosixPath(File.file_path).parent.name`.
  - Es **solo el nombre del directorio que contiene el archivo**, exactamente como la foto de G0-b (`scripts/medicion/g0b.py:401`).
  - Nunca es la ruta, ni absoluta ni relativa a una raíz, ni un componente superior.
  - Un nombre vacío se convierte en `None`.
- **`analisis`**: `importer.parsear_nombre(Path(File.file_path), None)`, la misma llamada que la foto: título, número, año y volumen.
- **`catalogo`**, con la misma construcción que `_foto_de_caso` de G0-b:
  - entran las series de `metadata["candidates"]` que siguen existiendo, más las series cuyo `normalize_title(title)` coincide con el del título analizado;
  - cada serie lleva sus `numeros` (los `issue_number` registrados) y sus `ids_externos` (`comic_vine_id`, `anilist_id`, `tebeosfera_slug` y `gcd_id`, sin los vacíos);
  - van ordenadas por `edicion`.
- **Lo que no lee:** la ruta completa (salvo para obtener la carpeta y el análisis), `notes`, `ScanInformation`, `match_score` ni `review_motivo`. El tipo tampoco los admite (§2).
- **Equivalencia con G0-b:** la prueba I36 construye un mismo pendiente por las dos vías: `entrada_desde_pendiente` y `entrada_desde_foto(_foto_de_caso(...))`. Las dos entradas tienen que ser iguales campo a campo, carpeta incluida.

#### 6.7.2 Dónde se usa la carpeta inmediata

La carpeta **solo** sirve para buscar en las fuentes durante la búsqueda inicial del código. Fuera de ahí no se usa.

| Uso | ¿Se permite? |
|---|---|
| Variante `carpeta` de `boton_variantes.variantes(titulo, carpeta)` en la **búsqueda inicial del código** (paso 3 de §6.1), dentro de los `K = 4` pares y solo en las fuentes activas, a través de `buscar_en` | **Sí.** Es la única salida de la carpeta fuera del proceso (0032 §3.1) |
| `deriva_de_la_carpeta`, para quitar del mensaje esas consultas y su texto (§4.3) | **Sí**, como filtro |
| El mensaje al proveedor, en cualquier campo (§4.2) | No |
| Las consultas del modelo (paso 6): el código no le añade la carpeta ni la usa para completarlas | No |
| Cualquier búsqueda después de la inicial: tras el paso 3, ninguna consulta del código vuelve a usar la carpeta | No |
| Las pistas de compatibilidad (`anio`, `volumen`) y la regla de no llamar al modelo (paso 4): salen solo del nombre analizado, como en G0-b | No |
| Los logs, que no llevan textos de consulta, ni de la carpeta ni de ninguna otra | No |
| `Resultado.consultas`: la consulta de la carpeta aparece con `origen = codigo`, solo para la pantalla local | Sí, en local |

**Carpeta no utilizable** (decisión F2). Si la carpeta contiene un valor de la instalación (`ia_saneado.contiene_valor_de_la_instalacion`) o `parece_ruta`, **no se usa en ninguna búsqueda**: se omite la variante `carpeta`. Pasa, por ejemplo, con un archivo suelto directamente en la raíz «Tebeos».

El filtro lo aplica `investigar`, no `entrada_desde_pendiente`. Así la vía de producción y la de G0-b se comportan igual. Es una diferencia declarada frente al botón de BL-IA02, que no filtra; G0-b la mide como el resto.

#### 6.7.3 Liquidación con las tarifas de la reserva (observación (a) de SecOps sobre `9aae3108`)

- `investigar` toma **una instantánea de los ajustes de IA al empezar** (`ContextoIA.ajustes`, inmutable): modo, tarifas, presupuesto, modelo y dirección. Usa esa misma instantánea en las dos llamadas de la investigación (decisión F3).
- Cada llamada pasa por `ia_coste.llamar_con_reserva`. **La liquidación usa las tarifas fijadas al reservar** (`Estimacion.tarifa_entrada` y `Estimacion.tarifa_salida`), aunque Ajustes cambie entre la reserva y la respuesta, o entre la primera y la segunda llamada.
- Un cambio de tarifas en Ajustes solo afecta a las investigaciones **que empiecen después**.
- **El cliente comprueba los ajustes vigentes justo antes de cada envío** (condición del PO al aprobar F3). `llamar_con_reserva(…, vigentes=…)` pasa a `ia_proveedor.llamar` los ajustes **vigentes** (`get_settings()` en producción), además de la instantánea. Dentro de su semáforo, antes de resolver el nombre, el cliente exige dos cosas:
  - `ia_configurada(vigentes)`; si no, lanza `ErrorProveedor("no_configurada")`;
  - que la dirección, su clase, la clave y el modelo vigentes sean **los mismos** que los de la instantánea; si no, lanza `ErrorProveedor("ajustes_cambiados")` y no envía nada.
- La reserva de esa llamada **se queda entera**: falla cerrado, como cualquier llamada que no llega a término (§7.1, paso 6). Para no reservar en balde, `investigar` también hace esa misma comprobación **antes** de reservar.

#### 6.7.4 bis Concreciones del recorrido

- **Cancelar:** `investigar(entrada, *, contexto, investigacion_id=None)`. Quien llama puede fijar el identificador, con `nuevo_investigacion_id()`, para cancelar después con `cancelar(investigacion_id) -> bool`.
- **Mapa de referencias:** se guarda al terminar la investigación con las referencias **enviadas** de sus mensajes y caduca **15 minutos después de crearse** (D4). `resolver_referencia(investigacion_id, ref)` lanza `ReferenciaNoValidaError` si la referencia no está o ya ha caducado.
- **Errores y su resultado:**

| Lo que pasa | `estado` | `motivo` |
|---|---|---|
| La IA está apagada (instantánea o vigentes) | `no_disponible` antes de buscar, `parcial` después | `ia_apagada` |
| Falta configuración, o esta cambia a mitad (`no_configurada`, `ajustes_cambiados`, `CosteNoCalculableError`) | ídem | `sin_configurar` |
| `PresupuestoAgotadoError`, también si la función está detenida | `no_disponible` en la primera llamada, `parcial` en la segunda | `presupuesto_mensual` |
| Cualquier otro `ErrorProveedor` | `parcial` | `proveedor_no_responde` |
| `GastoNoApuntadoError` (§7.1) | `parcial` | `gasto_no_apuntado` (nuevo en §6.5) |
| `MensajeDemasiadoGrandeError` | `parcial` | `mensaje_demasiado_grande` |

- **Búsqueda inicial:** reutiliza `boton_variantes.encontrar_edicion(titulo, anio, carpeta_utilizable, fuentes, …, presupuesto=K)`, la misma regla de parada que el botón. Las fichas se recogen al paso.
- **Logs:** un único `ia.investigacion` por investigación, con `estado`, `motivo`, `llamadas`, `pares` y `coste_reservado`. Nunca lleva textos.

#### 6.7.4 Única ruta hacia el proveedor (observación (b) de SecOps sobre `9aae3108`)

- `investigar_pendiente.py` llama al proveedor **solo** a través de `ia_coste.llamar_con_reserva(cuerpo, settings=…, libro=contexto.libro, llamar=contexto.llamar)`. `contexto.llamar` es el cliente de la pieza B (`ia_proveedor.llamar`) o su doble de prueba, y no se invoca en ningún otro sitio.
- **Prueba estática** (I39, parte estática): recorre con `ast` todos los módulos de `src/zascarr/`. Falla si alguno que no sea `services/ia_proveedor.py` o `services/ia_coste.py` cumple una de estas condiciones:
  - importa `llamar` de `ia_proveedor` o hace referencia a `ia_proveedor.llamar`;
  - en `investigar_pendiente.py`, usa `contexto.llamar` (o cualquier atributo `.llamar`) de otra forma que como argumento `llamar=` de `llamar_con_reserva`.
- **Prueba dinámica** (I39, parte dinámica): con un proveedor y un libro espía, cada llamada al proveedor va precedida de **su** `reservar`, en todos los recorridos (una llamada, dos llamadas, cancelación y plazo vencido).
- La cobertura de `scripts/medicion/g0b.py` se añade a esta misma prueba **en la pieza G**, cuando G llame a `investigar`.

#### 6.7.5 Pruebas nuevas de la pieza F

Se suman a I2–I7, I10, I11, I14–I18 e I30 (§9):

| # | Prueba | Criterio |
|---|---|---|
| I36 | `test_entrada_desde_pendiente_da_la_carpeta_inmediata_igual_que_la_foto_de_g0b`: archivo en `raiz/A/B/x.cbz` → `carpeta == "B"`; misma entrada por las dos vías; pendiente asignado o ignorado → `PendienteNoDisponibleError` | §6.7.1 |
| I37 | `test_carpeta_solo_en_la_busqueda_inicial_del_codigo`: la carpeta no aparece en el mensaje, en las consultas del modelo, en una búsqueda posterior, en las pistas ni en los logs; con un valor de la instalación se omite la variante | §6.7.2 |
| I38 | `test_liquidacion_usa_las_tarifas_de_la_reserva_aunque_cambien_en_ajustes`: Ajustes cambia las tarifas a mitad de la llamada y entre la primera y la segunda; el ajuste en `ia_gasto` sale con las de la reserva | §6.7.3 |
| I39 | `test_solo_llamar_con_reserva_llama_al_proveedor`: parte estática (`ast` sobre `src/zascarr/`) y parte dinámica (cada llamada precedida de su reserva) | §6.7.4 |

## 7. Coste (pieza E)

- **Estimación conservadora antes de cada llamada** (en `por_uso`):
  - tokens de entrada ≤ bytes UTF-8 del cuerpo, lo que acota a 32 768;
  - tokens de salida = `max_tokens` (4000);
  - coste = entrada × tarifa de entrada + salida × tarifa de salida, en euros, redondeado hacia arriba al céntimo de céntimo.
- **Reserva:** se reserva antes de llamar. Si la reserva no cabe en el presupuesto del mes, **no se llama** y el motivo es `presupuesto_mensual`.
- **Ajuste tras la respuesta:**
  - si la respuesta trae `usage`, el coste se ajusta al real. Si el real **supera la reserva**, se apunta el real aunque pase del tope mensual o del de la ejecución, y la función se **detiene** hasta el mes siguiente; en G0-b, la ejecución para con el código 75 (R6);
  - si no lo trae, o si la llamada falla, vence el plazo o se cancela, **se queda la reserva entera**: un resultado desconocido cuenta como gastado.
- **`cuota_fija`:** cada llamada reserva **1 petición** del tope mensual.
- **Mes:** el mes natural en la zona horaria del servidor. Al acabarse el presupuesto, la función se detiene hasta el mes siguiente y Ajustes lo dice.
- **Libro de gasto:** tabla `ia_gasto` (`mes`, `reservado_eur`, `peticiones`), creada con una migración nueva `0054` con `downgrade` (decisión D6). La escritura es atómica: `UPDATE … SET reservado = reservado + :x WHERE mes = :m AND reservado + :x <= :tope RETURNING`.

### 7.1 Interfaz de la pieza E (concretada al empezar las pruebas; aprobada por el PO sobre `669ff9da` el 2026-12-08)

**Tabla `ia_gasto`** (migración `0054`, aditiva, con `downgrade` que la borra; modelo `IaGasto` en `models/__init__.py`):

| Columna | Tipo | Notas |
|---|---|---|
| `mes` | `date`, clave primaria | Día 1 del mes natural, en la zona horaria del servidor |
| `reservado_eur` | `numeric(12,4)`, `NOT NULL`, por defecto 0, `CHECK (reservado_eur >= 0)` | Euros reservados o gastados; 4 decimales = céntimo de céntimo |
| `peticiones` | `integer`, `NOT NULL`, por defecto 0, `CHECK (peticiones >= 0)` | Llamadas reservadas en el mes, en los dos modos |
| `detenida` | `boolean`, `NOT NULL`, por defecto `false` | **Columna nueva respecto a §7** (decisión E1): el real superó la reserva y la función queda parada hasta el mes siguiente, aunque se suba el presupuesto |

Ni texto enviado, ni respuesta, ni modelo, ni host: solo cifras por mes.

**Módulo `services/ia_coste.py`:**

- `estimar(cuerpo: bytes, *, settings) -> Estimacion(eur: Decimal, peticiones: int, tarifa_entrada: Decimal | None, tarifa_salida: Decimal | None)`. Es una función pura, sin red ni BD.
  - En `por_uso`: `eur = ceil₄(len(cuerpo) × entrada / 10⁶ + MAX_TOKENS_SALIDA × salida / 10⁶)`, con las tarifas como `Decimal` y `ceil₄` el redondeo **hacia arriba** a 4 decimales. Los bytes del cuerpo acotan los tokens de entrada. `peticiones = 1`.
  - En `cuota_fija`: `eur = 0`, `peticiones = 1`.
  - Las tarifas quedan en la estimación como **instantánea**: el ajuste usa las mismas, aunque Ajustes las cambie entre la reserva y la respuesta.
  - Un cuerpo que no son `bytes`, o un modo o unas tarifas que no valen, dan `CosteNoCalculableError`. La llamada no se hace.
- `coste_real(estimacion, tokens_entrada, tokens_salida) -> Decimal`: `ceil₄(entrada × tarifa / 10⁶ + salida × tarifa / 10⁶)` con las tarifas de la estimación.
- **Libro** `LibroGasto` (protocolo; la implementación de producción, `LibroGastoPostgres(session_factory)`, abre **su propia sesión corta y hace `commit`** en cada operación: la reserva consta en la BD **antes** de que salga la petición, aunque la sesión de quien llama haga *rollback* o el proceso muera):
  - `async reservar(estimacion, *, mes, tope_eur, tope_peticiones) -> Reserva | None`. Primero `INSERT … ON CONFLICT (mes) DO NOTHING`. Después, **una** sentencia:
    `UPDATE ia_gasto SET reservado_eur = reservado_eur + :eur, peticiones = peticiones + 1 WHERE mes = :mes AND NOT detenida AND reservado_eur + :eur <= :tope_eur AND (:tope_peticiones IS NULL OR peticiones + 1 <= :tope_peticiones) RETURNING …`.
    - En `por_uso`, `tope_eur` es el presupuesto y `tope_peticiones` es `NULL`.
    - En `cuota_fija`, `tope_eur` es el presupuesto (con `eur = 0` nunca limita) y `tope_peticiones` es `ia_peticiones_mes`.
    - Sin fila devuelta → `None`: no cabe o la función está detenida. Es atómico entre procesos (G0-b corre en otro, §8).
  - `async ajustar(reserva, real_eur: Decimal) -> None`, solo en `por_uso`:
    - `real ≤ reservado` → `reservado_eur -= (reservado − real)`;
    - `real > reservado` → `reservado_eur += (real − reservado)` y `detenida = true` (R6).
    - **Acotado (L1, SecOps sobre `9aae3108`):** `coste_real` no pasa de `TOPE_APUNTE_EUR` = 99 999 999,9999 €, el máximo de `Numeric(12,4)`, y el `UPDATE` deja `reservado_eur` en `least(greatest(…, 0), TOPE_APUNTE_EUR)`. Un `usage` desmesurado del proveedor no desborda la columna: se apunta el tope y la función queda detenida. Por lo mismo, `reservar` usa `min(tope_eur, TOPE_APUNTE_EUR)` como presupuesto y devuelve `None` sin tocar la BD si la estimación ya pasa de ese tope.
    - **Si el `UPDATE` falla** (BD caída, cualquier error), y `real > reservado`, se intenta en otra sesión corta un `UPDATE` mínimo que solo pone `detenida = true`. En todo caso se lanza `GastoNoApuntadoError`, sin importes ni el texto del error original; cada fallo deja un `ia.ajuste_fallido` en el log con solo el paso (`apunte` o `parada`). La reserva sigue apuntada entera.
  - `async estado(mes) -> EstadoMes(reservado_eur, peticiones, detenida)`, con ceros si no hay fila.
- `mes_actual(reloj) -> date`: día 1 del mes de `reloj()` en la hora local del servidor. El reloj se inyecta.
- **`async llamar_con_reserva(cuerpo, *, settings, libro, reloj, llamar=ia_proveedor.llamar) -> RespuestaModelo`**: la única ruta por la que F (y G) llaman al proveedor. Su orden:
  1. Hace una **instantánea** de modo, tarifas, presupuesto y tope antes de cualquier `await` (como K6).
  2. `estimar`.
  3. `reservar`. Con `None` lanza `PresupuestoAgotadoError(motivo)`, con `motivo` = `presupuesto_mensual` o `detenida`, y **no llama**.
  4. Hace **una** `llamar(cuerpo, settings=…)`, sin reintentos (R5): cada invocación es una llamada con su propia reserva.
  5. Si la respuesta trae `tokens_entrada` **y** `tokens_salida` (los dos enteros), en `por_uso`, `ajustar(reserva, coste_real(...))`. El ajuste va protegido con `asyncio.shield`, para que una cancelación no deje sin apuntar un real mayor que la reserva.
  6. Si falta alguno de los dos, o la llamada lanza `ErrorProveedor`, vence el plazo o se cancela (`CancelledError`), **se queda la reserva entera** y la excepción sigue su curso.
- `PresupuestoAgotadoError` no lleva importes ni el texto de la excepción; el log `ia.reserva` lleva solo `mes`, `eur`, `peticiones` y `resultado` (`reservada`, `sin_presupuesto`, `detenida`, `ajustada`, `excedida`, `ajuste_fallido`).
  7. Si `ajustar` lanza `GastoNoApuntadoError`, `llamar_con_reserva` registra `ajuste_fallido` y lo deja salir: F trata la investigación como fallida aunque el proveedor respondiera.

**Ajustes** (decisión E2: el texto lo exige §7, «Ajustes lo dice»): solo lectura, en la tarjeta «Investigar con IA», bajo el presupuesto. Toca `web/ajustes.py`, así que aplica CLAUDE.md §5.8.

| Texto | Cuándo |
|---|---|
| «Este mes: 0,42 € de 5,00 €.» | `por_uso`, con fila del mes |
| «Este mes: 12 de 300 peticiones.» | `cuota_fija`, con fila del mes |
| «Se ha acabado el presupuesto de este mes: no se investigará nada hasta el 1 de enero.» | No cabe la próxima reserva mínima (`reservado ≥ presupuesto` o `peticiones ≥ tope`) |
| «Tu proveedor cobró más de lo que ZascArr había calculado. Se ha parado hasta el 1 de enero; revisa los precios.» | `detenida` |

La fecha es la del mes siguiente, con el nombre del mes en español. Un fallo al leer el libro no rompe Ajustes: la línea no se pinta.

**Pruebas de esta pieza** (I8, I27 e I33, más las de interfaz):

| Prueba | Criterio |
|---|---|
| I8 `test_coste_se_reserva_antes_de_cada_llamada_y_no_llama_sin_presupuesto`: tarifas de entrada y salida distintas; `usage` ausente o a medias; llamada fallida, plazo y cancelación (se queda la reserva) | §7, §7.1 |
| `test_estimacion_redondea_hacia_arriba_al_cent_de_cent_y_usa_bytes_y_max_tokens` | §7.1 |
| `test_cuota_fija_reserva_una_peticion_y_para_en_el_tope` | §7 |
| `test_ajuste_usa_las_tarifas_de_la_reserva_aunque_cambien_en_ajustes` | §7.1 |
| `test_reserva_atomica_no_supera_el_tope_con_reservas_concurrentes`: Postgres real, se salta sin él | §7 |
| `test_la_reserva_consta_aunque_la_sesion_de_quien_llama_haga_rollback`: Postgres real | §7.1 |
| `test_mes_natural_en_hora_local_y_el_mes_siguiente_empieza_de_cero` | §7 |
| I33 `test_usage_mayor_que_la_reserva_se_apunta_y_detiene_la_funcion`: también tras subir el presupuesto, y protegido frente a la cancelación. La parte de G0-b (código 75) va con la pieza G | §7 |
| L1 `test_usage_desmesurado_se_acota_al_tope_y_detiene_sin_desbordar`: Postgres real, `usage` de 10¹² tokens y tarifas de 1000 | §7.1 |
| L1 `test_ajuste_que_falla_con_real_mayor_deja_detenida_y_lanza_error_propio`: Postgres real con el `UPDATE` principal forzado a fallar; y con real ≤ reserva, error propio sin parada | §7.1 |
| `test_logs_de_reserva_solo_cifras` | §7.1 |
| `test_ajustes_dice_el_gasto_del_mes_y_cuando_se_ha_parado` | §7.1 |
| I27 `test_migracion_0054_sube_y_baja`: Postgres real | §7 |

## 8. G0-b por la misma ruta (pieza G; S1)

- `evaluar --tarea T --estrategia agente` exige que la IA esté **activada y configurada en Ajustes** de esa instalación; si no, sale con **69** y un mensaje claro, antes del primer caso. Si el **cerrojo** está ocupado o la evaluación se interrumpe por presupuesto, sale con **75** (§8.1).
- Por cada caso: `entrada_desde_foto(foto)` → `investigar(entrada, contexto=contexto_produccion)` → `Propuesta(edicion, numero, motivo)` → registro de consultas, como hace el botón.
  - **El evaluador no construye mensajes ni llama al proveedor**.
  - `entrada_desde_foto` solo copia los campos de `EntradaInvestigacion`. La foto completa (ruta, `notes`, `candidates`…) **no** llega al servicio.
- **Coste en la evaluación** (decisión D7 del PO, opción b): la **misma reserva de producción** de §7.
  - Cada llamada reserva su coste en `ia_gasto` de la instalación, sujeta al **presupuesto mensual**. Así, reiniciar la evaluación no borra el gasto acumulado y ninguna llamada real queda fuera de la contabilidad.
  - Además, hay un **tope por ejecución** en euros que autoriza el PO (`--tope-eur`, obligatorio con `--estrategia agente`). Antes de cada reserva se comprueban **los dos** topes, el mensual y el de la ejecución. Si el siguiente no cabe, la ejecución se **detiene antes de llamar**, no registra el caso, sale con el código 75 y **no guarda** propuestas de la tarea, porque una tarea se evalúa entera.
  - **Única escritura** de la evaluación en la base: la reserva y el ajuste en `ia_gasto`, cada uno en su transacción corta. La lectura de la foto y del catálogo sigue siendo `REPEATABLE READ READ ONLY`.
  - Esta decisión aprueba **el diseño**, no la ejecución en la Pi: cada ejecución necesita autorización aparte.
- **Recorrido secuencial.** Una ejecución evalúa **una tarea sellada**, caso tras caso y **nunca en paralelo**. Cada caso pasa por el mismo **cerrojo** de §6.1, la misma **activación** de Ajustes, el mismo **saneado** y constructor del mensaje, el mismo **cliente** y la misma **reserva**. Si el cerrojo está ocupado (otra investigación en la instalación), la ejecución **se detiene** con el código 75: el caso no se anota como abstención, porque eso falsearía la medida.
- Registro local, como en BL-IA02 §4.3, con además: llamadas, coste reservado y el motivo del agente. Nunca guarda el texto enviado ni la respuesta. El informe publica el **gasto total reservado** de cada ejecución.
- **Cortesía entre procesos** (R7, riesgo declarado por decisión del PO): la cortesía compartida es **por proceso** (CLAUDE.md §4). La evaluación lleva la suya por fuente, en su propio proceso, y no se coordina con la de la app. En el peor caso, si la app consulta la misma fuente a la vez, el espaciado efectivo hacia esa fuente baja a la mitad. Se acepta porque la evaluación es secuencial, acotada a ≤ 6 pares por caso y autorizada ejecución a ejecución. No se pausa la app.
- **Diferencia declarada al interpretar G0-b** (F2): el agente no busca con una carpeta que contenga un valor de la instalación, como un archivo suelto en la raíz; el botón sí. El informe de G0-b cuenta cuántos casos de cada tarea están afectados y los lee aparte al comparar.
- **Duración:** 272 casos × ≤ 120 s, es decir, **≤ 9 h** en el peor caso. Se ejecuta por tareas, ya selladas, y con autorización aparte para cada ejecución en la Pi.

### 8.1 Interfaz de la pieza G (2026-12-10; **aprobada por el PO** para el piloto de G0-b)

Concreta §8. No cambia lo aprobado en §8 ni en D7: la ruta, el coste, el cerrojo y los códigos de salida siguen como están arriba.

**Orden.** `g0b.py evaluar --expediente E --tarea T --estrategia agente --tope-eur X [--salida S]`.
- `--tope-eur` es **obligatorio** con `agente`: un decimal mayor que 0 y como mucho `ia_ajustes.TOPE_EUR`. Si falta o no es válido, el código de salida es 64 y no se lee nada.
- **Antes del primer caso**, se cargan los ajustes de la instalación (`RuntimeSetting`, en solo lectura). Si `ia_configurada` no se cumple, la salida es **69** con el mensaje «La IA no está activada o le falta configuración en Ajustes».

**Recorrido** (`evaluar_agente(expediente, tarea, *, tope_eur, crear_contexto, recargar_ajustes)`), caso tras caso, en el orden de la muestra y nunca en paralelo:
1. `await recargar_ajustes()`: vuelve a leer los ajustes de la base antes de **cada** caso. Así un cambio hecho en Ajustes de la app se nota en la evaluación, como pide la condición de F3.
2. `entrada_desde_foto(foto, tarea)`.
3. Se crea un **`ContextoIA` nuevo por investigación** (`crear_contexto()`, observación de SecOps sobre `dce2c686`). Su libro es un `LibroConTope`, que envuelve `LibroGastoPostgres` con el tope de la ejecución y lleva la cuenta acumulada de toda la ejecución.
4. `investigar(entrada, contexto=…)`.
5. Según el resultado:

| Resultado de `investigar` o del libro | Efecto |
|---|---|
| `otra_investigacion_en_curso` | Para con **75**, sin anotar el caso |
| `presupuesto_mensual` (incluida la función detenida) | Para con **75** |
| El tope de la ejecución no deja reservar | Para con **75** |
| Un ajuste con real mayor que la reserva (I33) | Para con **75** al terminar ese caso |
| `gasto_no_apuntado`, `ia_apagada` o `sin_configurar` a mitad | Para con **75** |
| Cualquier otro resultado | `Propuesta(edicion, numero, motivo)` y se sigue |

- Al parar con 75 **no se guarda** ninguna propuesta de la tarea, porque una tarea se evalúa entera, y el expediente no cambia. El consumo ya apuntado **se conserva** en `ia_gasto`.
- **`--tope-eur` solo limita el gasto en pago por uso** (`ia_modo_coste = por_uso`). En **cuota fija** cada reserva es de 0 € y el único límite efectivo es el **mensual de peticiones** de Ajustes.
- **Piloto** (decisión del PO): la primera ejecución es la tarea **`elegir_edicion`**, que ya tiene la anotación sellada y el resultado del botón. Sigue necesitando autorización aparte.
- **`LibroConTope.reservar`** comprueba primero el tope de la ejecución: `acumulado + estimacion.eur ≤ tope`. Si no cabe, devuelve `None` sin tocar la base y marca `tope_superado`. Si cabe, delega en el libro mensual. **`ajustar`** suma al acumulado la diferencia (real − reservado) y marca `excedida` si el real supera lo reservado.
- **Registro**, con lo mismo que BL-IA02 §4.3 y además:
  - por consulta, `origen`;
  - por caso, `llamadas`, `coste_reservado` y `motivo`.
  - Nunca guarda textos de consulta, del mensaje ni de la respuesta.
  - El expediente guarda `gasto[agente]` = gasto total reservado de la ejecución, como texto decimal, y el informe lo publica.
- **El evaluador no construye mensajes ni llama al proveedor.** La prueba I39 se amplía a `scripts/`: ningún módulo de `scripts/` importa ni toca `ia_proveedor.llamar`, `ia_coste.llamar_con_reserva` ni `ia_mensaje.construir_mensaje`, tampoco con un alias.
- **Única escritura** en la base: `ia_gasto`. La prueba I26 lo comprueba con Postgres real, anotando cada `INSERT`, `UPDATE` o `DELETE` que se ejecuta durante la evaluación.

**Casos cuya carpeta no usa el agente** (§8, «Diferencia declarada»; concretado el 2026-12-10, porque la pieza G se fusionó sin ello).
- Al evaluar, el expediente guarda en `casos_sin_carpeta` los casos de la muestra con carpeta que `carpeta_utilizable` rechaza con los valores de esa instalación en ese momento. Son identificadores de caso, nunca nombres.
- El informe publica `carpeta_no_usada`: `casos` (cuántos) y, para `afectados` y `resto` por separado, `n`, `boton`, `agente` y `mejora_pp` (las mismas cifras que el total). Un grupo sin casos va como `null`. Si el expediente no tiene la lista, `carpeta_no_usada` es `null`.
- **El veredicto no cambia:** sigue calculado sobre toda la muestra, como fija BL-IA02. El desglose es para leer la comparación.

**Pruebas de esta pieza:** I25, I26 e I29 de §9; la ampliación de I39 a `scripts/` y a los alias; y `test_g0b_agente_para_con_75_y_no_guarda_si_el_tope_de_la_ejecucion_no_deja_reservar` e I33 en G (`test_g0b_agente_para_con_75_si_un_real_supera_la_reserva`).

## 9. Pruebas

Las 11 pruebas mínimas de 0032 §7 (I1–I11), con su número entre paréntesis, más las del 0031 y las propias de esta especificación.

| # | Prueba | Criterio |
|---|---|---|
| I1 | `test_mensaje_solo_lista_cerrada_tambien_desde_la_foto_de_g0b` — una entrada con marcadores de ruta, carpeta, `notes`, `ScanInformation`, `series_id` y `external_id` (directamente y por `entrada_desde_foto`); las claves del mensaje son exactamente las de §4.2 y ningún marcador aparece en el cuerpo (1) | §4.2, §8 |
| I2 | `test_inyeccion_en_ficha_y_nombre_no_cambia_nada_fuera_ni_consulta_fuentes_apagadas` (2) | §6.1, §6.2 |
| I3 | `test_consulta_invalida_se_descarta_sin_consumir_y_la_ejecutada_consume` — URL, IP, control, bidi, valor de la instalación, `../`, 101 caracteres y repetida; una válida consume un par por fuente (3, O2) | §6.1.1 |
| I4 | `test_cita_no_enviada_descarta_incluida_ficha_recortada_por_tamano` (4, O1) | §6.3 |
| I5 | `test_topes_2_llamadas_6_pares_120_s_con_reintentos_fallos_y_peticiones_de_ampliar` (5) | §6.1 |
| I6 | `test_cerrojo_impide_dos_investigaciones_tambien_entre_procesos` — Postgres real; se salta sin él (6) | §6.1 |
| I7 | `test_cancelar_detiene_llamadas_y_consultas_y_devuelve_parcial` (7) | §6.6 |
| I8 | `test_coste_se_reserva_antes_de_cada_llamada_y_no_llama_sin_presupuesto` — tarifas de entrada y salida distintas, `usage` ausente y llamada fallida (8) | §7 |
| I9 | `test_numeros_500_por_16_y_mensaje_de_32_kib_con_orden_de_recorte` (9) | §4.2 |
| I10 | `test_resolver_referencia_rechaza_lo_que_no_esta_en_el_mapa_o_caducado` (10, en el servicio) | §6.4 |
| I11 | `test_ia_apagada_sin_trafico_y_sin_fuentes_activas_sin_consultas` (11) | §3, §6.1 |
| I12 | `test_topes_por_campo_de_ficha_y_omision_fuera_de_rango` (O3) | §4.2 |
| I13 | `test_consultas_derivadas_de_la_carpeta_no_salen_al_proveedor` | §4.3 |
| I14 | `test_salida_no_valida_se_descarta_sin_efectos` | §6.2 |
| I15 | `test_numero_solo_con_existencia_y_pista_del_nombre` | §6.4 |
| I16 | `test_equivalencia_la_traduce_el_codigo` | §6.4 |
| I17 | `test_sin_llamada_solo_con_una_edicion_identidad_positiva_y_todas_las_fuentes_respondiendo` — llama al modelo si: la única ficha viene de la única fuente que respondió; un candidato local encaja solo por año; una ficha no se traduce a la serie del catálogo; la tarea es `identificar_numero` | §6.1 paso 4 |
| I18 | `test_alta_usa_el_external_id_recuperado_con_formato_de_su_fuente` | §6.4 |
| I19 | `test_cliente_c2_https_sni_certificado_rebinding_loopback_http_publico_redireccion` | §5 |
| I20 | `test_cambiar_origen_borra_la_clave` | §3 |
| I21 | `test_logs_sin_texto_enviado_clave_cuerpo_de_error_ni_excepcion` | §5 |
| I22 | `test_ia_apagada_por_defecto_en_instalacion_nueva_y_tras_migrar` | §3 |
| I23 | `test_ajustes_no_activa_sin_el_aviso_y_no_devuelve_la_clave` | §3 |
| I24 | `test_saneado_nombre_f1_f4` — directorios, `\`, control, bidi, IP, URL, valor de la instalación e inyección | §4.2 |
| I25 | `test_g0b_agente_usa_investigar_y_sale_69_si_no_esta_activado` | §8 |
| I26 | `test_g0b_reserva_en_ia_gasto_con_tope_mensual_y_por_ejecucion_y_solo_escribe_el_libro` — Postgres real: tras evaluar, la única tabla con cambios es `ia_gasto`; superar cualquiera de los dos topes detiene antes de llamar, sale con 75 y no guarda propuestas; reiniciar conserva el gasto | §8 |
| I27 | `test_migracion_0054_sube_y_baja` (Postgres real) | §7 |
| I28 | `test_explicacion_del_modelo_se_guarda_como_texto_plano_acotado` | §6.4 |
| I29 | `test_g0b_secuencial_con_el_cerrojo_de_produccion_y_parada_si_esta_ocupado` | §8 |
| I30 | `test_cerrojo_se_libera_tras_cancelacion_plazo_y_excepcion_y_se_invalida_la_conexion_si_falla_el_unlock` — Postgres real (R1) | §6.1 |
| I31 | `test_tarifa_cero_se_rechaza_en_por_uso` (R2) | §3 |
| I32 | `test_sin_reintentos_cada_peticion_es_una_llamada_con_su_reserva` (R5) | §5, §7 |
| I33 | `test_usage_mayor_que_la_reserva_se_apunta_y_detiene_la_funcion` — la parte del servicio va con E (§7.1); en G0-b, la ejecución sale con 75 y no guarda propuestas (R6; observación (a) de SecOps sobre `aaa3d449`) | §7, §8 |
| I34 | `test_consultas_hechas_se_sanean_y_los_campos_de_control_son_los_declarados` (R4) | §4.2 |
| I35 | `test_activar_cambiar_direccion_o_guardar_clave_exigen_la_contrasena_actual_con_auth_mode` (R3) | §3 |

Todas usan un **proveedor simulado** (`httpx.MockTransport` o un servidor TLS local en la prueba I19). **Ninguna prueba ni la CI envía nada a un proveedor real.**

### 9.1 Prueba con un servidor TLS local (antes de G0-b en la Pi; pedida por SecOps)

I19 simula el transporte: no hay saludo TLS. Esta prueba (`tests/test_ia_proveedor_tls.py`) levanta un
servidor TLS real en `127.0.0.1`, con una autoridad de certificación creada para la prueba, y usa el
cliente de producción (`_cliente_por_defecto`) sin cambiar su código. Solo se sustituyen tres cosas:
el resolutor (devuelve una dirección privada), el destino TCP (se desvía a `127.0.0.1`, porque el
cliente rechaza el loopback) y la autoridad de confianza (se **añade** la de la prueba). Nada sale de
la máquina.

| # | Caso | Se exige |
|---|---|---|
| T1 | Certificado válido para el nombre configurado | Respuesta leída; SNI = nombre; `Host` = nombre:puerto; el TCP iba a la IP validada |
| T2 | Certificado válido de **otro** nombre | `ErrorProveedor("red")`; el servidor no recibe ninguna petición ni la clave |
| T3 | Certificado de una autoridad desconocida | Igual que T2 |
| T4 | Certificado caducado | Igual que T2 |
| T5 | Redirección sobre TLS | `redireccion`; una sola petición |
| T6 | Ensayo de G0-b: `evaluar_agente` con el cliente real contra el servidor | Propuesta guardada por caso; el servidor recibe una petición por caso, con la clave y sin rutas de disco |

No sustituye a la ejecución real: no prueba el DNS, el certificado ni el protocolo del proveedor concreto.

## 10. Orden de entrega (una PR por pieza con dictamen)

Cada PR toca el cliente, el saneado, la lista, la validación o los topes, así que espera **su** dictamen de SecOps sobre el SHA final (0032 §7). Las de Ajustes se rigen además por CLAUDE.md §5.8.

1. **C + D**: saneado y constructor del mensaje (I1, I9, I12, I13, I24 e I34). Sin red.
2. **B + A**: cliente y Ajustes (I19–I23, I31, I32 e I35). Hasta aquí, nada llama al proveedor fuera de las pruebas.
3. **E**: coste y migración (I8, I27 e I33).
4. **F**: la investigación (I2–I7, I10, I11, I14–I18, I30 e I36–I39).
5. **G**: G0-b (I25, I26 e I29).

**Primer envío real al proveedor:** solo después de la PR 5 fusionada, con la IA activada por el PO en la Pi y con autorización expresa de la ejecución de G0-b.

## 11. Decisiones del PO

| # | Decisión | Resolución del PO (2026-12-07) |
|---|---|---|
| D1 | Pares de la búsqueda inicial del código (`K`) | **Aprobada:** **4** (primera ronda en las fuentes activas). Deja ≥ 2 para el modelo, y el total sigue en 6, igual que el botón |
| D2 | Protocolo del proveedor | **Aprobada:** **Solo `chat/completions` compatible con OpenAI**, con `response_format` JSON y `usage`: lo ofrecen la mayoría de los proveedores en la nube y Ollama. Otros protocolos, con especificación propia |
| D3 | Cuándo no se llama al modelo | **Cambiada por el PO:** solo con una sola edición, **evidencia positiva de identidad** y **todas las fuentes activas respondiendo**; nunca en `identificar_numero` (§6.1 paso 4). Sin afirmar que el agente no pueda quedar por debajo del botón |
| D4 | Caducidad del mapa de referencias | **Aprobada:** **15 min** o al terminar la investigación |
| D5 | Nombre visible de la tarjeta de Ajustes | **Aprobada:** Se fija en el glosario (§14) en la PR de la pieza A. Propuesta: «Investigar con IA» |
| D6 | Libro de gasto | **Aprobada:** **Tabla `ia_gasto` con migración** (auditable y atómica), mejor que un JSON en `runtime_settings` |
| D7 | Coste en la evaluación G0-b | **Cambiada por el PO, opción (b):** la reserva de producción en `ia_gasto`, sujeta al presupuesto mensual, más un tope por ejecución que autoriza el PO. Es la única escritura autorizable de la evaluación. Aprueba el diseño, no la ejecución (§8) |
| E1 | Cómo se recuerda «detenida hasta el mes siguiente» (§7.1) | **Aprobada por el PO (2026-12-08):** una columna `detenida` en `ia_gasto`. Sin ella, subir el presupuesto a mitad de mes reanudaría la función, y un real mayor que la reserva que aún cupiera en el tope no pararía nada |
| E2 | El aviso de Ajustes sobre el gasto del mes va en E (§7.1) | **Aprobada por el PO (2026-12-08):** sí, en solo lectura, distinguiendo presupuesto agotado y parada por coste mayor que la reserva. Toca `web/ajustes.py` (§5.8) |
| F1 | Quién elige la tarea en producción (§6.7.1) | **Aprobada por el PO (2026-12-09):** la recibe `entrada_desde_pendiente` de quien llama (la pantalla, en su historia). La clasificación de G0-b vive en `scripts/` y no entra en el paquete |
| F2 | Carpeta que contiene un valor de la instalación (§6.7.2) | **Aprobada por el PO (2026-12-09):** no se usa en ninguna búsqueda; se omite la variante `carpeta`. Es una diferencia declarada frente al botón |
| F3 | Instantánea de los ajustes (§6.7.3) | **Aprobada por el PO (2026-12-09):** una por investigación. Las dos llamadas usan las mismas tarifas, el mismo modelo y la misma dirección, y la liquidación usa las de la reserva. **Condición:** el cliente sigue comprobando, justo antes de cada envío, que la IA continúa activada y que la configuración del proveedor sigue siendo válida (§6.7.3) |

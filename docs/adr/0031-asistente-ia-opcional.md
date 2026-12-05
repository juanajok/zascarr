# ADR 0031: IA opcional y externa que solo propone, y MCP de solo lectura

- Estado: **Propuesto** · 2026-12-05. Decisiones del PO incorporadas el 2026-12-05 (ver «Decisiones del PO»). SecOps dictaminó `1a03f0ee` como **apto con condiciones** (C1–C9); las condiciones están incorporadas en este texto. Pendiente del dictamen de SecOps sobre el SHA final.
- **Sustituye a la épica BL-IA (#1297)** (decisión del PO, 2026-12-05): la épica se reescribe a partir de este ADR.
- Relacionado: [ADR 0004](0004-exposicion-de-red.md) (exposición de red), [ADR 0008](0008-catalogacion-explicita-y-propuestas-sin-ejecucion-silenciosa.md) (propuestas sin ejecución silenciosa), [ADR 0011](0011-retirar-redis.md) (sin servicios residentes extra), [ADR 0012](0012-credenciales-del-env.md) (credenciales), [ADR 0013](0013-fuentes-de-metadatos-apagadas-por-defecto.md) (integraciones apagadas por defecto), [ADR 0018](0018-cache-http-y-fuentes-externas-lectura.md); CLAUDE.md §1, §3.1, §3.2, §4, §5 y §14; `LEGAL.md`.

## Contexto

Se ha presentado una propuesta de producto que convierte a ZascArr en un «sistema de agentes» (completista, curador, guía de lectura, documentalista, explorador, conservador, analista y acompañante de lectura) coordinado por un orquestador, con control en lenguaje natural, servidor MCP, objetivos persistentes y cuatro niveles de autonomía. Su principio rector —**primero lo determinista; el modelo de lenguaje solo donde un algoritmo no basta**— coincide con el del proyecto.

Antes de especificar ninguna historia hay que fijar las restricciones que cualquier función de IA debe cumplir, porque varias partes de la propuesta chocan con decisiones vigentes:

- **Presupuesto de la Pi.** El contenedor tiene 512 MB (`docker-compose.yml`) y convive con Transmission, aMule, Prowlarr y Kavita. Un modelo de lenguaje local no cabe; un modelo de *embeddings* residente tampoco sale gratis.
- **Privacidad.** CLAUDE.md §5.3: «Telemetría: cero» y datos cacheados de uso privado. Enviar a un tercero títulos, rutas o hábitos de lectura es un cambio de postura, no un detalle técnico.
- **Postura legal.** «El software gestiona, nunca facilita» (§5.1, `LEGAL.md`). Funciones que «vigilan disponibilidad» o «proponen un plan de adquisición» quedan muy cerca de facilitar.
- **Entrada no confiable.** Nombres de archivo, `ComicInfo.xml`, metadatos de proveedores y páginas web son texto de terceros que acabaría dentro del contexto del modelo (inyección de instrucciones).
- **Persona.** El Coleccionista no abre terminales ni JSON; una clave de API, un coste por uso o cuatro niveles de autonomía son fricción y riesgo para él.
- **Propuestas, no ejecución.** ADR 0008: nada se cataloga ni se mueve en silencio; la persona decide.

## Decisión

1. **Opcional y apagada por defecto.** Ninguna función de IA consulta un servicio externo hasta que el coleccionista la activa en Ajustes (mismo patrón que ADR 0013). Sin activar, la interfaz no muestra nada de IA salvo la tarjeta de Ajustes. Una actualización nunca la enciende.

2. **El núcleo no depende de ella.** Toda pantalla y operación existente funciona igual con la IA apagada, caída o sin presupuesto. Un fallo del proveedor se muestra como «Desactivado» o aviso en Estado, nunca bloquea (mismo criterio que el healthcheck observacional, §3.2).

3. **Proveedor externo, sin modelo dentro del contenedor.** ZascArr solo actúa como cliente HTTP de un proveedor configurado por el usuario: un proveedor **en la nube** (por API de pago por uso o con una suscripción) o un servidor local en **otra máquina** de su red (p. ej. Ollama). Una suscripción solo se admite si el proveedor ofrece con ella **acceso programático oficial** y sus condiciones permiten usarlo desde una aplicación de terceros; ZascArr no automatiza interfaces web ni reutiliza sesiones de navegador. Ningún proveedor viene preconfigurado. La dirección del proveedor la fija el operador en Ajustes (no llega de contenido externo); como puede ser una IP privada de su red, **no** puede pasar tal cual por `utils/url_portada.py`, que las rechaza. En su lugar (condición C2 de SecOps):
   - La dirección se valida al guardar y en cada petición. Solo `https://`, o `http://` únicamente si el host resuelve a una dirección privada de la LAN (Ajustes avisa entonces de que los datos viajan sin cifrar, como con el foro). Sin credenciales, query ni fragmento (patrón de `web/ajustes.py::_direccion_de_foro_valida`). Se rechazan loopback, enlace local, multidifusión y direcciones no especificadas.
   - Al guardar se fija la **clase** de dirección (pública o privada), no la IP. En cada petición se resuelve, se comprueba que la clase no ha cambiado y se conecta a la IP validada, sin redirecciones, con `trust_env=False`, tiempo límite y tope de bytes de respuesta.
   - **Cambiar el host del proveedor borra la clave guardada**, que hay que volver a escribir. La clave va solo en una cabecera, nunca en la URL.
   - Ni el cuerpo de una respuesta de error ni el texto de una excepción se muestran ni se registran: solo el tipo y el código.
   - En esta fase, la autenticación con el proveedor es **solo una clave estática en una cabecera**; OAuth, tokens de refresco o sesiones requieren especificación propia y dictamen de SecOps (C8). No se añade ningún modelo, runtime de inferencia ni base vectorial a la imagen. Ninguna dependencia nueva salvo que la especificación la justifique contra la stdlib y el cliente HTTP ya presente.

4. **Qué datos salen: los del tebeo, nunca los del almacenamiento.**
   - **Pueden salir** los datos y metadatos de los archivos y de la biblioteca: nombre del archivo (solo el nombre final, que puede incluir etiquetas de quién lo escaneó o de dónde salió; Ajustes lo dice antes de activar), formato, número de páginas, `ComicInfo.xml`, metadatos de proveedores, datos de serie, número, editorial, autores, tradición, estado de lectura y, si la función lo declara, la portada o páginas del archivo.
   - **Nunca salen** rutas ni fragmentos de ruta (carpetas, raíces de biblioteca, puntos de montaje), ni ningún dato sobre el almacenamiento o la infraestructura del coleccionista: nombres de disco o volumen, nombre de la máquina, usuarios del sistema, direcciones IP o de red, URL internas, puertos, configuración de servicios vecinos (Transmission, aMule, Prowlarr, Kavita), credenciales ni datos de Ajustes. Un campo de metadatos que contenga uno de estos datos (p. ej. una ruta o una URL interna en las notas de `ComicInfo.xml`) se sanea o se omite antes de enviar.
   - **El saneado falla cerrado y es determinista** (C5): quita cualquier valor exacto conocido de la instalación (raíces, nombre de la máquina, usuarios y hosts de Ajustes, secretos), los patrones de ruta de `utils/saneado_logs.py`, IP literales y URL que no sean de una fuente integrada. Si tras sanear un campo sigue pareciendo una ruta, se omite. Cada campo tiene tope de longitud. `ScanInformation` no sale nunca, y `Notes` solo si la función lo declara. Una imagen enviada se recodifica sin metadatos (EXIF incluido).
   - Cada función declara en su especificación los campos exactos que envía, dentro de ese marco; el saneado es una función única con sus pruebas, no una limpieza por función.
   - Ajustes enseña, en español llano y antes de activar, qué se envía y a quién («Se enviarán los datos de tus tebeos —títulos, nombres de archivo, metadatos— a <proveedor>; nunca dónde ni cómo los guardas»).
   - Nada se envía en segundo plano sin que la persona lo haya pedido, salvo funciones que lo declaren expresamente y tengan su propio interruptor.
   - Los logs (structlog) no guardan el texto enviado ni la respuesta completa: solo función, proveedor (host, sin ruta ni query), duración, tokens y resultado; las excepciones del cliente, solo por tipo (C6).
   - `LEGAL.md` se actualiza para describir la integración; al cambiar su hash se pide de nuevo la aceptación (como en ADR 0013).

5. **La IA solo propone; ejecuta la capa de servicios tras aprobación humana.**
   - El modelo nunca escribe en la base de datos ni en el disco. Su salida es una **propuesta** con evidencias, fuentes consultadas y confianza, validada contra un esquema estricto (Pydantic). Una salida que no valida se descarta.
   - **Presentación** (C3): el texto de una propuesta se muestra como texto plano y escapado: sin Markdown, HTML, imágenes ni enlaces creados a partir de la salida del modelo. Una «fuente consultada» es un identificador de una fuente ya integrada, y el enlace, si lo hay, lo construye ZascArr a partir de ese identificador. Una propuesta solo puede referirse a candidatos que ZascArr envió (pertenencia y vigencia comprobadas); si no, se descarta.
   - Aplicar una propuesta es una acción de la persona que llama al servicio de siempre (`services/…`), con sus reglas (ADR 0006, 0008, 0014), su confirmación y su forma de deshacer. No hay `execute_approved_action` genérico.
   - Un solo nivel de autonomía en esta fase: **«Prepara y yo apruebo»**. Los niveles «proactivo» y «autónomo supervisado» de la propuesta quedan **fuera** de este ADR; si algún día se quieren, requieren otro ADR con datos de acierto medidos.
   - Nunca borra, mueve, renombra, descarga, añade a deseados ni lanza búsquedas por su cuenta.

6. **Herramientas cerradas y de solo lectura.** Si una función necesita que el modelo consulte la biblioteca, lo hace mediante una lista cerrada de herramientas de **solo lectura** implementadas sobre servicios existentes, con parámetros tipados y topes de filas. El modelo nunca genera SQL ni rutas que se ejecuten. **La primera historia (punto 12) no da herramientas al modelo** (C4): envía candidatos ya calculados y pide **una** respuesta. Si una historia posterior da herramientas, lo que devuelven entra en la lista declarada de campos (punto 4) y pasa por el mismo saneado, con un tope de llamadas por propuesta y su coste dentro del tope de gasto.

7. **Entrada de terceros tratada como dato.** Todo texto de archivos, metadatos o fuentes externas va delimitado como dato en el mensaje al modelo; ninguna herramienta disponible para el modelo tiene efectos, la primera historia no le da herramientas (punto 6) y su salida se muestra como texto plano (punto 5), así que una instrucción inyectada no puede escribir, sacar más datos de los declarados ni filtrarlos al mostrarse: solo puede estropear una propuesta, que la persona ve antes de aplicar. Hay pruebas de regresión con cargas de inyección conocidas en nombres de archivo y `ComicInfo.xml`.

8. **La IA no navega por Internet.** En esta fase, el modelo no hace peticiones web ni el servidor las hace por él. La investigación bibliográfica usa las fuentes de metadatos ya integradas, con su cortesía compartida (`utils/cortesia.py`) y su interruptor propio. Cualquier URL que llegue en una respuesta del modelo **no se sigue**; si en el futuro se sigue, pasa por `utils/url_portada.py` (§5.7).

9. **Fuera del ámbito por la barrera legal.** Ninguna función de IA busca, valora ni propone fuentes de descarga, disponibilidad en foros o trackers, ni «planes de adquisición» que no sean de tiendas o editoriales elegidas por el usuario. La conexión con el orquestador de descargas está excluida.

10. **MCP de solo lectura en la red de casa, sin control conversacional con escritura.** (Decisión del PO, 2026-12-05, que recupera D-4 de la épica #1297.) ZascArr puede exponer en `/mcp` las mismas herramientas de solo lectura del punto 6 para que un asistente de IA del usuario, en otro equipo de su red, consulte la biblioteca. Sin inferencia en ZascArr.
    - **Apagado por defecto**, con interruptor propio, independiente del de la IA. Solo se puede encender con una contraseña activa (`auth_mode` distinto de `none`), coherente con ADR 0004. Al quitar la contraseña, el MCP se apaga y sus claves se revocan (C1).
    - **Nunca desde Internet:** `/mcp` no se publica a través del proxy inverso. Con `base_url` en `https://`, la aplicación rechaza `/mcp` salvo que el operador lo permita expresamente, y la documentación y el ejemplo de proxy del instalador lo bloquean. Si ZascArr no puede comprobar algo, lo dice; no lo da por hecho.
    - **Clave de conexión propia:** se genera en el servidor, se muestra una sola vez, se guarda solo como hash (no en claro en `runtime_settings`) y crearla exige la contraseña actual (`services/reautenticacion.py`). Solo vale en `/mcp`, y en `/mcp` no valen la cookie ni Basic. `/mcp` comprueba la clave sea cual sea `auth_mode`. Deja de valer al revocarla en Ajustes y al cambiar la contraseña o la versión de sesión (`auth_session_version`). Los fallos de clave tienen retraso y bloqueo como `/login`. Si llega un `Origin` y no es admisible, se rechaza.
    - **Solo lectura:** ninguna herramienta MCP escribe, lanza búsquedas, toca deseados ni descarga. Las herramientas aplican el punto 4: nunca devuelven rutas ni datos de almacenamiento o infraestructura. El texto de terceros que devuelven (notas, resúmenes) va marcado como dato y con longitud acotada (C9).
    - Ninguna herramienta MCP llama a un modelo (sin inferencia recursiva).
    - **Puerta G1 (SecOps, SHA final):** pruebas negativas de acceso con `auth_mode` `none` y con contraseña; cookie, Basic y clave no intercambiables; revocación inmediata; clave no recuperable de la BD; `/mcp` rechazado tras el proxy; topes de filas, de tamaño de respuesta y de concurrencia; con todo apagado, RSS +20 MiB como máximo; imagen ≤ 750 MiB; ARM64.
    - El control conversacional con escritura queda fuera; si se quiere, requiere otro ADR.

11. **Credencial y coste.** La clave del proveedor se guarda como cualquier secreto de Ajustes (nunca en `.env.example`, nunca en logs, nunca devuelta al navegador tras guardarla). Hay un **tope de gasto mensual que fija el coleccionista** en Ajustes. Por defecto, **5 € al mes**, convertidos internamente en su equivalente en tokens con la tarifa de referencia de DeepSeek; la especificación registra la tarifa y su fecha, y Ajustes muestra el tope en euros, no en tokens. DeepSeek es solo la referencia de cálculo del valor por defecto, no un proveedor preconfigurado, y su nombre no aparece en la interfaz. Al alcanzar el tope, la función se detiene hasta el mes siguiente y lo dice. El gasto se **reserva antes de cada llamada**, con un máximo de tokens de salida por petición. Si el proveedor no informa del uso, la función no se ofrece con tope en euros. El tope interno no sustituye al límite de gasto del propio proveedor, y Ajustes recomienda fijarlo también allí (C7). Las peticiones al proveedor pasan por un semáforo (1–2 simultáneas) y tienen tiempo límite.

12. **Medir antes de construir y antes de ampliar.**
    - **Puerta G0 (PO), antes de programar nada de IA:** se mide en la cola real de la Pi, solo con agregados, cuántos pendientes deja ambiguos el emparejador actual. Umbral propuesto en la épica (D-6): **≥ 100 pendientes ambiguos o ≥ 15 % de la cola**. Si no se alcanza, la sugerencia con IA se archiva y queda solo el MCP. La fase sin inferencia (herramientas y MCP) puede avanzar en paralelo.
    - Si se supera G0, la primera historia de IA es una sola y vertical: **propuestas para pendientes ambiguos de «Por revisar»** que el emparejador determinista no resuelve. Se mide frente a la decisión del coleccionista sobre un conjunto real de la biblioteca de la Pi, anonimizado. **Umbral para abrir la siguiente historia: ≥ 90 % de propuestas correctas y < 5 % de errores con confianza alta.** La especificación define qué es «correcta» y «confianza alta» y el tamaño mínimo del conjunto. Ninguna otra función de la propuesta se especifica hasta superar ese umbral.

13. **Vocabulario.** En superficie no hay «agentes», «Intelligence», «LLM» ni «tokens»: hay propuestas en las pantallas que ya existen («Sugerencia», con su evidencia y su confianza en palabras). Cualquier término nuevo pasa antes por el glosario (§14).

## Alternativas consideradas

- **Modelo local en la Pi.** Descartado: no cabe en el presupuesto de RAM ni comparte bien CPU con los demás servicios.
- **Orquestador con ocho agentes, autonomía por niveles y MCP con escritura** (propuesta de «sistema de agentes»). Descartado por ahora: mucha infraestructura antes de demostrar valor; amplía superficie de ataque y de mantenimiento sin datos de acierto. Se conserva solo el MCP de solo lectura (punto 10).
- **Activada por defecto con proveedor preconfigurado.** Descartado: contradice §5.3 y ADR 0013, y obligaría a elegir un tercero en nombre del usuario.
- **No hacer nada.** Posible. Este ADR no obliga a construir; fija las condiciones si se construye.

## Consecuencias

- Las funciones de IA solo existen para quien tiene o contrata un proveedor; el coleccionista sin él no pierde nada.
- Muchas ideas de la propuesta (escaparate dinámico, objetivos persistentes, explorador de novedades, acompañante de lectura) quedan fuera hasta nuevo ADR.
- El trabajo de **modelo de datos determinista** que la propuesta llama «grafo de conocimiento» (obra, historia, número, edición, recopilatorio) no depende de este ADR y mejora la aplicación con o sin IA; se trata como historias propias.
- SecOps debe dictaminar este ADR antes de aceptarlo y cada PR que toque el cliente del proveedor, el saneado de datos salientes o las herramientas expuestas al modelo.

## Decisiones del PO (2026-12-05)

1. **Proveedor:** se admiten proveedores en la nube, por API o con suscripción (punto 3).
2. **Datos que salen:** cualquier dato o metadato de los archivos, salvo rutas y cualquier dato sobre el almacenamiento o la infraestructura del coleccionista (punto 4).
3. **Tope de gasto:** lo fija el coleccionista; por defecto 5 €/mes, con su equivalente en tokens según la tarifa de DeepSeek (punto 11).
4. **Umbral de acierto:** ≥ 90 % de propuestas correctas y < 5 % de errores con confianza alta (punto 12).
5. **Épica #1297:** este ADR la sustituye. Al reescribirla se conservan de su plan la medición previa G0 (punto 12) y el MCP de solo lectura en la LAN con su puerta G1 (punto 10). Los principios que la épica proponía como «ADR 0027» quedan absorbidos aquí (ese número ya lo usa otro ADR).

## Pruebas (para las historias que se deriven)

Cada historia que implemente este ADR incluye, como mínimo: IA apagada por defecto en instalación nueva y tras actualizar; ninguna petición saliente con la IA apagada; los datos enviados coinciden exactamente con la lista declarada y no contienen rutas ni datos de almacenamiento o infraestructura (también cuando vienen escondidos en `ComicInfo.xml` u otros metadatos); una salida del modelo que no valida se descarta sin efectos; ninguna herramienta expuesta al modelo escribe; cargas de inyección en nombre de archivo y `ComicInfo.xml` no cambian nada fuera de la propuesta; el tope de gasto detiene la función y se reserva antes de cada llamada; los logs no contienen el texto enviado, la clave, el cuerpo de un error ni el texto de una excepción; la salida del modelo con Markdown, HTML, imágenes o enlaces se muestra como texto plano; una propuesta que cita candidatos no enviados se descarta; cambiar el host del proveedor borra la clave; direcciones loopback, de enlace local o con redirección se rechazan; `ScanInformation` nunca sale y las imágenes salen sin EXIF. Las pruebas del MCP son las de G1 (punto 10).

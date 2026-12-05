# ADR 0031: Asistente de IA opcional, externo y que solo propone

- Estado: **Propuesto** · 2026-12-05. Pendiente de decisión del PO y de dictamen de SecOps (toca exposición de datos, superficie de red y entrada no confiable).
- Relacionado: épica BL-IA (#1297); [ADR 0004](0004-exposicion-de-red.md) (exposición de red), [ADR 0008](0008-catalogacion-explicita-y-propuestas-sin-ejecucion-silenciosa.md) (propuestas sin ejecución silenciosa), [ADR 0011](0011-retirar-redis.md) (sin servicios residentes extra), [ADR 0012](0012-credenciales-del-env.md) (credenciales), [ADR 0013](0013-fuentes-de-metadatos-apagadas-por-defecto.md) (integraciones apagadas por defecto), [ADR 0018](0018-cache-http-y-fuentes-externas-lectura.md); CLAUDE.md §1, §3.1, §3.2, §4, §5 y §14; `LEGAL.md`.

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

3. **Proveedor externo, sin modelo dentro del contenedor.** ZascArr solo actúa como cliente HTTP de un proveedor configurado por el usuario: una API compatible (en la nube) o un servidor local en **otra máquina** de su red (p. ej. Ollama). No se añade ningún modelo, runtime de inferencia ni base vectorial a la imagen. Ninguna dependencia nueva salvo que la especificación la justifique contra la stdlib y el cliente HTTP ya presente.

4. **Qué datos salen, declarado y mínimo.**
   - Cada función declara en su especificación los campos exactos que envía. Por defecto: título de serie, número, editorial, año, nombre de archivo **sin la ruta**. Nunca rutas completas, nombres de usuario, credenciales, direcciones de red ni el contenido de las páginas.
   - Ajustes enseña, en español llano y antes de activar, qué se envía y a quién («Se enviarán títulos y nombres de archivo a <proveedor>; no se envía nada más»).
   - Nada se envía en segundo plano sin que la persona lo haya pedido, salvo funciones que lo declaren expresamente y tengan su propio interruptor.
   - Los logs (structlog) no guardan el texto enviado ni la respuesta completa: solo función, proveedor, duración, tokens y resultado.
   - `LEGAL.md` se actualiza para describir la integración; al cambiar su hash se pide de nuevo la aceptación (como en ADR 0013).

5. **La IA solo propone; ejecuta la capa de servicios tras aprobación humana.**
   - El modelo nunca escribe en la base de datos ni en el disco. Su salida es una **propuesta** con evidencias, fuentes consultadas y confianza, validada contra un esquema estricto (Pydantic). Una salida que no valida se descarta.
   - Aplicar una propuesta es una acción de la persona que llama al servicio de siempre (`services/…`), con sus reglas (ADR 0006, 0008, 0014), su confirmación y su forma de deshacer. No hay `execute_approved_action` genérico.
   - Un solo nivel de autonomía en esta fase: **«Prepara y yo apruebo»**. Los niveles «proactivo» y «autónomo supervisado» de la propuesta quedan **fuera** de este ADR; si algún día se quieren, requieren otro ADR con datos de acierto medidos.
   - Nunca borra, mueve, renombra, descarga, añade a deseados ni lanza búsquedas por su cuenta.

6. **Herramientas cerradas y de solo lectura.** Si una función necesita que el modelo consulte la biblioteca, lo hace mediante una lista cerrada de herramientas de **solo lectura** implementadas sobre servicios existentes, con parámetros tipados y topes de filas. El modelo nunca genera SQL ni rutas que se ejecuten.

7. **Entrada de terceros tratada como dato.** Todo texto de archivos, metadatos o fuentes externas va delimitado como dato en el mensaje al modelo; ninguna herramienta disponible para el modelo tiene efectos, así que una instrucción inyectada no puede hacer nada más que estropear una propuesta, que la persona ve antes de aplicar. Hay pruebas de regresión con cargas de inyección conocidas en nombres de archivo y `ComicInfo.xml`.

8. **La IA no navega por Internet.** En esta fase, el modelo no hace peticiones web ni el servidor las hace por él. La investigación bibliográfica usa las fuentes de metadatos ya integradas, con su cortesía compartida (`utils/cortesia.py`) y su interruptor propio. Cualquier URL que llegue en una respuesta del modelo **no se sigue**; si en el futuro se sigue, pasa por `utils/url_portada.py` (§5.7).

9. **Fuera del ámbito por la barrera legal.** Ninguna función de IA busca, valora ni propone fuentes de descarga, disponibilidad en foros o trackers, ni «planes de adquisición» que no sean de tiendas o editoriales elegidas por el usuario. La conexión con el orquestador de descargas está excluida.

10. **Sin servidor MCP ni control conversacional con escritura en esta fase.** Exponer las herramientas por MCP abre superficie de red nueva (ADR 0004) y un cliente que no controlamos. Queda para un ADR posterior, con autenticación, alcance de solo lectura y dictamen de SecOps.

11. **Credencial y coste.** La clave del proveedor se guarda como cualquier secreto de Ajustes (nunca en `.env.example`, nunca en logs, nunca devuelta al navegador tras guardarla). Hay un **tope de gasto** configurable por día o mes (en tokens o peticiones) con un valor por defecto prudente; al alcanzarlo, la función se detiene y lo dice. Las peticiones al proveedor pasan por un semáforo (1–2 simultáneas) y tienen tiempo límite.

12. **Medir antes de ampliar.** La primera historia de IA es una sola y vertical: **propuestas para pendientes ambiguos de «Por revisar»** que el matcher determinista no resuelve. Su especificación fija la métrica (aciertos y errores frente a la decisión del coleccionista sobre un conjunto real de la biblioteca de la Pi, anonimizado) y el umbral para seguir. Ninguna otra función de la propuesta se especifica hasta tener ese resultado.

13. **Vocabulario.** En superficie no hay «agentes», «Intelligence», «LLM» ni «tokens»: hay propuestas en las pantallas que ya existen («Sugerencia», con su evidencia y su confianza en palabras). Cualquier término nuevo pasa antes por el glosario (§14).

## Alternativas consideradas

- **Modelo local en la Pi.** Descartado: no cabe en el presupuesto de RAM ni comparte bien CPU con los demás servicios.
- **Orquestador con ocho agentes y servidor MCP como primera fase** (propuesta original). Descartado por ahora: mucha infraestructura antes de demostrar valor; amplía superficie de ataque y de mantenimiento sin datos de acierto.
- **Activada por defecto con proveedor preconfigurado.** Descartado: contradice §5.3 y ADR 0013, y obligaría a elegir un tercero en nombre del usuario.
- **No hacer nada.** Posible. Este ADR no obliga a construir; fija las condiciones si se construye.

## Consecuencias

- Las funciones de IA solo existen para quien tiene o contrata un proveedor; el coleccionista sin él no pierde nada.
- Muchas ideas de la propuesta (escaparate dinámico, objetivos persistentes, explorador de novedades, acompañante de lectura) quedan fuera hasta nuevo ADR.
- El trabajo de **modelo de datos determinista** que la propuesta llama «grafo de conocimiento» (obra, historia, número, edición, recopilatorio) no depende de este ADR y mejora la aplicación con o sin IA; se trata como historias propias.
- SecOps debe dictaminar este ADR antes de aceptarlo y cada PR que toque el cliente del proveedor, el saneado de datos salientes o las herramientas expuestas al modelo.

## Preguntas abiertas para el PO

1. ¿Se admite un proveedor en la nube, o solo servidores locales en la red del usuario?
2. ¿Qué campos mínimos se aceptan como «datos que salen» por defecto (¿nombre de archivo sí o no?).
3. ¿Tope de gasto por defecto y unidad (peticiones al día, tokens al mes)?
4. ¿Umbral de acierto que debe alcanzar la primera historia para abrir la siguiente?
5. ¿Relación con la épica #1297: este ADR la acota o la sustituye?

## Pruebas (para las historias que se deriven)

Cada historia que implemente este ADR incluye, como mínimo: IA apagada por defecto en instalación nueva y tras actualizar; ninguna petición saliente con la IA apagada; los datos enviados coinciden exactamente con la lista declarada (sin rutas); una salida del modelo que no valida se descarta sin efectos; ninguna herramienta expuesta al modelo escribe; cargas de inyección en nombre de archivo y `ComicInfo.xml` no cambian nada fuera de la propuesta; el tope de gasto detiene la función; los logs no contienen el texto enviado ni la clave.

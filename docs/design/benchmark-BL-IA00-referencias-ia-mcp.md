# Ficha de benchmark — BL-IA00: IA opcional y MCP de solo lectura en las referencias

> **Tarjeta:** [#1298](https://github.com/juanajok/zascarr/issues/1298) · **Épica:** [#1297](https://github.com/juanajok/zascarr/issues/1297) · **Fecha:** 2026-12-09
> **Base:** `main` `e508e08e` (2026-12-08).
> **Estado:** insumo para la decisión; no aprueba alcance. Las decisiones vigentes son el
> [ADR 0031](../adr/0031-asistente-ia-opcional.md) y su enmienda
> [ADR 0032](../adr/0032-agente-investigar-pendiente.md).
> **Alcance:** qué hacen Sonarr, Radarr, Kapowarr, Mylar3, Komga y Kavita con IA o MCP. No se
> comparan otras funciones de biblioteca, salvo las que explican por qué esas referencias no
> resuelven este problema.

## 1. Problema local

ZascArr necesita dos capacidades **opcionales y apagadas por defecto** (ADR 0031):

1. una **propuesta de IA** para un pendiente difícil, pedida a un proveedor externo, que solo
   propone y que la persona aplica con los servicios de siempre;
2. un **MCP de solo lectura** para un asistente del usuario en la LAN, con clave propia y sin
   inferencia dentro de ZascArr.

Las restricciones que cualquier referencia debe respetar: el modelo no escribe, no se ejecuta
en la Pi, no salen rutas ni datos de infraestructura, la lista de datos es cerrada y saneada,
y todo está apagado por defecto. La pregunta del benchmark es doble: **¿alguna referencia ya
resuelve esto?** y **¿qué patrón se puede adaptar sin copiar código?**

## 2. Método

- **Referencias oficiales:** [Sonarr](https://github.com/Sonarr/Sonarr),
  [Radarr](https://github.com/Radarr/Radarr), [Kapowarr](https://github.com/Casvt/Kapowarr),
  [Mylar3](https://github.com/mylar3/mylar3), [Komga](https://github.com/gotson/komga) y
  [Kavita](https://github.com/Kareadita/Kavita).
- **Fecha de la consulta:** 2026-12-09. Para cada referencia se toma la última release, el
  `HEAD` de la rama por defecto, el README y una búsqueda en código y en issues/PRs con los
  términos `MCP`, `OpenAI`, `LLM` y `AI assistant`.
- **Aciertos falsos descartados:** por ejemplo, `mcp: false` de UniDevTools en
  `next-ui/vite.config.mts` de Komga, o las apariciones de `LLM` dentro de palabras. Un
  resultado de búsqueda no se cuenta como función hasta leer el código o el issue.
- **Límite:** no se ejecutaron las aplicaciones ni se probaron sus interfaces. La evidencia es
  inspección de código, documentación e issues. «No se encontró» se refiere a **lo oficial**
  del repositorio consultado; no demuestra que no exista un plugin de terceros.
- **Reproducibilidad:** las URLs de release y los SHA de la tabla permiten repetir la consulta.

## 3. Referencias y estado

| Referencia | Última release | `HEAD` de la rama por defecto | ¿IA oficial? | ¿MCP oficial? |
|---|---|---|---|---|
| Sonarr | [`v4.0.20.3014`](https://github.com/Sonarr/Sonarr/releases/tag/v4.0.20.3014) (2026-09-16) | [`5c6c271fdabaf3f6dda17511672f1f2ad7596ec5`](https://github.com/Sonarr/Sonarr/commit/5c6c271fdabaf3f6dda17511672f1f2ad7596ec5) (2026-12-07, `develop`) | No se encontró | No se encontró; propuesta [#9157](https://github.com/Sonarr/Sonarr/issues/9157) cerrada |
| Radarr | [`v7.0.3.10918`](https://github.com/Radarr/Radarr/releases/tag/v7.0.3.10918) (2026-11-16) | [`68dd818a7a213ea1e5557c6092a8f8afce4c29e9`](https://github.com/Radarr/Radarr/commit/68dd818a7a213ea1e5557c6092a8f8afce4c29e9) (2026-12-07, `develop`) | No se encontró; petición abierta [#11385](https://github.com/Radarr/Radarr/issues/11385) (idioma de audio) | No se encontró |
| Kapowarr | [`V1.3.2`](https://github.com/Casvt/Kapowarr/releases/tag/V1.3.2) (2026-09-14) | [`c191dda6617929c81292483a8cc07f631111dae2`](https://github.com/Casvt/Kapowarr/commit/c191dda6617929c81292483a8cc07f631111dae2) (2026-09-14, `main`) | No se encontró | No se encontró |
| Mylar3 | [`v0.8.3`](https://github.com/mylar3/mylar3/releases/tag/v0.8.3) (2025-08-17) | [`cdc94a44425b6f3f9cdb9b6e5f9d88ae2fee3316`](https://github.com/mylar3/mylar3/commit/cdc94a44425b6f3f9cdb9b6e5f9d88ae2fee3316) (2025-08-17, `master`) | No se encontró | No se encontró |
| Komga | [`1.30.3`](https://github.com/gotson/komga/releases/tag/1.30.3) (2026-12-08) | [`4c6f8666432e24203e6bfb90a936596557036fe6`](https://github.com/gotson/komga/commit/4c6f8666432e24203e6bfb90a936596557036fe6) (2026-12-08, `master`) | No se encontró | No se encontró; hay puentes de terceros |
| Kavita | [`v0.9.1.4`](https://github.com/Kareadita/Kavita/releases/tag/v0.9.1.4) (2026-09-02) | [`7428bab014fa02dc6254309a65af732b38a8a9ee`](https://github.com/Kareadita/Kavita/commit/7428bab014fa02dc6254309a65af732b38a8a9ee) (2026-12-08, `develop`) | No se encontró | No se encontró |

## 4. Qué se encontró en cada referencia

### Sonarr

No hay MCP en el código ni en la documentación del repositorio. La propuesta
[#9157 «MCP server»](https://github.com/Sonarr/Sonarr/issues/9157) se cerró el 2026-10-17, doce
minutos después de abrirse, con las etiquetas `one-day-maybe` y `needs-triage`. El mantenedor
`markus101` respondió que no lo haría antes de
[#7549](https://github.com/Sonarr/Sonarr/issues/7549) y que no lo ve «en el corto plazo». La
propuesta, que **no está implementada**, planteaba:

- un endpoint `/api/v5/mcp` con la **clave de la API existente**;
- dos ajustes, ambos apagados por defecto: «Enable MCP Server» y «Allow Changes»;
- herramientas de lectura (series, episodios, calendario, cola, historial, salud, perfiles,
  carpetas) y, solo con «Allow Changes», herramientas de escritura (añadir, monitorizar,
  buscar).

El propio issue cita un puente de terceros,
[`BerryKuipers/mcp_services_radarr_sonarr`](https://github.com/BerryKuipers/mcp_services_radarr_sonarr).
En IA, la petición [#8453](https://github.com/Sonarr/Sonarr/issues/8453) (etiquetado asistido
por Whisper) se cerró como no planificada; los mantenedores remitieron a un *custom import
script*. **No hay una función de sugerencias de biblioteca.**

### Radarr

Mismo patrón: sin MCP oficial. La petición de IA
[#11385](https://github.com/Radarr/Radarr/issues/11385) está **abierta** y también trata del
idioma de audio con Whisper, no de sugerir vínculos o series. No hay código de MCP ni de
inferencia en el repositorio.

### Kapowarr, Mylar3, Komga y Kavita

No se encontró IA ni MCP **oficial** en ninguno de los cuatro. Las búsquedas de código e
issues con `MCP`, `OpenAI`, `LLM` y `AI assistant` no devolvieron una función propia que
leyera el código o un issue abierto con implementación. En Komga, el único acierto de `MCP` fue
la opción `mcp: false` de UniDevTools en `next-ui/vite.config.mts`, que no tiene relación con
Model Context Protocol. En Kavita, la búsqueda de issues con `LLM` devolvió un caso del parser
([#5035](https://github.com/Kareadita/Kavita/issues/5035)), sin relación con IA.

### Ecosistema: puentes MCP de terceros

Sí existen puentes comunitarios, y son la evidencia más útil de este benchmark:

| Puente | Estado | Qué expone | Licencia |
|---|---|---|---|
| [`BerryKuipers/mcp_services_radarr_sonarr`](https://github.com/BerryKuipers/mcp_services_radarr_sonarr) | `HEAD` [`42f567879895`](https://github.com/BerryKuipers/mcp_services_radarr_sonarr/commit/42f5678798950c89fa0d085bb92e6985c2b9e346) (2025-03-02) | Consulta de Radarr y Sonarr con FastMCP; el README lo presenta como acceso a datos | No detectada en la API de GitHub; revisar antes de reutilizar |
| [`modrzjwzki/sonarr-mcp`](https://github.com/modrzjwzki/sonarr-mcp) | `HEAD` [`7cf2baaf83ea`](https://github.com/modrzjwzki/sonarr-mcp/commit/7cf2baaf83eae73307ff1e1c71011f3d3118d9aa) (2026-05-27) | 31 herramientas, incluidas `add_series`, `delete_series` y cambios de monitorización; transporte stdio y HTTP | No detectada en la API de GitHub; revisar antes de reutilizar |
| [`sandraschi/komga-mcp`](https://github.com/sandraschi/komga-mcp) | release [`v0.1.2`](https://github.com/sandraschi/komga-mcp/releases/tag/v0.1.2), `HEAD` [`146a18e9071b`](https://github.com/sandraschi/komga-mcp/commit/146a18e9071b39f4247647af9605cf3ca108ffb4) (2026-12-07) | Puente a Komga 1.26.3: bibliotecas, series, libros, progreso y OPDS | MIT |

Estos puentes confirman que el patrón «envolver la API REST en herramientas MCP» es común,
pero **ninguno es oficial** y varios incluyen escritura. ZascArr no necesita copiar su código:
la decisión de producto (solo lectura, clave propia, apagado por defecto) es más estricta.

## 5. Ideas y decisión

### Supuestos de las referencias que no valen en ZascArr

- **Una sola clave para todo.** La propuesta de Sonarr reutiliza la clave de la API; ZascArr
  separa la clave del MCP y la ata a la contraseña activa (ADR 0031, punto 10).
- **Escritura opcional.** Los puentes comunitarios y la propuesta de Sonarr contemplan
  herramientas que añaden, borran o monitorizan; ZascArr no expone ninguna escritura.
- **Servidor de confianza en la misma red.** Los puentes asumen que el cliente MCP es de
  confianza; ZascArr exige contraseña, clave propia y limita el MCP a la LAN.
- **Aplicaciones con su propio runtime y base de datos.** Sonarr/Radarr son .NET, Komga es
  Kotlin/JVM y Kavita .NET; ZascArr es FastAPI + Postgres en una Pi compartida y no puede
  permitirse un modelo local.
- **Análisis de audio como «IA».** Las peticiones de Sonarr y Radarr usan Whisper para el
  idioma de audio; no son sugerencias bibliográficas ni tienen que ver con el pendiente.

### Resultado por idea

| Idea | Referencia | Decisión | Motivo |
|---|---|---|---|
| MCP apagado por defecto y solo lectura como primer paso | Propuesta de Sonarr #9157 | **Adaptar** | Coincide con el ADR 0031. La propuesta de Sonarr usa la clave de la API y prevé escritura opcional; ZascArr descarta ambas cosas. |
| Clave propia para el MCP, distinta de la de la API | Ninguna | **Construir sobre lo propio** | ADR 0031, punto 10: clave propia, revocable y separada. Ninguna referencia lo resuelve. |
| `/mcp` separado, con contraseña activa y solo LAN | Ninguna | **Construir sobre lo propio** | ADR 0031 y ADR 0004. El endpoint de Sonarr sería `/api/v5/mcp` con la clave de la API; no encaja. |
| Herramientas tipadas de solo lectura sobre servicios existentes | Puentes comunitarios | **Adaptar** | Patrón útil para BL-IA10 (`tools/`): parámetros tipados, topes de filas, sin SQL generado. |
| Herramientas de escritura (`add_series`, `delete_series`, cambios de monitorización) | `modrzjwzki/sonarr-mcp` | **Descartar** | ADR 0031: el modelo nunca escribe; la persona aplica con los servicios de siempre. |
| Proveedor externo, sin modelo en la Pi | Ninguna | **Construir sobre lo propio** | ADR 0031: proveedor externo, apagado por defecto. Las referencias no tienen inferencia. |
| Lista cerrada de datos, saneado que falla cerrado y sin rutas | Ninguna | **Construir sobre lo propio** | ADR 0031 y 0032. No hay referencia que lo resuelva; es el núcleo de la postura de ZascArr. |
| Etiquetado de idioma de audio con Whisper | Sonarr #8453 y Radarr #11385 | **Descartar** | Es otro problema (idioma de audio), no una sugerencia de biblioteca. Confirma que las referencias no cubren el caso. |
| MCP de Komga de terceros | `sandraschi/komga-mcp` | **Descartar como referencia de producto** | No es oficial; sirve como evidencia de ecosistema, no como contrato. |

### IGUALAR / MEJORAR

- **IGUALAR:** no hay nada que igualar en IA/MCP oficial: ninguna de las seis referencias
  implementa el requisito. El mínimo es el que fija el ADR 0031.
- **MEJORAR:** clave propia separada de la API, lista cerrada de datos con saneado, MCP de
  solo lectura, apagado por defecto y sin modelo en la Pi. Ninguna referencia cubre estas
  garantías; son la razón de ser de la decisión propia.

### Casos de prueba

No se redefinen aquí: los criterios y las pruebas de las historias BL-IA están en el
[ADR 0031](../adr/0031-asistente-ia-opcional.md) (§Pruebas) y en las especificaciones
`especificacion-BL-IA03.md`, `especificacion-BL-IA10.md` (cuando exista) y
`especificacion-BL-IA11.md` (cuando exista). Este benchmark no añade un caso nuevo; solo
confirma que no hay una referencia de la que copiarlo.

### Matriz

No se hace matriz ponderada: no hay candidatos que implementen el requisito. El procedimiento
(§Gate) permite documentar dónde se buscó y continuar cuando no existe referencia comparable.

### Caducidad

**2027-02-07** (60 días), o antes si cambia una de las referencias, si Sonarr retoma #9157 o si
aparece un MCP oficial en Komga, Kavita, Kapowarr o Mylar3.

## 6. Consecuencias para las historias BL-IA

- **No cambia** el ADR 0031 ni el ADR 0032. El benchmark confirma que no hay una referencia
  que copiar y que las decisiones de ZascArr son propias.
- **BL-IA10 (`tools/`)**: herramientas de solo lectura, tipadas y con topes; se inspira en el
  patrón de los puentes comunitarios, no en su código.
- **BL-IA11 (MCP)**: `/mcp`, apagado por defecto, solo LAN, contraseña activa obligatoria y
  clave propia; sin herramientas de escritura.
- **BL-IA20/21 (cliente y UI)**: proveedor externo, presupuesto y consentimiento; ninguna
  referencia lo aporta.
- **BL-IA03** ya está implementada y no se reabre por esta ficha; el benchmark es el cierre
  documental de la fase 0.

## 7. Evidencia y límites

| Juicio | Qué se hizo |
|---|---|
| **PASS** | Versiones y `HEAD` de las seis referencias, con URL y SHA. Búsqueda en código e issues/PRs y lectura de los issues citados. |
| **PASS** | Se comprobó que la propuesta de Sonarr #9157 está cerrada y que su texto describe un MCP con clave de API y escritura opcional. |
| **NOT RUN** | No se ejecutaron Sonarr, Radarr, Kapowarr, Mylar3, Komga ni Kavita; no se probaron sus interfaces ni sus plugins. |
| **NOT RUN** | No se hizo un inventario exhaustivo de plugins o extensiones de terceros. La conclusión se limita a lo oficial. |

## 8. Licencias

Sonarr, Radarr, Kapowarr, Mylar3 y Kavita son **GPL-3.0**; Komga es **MIT**. Los puentes de
terceros tienen su propia licencia: `sandraschi/komga-mcp` es MIT y en los otros dos la API de
GitHub no detecta licencia, así que hay que revisarla antes de reutilizar cualquier fragmento.
Esta ficha no reutiliza código: solo registra patrones. Si una historia posterior reutiliza una
implementación concreta, se revisa el fichero, sus avisos y sus obligaciones.

## 9. Referencias consultadas

- Releases y commits de la tabla del §3.
- [Sonarr #9157 — MCP server](https://github.com/Sonarr/Sonarr/issues/9157) (cerrado; comentario de `markus101`).
- [Sonarr #8453 — AI-assisted tagging](https://github.com/Sonarr/Sonarr/issues/8453) (cerrado como no planificado).
- [Radarr #11385 — AI-assisted tagging](https://github.com/Radarr/Radarr/issues/11385) (abierto; idioma de audio).
- [BerryKuipers/mcp_services_radarr_sonarr](https://github.com/BerryKuipers/mcp_services_radarr_sonarr), [modrzjwzki/sonarr-mcp](https://github.com/modrzjwzki/sonarr-mcp) y [sandraschi/komga-mcp](https://github.com/sandraschi/komga-mcp) como evidencia de ecosistema, no como referencias oficiales.

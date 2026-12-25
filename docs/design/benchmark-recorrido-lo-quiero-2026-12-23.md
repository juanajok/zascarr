# Benchmark — del «quiero este tebeo» a tenerlo en la biblioteca

> **Nivel 2** ([procedimiento](benchmark-referencias.md)): toca búsqueda, descarga y modelo de datos.
> **Fecha:** 2026-12-23. **ZascArr contrastado:** `origin/main@f43a1157`. **Caduca:** 2027-02-21.
> **Estado:** insumo para decidir; no aprueba ni implementa nada.
> Amplía, sin repetirlas, las fichas [DESEADOS](benchmark-DESEADOS-2026-11-16.md),
> [Prowlarr](benchmark-busqueda-deseados-prowlarr-2026-11-11.md),
> [seguimiento](benchmark-seguimiento-series-2026-11-17.md) y [B23](benchmark-B23-alta-serie-descarga.md).
> Aquellas compararon piezas; esta mide el recorrido entero y, a diferencia de la de DESEADOS, lee el código de las referencias.

## 1. Conclusión

ZascArr ya tiene casi todas las piezas de Sonarr. Fallan dos cosas:

1. **El ciclo automático no cumple lo que promete.** Hay cuatro defectos reproducidos (§2). El peor: con muchos deseos
   sin resultado, los que pasan del duodécimo no se buscan nunca.
2. **El recorrido está partido.** Conseguir un tebeo nuevo cuesta 9 acciones en dos pantallas; en Radarr, 3; en Seerr, 2.

Propuesta: arreglar primero el ciclo y después unir el recorrido en un botón **«Lo quiero»**. En ese orden: un botón más
cómodo sobre un ciclo que no busca solo escondería el problema.

## 2. Defectos reproducidos en `main`

Ejecutados con el código real en una copia aislada; P1, P2 y P4 sobre un Postgres 16 desechable. Sin red ni datos de la Pi.

| # | Qué pasa | Prueba | Causa |
|---|---|---|---|
| **P1** | **Los deseos nuevos pueden no buscarse nunca.** | 82 deseos a mano, misma prioridad, sin resultados, 30 días simulados: se buscan **12**; los otros **70, ni una vez**. | Cada ciclo (60 min) toma 2 deseos a mano, los más antiguos (`orchestrator.py:344`, `config.py:315`). A las 6 h los primeros vuelven a ser elegibles y se cuelan otra vez. |
| **P2** | **Descargas ya importadas siguen en «Descargando…».** | 4 deseos descargando, 2 atascados y 2 ya importados: tras 3 ciclos se cierran **0**. | `check_completions` recibe el mismo límite de 2 y consulta sin orden (`main.py:295`, `orchestrator.py:1287-1296`). Dos atascados tapan al resto. |
| **P3** | **Puede descargar solo un tebeo de otra serie.** | Deseo de «Batman»: el primer candidato, el que se enviaría sin preguntar, es «Superman Batman 12»; el segundo, «Batman Beyond 012». | El filtro estricto de serie y número solo se aplica si el deseo lleva `numero` (`orchestrator.py:598`). Los de serie entera y los de saga no lo llevan. |
| **P4** | **«Añadir a deseados» una serie no la completa: lo impide.** | Serie de 50 con «completar» activo: busca 50 números. Tras «Añadir a deseados» busca **0**, y el deseo se da por cumplido al llegar **solo el #7**. | `politica.py:161` y `orchestrator.py:1323`. Es coherente con la ficha D8, pero no con lo que promete el botón. |

Otros huecos vistos en el código, no ejecutados salvo el primero:

- Un paquete de más de 500 MB desaparece sin explicación, también en la búsqueda manual (`orchestrator.py:89,1043`; probado).
- Nada saca un deseo de «Descargando…» si la descarga muere: el ciclo solo retoma `wanted` y `failed`.
- Lo conseguido se queda en Deseados hasta pulsar «Quitar» (`web/wishlist.py:119`).
- Los números de «Te faltan» son etiquetas sin acción (`series_detail.html:164`).
- Las descargas de aMule no muestran progreso (`web/wishlist.py:230`).
- Entre que termina una descarga y Deseados lo refleja pueden pasar unos 75 min: 15 del importador y 60 del ciclo.

### aMule: el canal actual tiene fecha de caducidad

ZascArr habla con aMule por **amuleweb** (`services/amule.py`). El proyecto lo declaró en desuso en la 3.1.0 y lo
[eliminó de la rama principal el 2026-11-14](https://github.com/amule-org/amule/commit/a747ad10). La 3.2.0
([2026-10-28](https://github.com/amule-org/amule/releases/tag/3.2.0)) todavía lo trae; la siguiente previsiblemente no.
El sustituto, **amuleapi** (REST, puerto 4713, desde la 3.1.0), lista cada descarga por su hash ed2k. ZascArr ya guarda ese
hash en `download_ref`, así que serviría también para el progreso. 
**En la Pi corre aMule 2.3.3** (paquete de Debian `2.3.3-3.2`; leído el 2026-12-23): trae amuleweb y `amulecmd`, pero no
amuleapi. La retirada de amuleweb no le afecta mientras siga con ese paquete, pero **sí conviene actualizar por seguridad**: la
[3.2.0](https://github.com/amule-org/amule/releases/tag/3.2.0) corrige 15 vulnerabilidades, 11 presentes en la 2.3.3 según sus notas.
Debian estable sigue en 2.3.3; *testing* ya tiene la 3.2.0.

**Probado el 2026-12-23** en contenedores x64 sin salida a internet, con el `AMuleClient` real de `main`:

| Combinación | Entrar y añadir un enlace | Nota |
|---|---|---|
| 2.3.3 completa (la de la Pi) | Funciona | Referencia |
| 3.2.0 de Debian *testing* | Funciona | En una trixie x64 sube 11 paquetes, **incluida libc6**: no recomendable en la Pi |
| **`amuled` 3.2.0 estático + amuleweb 2.3.3 de Debian** | **Funciona** | Sin tocar librerías. Vía recomendada. El paquete estático no trae amuleweb |

- La 3.2.0 leyó la configuración y la descarga pendiente de la 2.3.3, y la 2.3.3 volvió a leerlas después.
- amuleapi convive con amuleweb: aceptó un enlace (`{"links": […]}`) y listó hash, estado y porcentaje.
- **La página `amuleweb-main-dload.php` ya da hash, porcentaje y estado, también en la 2.3.3.** El progreso no necesita amuleapi:
  `list_completed_comics` lee otra página (`/amuleweb/`), que no los trae.
- `add_ed2k_link` devuelve éxito aunque aMule no añada nada (reproducido sin sesión). El orquestador entra antes de cada envío, lo
  que lo hace menos probable; aun así conviene confirmar que el hash aparece en la lista.
- **No probado:** ARM64, descargas reales con avance (todo al 0 %), final de descarga y el servicio de arranque de la Pi.

## 3. Cuántas acciones cuesta

Tebeo que no está en la biblioteca, con todo configurado. Se cuentan pulsaciones y elecciones obligatorias, no el texto.
Contado sobre el código, sin ejecutar las aplicaciones; ±1 según la pantalla de partida.

| Aplicación | Acciones | ¿Busca al añadir? | Si no aparece |
|---|---:|---|---|
| **Seerr** | 2 | Sí, salvo que el administrador lo impida | Dice «Solicitado» |
| **Radarr** | 3 | **Sí, por defecto** | Solo RSS |
| **Listenarr** | 3 | Casilla, apagada | Repite: ciclo de 1 h, 24 h por libro |
| **Sonarr** | 4 (3 si recuerda la casilla) | Casilla, apagada | Solo RSS |
| **Kapowarr** | 4 | Casilla, apagada | Solo RSS cada 30 min |
| **Mylar3** | 4 | Solo lo marcado «Wanted» | Diaria; tras 14 días la búsqueda activa lo salta |
| **Tranga** | 5 | Sí | Repite cada minuto |
| **Kaizoku** (archivado) | ~10 | Sí | 20 intentos |
| **ZascArr, viéndolo** | **9** | No | Repite cada 6 h, salvo P1 |
| **ZascArr, dejándolo al ciclo** | 5 | No: hasta 60 min, o nunca (P1) | Igual |

Las 9: Descubrir → tradición → Revisar → Crear serie vacía → Añadir a deseados → Deseados → Buscar ahora →
Descargar este… → Sí, descargar.

## 4. Qué hace bien y mal cada referencia

Commits leídos: Kapowarr `c191dda`, Mylar3 `cdc94a4`, Sonarr `f8e9c8e`, Radarr `98b302f`, Seerr `324893f`,
Listenarr `12a37e8`, Suwayomi `c10e0a6`, Tranga `f3e791c`, Kaizoku `fc86b7d`.

**Kapowarr** (la más cercana)
- Bien: combina paquetes y números sueltos sin solapes, los rangos amplios primero (`search_full.py:78-193`); da el motivo de cada rechazo y deja forzar.
- Mal: no repite la búsqueda de lo antiguo (`tasks.py:30-36`). Si buscas un número, rechaza el paquete que lo contiene (`matching.py:491-494`). Bloquea enlaces buenos tras varios errores 429 ([#399](https://github.com/Casvt/Kapowarr/issues/399)). No tiene calendario ni avisos.
- Dato para nosotros: piden aMule porque el cómic europeo circula por ed2k ([#178](https://github.com/Casvt/Kapowarr/issues/178), abierta). ZascArr ya lo tiene.

**Mylar3**
- Bien: siete estados por número, acciones en bloque y lista semanal con acciones.
- Mal: lo ya publicado entra como «Skipped» y hay que marcarlo aparte; a los 14 días la búsqueda activa lo abandona (`config.py:114`, `search.py:1907-1930`) y solo lo cuenta el registro.

**Sonarr y Radarr**
- Bien: identifican serie y número **antes** de valorar nada, y ante la duda rechazan (`DownloadDecisionMaker.cs:104-124`). Siguen la descarga por su id cada minuto. Si falla, la bloquean y buscan otra. Radarr busca al añadir (`addMovieActions.js:36`).
- Mal: ocho campos al añadir en Sonarr. No repiten la búsqueda de lo que falta (`TaskManager.cs:66-141`), malo para tebeos descatalogados. Las descargas atascadas esperan a la persona ([Sonarr #958](https://github.com/Sonarr/Sonarr/issues/958), desde 2015).

**Seerr** (pensada para quien no sabe qué es un indexer)
- Bien: un botón en la portada, cero ajustes para el usuario normal y el progreso dentro de la propia etiqueta de estado.
- Mal: no distingue «buscando» de «no encontrado» ([#701](https://github.com/seerr-team/seerr/issues/701)).

**Listenarr, Tranga, Suwayomi, Kaizoku**
- Tranga une seguir y descargar en un gesto. Listenarr repite con pausa por libro y entre búsquedas, pero deja el resultado de la primera solo en el registro. Suwayomi guarda y reanuda la cola.

**Donde ZascArr puede ser mejor que todas:** buscar siempre lo antiguo sin abandonarlo en silencio, decir cuándo será el
próximo intento, y mezclar torrent y ed2k en una misma lista.

## 5. Opciones

Pesos por defecto del procedimiento; notas de 1 a 5, **a juicio de quien redacta**.

| Opción | Coleccionista (25) | Pi (20) | Seguridad y legal (20) | Requisito (15) | Encaje (10) | Mantenimiento (5) | Salida (5) | /100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A. Seguir como hoy | 2 | 5 | 4 | 2 | 5 | 5 | 5 | **72** |
| B. Alta con formulario, como Sonarr | 3 | 5 | 4 | 4 | 3 | 5 | 4 | **78** |
| C. «Lo quiero»: un gesto, sin preguntas técnicas | 5 | 4 | 4 | 5 | 4 | 4 | 4 | **88** |
| D. Delegar en Kapowarr o Mylar3 por su API | 3 | 1 | 3 | 2 | 1 | 3 | 1 | **43** |

**Recomendación: C**, sobre los servicios que ya existen y sin dependencias nuevas.

## 6. Cómo quedaría

**Pedirlo (3 acciones).** Descubrir → **«Lo quiero»** en el resultado → una sola confirmación:

> **Saga (2012)** · Grapa americana
> ¿Qué quieres? ◉ Todos los números y los que salgan ○ Solo los que salgan desde ahora ○ Un número: [ ]
> ZascArr la añadirá a tu biblioteca y empezará a buscarla ahora. **[Sí, lo quiero]**

La opción elegida se recuerda. Una obra de un solo tomo no pregunta nada. En la ficha de la serie, cada número de
«Te faltan» se pulsa y ofrece lo mismo.

**Verlo.** La misma etiqueta en la ficha y en Deseados:

| Etiqueta | Qué dice debajo |
|---|---|
| Buscando | En Prowlarr y en el foro |
| Necesita que elijas | 3 opciones dudosas; ninguna se ha descargado |
| Descargando 43 % | Con aMule |
| Atascado | Sin avanzar desde el martes · **Probar con otro** |
| Aún no aparece | Vuelvo a buscar mañana a las 9:00 |
| En tu biblioteca | Sale de la lista a los 7 días |

**Descargar solo.** Únicamente si serie y número coinciden sin duda. Si no, pasa a «Necesita que elijas». Es **más
prudente que hoy** (P3).

## 7. Resultado por idea

| Idea | De | Resultado | Motivo o cambio |
|---|---|---|---|
| Un gesto da de alta, desea y busca | Seerr, Radarr, Tranga | **Adaptar** | Se mantienen la confirmación, el alta con deshacer y el aviso legal |
| Recordar la última elección | Sonarr, Kapowarr | **Adoptar** | Solo el alcance; lo técnico sigue en Ajustes |
| Identidad antes que calidad | Sonarr, Listenarr | **Adoptar** | Extiende a todos los deseos el filtro que ya existe |
| Repetir la búsqueda con pausa | Listenarr | **Mejorar** | Esperas crecientes que nunca acaban, con la fecha visible |
| Progreso por identificador | Sonarr | **Adoptar** | Transmission ya; aMule con amuleapi |
| «No es este, busca otro» | Sonarr | **Adaptar** | Un 429 o una fuente caída no bloquea el enlace |
| Aviso de atasco | – | **Construir sobre lo propio** | Umbral más largo en aMule, donde esperar es normal |
| Paquete que cubre varios números | Kapowarr | **Mejorar** | «Cubre 1–12; te faltan 5», también al buscar un número |
| Perfiles, etiquetas, carpeta al añadir | Sonarr | **Descartar** | Ocho campos no son para el Coleccionista |
| Descarga directa de webs | Kapowarr, Mylar3 | **Descartar** | Postura legal del proyecto |

## 8. Orden propuesto

| Lote | Contenido | Resuelve | Talla | ¿Migración? |
|---|---|---|---|---|
| **0. El ciclo cumple** | Turno por «el que lleva más sin buscarse»; cierre de todas las descargas, tras cada importación; envío solo con identidad segura | P1, P2, P3 | M | No |
| **1. «Lo quiero»** | Un gesto en Descubrir, con alcance y búsqueda inmediata en segundo plano | P4 y de 9 a 3 acciones | L | Por ver |
| **2. Números que se piden** | «Te faltan» accionable y estado por número | Pedir un número suelto | M | No |
| **3. Deseados se explica** | Etiquetas de §6, próximo intento y lo conseguido fuera de la lista | Esperar a ciegas | M | No |
| **4. aMule al día** | Progreso y confirmación del envío leyendo la página de descargas de amuleweb (sirve la 2.3.3); después, amuleapi | Progreso y caducidad de amuleweb | M | No |
| **5. Si falla, otro** | Atasco, «No es este» y enlaces bloqueados con deshacer | Descargas muertas | L | Sí |
| **6. Paquetes** | Cobertura visible y límite de tamaño explicado | Series largas y antiguas | L | Por ver |

El 0 va primero. El 4 se adelanta si la Pi va a pasar a una versión de aMule sin amuleweb.

## 9. Decisiones del PO

1. **Buscar al pulsar «Lo quiero».** El 2026-11-11 se decidió no buscar al añadir, para no lanzar red sin acción ni
   consentimiento. *Recomendación:* permitirlo aquí, porque el botón lo dice y el aviso legal ya está aceptado.
   «Añadir» a secas seguiría sin buscar.
2. **Tradición preseleccionada.** ADR 0009 y 0010 exigen elegirla. En «Por revisar» ya se aceptó preseleccionarla cuando
   es clara ([BL-UX3](especificacion-BL-UX3.md), D2). *Recomendación:* la misma regla en Descubrir.
3. **Qué significa desear una serie.** Hoy es «cualquier archivo de la serie» (D8). *Recomendación:* que sea lo que se
   elija en la confirmación. Si no se sabe cuántos números tiene, decirlo y ofrecer las opciones encontradas.
4. **Cadencia.** *Propuesta sin medir:* cada 6 h los 2 primeros días, a diario hasta las 2 semanas y después cada semana.
   Antes hay que comprobar cuántas búsquedas por hora admiten el foro y Prowlarr.

## 10. Pruebas que debe traer el lote 0

1. 82 deseos sin resultado: todos se buscan al menos una vez antes de repetir ninguno.
2. Dos descargas atascadas no impiden cerrar las demás.
3. Deseo de «Batman»: «Superman Batman 12» y «Batman Beyond 012» nunca se envían solos.
4. Deseo de saga «Batman 12»: acepta «Batman 012» (hoy lo descarta; probado).
5. Límite: serie en inglés con descargas en español y sin alias («X-Men» frente a «La Patrulla-X»). Hoy da cero
   candidatos; debe acabar en «Necesita que elijas», no en silencio.

## 11. Límites

- **No ejecutado:** ninguna aplicación de referencia, Prowlarr, foro, Transmission. aMule, solo en contenedores aislados (§2). En la Pi solo se leyó la versión de aMule.
- **Sin confirmar en la Pi:** cuántos deseos afecta P1 (depende de cuántos sean a mano), y si hay descargas tapadas por P2.
- En Radarr se leyeron alta, tareas, disponibilidad y búsqueda; la cola se supone como la de Sonarr.
- Los issues son una muestra por palabras clave. Sin pruebas con coleccionistas (U10).
- **Licencias:** Kapowarr, Mylar3, Sonarr y Radarr son GPL-3.0. Se toman patrones, no código.

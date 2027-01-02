# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/),
versionado según [SemVer](https://semver.org/lang/es/). Fechas en `AAAA-MM-DD`.

## [No publicado]

### Mantenimiento

- **Dependencias de Python con `uv.lock` (2026-11-24).** `pyproject.toml` pasa a
  ser la única declaración y `uv.lock` fija versiones y hashes para desarrollo,
  CI e imagen. El Dockerfile exporta el lock con `uv export --locked` y sigue
  instalando con `--require-hashes`; la CI usa `uv sync --locked`. Dependabot
  mantiene también las dependencias de Python. Se retira
  `requirements-runtime.txt`.
- **Cobertura completa de Dependabot (2026-11-24).** Añadidos los ecosistemas
  `npm` para `uxlab/` y `pre-commit`; `uv` usa `lockfile-only` para actualizar
  `uv.lock` sin elevar los mínimos de `pyproject.toml`. El workflow de UXLab
  valida `npm ci` cuando cambian sus dependencias.
- **Metadatos de repositorio y automatización (2026-11-23).** Añadidos
  `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `.editorconfig`, `.gitattributes`,
  hooks de pre-commit, plantillas de issue y Dependabot para las acciones de
  GitHub. La CI declara permisos de solo lectura, cancela ejecuciones obsoletas
  de una misma PR y fija tiempos máximos por job.

### Cambiado

- **El foro va primero (BL-FORO4, 2027-01-02).** Si lo que pides está en el foro y en Prowlarr, se descarga lo del foro. Antes
  ganaba siempre el torrent. Si aMule no responde se prueba con Transmission, y al revés.
- **Novedades enseña antes lo tuyo (#980, 2027-01-01).** En el móvil la primera
  tarjeta se ve sin desplazarse; cada día van primero las
  series que sigues; las que no tienes enlazan a Descubrir; y se avisa si Comic
  Vine está apagado.
- **Lo que ZascArr encuentra llega a Transmission (BL-ENVIO1, 2027-01-01).** Los archivos de Prowlarr los abre ZascArr y a
  Transmission le llega el contenido: antes recibía una dirección que solo valía dentro del contenedor y la descarga se
  perdía. Si un enlace guardado ya no funciona se prueba el siguiente, y si no sirve ninguno se vuelve a buscar.
- **El foro se lee entero y dice si falla (BL-FORO3, 2027-01-01).** Se reconocen los enlaces con espacios y los magnets
  completos, se abren primero los temas con el número pedido y, si el foro pide esperar a mitad, se usa lo ya leído. Si el
  foro falla o no acepta tu usuario, Deseados lo dice.
- **Un indexador lento no deja sin resultados a los demás (BL-PROW1, 2027-01-01).** ZascArr pregunta a Prowlarr por grupos y
  usa lo que llega. Un resultado incompleto ya no anula la búsqueda y Ajustes enseña qué indexadores tiene Prowlarr en pausa.
- **El seguimiento no pierde turnos con indexadores en pausa (BL-RSS2, 2027-01-02).** Al buscar novedades de tus series,
  ZascArr se salta los que Prowlarr ha apartado por fallar y pregunta a los que responden. Cuando vuelven, van los primeros.
- **Se ve qué descarga no avanza (BL-DESC1, 2027-01-01).** «Descargas en curso» dice cuántos días lleva una descarga de
  Transmission que no termina en una semana y cómo elegir otra.
- **Inicio avisa si las búsquedas están en pausa (BL-AVISO1, 2027-01-01).** Pasa cuando cambia el aviso legal después de
  aceptarlo: hasta aceptarlo otra vez no se busca nada.
- **Las claves de mantenimiento pueden tener su propio grupo (#1420, 2027-01-01).** Nuevo `scripts/separar_grupo_ops.sh`: las claves
  de «Hacer una copia ahora» y «Actualizar ZascArr» dejan de ser legibles por el grupo `media`. Hay que ejecutarlo una vez; actualizar
  no lo hace solo.
- **El instalador de «Hacer una copia ahora» no acepta ficheros a medias (#1420, 2027-01-01).** Si el disco se llena o un fichero
  del repositorio está mal, se detiene con error y deja lo anterior como estaba. Antes podía instalar un fichero vacío y decir «Listo».
- **El filtro «Género» mira también tus etiquetas (U62, 2027-01-01).** Encuentra las series etiquetadas con ese género, aunque las
  fuentes no lo den. La etiqueta cuenta entera y las ocultas no cuentan. No cambia ningún dato.
- **Un código ya no es un género (U61, 2027-01-01).** Los códigos de Comic Vine que llevan algunos archivos, como `CVDB45955`, no
  se guardan como género ni como etiqueta. Al actualizar se quitan los géneros así guardados, y las fuentes pueden poner los buenos.
- **Géneros en español (U43, 2027-01-01).** La ficha de serie y el filtro de Biblioteca reconocen los nombres de las fuentes:
  «Sci-Fi» se lee «Ciencia ficción» y «horror», «Terror», y se encuentran escribiéndolos de cualquiera de las dos formas.
  No cambia ningún dato guardado.
- **Instalar sin terminal (BL-INST1, 2027-01-01).** `bootstrap.sh` admite `--no-interactivo`, `--comprobar` y
  `--cambiar-configuracion`, con las respuestas en variables `ZASCARR_*` y códigos de salida propios. Reinstalar sin terminal ya
  no cambia tus carpetas. Las respuestas ya no se pueden pasar por una tubería.
- **Ajustes de revisión y asociación (2027-01-01).** «Por revisar» ya no sugiere una serie que se borró: usa la actual si es
  una sola y clara. Al asociar una fuente se guarda también su ficha y se ve si es colección, one-shot o saga. «Completar
  datos» avisa cuando una fuente trae datos de edición que no se usan.
- **Consultar desde otra aplicación (BL-IA10 y BL-IA11, 2027-01-01).** Un programa de tu red, por ejemplo uno de IA, puede leer
  datos de tu biblioteca por MCP con una clave que creas en Ajustes. No puede cambiar nada. Viene apagado y exige contraseña.
  Cambia el aviso legal: se vuelve a pedir la aceptación.
- **Redescubrir e Itinerarios (BL-REDESC1 y BL-ITIN1, 2027-01-01).** Con «Investigar con IA» configurado, la Biblioteca puede
  proponer qué leer entre lo que ya tienes y ordenar un recorrido de lectura, que se guarda como lista. Vienen apagados, cada
  uno con su permiso, y solo envían datos al pulsar. Cambia el aviso legal: se vuelve a pedir la aceptación.
- **Remates de la ronda de aceptación (U55–U59, 2027-01-01).** En el móvil, la pastilla de tareas ya no tapa el menú «Más»
  ni el final de la página; Deseados dice que las búsquedas están en pausa si falta el aviso legal; la saga enseña su orden
  antes que el formulario de añadir; el Inicio lleva directo al registro de la biblioteca; y la ficha de serie explica las
  marcas de los números.
- **Ronda de aceptación simulada (U44–U54, 2027-01-01).** Novedades abre al momento y trae la semana después; la búsqueda
  de series admite palabras sueltas, en cualquier orden, y el año; las listas empiezan por «Continuar la lista» y borrarlas
  pide confirmación; un número leído ofrece «Volver a leer»; un número que no tienes se pide desde su ficha; a una saga se
  le pueden añadir números de series con el mismo título; «Por revisar» guía a quien aún no ha registrado su biblioteca.
  Además, una grapa desaparecida ya no sale en «Tomos y especiales», Deseados no pinta cajas vacías y varios textos dejan
  de contradecirse. Sin migraciones ni dependencias.
- **Vinculación: otra edición es otra serie; una copia no es una edición (UXA-12b, #1250).** El panel
  del número ocupado distingue el formato distinto (otra línea: enlaza a elegir o crear su serie) de
  la copia o calidad distinta (otro archivo del mismo número). Sin migración ni cambios de modelo;
  glosario actualizado a B/C. La ficha y Mejoras pasan a «Otros volúmenes de este número» y
  «Mejores copias».
- **Deseados: «Dejar de esperar» dice qué sigue y qué no (UXA-13b, #1254).** El botón de cancelar
  de «Buscar ahora» y la nueva salida de «Buscar seleccionados» dejan de prometer una cancelación
  que no ocurre: explican que el navegador deja de esperar, que ZascArr puede seguir con la búsqueda
  o con la tanda completa (hasta 8, también los deseos que aún no había empezado), que esa
  búsqueda/tanda no envía nada al programa de descargas (el envío manual solo ocurre al confirmar
  un candidato; el ciclo automático puede enviar por su cuenta) y que los resultados no se guardan.
  Sin cancelación cooperativa, migración, dependencias ni JavaScript nuevo.
- **Ajustes: los errores se leen junto al campo (UXA-14b, #1257).** Las tarjetas de Avisos, Blog o
  RSS, Nombres de archivo, Transmission y Foro repintan solo su bloque de campos fuera de banda con
  el error en el control que lo causa (`aria-invalid`/`aria-describedby`) y, con dos o más, un
  resumen enfocable al principio de la tarjeta. Los valores válidos se conservan y los secretos no
  vuelven a pintarse. Sin migración, dependencias ni JavaScript nuevo; pendiente de SecOps.
- **Lector: la lengüeta «Controles» sale del centro de la viñeta (2026-11-23).** El rótulo
  añadido en UATP-09 dejaba una caja de ~117×44 sobre el borde superior de la página. La
  lengüeta pasa a la esquina superior derecha, donde cae en el margen en el caso normal (en
  tableta vertical con la página a sangre queda el botón de 44×44 en la esquina), con un velo de
  papel al 75 % que deja ver la viñeta y el rótulo se desvanece a los 6 s; vuelve al pasar el ratón o con el foco. El botón de 44×44 sigue
  visible mientras la barra está oculta y la ayuda lo nombra.
- **Restaurar una copia desde la interfaz (BL-OPS2, #443).** Estado ofrece «Restaurar…» para
  copias verificadas de la misma versión; la confirmación pide la contraseña actual y una
  casilla explícita, y la petición v2 firmada permite al auxiliar del host comprobar la
  contraseña, elegir una copia propia de su lista y arrancar la unidad de restauración. La
  contraseña no se guarda, no se registra y no vuelve a la pantalla. El script gana
  `--produccion --copia`, conserva la configuración vigente (incluida la contraseña y la
  versión de sesión) y deja `ops-restaurar.json`. Sin desplegar ni aplicar en la Pi.
- **La descarga de registros pasa de Inicio a Estado (2026-11-17).** Inicio deja de
  mostrar «Descargar logs» y su aviso, que competían con la tarea principal. El acceso vive
  en **Estado → Registro de la aplicación**, con texto llano y la garantía de saneado de #369.
  El endpoint `/ui/logs` no cambia.
- **Ficha de serie: números primero y densidad (2026-11-14).** Los números pasan justo
  después de la cabecera; «Retirar de mi biblioteca» se pliega; «Otras fuentes» desaparece si
  no hay fuente; las rejillas de más de 30 números se colapsan con «Ver los N que faltan /
  tienes» (medido: 17 series con ≥50 y 6 con ≥100, máximo 426). Portada móvil a 96 px para
  que el índice quepa en el primer pantallazo. Validación renderizada en
  `docs/design/validacion-ux-ficha-serie.md`; personas reales pendientes.
- **Ficha de serie: navegación por secciones y «Completitud» (2026-11-14).** La ficha
  estrena un índice de anclas (Números, Búsqueda, Etiquetas, Colecciones, Completitud, Datos
  y Archivos si existe) para no recorrer diez secciones en móvil. El bloque D8 deja de llamarse
  «Estado de la colección» para no confundirse con las colecciones M:N, y la frase de entrada
  pasa antes de los datos. Sin JS ni componentes nuevos; benchmark en
  `docs/design/benchmark-ficha-serie.md`.
- **Alta de series en colecciones: divulgación progresiva (2026-11-14).** La ficha de una
  colección ya no muestra siempre el selector con hasta 40 series de la biblioteca. Un botón
  «Añadir series» (antes de la lista) despliega el panel; el fragmento solo se pide al abrir
  (`/ui/colecciones/{id}/anadir`). Una colección vacía lo abre sola. Se corrige la copia
  «Añadir series sin colección» (M:N), se conserva búsqueda/tradición/página/selección y se
  mantienen vista lista/tarjetas y el foco. Ficha: `docs/design/benchmark-alta-series-colecciones.md`.
- **Colecciones solapadas (2026-11-14).** Una serie puede pertenecer a varias colecciones: la
  pertenencia única `series.collection_id` pasa a la tabla puente `collection_series`
  (migración 0040, conserva todas las asignaciones existentes). La ficha muestra todas sus
  colecciones, la lista de alta permite series que ya están en otras y la política efectiva
  combina las colecciones: `excluir` gana sobre `incluir`, y `incluir` sobre la política guardada.
  Portada y exportación leen la tabla puente.
- **Registros fiables para saber qué falló (BL-OBS1, 2027-01-01).** El visor enseña lo último, no lo primero del día, y filtra
  por gravedad y por código. La página de error da ese código. Ya llegan al registro los errores 500 y los de las bibliotecas, y
  las trazas largas conservan la causa. Cada 15 minutos se anota un resumen de salud (`zascarr.latido`): respuestas, errores,
  memoria y trabajos periódicos. Nuevo tope de disco, `LOG_MAX_TOTAL_BYTES` (200 MiB). Nada sale de tu equipo.

### Corregido

- **Al descargar al dispositivo sale el archivo que se comprobó (#1588, 2027-01-01).** ZascArr lo abre una sola vez y
  entrega ese mismo, aunque otro programa lo cambie o lo borre en ese momento.
- **Búsqueda de series (U60).** Encuentra la serie aunque su artículo no se escriba delante: «sandman the» da con
  «The Sandman».
- **Seguimiento: parser del listado real del foro.** El primer enlace de cada fila es la
  imagen «nuevo mensaje» (sin título) y el foro sirve la última actividad en inglés
  (`5th August 2026 - 18:24`). El parser usa el ancla `tid-link` para el título y entiende
  fechas inglesas/españolas; sin esto `showforum=5` devolvía 0 temas.
- **Con la base de datos parada, ZascArr lo dice (BL-BD1, 2027-01-01).** Biblioteca y otras pantallas mostraban «Algo ha
  fallado» si PostgreSQL se paraba con la app en marcha. Ahora dicen que no pueden conectar con la base, y la API responde 503.

### Añadido

- **Unir personajes repetidos (BL-AUT1, 2027-01-02).** Lo mismo que con los autores: filtra la Biblioteca por un personaje y pulsa
  «Unir con otro personaje». ZascArr propone también los que solo cambian en espacios o guiones, como «Spider-Man» y «Spiderman».
- **Unir autores repetidos (BL-AUT1, 2027-01-02).** Si la misma persona está con dos nombres, filtra la Biblioteca por uno y pulsa
  «Unir con otro autor»: eliges qué nombre se queda y sus series se ven juntas. Se puede separar, las fuentes no vuelven a crear el
  repetido y tus archivos no cambian. ZascArr propone los que tienen las mismas palabras, pero nunca une solo.
- **Autores con otra grafía (2027-01-02).** Si una fuente escribe «Jose Ortiz» y ya tienes a «José Ortiz», se reutiliza. Antes la
  base rechazaba el segundo y se cortaba el enriquecimiento de números.
- **Dos tomos con el mismo número (BL-COMP1, 2027-01-01).** Si desaparece el archivo de uno, las sagas y el porcentaje leído usan
  el otro. Antes daban el número por perdido.
- **Corregir un tomo no deja números vacíos (BL-COMP1, 2027-01-01).** Al acortar los números que recopila un tomo, se retiran
  las fichas que creó y nadie ha usado. Las que tienen lectura, nota, saga o algún dato se quedan.
- **Relacionadas en tu biblioteca (BL-GRAF1, 2027-01-01).** La ficha de una serie dice qué otras series tuyas comparten saga,
  autor o personaje, y cuál. Desde ahí puedes ver todo lo de ese autor o personaje. Sustituye a «Más en tu biblioteca».
- **Números que recopila un tomo (BL-COMP1, 2027-01-01).** En la ficha de un tomo puedes decir, y corregir, qué números de la
  serie trae. Dejan de salir en «Te faltan» mientras tengas el archivo; si desaparece, vuelven.
- **«Quiero completar» (BL-META1, 2027-01-01).** Apunta hasta cinco series o sagas que quieras completar y mira en el
  Inicio cuántos números te faltan. Solo se ofrece donde se puede calcular. No busca ni descarga nada.
- **Obra autoconclusiva / one-shot sin `#1` inventado (2026-11-17).** La ficha permite
  marcar una serie como **tomo único** (`SeriesKind.ONE_SHOT`) y Pendientes ofrece el alta
  «Es un tomo único / novela gráfica / one-shot»: crea la serie y su publicación (número solo
  si la fuente lo da; si no, sin número), enlaza el archivo sin moverlo y no inventa un `#1`.
  Se muestra completa cuando tiene una publicación **con archivo disponible**, sin huecos ni
  deseos de faltantes/futuros; los one-shot se ocultan del selector de series por defecto.
  Migración 0049 (solo enum). Anuales, especiales ADR 0016 e integrales no cambian.

- **Seguir una serie: números nuevos desde las fuentes (2026-11-17).** La ficha gana
  «Seguir esta serie» (independiente de «Qué buscar»). Un job (45 min, configurable)
  mira el subforo **E-links diarios** autenticado y Prowlarr; cuando aparece un número
  nuevo de una serie seguida crea el deseo (`origen=seguimiento`) y el ciclo normal lo
  busca/descarga con su cortesía y backoff. Avisa una vez por pasada por el webhook
  existente. No descarga el histórico: empieza en lo posterior a la activación.

- **Ajustes → Transmission: carpeta de descargas y aviso de incoherencia (2026-11-17).**
  Se puede editar la carpeta que ZascArr pasa a Transmission (ruta del **host**). «Probar
  conexión» compara esa carpeta con la que Transmission tiene configurada y, si difieren,
  avisa con las dos rutas (si la de ZascArr no existe en la Pi, los envíos fallarán).
  Se valida que la ruta sea absoluta y sin «..».
- **Cancelar la espera de «Buscar ahora» y buscar en lote (2026-11-17).** Durante la
  búsqueda manual aparece «Cancelar búsqueda», que aborta la petición del navegador
  (htmx:abort); avisa de que lo ya enviado no se deshace. Además, cada deseo buscable
  tiene checkbox y la barra «Buscar seleccionados» lanza hasta 8 búsquedas seguidas y
  rellena cada panel de resultados (OOB) sin cambiar el estado ni enviar descargas; la
  ruta conserva el aviso legal y el tope avisa antes de buscar.
 (feat(deseos): cancelar búsqueda en curso y buscar en lote (hasta 8))

- **Logs persistidos, rotados y consultables (2026-11-17).** `LOG_DIR` guarda un fichero
  JSONL por día (5 MiB, 3 backups por día, retención 30 días) con los eventos ya saneados.
  `GET /ui/logs/visor` permite filtrar por fecha/hora/evento y descargar el subconjunto;
  `/ui/logs` conserva el búfer si no hay ficheros. Ver
  `docs/design/logs-persistencia-rotacion.md`.
- **Logs estructurados y correlacionables (2026-11-17).** `LOG_LEVEL` y `LOG_JSON` ya tienen
  efecto: JSON por defecto (consola legible si `LOG_JSON=false`), `timestamp` ISO-8601 UTC,
  `level` una sola vez y `request_id`/`method`/`path` en cada petición (cabecera
  `X-Request-ID`). Los resúmenes de ciclo incluyen `run_id` y `duracion_ms`; los hits de caché
  y duplicados por archivo bajan a DEBUG para que INFO sea señal. La descarga `/ui/logs` deja
  de repetir `level=info`. Benchmark y matriz en `docs/design/benchmark-logs-zascarr.md`.
- **Cola/progreso de Deseados en la propia pantalla (2026-11-17).** Cuando hay deseos
  en descarga, Deseados muestra un panel «Descargas en curso» que se refresca solo
  (cada 30 s) y lee **una vez** Transmission por refresco: barra de progreso y
  porcentaje para los torrents, estado para aMule (su web no expone progreso). Cierra
  el hueco declarado en el benchmark de Deseados (§13) sin depender de abrir el cliente.



- **Consistencia del registro de adopción (2026-11-17).** El marcador solo cuenta si es
  exactamente `true`: un valor corrupto ya no se presenta como «biblioteca registrada» ni
  habilita el registro incremental. Un registro de aceptación huérfano (sin marcador) se
  rechaza con aviso y no se sobrescribe por un POST directo. Sin migración.

- **Pasada de UI/UX en Deseados (2026-11-16).** Introducción más corta y «¿Cómo funciona?»
  plegado (menos ruido antes de la acción), indicador «Buscando series…» al buscar,
  resumen «N deseos · M en descarga», estado vacío con siguiente paso, nombres
  accesibles en todos los botones de la fila, y panel de candidatos con cabecera
  («N resultados — elige uno o varios»), scroll para listas largas, «Enviado» como chip,
  botón de descarga deshabilitado mientras envía y apilado correcto en móvil.
  DOWNLOADED ya dice «Descargado» (antes «Descargando…», que confundía con la descarga
  en curso).

- **Tomo recopilatorio: números que cubre (2026-11-16).** Al guardar un especial sin
  número se puede indicar un rango (`1-12`, `1,3,5-7`): el tomo queda como publicación
  sin número pero esos números **cuentan como poseídos**, dejan de ser huecos y no se
  vuelven a buscar. Se guarda en `metadata.numeros_cubiertos` del archivo (sin
  migración); `numeros_poseidos`/dashboard lo incluyen. Tope de 300 números y rangos
  invertidos rechazados.
- **«Ya lo tengo» para desechos descargados que el importador no enlaza (2026-11-16).**
  Una descarga manual que acaba en `_Unsorted` (sin Issue) dejaba el deseo en
  «Descargando…» para siempre, porque la comprobación automática solo lo cierra si ve
  un fichero ligado a la serie importado después de añadir el deseo. Ahora esos deseos
  muestran **«Ya lo tengo»**: lo marca como importado a mano, sin volver a buscarlo.
 (feat(deseos): botón «Ya lo tengo» para descargas que el importador no enlaza)

- **Especiales sin número en `Serie/Especiales/` (2026-11-16).** «Por revisar» ofrece
  «Guardar como especial (sin número)» cuando la serie está reconocida: crea el Issue
  sin número, enlaza el archivo y lo **mueve** a `…/Serie (Año)/Especiales/<archivo>`
  (la carpeta se crea si no existe), saliendo de `_Unsorted`. Formatos: novela
  gráfica, tomo, tapa dura u ómnibus. La ruta existía en el servicio pero no estaba
  expuesta en la tarjeta.

- **«Por revisar» sugiere la serie cuando el nombre no trae número (2026-11-16).**
  Tomos, especiales y aniversarios (`Sector Lejano (Young Animals - ECC) [GVS]
  [22 Aniversario CRG].cbz`) se quedaban en `_Unsorted` sin ninguna pista. El matcher
  sigue sin inventar el número, pero guarda la serie reconocida como candidata: la
  tarjeta de Pendientes la ofrece con un clic y basta escribir el número y pulsar
  «Organizar» para mover el fichero a la carpeta de la serie (se crea si no existe).

- **NFR-03: límite del cuerpo de las peticiones (2026-11-16).** Middleware ASGI que
  rechaza con 413 los cuerpos de escritura que superan 256 KiB, comprobando `Content-Length`
  y los bytes reales (chunked o cabecera falsa) antes de que FastAPI los parsee. Tope en
  `config.py`, por `.env`, por encima del cuerpo válido máximo de #115 (~73,5 KiB).
- **BL-A11Y: foco, avisos y título del asistente de vinculación (2026-11-16).**
  «Marcar/Desmarcar todos» deja el foco en el recuento (sin región viva anidada); el resultado
  inmediato y el fallo enfocan su encabezado; el resultado guardado y el inmediato titulan
  «Resultado de la vinculación». El paso 3 pasa a «Vincular y ver el resultado» en todo el
  recorrido. Sin JS propio ni cambios de contrato HTMX.
- **BL-DUP3: resolver una carpeta repetida o contenida (2026-11-16).** «Duplicados»
  permite revisar una pareja de carpetas: muestra comunes idénticos, comunes con contenido
  distinto y lo que solo está en cada lado. Solo se apartan los comunes idénticos de la carpeta
  que no se queda, con la cuarentena y el deshacer de BL-DUP1; si queda vacía, se ofrece
  apartarla también. No se fusionan carpetas ni se toca lo que solo está en un lado. Sin migración.
- **Varias descargas desde un mismo «Buscar ahora» (2026-11-16).** Al descargar un
  candidato ya no desaparece el resto de la lista: se actualiza solo el estado de la
  fila y ese candidato (marcado «Enviado a la cola de descarga»), de modo que se pueden
  encolar varios números o un tie-in sin repetir la búsqueda de minutos. El mismo
  enlace no se encola dos veces y el estado/`download_ref` del deseo siguen apuntando a
  la primera descarga; las extra las recoge el importador.



- **BL-DUP2: unir copias idénticas con enlace duro (2026-11-16).** En «Duplicados»,
  «Unir con enlace duro» reemplaza cada copia sobrante por un enlace a la que se queda: ambas
  rutas siguen existiendo y comparten el mismo contenido. La copia original pasa por la
  cuarentena de BL-DUP1 y la operación se puede deshacer; no se libera espacio hasta vaciarla.
  La opción solo aparece si hay misma montura y permiso de escritura. Migración 0044 aditiva.

- **CUR7: filtro por rango de años en Biblioteca (2026-11-16).** Dos campos, «Desde el
  año» y «Hasta el año», acotan por `start_year` y se combinan con el resto de filtros; la URL
  canónica, los chips, la limpieza y la paginación los conservan. Años inválidos se descartan y
  un rango invertido se corrige avisando. Sin etapas inventadas ni migración.
- **«Buscar ahora» avisa de que puede tardar (2026-11-16).** El botón se deshabilita
  mientras busca y muestra un aviso con `aria-live` («Buscando en Prowlarr y en el
  foro… puede tardar hasta 2 minutos; no cierres la página»), porque el foro espacia
  sus consultas. La cabecera de Deseados también lo explica.
 (fix(ui): «Buscar ahora» avisa de que puede tardar y se deshabilita mientras trabaja)
- **CUR6: sagas como guías con portada y progreso (2026-11-16).** El listado y la ficha
  de una saga muestran una portada tomada de su primer número miembro (servida por la caché
  local, sin hotlinking) y el progreso de lectura completada (`leídos de total`). Solo lectura:
  no cambia el orden, los números ni los archivos; sin migración.
- **CUR5: «Continuar leyendo» en Inicio (2026-11-16).** Si hay algún número marcado
  «Leyendo», el Inicio muestra una tarjeta con serie, número y progreso de páginas, con enlace
  directo al número y a la ficha de la serie. Solo estado local: sin telemetría ni fuentes;
  una consulta y sin migración.
- **CUR4: idioma y edición de la serie (2026-11-16).** Campos estructurados opcionales
  `language` (código corto normalizado) y `edition_kind` (oficial, tradumaqueta, escaneo
  propio u otro), editables a mano, visibles en la ficha y filtrables en Biblioteca. No se
  infieren de la tradición ni se importan de fuentes no autorizadas. Migración 0043 reversible.
- **CUR3: favoritos locales de series (2026-11-16).** La ficha permite marcar/desmarcar
  una serie como favorita y Biblioteca incorpora «Solo favoritas» con estado en URL. La marca
  es local, idempotente y no toca etiquetas, Deseados, búsqueda ni archivos. Migración 0042
  reversible; sin sincronización externa.
- **CUR2: filtro por autor en Biblioteca (2026-11-15).** La barra de filtros incorpora
  un buscador de autores (`/ui/biblioteca/buscar-autor`) y el filtro `author_id`, combinable
  con editorial, tradición, personaje, saga, etiquetas y lectura. Los autores de la ficha de
  serie enlazan directamente a sus series. Sin migración ni cambios en archivos.
- **«Probar conexión» del foro en Ajustes (2026-11-15, #877).** La tarjeta Foro permite comprobar
  URL, usuario y contraseña **antes de guardar** (contraseña en blanco = la guardada): solo inicia
  sesión (no busca ni gasta el intervalo de búsqueda), funciona aunque el foro esté apagado y
  responde en español llano (OK, credenciales rechazadas, espera por cortesía/flood, URL inválida
  o sin conexión), sin mostrar ni guardar credenciales.
 (docs: changelog del botón Probar conexión del foro)
- **Importación de guías de lectura desde la interfaz (2026-11-15, #843).** Nueva pantalla
  «Importar una guía» en Sagas en orden: eliges fuente (Comic Book Reading Orders / Continuity
  Guide) y pegas la URL; ZascArr valida la URL contra la allowlist del extractor, comprueba que
  la fuente esté encendida en Ajustes, reconcilia la guía y te lleva a la saga con el resumen
  (números enlazados y omitidos con motivo). Los errores, la fuente apagada y las esperas de
  cortesía se explican en español llano, sin pantallas de error. Complementa el script manual
  `scripts/reconciliar-lecturas.py`.

- **SCR7: GCD, Metron y Open Library rellenan huecos (2026-11-14, #736).** Las series que ya
  tienen `gcd_id`, `metron_id` u `open_library_id` completan año, fin y sinopsis **solo si el
  campo está vacío** (nunca pisan título, ids, procedencia, portada, total ni bloqueos) por
  id exacto y por orden Metron → Open Library → GCD, con tope de 5 peticiones por fuente y
  ciclo, TTL de 30 días para las negativas y fuentes apagadas por defecto. Ficha con
  atribución CC BY-SA 4.0 (Metron/GCD) y Open Library; `LEGAL.md` y `/api/health` al día.
- **BL-E5 (#164): descargar logs recientes desde Inicio (2026-11-14).** El dashboard
  ofrece «Descargar logs» y `/ui/logs` entrega un `.txt` con los últimos eventos de la app.
  El búfer es en memoria (500 eventos / 256 KiB), no lee Docker ni monta rutas del host, y
  redacta contraseñas, tokens, cookies y queries sensibles; avisa de que puede contener rutas.
  Sin migración ni dependencias. Ficha: `docs/design/especificacion-BL-E5-logs.md`.
- **SCR5: novedades de Comic Book Herald por RSS (2026-11-14).** Fuente opcional (apagada por
  defecto) que lee **solo el feed RSS 2.0 público** del sitio —título, enlace, fecha y
  categorías, nunca el HTML del artículo ni imágenes, sin evadir el WAF— con la caché
  condicional y robots.txt de SCR1 (TTL 6 h, retención 2 días, negativa 6 h), cortesía de
  3,5 s, tope de 1 MiB y `lxml` sin entidades ni red. «Sagas en orden» muestra al final
  «Novedades de Comic Book Herald» (hasta 5 guías, enlace externo con `rel="noopener
  noreferrer"` y fecha en español) solo si la fuente está encendida en Ajustes; la fila de
  `LEGAL.md` atribuye el artículo y la fuente sin copiar su contenido.

- **SCR4: foro IPB con charset real, control de saturación y tarjeta en Ajustes (2026-11-14, #705).**
  El foro se lee decodificando su charset real (cabecera → `<meta>` → cp1252, nunca UTF-8 a
  ciegas) y el login/búsqueda envían el formulario en ese charset, conservando `s=`; se detecta
  el *Search Flood Control* de IPB (HTTP 200) como espera compartida de 20–60 s, no como «sin
  resultados»; la búsqueda tiene su propio ritmo (25 s) separado de la lectura (2 s); Ajustes
  estrena tarjeta **Foro** (URL, usuario, contraseña «en blanco = no cambia», activar) con aviso
  de HTTP sin TLS, y `LEGAL.md` lo advierte. Incluye `scripts/diagnostico_foro.py` (sin
  credenciales en pantalla) y pruebas con fixtures latin-1/cp1252 y de saturación.

### Añadido

- **CUR1: sagas en la ficha de serie (2026-11-15).** La ficha muestra un bloque perezoso
  «Sagas» con las sagas en las que participa la serie y su tramo (`puesto 3 de 12` o
  `puestos 3–4 de 12`), enlazando a `/ui/arcos/{id}`. Solo lectura sobre
  `story_arc_issues.reading_order`; sin migración, sin tocar números ni archivos.

### Corregido

- **C6-O1: la ficha y el enriquecedor comparten la condición de Comic Vine (2026-11-17).**
  La predicción de enlace exige ahora clave utilizable, no tener identidad externa (incluidas
  Fandom) y respetar el plazo de reintento; usa las mismas condiciones SQL que el enriquecedor.
  Una prueba PG de paridad falla si Python y SQL discrepan. Sin cambios en el flujo de enriquecimiento.
- **Backoff propio tras un fallo de envío en Deseados (2026-11-17).** Un fallo del
  cliente de descargas (`_send` sin referencia) ya no deja el deseo esperando el
  cooldown global de 6 h junto con todos los demás: se reintenta a los 10 min, 30 min,
  2 h y 6 h (tope), con dos columnas nuevas en `wishlist` (`retry_count` y
  `next_retry_at`, migración 0046). Un envío correcto —automático, manual o extra—
  limpia el backoff, y «Reintentar» lo salta; «sin resultados» y «candidato rechazado»
  no lo activan porque no son fallos del cliente.
 (feat(deseos): backoff persistente tras fallos de envío (10m/30m/2h/6h))

- **«Buscar ahora» devolvía 500 (2026-11-17).** La etiqueta de resultados construía el
  título con `_row(item)` sobre un `item` cargado sin relaciones precargadas; en async
  eso lanza `MissingGreenlet`. Ahora la ruta no toca `item.series`/`item.issue`: usa la
  consulta guardada (`search_query`) para la etiqueta, con prueba de regresión que falla
  si se accede a una relación perezosa.

- **El fallo de envío nombra al cliente que no responde (2026-11-17).** El deseo decía
  «No se pudo enviar a ningún cliente de descarga», sin distinguir Transmission de aMule.
  Ahora el motivo es «Transmission no respondió — se reintentará más tarde» o «aMule no
  respondió — se reintentará más tarde» según el backend del candidato (el genérico queda
  solo para un backend desconocido). Aplica al ciclo automático y a las descargas manuales.

- **Transmission: si la carpeta configurada no existe, usa la suya (2026-11-16).**
  Caso real: Ajustes apuntaba a `/media/downloads/comics`, que no existía en el host, y
  Transmission rechazaba cada `torrent-add` en silencio. Ahora se registra
  `transmission.download_dir_invalido` y se **reintenta sin `download-dir`** (carpeta por
  defecto de Transmission), que el importador ve por el montaje de descargas. Si también
  falla, queda `transmission.add_failed` con el motivo del RPC.

- **Transmission: un `torrent-add` rechazado ya no se pierde en silencio (2026-11-16).**
  `add_torrent` devolvía `None` sin registrar nada; el deseo solo decía «no se pudo
  enviar». Ahora se registra `transmission.add_failed` con el resultado del RPC y las
  claves de la respuesta (nunca la URL, que puede llevar passkey).
- **Candidatos de Prowlarr duplicados (2026-11-16).** El mismo release aparecía dos
  veces si lo listaban varios indexers (mismo título y tamaño, URL distinta). Se
  conserva uno —el de más seeders— por título normalizado y tamaño; un tamaño
  distinto es otra edición y se mantiene.

- **Abreviaturas con puntos en el nombre del fichero (2026-11-16).** `DC K.O. #1…cbz`
  se parseaba como serie «DC K O» y el matcher no encontraba la serie «DC K.O.»:
  el fichero caía en `_Unsorted` aunque el deseo apuntara a ella. Ahora los puntos
  entre letras sueltas («DC K.O.», «S.H.I.E.L.D.») se colapsan antes de separar por
  puntos, así que quedan «DC KO»/«SHIELD» y el match exacto con `title_norm` funciona.
- **Candidatos del foro duplicados (2026-11-16).** Un mismo fichero podía estar
  enlazado dos veces en el tema con distinta codificación (`%20` frente a espacio):
  se deduplicaba por URL cruda y aparecía dos veces en «Buscar ahora» (Sector Lejano).
  Ahora la identidad es el **hash** `ed2k`/`btih`. Además se lee el tamaño declarado
  en el enlace (la fila ya no muestra «0 Bytes»: muestra el tamaño o «tamaño
  desconocido»).
 (fix(foro): deduplicar candidatos por hash y mostrar el tamaño del enlace)

- **Añadir a Deseados muestra la fila al instante (2026-11-16).** El botón dependía
  de un `window.location.reload()` en un hook de htmx que no llegaba a ejecutarse:
  el deseo se creaba, pero había que refrescar la página para verlo. Ahora la fila
  se inserta al final de la lista (`hx-target="#wishlist-list"`, `beforeend`), el
  botón queda «Añadido» y deshabilitado, y el texto de lista vacía desaparece solo.

- **Candidatos del foro con el nombre de cada fichero (2026-11-16).** Un tema con
  varios enlaces `ed2k` (varios números/ediciones) pintaba todos los candidatos con el
  título del tema (27 filas idénticas). Ahora el título del candidato es el nombre del
  fichero que viaja en el enlace (y la fila muestra su formato real); el tema sigue
  como fuente `forum:crg`. En magnet se usa el parámetro `dn`.
- **aMule: el enlace se envía con el formulario real de su web (2026-11-16).**
  `add_ed2k_link` usaba `GET /amuleweb/?ed2k=…`, que en el phpUI de aMule no
  existe: respondía HTTP 200 con una página de error de ~458 bytes y el enlace
  nunca se encolaba (síntoma: «le doy descargar y en aMule no aparece nada»).
  Ahora hace `POST /footer.php` con los campos del formulario real
  (`ed2klink`, `selectcat`, `Submit`) y desescapa el nombre URL-encoded del
  foro (`%20` → espacio), que es lo que haría el navegador.
 (fix(amule): añadir enlaces con el formulario POST real de footer.php)

- **Búsqueda del foro: el salto de redirección no cabía en el presupuesto (2026-11-16).**
  IPB responde `302` al POST de búsqueda y el salto de redirección volvía a esperar el
  intervalo de 25 s; con un presupuesto de 30 s solo cabía una espera, así que la búsqueda
  se saltaba siempre («el foro pidió esperar») y no encontraba series como DC K.O. Ahora
  los **saltos de redirección se cobran con la política de lectura** (2 s), no con el
  intervalo de búsqueda: son parte de la misma búsqueda. El presupuesto además cubre dos
  esperas (60 s) por si la cadena de saltos es más larga. Una búsqueda manual tarda ~27 s.

- **Lote 2 de deudas menores (2026-11-15).** El enricher de huecos ya no se queda con las
  primeras series por id (rota por `enrichment_attempted_at` y marca 30 días las que no tienen
  huecos cubribles); Metron/GCD/Open Library tratan un payload vacío como «sin ficha»; la
  atribución de relleno se muestra aunque la URL de la ficha no sea válida; y la importación de
  guías captura también fallos de `commit` (200 con aviso, sin 500) y registra el error sin
  trazas ni URL.

- **Asistente de carpeta: «pendientes» en avisos y «archivo» para el fichero (#834).** Los avisos de carpeta sin pendientes dejan de decir «registros»; el motivo de fichero inexistente pasa a «El archivo ya no existe…». El recuento de la carpeta ya decía «pendientes» y no se toca. Sin cambios de lógica, URLs ni datos.

- **V14 cerrada: migración de la UI sin restos (2026-11-14, #750).** Capturas nuevas en
  `docs/design/ui-actual/` (claro/oscuro, escritorio/móvil), enlace desde el README, cierre
  documental en BACKLOG y medición de peso: `web.css` pasa de 130.813 B a **128.037 B**, con
  0 reglas sin uso y 27 alias retirados cubiertos por una prueba de no regresión.
- **V14 F4: se cierra la lista de compatibilidad (2026-11-13, #750).** El último `.neutro` pasa a
  la base neutra y se retira su regla; `CLASES_ANTERIORES_A_V2` se sustituye por
  `ALIAS_RETIRADOS_EN_V14`, una prueba que impide que vuelvan los 27 alias retirados.
- **Sagas: añadir un número desde la ficha de la saga (2026-11-14).** La ruta
  `POST /ui/arcos/{id}/numeros` y el servicio existían, pero la plantilla no ofrecía el
  formulario: ahora la ficha muestra «Añadir un número» (serie, número y posición opcional),
  con errores en español llano, valores conservados al reintentar y la garantía de que no se
  toca ningún archivo. Se reutilizan las clases del sistema de diseño (`.edicion-form`,
  `.campo-error`, …). PR del arreglo en el historial de `main`.

- **V14 F3b: los números de la ficha usan `ui.chip` (2026-11-13, #750).** Fuera `.issue-chip`,
  `.issue-missing`, `.issue-present`, `.issue-leido` y `.issue-leyendo`: presente `ok` (✓), leyendo
  `info`, leído `neutro`, y «te falta» `neutro` con `chip-falta` (borde discontinuo); los números
  con ficha van en `.chip-enlace`. `.estado-dot` se conserva como excepción justificada: el sistema
  de diseño lo documenta como componente actual del semáforo.
- **V14 F3a: botones principales y avisos legales con los componentes (2026-11-13, #750).**
  Las 8 plantillas que usaban el alias `.btn-primary` pasan a `.btn.primary` y los avisos legales de
  Deseados y Ajustes, a `ui.aviso("warn")` (mismo texto, enlace y negritas; ahora con icono y
  `role="alert"`). Se retiran las reglas del alias y las de `.legal-notice-warn`; la auditoría de
  clases sigue en 0 reglas sin uso.
- **D3: conciliación de la descarga importada e historial (2026-11-13).** Cuando el archivo de
  una propuesta enviada se importa, la propuesta pasa a «importada» y se liga a su `File`
  (sin tocar el archivo). Mejoras muestra un historial reciente con el estado de las últimas
  propuestas: importada, enviada o descartada.
- **D3: lote de escaneo configurable (2026-11-13).** Ajustes → Calidad permite elegir cuántos
  números revisa cada pasada (1/3/5/10); el valor se valida en servidor y se guarda como override
  en caliente. Cambio en `web/ajustes.py`: pendiente de dictamen de SecOps antes de fusionar.
- **V14: auditoría de clases y retirada del CSS muerto (2026-11-13, #750).** Nuevo
  `scripts/auditar_css.py` (con lista blanca declarada para las clases que añaden htmx y el JS de
  `/estado`, y comprensión de prefijos y ternarios Jinja) que se ejecuta en la CI con `--strict`.
  Se retiran las reglas que ya no usaba ninguna plantilla: `.topnav` (14), `.hero-state` (6),
  `.toast` (1), `.audit-ok`, `.ajustes-grid`, `.filter-bar-secondary`, `.filter-search-box`,
  `.cover`, `.arco-anadir`, `.vinc-candidata-titulo`, `.lectura-nota`, `.library-vista*`,
  `.tabla-ficha`, `.recuento-biblioteca` y `.hero-state .big`; la hoja baja de 934 a 892 reglas y
  de 130.813 a 124.986 bytes. La lista de compatibilidad de V2 se reduce a las clases que siguen
  vivas.
- **D3: progreso del escaneo y acceso a Mejoras (2026-11-13).** «Buscar mejoras ahora»
  informa de cuántos números se revisaron, cuántas propuestas salieron y cuántos fallos se
  reintentarán; el ciclo periódico lo registra igual. Mejoras entra en el menú (Mi colección),
  con entrada activa y acceso desde el panel «Más» en móvil.
- **Portada de «Por revisar» con `ui.portada` (2026-11-13, #689 deuda 6).** Decisión del PO: se revierte
  U12 y el marcador vuelve a reservar el 2:3 y va **arriba del nombre** para que las tarjetas de una fila se alineen; la `<img>` solo se
  pide cuando la extensión tiene extractor (cero peticiones que darán 404) y sin `onerror`. Detalle:
  `docs/design/ui-auditoria-sistema-diseno-2026-11-13.md`.

- **Fandom (SCR2): la búsqueda por título encontraba personajes, no volúmenes.** Verificado en vivo:
  `Batman` devuelve fichas de personaje y números, así que el enricher no emparejaba. Ahora se busca
  con el sufijo `Vol` y se descartan las páginas que no son volúmenes (`X Vol N`), con hasta 4
  candidatas desambiguadas por año; la portada solo se pide para la elegida.
- **Fandom (SCR2): los arcos de DC declaraban sus números con `{{c|…}}`, no con enlaces.** El
  extractor lee la plantilla `Storyline Template` (y mantiene los respaldos de sección/enlaces); el
  arco «Batman: Year One» ya enlaza su número 404 en `story_arc_issues.reading_order`.
- **Portadas externas: 403 de Cloudflare en CDN que exigen identificación y referencia.** La descarga
  con IP fijada manda ahora `User-Agent` propio y `Referer` del propio origen; verificado con la
  portada de Fandom (200, 768 KB; el endpoint sirve y cachea en `covers/externa/`).

- **D3: perfil, identidad y escala de las mejoras (2026-11-13).** La búsqueda bajo demanda de
  la ficha respeta el perfil de calidad; el clasificador ya no confunde «Digitalizado» con
  digital, reserva «alta» al origen digital, y descarta packs, variantes, volúmenes y años de
  otra etapa; el escaneo usa los indexers elegidos en Prowlarr y el tope de 500 MB. Mejoras
  pagina de 20 en 20 con total pendiente. La oferta caducada se explica en la página, no como JSON.
- **Tokens de tipografía, forma y espaciado (2026-11-13, #689).** `web.css` declara en `:root`
  la escala de texto del sistema (15 estilos + la excepción del móvil) y los tokens
  `--border-panel/control/chip/line` y `--space-1..6`; las 140 declaraciones `font-size`, los
  130 grosores de borde y los 335 huecos exactos usan tokens. Sin cambios visuales salvo dos
  redondeos subpíxel declarados. Detalle: `docs/design/especificacion-tokens-css.md` y
  `docs/design/ui-auditoria-sistema-diseno-2026-11-13.md`.
- **Deuda pequeña del sistema de diseño (2026-11-13, #689).** Los avisos de auditoría y de
  duplicados pasan a `ui.aviso` (icono, `role` y borde de tinta, en vez de `.audit-ok` a mano);
  se corrige el `btn-secondary` inexistente (ahora `.btn.ghost`); las filas de archivo separan con
  tinta visible (`--ink-faint`, no `--paper-2` sobre viñeta) y las filas de vinculación usan el
  borde de 2 px del sistema en vez de `1px solid currentColor`.
- **D3: cadencia viva, escaneo idempotente y fallos honestos (2026-11-13).** El bucle lee la
  cadencia y el perfil en cada vuelta (activar/desactivar ya no exige reiniciar); descartar o
  descargar una propuesta y reescanear el mismo enlace ya no choca con la restricción única
  (se comprueba cualquier estado y se usa savepoint); un fallo de Prowlarr no marca el número
  como escaneado y «Buscar mejoras ahora» explica el motivo si no puede buscar. La descarga
  se reclama de forma atómica para que un doble clic no envíe dos veces.
- **Alineación de las pantallas nuevas con el sistema de diseño (2026-11-13).** Calidad pasa a
  Descargas; los títulos-frase usan `.titulo-frase`; acciones de descarte con `.btn-ignorar`;
  filas de Sagas/Mejoras como viñetas de 3 px; botones con verbo y objeto. Detalle:
  `docs/design/ui-auditoria-sistema-diseno-2026-11-13.md`.
- **Miniatura de portada endurecida (BL-INF9, #603).** Presupuesto y concurrencia acotados
  (`wait_for` + semáforo global de 2 generaciones), consulta corta que libera la conexión de BD
  antes de esperar el lock, tope de píxeles específico para miniaturas (6/12 Mpx) y caché
  invalidada por huella (tamaño/mtime), con caché negativa para no repetir extracciones sin
  portada. La escritura comprueba espacio y limpia temporales; no se escribe en la biblioteca.
- **Selector de indexers de Prowlarr legible.** Ya no pinta todas las categorías de cada
  indexer: muestra solo las de cómic/libros (máximo 2), un contador `+N` si hay más y una
  lista compacta con scroll; los indexers relevantes van primero y los apagados no se ofrecen.
- **Deseados distingue Prowlarr incompleto de «sin resultados».** Si Prowlarr está encendido
  pero le falta la URL o la clave de API, no se consulta y el deseo muestra esa causa con un
  aviso y enlace a Ajustes, en vez de parecer que la búsqueda no encontró nada. La pantalla
  aclara que el ciclo busca periódicamente y «Buscar ahora» es inmediato; no se busca solo al
  añadir. Ficha: `docs/design/benchmark-busqueda-deseados-prowlarr-2026-11-11.md`.
- **«Sí, organizar» enseña el destino y pide confirmación antes de mover (F1 de #272, #636).**
  El botón ya no lanza el movimiento directo: abre una vista previa de solo lectura con serie,
  número, carpeta de destino y nombre final, y solo «Confirmar y organizar» ejecuta la asignación
  de siempre. La nota «Mueve y renombra el archivo» pasa a estar antes del botón y a tamaño de
  lectura, no en un `title` ni en un `<small>` del navegador. La vista previa no escribe ni reserva
  nada; si el destino cambia antes de confirmar, el servicio existente sigue siendo la autoridad.
- **Archivos de colecciones distintas ya no se mezclan en el mismo número (BL-INF11, #616).**
  El nombre «Superman - Godfall #01» se entendía como «Superman» nº 1 y se colgaba del número 1
  existente junto a «Superman #01» o «Origen Secreto #01». Ahora, si el número ya tiene archivos
  de otro título, el nuevo va a Pendientes con aviso en vez de enlazarse; los números ya mezclados
  se señalan en la ficha para poder desvincularlos.
- **La vista previa podía lanzar el lector de RAR con `LECTOR_RAR_ENABLED=false` (SecOps, ALTO).**\n  El servicio de miniaturas ahora respeta el interruptor igual que la portada de serie: con el\n  lector apagado, un `.cbr` no es candidato y no se envía a `lsar`/`unar`. Regresión incluida.\n- **El estado de lectura solo se toca dentro del número.** La ficha de serie ya no pinta los\n  controles «Sin leer / Leyendo / Leído» de cada número; se quitan también de su contexto y de\n  la consulta que los cargaba.\n- **Al pasar el ratón por los números se acumulaban las previas de portada.** Cada chip conservaba
  la suya al salir; ahora solo se muestra la del número que tiene el ratón o el foco y las demás
  quedan ocultas. En series de cientos de números la ficha vuelve a leerse.
- **Los botones no se deshabilitaban durante una petición htmx.** El proyecto usa htmx 4.0.0, donde
  el atributo es `hx-disable`; 14 plantillas seguían con `hx-disabled-elt` (htmx 2) y se ignoraba.
  Corregido en todas (convertir, tanda, originales, rescan, comprobación de disco, desvincular…).
- **Los CBZ convertidos se creaban con permisos 0600 y otros programas no podían abrirlos.**
  El CBZ se construía en un temporal de `mkstemp` y se publicaba tal cual; ahora se copia el modo
  del CBR original (y el dueño, si se puede), así que Kavita, SMB u otra persona lo leen. Los CBZ
  ya creados se arreglan con `chmod 644` una vez.
- **El cierre de una conversión ya hecha enseñaba el UUID del archivo.** Ahora nombra el CBZ
  («XIII 01…cbz») o dice «el tebeo» si no hay nombre; nunca el identificador interno.
- **Un fallo al confirmar podía no verse**: si la vista previa caducaba o no era válida en una
  petición HTMX, el aviso no se pintaba; ahora aparece dentro de la ficha con «Abrir la vista previa
  de nuevo». Además el formulario de confirmar apunta por id al fragmento (no por `closest`).
- **Convertir un CBR dejaba una página en blanco con el resultado.** El botón «Convertir a CBZ»
  de la vista previa era un envío normal del formulario, así que el navegador cargaba el fragmento
  del resultado como página suelta (sin menú ni estilos). Ahora la confirmación va por HTMX y el
  resultado se pinta en la ficha; el botón se desactiva mientras dura. El lote de #479 hace lo
  mismo. Además, «otra operación coincidió» ahora explica qué pasa y qué hacer (esperar a que
  termine la importación, el rescan u otra conversión).
- **La ficha de serie enseñaba HTML y errores en crudo.** La tabla «De dónde sale cada dato»
  pintaba el HTML con el que Comic Vine entrega la sinopsis, y un formulario de etiquetas sin el
  campo (petición manipulada o plantilla vieja) devolvía un 422 con el JSON de validación dentro
  de la página. Ahora la sinopsis se enseña en texto plano y el alta/baja de etiquetas acepta el
  campo vacío y responde con su aviso en HTML; además, los valores largos de la tabla no pueden
  ensanchar la página. Regresión: texto plano en la procedencia y POST sin `etiqueta` con aviso.
- **«Probar conexión» de Comic Vine daba un 403 engañoso con una clave válida.** GameSpot bloquea con
  HTTP 403 («Anonymous Bot or Scraper Blocked») las peticiones cuyo `User-Agent` es el genérico de las
  librerías Python o no existe; el cliente real de ZascArr manda uno propio y funcionaba, pero la prueba
  de Ajustes creaba un cliente sin esa cabecera. Ahora la prueba usa el mismo `User-Agent` que el cliente
  real (constante única) y los mensajes distinguen la causa: 401 = clave rechazada, 403 = bloqueo
  anti-bots o de la red (VPN/proxy). Regresión con el `User-Agent` capturado y con ambos códigos.

### Añadido

- **Pool inicial de 60 etiquetas (2026-11-13).** La ficha de una serie nueva ofrece hasta 12
  ideas en español («superhéroes», «noir», «ciencia ficción»…) que se añaden con un clic; el
  resto del vocabulario queda en el autocompletado. Se siembra una vez (migración 0039), sin
  asignar nada; las fuentes y ComicInfo siguen aportando sus tags con procedencia. Ficha:
  `docs/design/benchmark-pool-etiquetas-inicial.md`.

- **Guías y órdenes de lectura (SCR3, entrega 2).** Extractores de Comic Book Reading
  Orders y Continuity Guide (solo referencias fácticas, `use=reference`, nunca la prosa;
  CG sin `?format=json`) y `reading_order_resolver` puro; reconciliación con la colección
  reutilizando **`story_arcs` / `story_arc_issues.reading_order`** (sin modelo nuevo ni
  migración), idempotente y solo lectura de la biblioteca. Fuentes apagadas por defecto
  (`reading_orders_enabled`/`continuity_guide_enabled` en Ajustes), cortesía 2,5/3,5 s,
  descargas por la caché/robots de SCR1 y enlace a la guía original en la ficha del arco.
  Disparador manual: `scripts/reconciliar-lecturas.py --fuente … --url …`.
  Spec: `docs/design/especificacion-SCR3-lecturas.md`.

- **Caché HTTP condicional y `robots.txt` (SCR1, Fase 1).** Tabla `http_cache` (migración
  `0038`) con dos horizontes (`fresh_until` para servir sin red, `retain_until` para revalidar
  con `304`), cuerpos comprimidos con zlib ≤2 MiB, negativas cortas (`404`/`410` y
  `missingtitle` de MediaWiki), `singleflight` por URL y `bypass_cache` para acciones manuales;
  `429`/`5xx`/red nunca se cachean. `utils/robots.py` evalúa `robots.txt` con `protego`
  (RFC 9309: 2xx 24 h, 4xx≠429 permite 12 h, 429/5xx/red prohíbe 15 min) y su `Crawl-delay`
  solo sube el intervalo de cortesía. Integrado en la API de Fandom (sin caché inyectada el
  cliente se comporta igual) y purga por ciclo del enricher. Dependencia nueva: `protego`
  (BSD-3, Python puro). Spec: `docs/design/especificacion-SCR1-robots-cache.md`.

- **Perfil de calidad y mejoras de edición (BL-D2/D3, #154).** Ajustes → Calidad elige
  «solo lo mejor / equilibrado / lo que haya» y cada cuánto buscar mejoras. Un escaneo
  acotado guarda propuestas en `upgrade_proposals` (migración 0034); Biblioteca → Mejoras
  las lista, «Descargar esta edición» confirma con token firmado y «Descartar» las retira.
  En la ficha de un número sigue estando «Buscar una edición mejor». No sustituye ni borra
  archivos; la nueva edición se importa junto a la actual.

- **DC Database y Marvel Database (Fandom) como fuentes (SCR2, #703).** Dos wikis MediaWiki
  consumidas solo por su API `/api.php` (wikitext de sus plantillas), en tres niveles: serie
  (años, descripción, portada, nº de números), número (fecha de venta, sinopsis, créditos y
  portada) y arcos declarados por DC Database con sus números en
  `story_arc_issues.reading_order`. Apagadas por defecto (ADR 0013), 1,5 s por wiki y bloqueo
  `maxlag`; atribución CC-BY-SA 3.0 con doble enlace en ficha de serie, número y saga. Migración
  `0036` (columnas `fandom_*_slug`). Ficha: `docs/design/benchmark-SCR2-fandom-fuentes.md`;
  spec, QA y seguridad: `especificacion-SCR2-fandom-fuentes.md`, `informe-qa-SCR2-fandom-2026-11-13.md`
  y `secops-SCR2-fandom-2026-11-13.md`.
- **Sagas en orden de lectura y gestión manual (BL-C4, #151).** Biblioteca → «Sagas en orden»:
  lista de arcos y ficha que respeta `story_arc_issues.reading_order` para crossovers. Ahora
  también se pueden **crear, editar y eliminar** sagas, **añadir/quitar números** y
  **reordenarlos**; borrar una saga no borra números, archivos ni series. Sin migración.
  Ficha: `docs/design/benchmark-BL-C4-gestion-sagas.md`.
- **Editar metadatos de serie y número a mano (BL-INF5, #591).** Formulario propio para corregir
  título, años, editorial, sinopsis y total de la serie; y número, título, fecha, formato y
  sinopsis del número. Cada campo que cambia queda **manual** (`metadata_["manual"]` con fecha)
  y **bloqueado** por defecto; la tabla de procedencia lo muestra y permite «Volver a la fuente»
  sin borrar el valor. Valida años/total/longitudes y colisión de número; no toca archivos ni
  `metadata_source`. Sin migración. Ficha: `docs/design/benchmark-BL-INF5-edicion-metadatos.md`.
- **Elegir qué indexers de Prowlarr usa ZascArr.** En Ajustes → Prowlarr se puede cargar la lista
  real de indexers y marcar solo los que quieres para cómics; ZascArr pasa `indexerIds` en la
  búsqueda y no toca los indexers que usan Sonarr/Radarr u otras apps. Sin marcar ninguno se
  mantiene el comportamiento anterior (todos los activos). Los indexers apagados en Prowlarr no
  se ofrecen. Ficha: `docs/design/benchmark-busqueda-deseados-prowlarr-2026-11-11.md`.
- **Metron y Open Library como fuentes de Descubrir (2026-11-11).** Se pueden encender en Ajustes
  (Metron con token propio; Open Library sin clave) y buscar series/tomos al dar de alta. Guardan
  `metron_id`/`open_library_id` en `Series` (migración aditiva 0027), respetan los estados #133 y
  no consultan si están apagadas o sin token. Metron no muestra portadas (su licencia no las cubre)
  y se atribuye CC BY-SA 4.0; Open Library enlaza su ficha. Por ahora ambas son **solo Descubrir**:
  no se integran en el enricher. La decisión previa que descartaba Metron como fuente queda reabierta
  y registrada en `docs/design/benchmark-metron-openlibrary-2026-11-11.md`.
- **Metron tiene «Probar conexión» en Ajustes.** Prueba el token del formulario o el guardado con
  una búsqueda de una página, sin guardar ni tocar la biblioteca; el token no se registra.
- **Vistas de trabajo predefinidas (BL-R7, #236).** Nueva pantalla «Vistas de trabajo» con cinco
  consultas vivas y su recuento: **sin identificar**, **identificación dudosa**, **con
  discrepancias**, **no disponibles** y **con varias variantes** (publicaciones con más de un
  contenido distinto). Cada una es una consulta: un archivo entra o sale por su estado, no se
  guarda pertenencia, no hay listas personales ni colecciones y abrirla no escribe nada. Las
  listas se recortan en SQL (50 por página) y los recuentos no materializan filas. Enlaces
  desde «Por revisar» y «No disponibles».
- **Copia, variante o edición distinta en la ficha del número (BL-R6, #235).** Si un número tiene
  varios archivos, la ficha dice cuáles son **copia exacta** (mismo SHA-256), **variante** (otra
  digitalización del mismo número) o **contenido sin comprobar** (no se ha hasheado), con formato y
  tamaño. Si hay otra publicación de la serie con el mismo número, se muestra aparte como
  **edición distinta** (con volumen y formato); nunca se agrupa solo por título y número. Cada
  archivo ofrece «Separar del número» (BL-R1, sin borrar ni mover) y no se elige ninguna copia
  como «la buena».
- **Resolver una serie por identificador o enlace (BL-R5, #234).** En Descubrir se puede pegar
  un id o la URL de la ficha (Comic Vine 4050-…, GCD, Tebeosfera y AniList); se valida la
  forma sin red y, solo al pedirlo, se consulta esa fuente antes que buscar por título. La
  pantalla dice por qué camino se llegó, un fallo de la fuente no se presenta como «no
  existe» y el resultado sigue pasando por la candidata firmada y la confirmación. Si la
  serie ya está en la biblioteca, se enlaza sin consultar. ISBN queda fuera (#182).
- **Decisiones reutilizables: los alias aprendidos piden consentimiento (MIT-M7-US03, #132).**
  Nueva pantalla «Decisiones reutilizables» (declaraciones, correspondencias, alias aprendidos y
  alias importados) con tipo, origen, estado, alcance, versión, efectos, precedencia y conflictos.
  Los alias aprendidos nacen pendientes de activar; activar/reactivar/retirar pide confirmación
  explícita, con versión e historial. Desactivar no borra y nada de esto mueve archivos ni cambia
  lo ya decidido. El matcher y el orquestador solo usan alias activos.
- **Progreso de lectura en las tarjetas y pastillas (BL-INF10, #611).** Cada tarjeta de la
  Biblioteca lleva una barra bajo la portada con el % de números leídos del total y «N de M»;
  la consulta del listado ya trae el agregado (sin consultas por tarjeta). En la ficha de serie,
  las pastillas se tiñen si el número está leído o leyendo, con texto para lectores de pantalla.
- **La ficha del número enseña la portada del número y sus datos completos (BL-INF8, #600).**
  Deja de mostrar la portada de la serie: usa la del propio número (600 px, caché por archivo y
  ancho) y añade editorial, publicación (mes y año) e ISBN cuando consta, además de los autores por
  papel, la sinopsis y los archivos.
- **Elegir la portada de una serie entre varias (BL-INF6, #592).** En la ficha, «Elegir portada»
  abre las disponibles —la que se ve ahora, las de los primeros números con archivo (de 12 en 12,
  con «Ver más números») y la externa ya guardada— con su origen en llano («Del archivo del nº 3»,
  «De Comic Vine»). «Usar esta portada» la fija al momento y solo en ZascArr: no se escribe,
  mueve ni renombra ningún archivo. La elección se guarda como una referencia al archivo (si lo
  reemplazas, la portada se vuelve a sacar de él), sobrevive a recargas y al enriquecimiento, y si
  ese archivo deja de dar portada la ficha vuelve a la de siempre sin borrar tu elección. El
  panel permite además volver a la portada automática. Miniaturas perezosas y sin JS nuevo.
- **Vista previa de la portada de cada número (BL-INF4, #590).** Al pasar el ratón o enfocar un
  número en la ficha se enseña su portada, sin abrirlo: tarjeta de 220 px con «Nº N · título» y
  «Pulsa para abrir la ficha», flecha al chip y un pequeño retardo para no dispararse al barrer. La
  miniatura (240 px) se saca del propio
  archivo del número, se guarda por archivo en la caché de portadas y se sirve con ETag y caché
  privada de un día; no se precarga nada y solo se pide lo que se mira. En móvil, tocar el número
  sigue abriéndolo. Sin JS nuevo y sin tocar los archivos.
- **Los originales de las conversiones se explican y se liberan desde la interfaz (BL-CNV2b,
  #586).** En «Duplicados» hay un bloque «Originales guardados»: dice cuántos hay, cuánto ocupan
  y dónde están (una carpeta oculta de tu biblioteca, que no hace falta abrir), con «Liberar
  espacio» y confirmación explícita porque después no se puede deshacer. Libera por tandas y dice
  cuántos quedan; si una tarea usa la biblioteca, avisa y no toca. El cierre de la conversión y el
  informe del lote lo recuerdan en una frase.
- **Convertir los CBR de una serie en lote (BL-CNV2, #479).** En «Archivos por número» de la
  ficha, «Convertir los CBR» abre una vista previa y convierte **de 5 en 5**, reutilizando la
  conversión verificada y reversible de #478 (token, guardián de compartidos y cuarentena del
  original). Solo se analiza lo necesario para llenar la tanda; los bloqueados se muestran con su
  motivo, los compartidos se omiten (se pueden convertir uno a uno desde su fila) y el informe
  cuadra (convertidas + omitidas). Si una conversión acaba con resultado incierto, la tanda para.
- **«Reescanear la biblioteca», a demanda y solo** (BL-R9). Un botón en Auditoría y una cadencia diaria
  configurable (`RESCAN_INTERVAL_MINUTES`, 1440 = una vez al día, 0 la apaga) reescanean la tebeoteca y
  actualizan el catálogo: los tebeos nuevos se registran (a su serie si se reconocen, y a «Por revisar» si
  no), los sustituidos se re-clasifican sobre la misma ficha (migración 0021: se guarda la fecha de cada
  archivo junto a su hash), los movidos se reenlazan y los desaparecidos se marcan o se revierten — **sin
  mover, renombrar ni borrar nada y sin consultar fuentes de datos**. El rescan comparte el turno con el
  ciclo del importador (nunca coinciden dos paseos del disco) y deja su informe por categorías en
  `import_runs`. Ficha de referencias: `docs/design/benchmark-BL-R9-rescan-biblioteca.md`;
  especificación: `docs/design/especificacion-BL-R9-rescan-biblioteca.md`.

### Seguridad

- **Los registros de acceso ya no llevan la query de las peticiones** (#361). uvicorn escribía `GET /ruta?clave=…&cursor=…&ref=…`, que puede incluir el nombre de una carpeta, un cursor que decodifica a un nombre de archivo o un token firmado de 24 h. Ahora queda la ruta y el estado. Además, los registros de los contenedores rotan (10 MB × 3 ficheros por contenedor, 30 MB nominales en disco). Las URLs y los enlaces no cambian.

### Cambiado

- **Convertir un CBR ahora se ve: espera y cierre claros.** Mientras dura la conversión se muestra
  «Convirtiendo… no cierres esta página» con una rueda de espera y el botón se desactiva (en el
  lote, «Convirtiendo la tanda…»). Al terminar, el cierre dice qué archivo se convirtió, el cambio
  de tamaño y el aviso si parecía compartido, con «Deshacer» y «Volver a la serie»; si no se pudo,
  explica el motivo y ofrece «Reintentar».
- **`scripts/update.sh` exige indicar la rama** (`--rama main` o `BRANCH=<rama>`). Antes instalaba por su cuenta la rama en la que
  estuviera el repo —en la práctica, la cabeza de `main`— y cualquiera con acceso podía actualizar sin decidir qué versión instalaba.
  Sin rama, se detiene **antes de tocar nada** (ni copia de seguridad, ni referencia de rescate, ni Docker) y explica el comando.
  El resto del flujo (backup verificado, `--ff-only`, migraciones, healthcheck) no cambia.

### Seguridad

- **Un fallo inesperado al confirmar el alta de una serie deja rastro en los registros.** La pantalla ya decía «no se sabe
  si la serie llegó a crearse», pero el error no quedaba anotado en ningún sitio. Ahora se registra
  `descubrir.crear_fallo` con el tipo de error, sin el título ni el token.
- **La contraseña de la base de datos ya no hay que ponerla a mano ni puede ser una conocida** ([ADR 0012](docs/adr/0012-credenciales-del-env.md)).
  Una instalación nueva **ya no se detiene** pidiéndote editar el `.env`: el instalador genera una contraseña propia
  (aleatoria, sin mostrarla) y la guarda antes de crear la base de datos. Si vuelves a ejecutarlo la conserva; si ya existía
  una base de datos y no encuentra su contraseña, **se detiene sin cambiar nada** y te dice cómo recuperarte (no inventa otra,
  que la dejaría inaccesible). Docker Compose se niega a crear PostgreSQL con una contraseña ausente, vacía o de ejemplo
  —se acabó el antiguo valor por defecto publicado en el repositorio— y la aplicación no abre ninguna conexión con una conocida.
- **El `.env` ya no lo lee ni lo cambia cualquiera.** Queda como `root`, modo 600; la carpeta que lo contiene y el repo
  (compose, Dockerfile, scripts y el enlace `.env`) también son de `root`: el usuario de servicio, que comparte identidad
  con Sonarr/Prowlarr/Transmission, ya no puede leerlo, editarlo, borrarlo, reemplazarlo ni redirigir su enlace. Una carpeta
  compartida (un home, o una ruta que otra cuenta pueda cambiar: un antecesor suyo, un enlace) no se reclama y **el instalador se
  detiene sin escribir nada** y dice cómo salir (instalar en `/opt/zascarr`): antes avisaba y seguía. La protección va **antes**
  de escribir: la contraseña nueva nunca vive en un fichero abierto (un `.env` heredado en 644 se cierra antes, y el temporal ya
  nace 600 de root sin heredar el modo del original) y, si no se consigue el propietario o los permisos, no se sigue. Los comandos
  manuales de `docker compose`, `backup.sh`, `etiquetar.sh` y `uninstall.sh` piden `sudo` en español si no pueden leer el `.env`
  (un `.env` ilegible ya no se confunde con uno ausente). La ubicación se examina con la ruta REAL (un salto de línea en el nombre de
  una carpeta ya no hace que se compruebe otra) y las rutas con saltos de línea se rechazan. La misma regla decide si una contraseña «no vale» en el instalador,
  en Compose y en la aplicación (la contraseña personal `change me` ya no se rechaza como `changeme`), y sin contraseña solo se
  acepta el socket Unix local.
  Para endurecer una instalación existente sin cambiar su contraseña: `sudo bash scripts/credenciales.sh`.
- Escribir el `.env` es **atómico** (un fallo lo deja como estaba, sin temporales ni copias de la contraseña) y `update.sh`
  comprueba la contraseña **antes** de hacer el backup o traer código.

### Añadido

- **Retirar una serie de tu biblioteca sin borrar sus archivos** (#303, BL-SER1). Desde la ficha de
  la serie, «Retirar de mi biblioteca» enseña una vista previa (números, archivos, deseados y avisos),
  se bloquea si hay una asignación o una búsqueda/descarga en marcha y confirma en una sola operación
  atómica: la serie y sus números salen de ZascArr, los archivos vuelven a «Por revisar» con su
  historial y **no se borra, mueve ni renombra nada del disco**. Queda un comprobante en el registro
  de operaciones; `DELETE /api/series/{id}` conserva su contrato. Sin migración.

- `scripts/credenciales.sh` (`iniciar` / `comprobar`): inicialización explícita para la instalación manual y comprobación sin
  mostrar valores.

- **Crear una serie a mano, sin fuentes** (#189). Desde «Descubrir» («Crear la serie a mano») y desde el asistente de una
  carpeta puedes dar de alta una serie escribiendo solo el **título**, la **tradición** (la eliges tú) y, si quieres, el
  **año**. No consulta ninguna fuente ni necesita claves, no inventa editorial, país, idioma ni formato, y queda con origen
  «manual». Antes de crearla ves **qué se creará** y, si ya tienes series que se parecen (mismo título, año cercano y misma
  tradición), eliges tú entre **usar la que ya tienes** o **crear otra**: no se fusiona nada. Crear es una acción aparte y
  explícita; si falla en mitad, te dice que no sabe si se llegó a crear y «Comprobar el resultado» no la duplica. Si el alta
  parte de una carpeta, el resultado te lleva a **revisar los archivos** de esa carpeta con la serie ya elegida (#119);
  confirmar el alta **no vincula** nada. Sin carpeta, dice que no hay ninguna vinculación pendiente. El formulario a mano del
  asistente de carpeta deja de terminar en «Elección anotada» y envía a esta misma vista previa; la candidata de una fuente
  sigue terminando allí.
- **Confirmar la vinculación desde el navegador** (#120, rebanada 2e). En la revisión de selección y números (#119),
  cuando hay un lote preparado aparece «Vincular N archivos», con lo que hará: vincula en su sitio, no mueve ni renombra
  nada y no crea ninguna serie. **Revisar y confirmar son acciones distintas**: hasta que pulsas el botón no cambia
  nada, y recargar o abrir el enlace no confirma. El resultado separa lo **vinculado**, lo que **ya estaba vinculado** y lo
  **pendiente** (con el motivo de cada archivo) y conserva la serie, la carpeta y la página; un resultado parcial dice que
  NO está completo y ofrece «Revisar de nuevo», que prepara una vista nueva antes de poder confirmar otra vez (no se
  reutiliza el lote anterior). Si algo falla, se distingue **«no se sabe si se llegó a vincular»** —con «Comprobar el
  resultado», que repite la misma confirmación sin duplicar nada— de un fallo definitivo, y nunca se dice «hecho» sin que
  el servicio lo confirme. Repetir una confirmación ya aplicada muestra su resultado guardado. La traducción de fallos
  se comparte con `POST /api/revision/vinculacion` (sin cambios en la API).
- **Revisar la selección y los números antes de vincular** (#119, rebanada 2e). Con una carpeta y una **serie de tu
  biblioteca** ya elegida, `/ui/pendientes/carpetas/asistente/vinculacion` te enseña los archivos de la carpeta
  (hasta 100 por página) **sin ninguno marcado**, con el número que sale del nombre —o el que tú escribas— y por qué
  cada archivo se puede o no marcar: falta el número, el número es ambiguo en la serie, otro archivo marcado tiene el
  mismo número, ya existe esa publicación con archivo o como otra edición… Un archivo que marcas y queda bloqueado
  **no se desmarca en silencio**: sigue marcado y te dice por qué queda fuera. Cada cambio vuelve a preparar la
  revisión; arriba ves cuántos están marcados, cuántos entran en el lote y cuántos marcados quedan bloqueados.
  Lo que marcas y escribes vale **solo para la página que ves**; al pasar a otra página queda como borrador y al volver
  se recupera y se revisa de nuevo (no se guarda si recargas). **No vincula nada ni crea la serie**: el lote preparado
  espera al paso de confirmar, que llega aparte (#120). Se llega desde el asistente de #118 cuando la candidata ya es una
  serie de tu biblioteca («Preparar los archivos de esta carpeta para esa serie»).
- **Asistente «Elegir la serie de una carpeta», primer paso** (#118, rebanada 2e). Desde «Pendientes por carpeta»
  cada carpeta tiene un enlace para abrirlo: enseña la carpeta, cuántos registros tiene y una búsqueda propuesta
  que puedes cambiar. **Abrirlo no consulta ninguna fuente**; solo se busca cuando pulsas «Buscar». Los resultados
  salen sin ninguno elegido (aunque haya uno solo), cada uno con su fuente y solo los datos que la fuente da, y te
  dice **qué fuente no ha respondido** en lugar de contarlo como «sin coincidencias». Eliges la serie y **la
  tradición tú**: la que sugiere la fuente o la carpeta se ve como pista, nunca marcada. Si no aparece, o no hay
  fuentes activas ni claves, puedes crearla **a mano** (título, año opcional y tradición) sin consultar nada. En
  este paso **no se crea ninguna serie ni se vincula ningún archivo**: queda anotada la elección. El paso siguiente
  (ver qué se crearía antes de confirmar) llega aparte (#119). La búsqueda del asistente comparte el ritmo de
  cortesía con `POST /api/revision/descubrir`.
- **Crear una serie vacía por la API sin carpeta de origen** (#114, primer paso de I6):
  `POST /api/revision/serie/sin-carpeta/previsualizar` con `{"manual": {"titulo", "anio"}, "tradicion"}`
  (o una `candidata` firmada por Descubrir). Es el **sustituto de `POST /api/series`**: eliges la tradición
  (no hay valor por defecto), ves qué pasaría **sin que se escriba nada** (si ya existe, si hay series
  parecidas), confirmas con `POST /api/revision/serie` y el token, y puedes deshacer con
  `POST /api/revision/serie/{id}/deshacer`. Para la descripción, la portada, el estado o el total de
  números, usa después `PATCH /api/series/{id}`. No acepta `clave` ni datos sueltos de la serie.
- **El instalador te pregunta si quieres usar ZascArr desde otros dispositivos (A11).**
  Una cuarta pregunta, **que por defecto no abre nada** (`Intro` = solo esta
  máquina): «solo esta máquina», «mi red local» o «detrás de un proxy inverso con
  HTTPS». Las dos que abren **te piden una contraseña antes de abrir el puerto**
  (mínimo 12 caracteres; se fija después de migrar y antes de levantar la
  aplicación, así que no hay ni un instante abierto y sin ella). Si no se
  consigue —contraseña rechazada, sin terminal, cualquier duda—, **no se abre
  nada** y el instalador te lo dice. La contraseña no se escribe en el `.env` ni
  viaja por argumentos. Volver a ejecutar el instalador permite cambiar de opción
  (`Intro` mantiene la que ya tenías) y **cierra las transiciones de una
  instalación existente**: si la aplicación ya estaba publicada fuera de localhost
  la **para** antes de nada que pueda fallar (escribir `127.0.0.1` en el `.env` no
  cierra un puerto ya abierto) —y lo hace con cualquier instalación existente, también
  si solo escucha en localhost tras un proxy, avisando de la interrupción—; si no
  puede comprobar el estado de Docker, **se detiene** en vez de dar por cerrado; la **recrea** al final para que una contraseña nueva
  valga de inmediato (con `up -d` seguía aceptando la antigua); y deja **una sola**
  dirección pública (la del `.env`; la que se hubiera guardado en Ajustes se retira,
  incluidas las antiguas con `http://` o subruta; el proxy que ya tuvieras configurado
  sigue siendo cosa tuya) y
  cuenta la configuración **efectiva**, no lo que escribió en el `.env`. La dirección
  del proxy admitida es `https://dominio[:puerto]`, sin ruta. La regla de cortafuegos
  que sugiere usa la subred real de la máquina, no una deducida.
- **`/api/health` y `/estado` avisan si ZascArr está abierto y sin contraseña**: con
  el puerto publicado fuera de localhost, o con una dirección pública configurada.
  Solo avisa: no cambia el estado global. `/api/health` añade un bloque `seguridad`
  (`exposicion`, `contrasena`, `atencion`) separado de la salud técnica.
- **Variable `ZASCARR_BIND_ADDRESS`** (`127.0.0.1` por defecto) para el puerto de la
  interfaz. PostgreSQL y Redis **no** se parametrizan: siguen solo en localhost.

### Cambiado

- **Desvincular ya no depende de cómo se vinculó el archivo** (BL-R1, revisión de D9). En la ficha de una serie, antes solo tenían «Desvincular»
  los archivos vinculados desde «Pendientes por carpeta»; los vinculados uno a uno desde «Por revisar», al importar o con «organizar» salían sin botón y
  con una explicación. Ahora **todos** lo tienen. Si no consta cómo se vinculó, la pantalla lo dice («No consta cómo se vinculó este archivo…») y ZascArr
  deja anotado qué había. Un archivo con una operación en curso sigue sin botón, con su motivo. No se toca el fichero, el número se conserva y el importador
  no vuelve a vincular lo que desvincules (un archivo ya registrado con el mismo contenido se descarta como duplicado).
- **Hay que volver a aceptar el aviso legal una vez.** Se ha limpiado su texto (quitadas unas marcas
  de cita «[web:168]» que no llevaban a ninguna parte y separadas las listas para que se vean como
  listas); lo que dice no cambia. La versión aceptada es la huella del fichero, así que tras actualizar
  ZascArr vuelve a pedir la aceptación: hasta entonces **las búsquedas de Deseados quedan en pausa**,
  como en una instalación nueva (lo que ya se esté descargando sigue). Ver la biblioteca no requiere nada.
- **Guiños de tebeo antiguo en los estados vacíos y en la página de error.** Los avisos de «no hay
  nada aquí» llevan una trama de puntos en la esquina, por debajo del texto. La página de error
  lleva un disco de trama a la derecha (en pantallas anchas) y su titular tiene las tintas cian y
  magenta un poco corridas, como un fotolito desalineado. Ese efecto no se usa en ningún otro
  texto, para que nada se lea borroso.
- **Con alto contraste, las tramas desaparecen.** Si el sistema pide más contraste o colores forzados,
  se apagan todas las tramas (fondo, tarjetas de cifras, portadas que faltan, estados vacíos y
  error) y el titular desalineado. Antes la trama del fondo seguía detrás del texto.
- **El logo se distingue a su tamaño real.** En la barra lateral y en la pestaña del navegador se veía
  empastado: la Z, pequeña y gris, y la trama ensuciando el estallido. Ahora cada tamaño tiene su dibujo,
  con una Z grande y gruesa que sobresale un poco del estallido. La pestaña ya no lleva el cuadrado
  claro de fondo, que se perdía en los navegadores con tema claro. El icono de iOS lleva la misma Z.
- **Confirmar una vinculación con un token caducado y sin informe dice qué se sabe y qué no** (#116).
  Antes respondía `410` con un texto único. Ahora, además del `codigo: token_caducado`, el detalle trae
  `informe_disponible: false` (esto **no es un informe**: no hay `resultado` ni `repetida`) y
  `puede_haberse_aplicado`:
  - `false` — el token caducó **dentro de las 24 h** en que se conserva el informe y no hay ninguno: la
    operación **no llegó a aplicarse** (el informe se escribe en la misma transacción que los vínculos).
    Repite la vista previa.
  - `true` — han pasado **24 h o más** desde la firma: el informe pudo haberse purgado y **ya no se puede
    saber** si se aplicó ni reconstruir lo que se iba a confirmar. Repite la vista previa: mostrará el
    estado actual de los archivos.

  Si el informe sigue guardado, un token caducado **sigue devolviendo ese informe** (sin cambios). Los
  demás resultados (fallo antes del commit → `500` «no se ha cambiado nada»; resultado no determinable →
  `503 resultado_incierto`, «repite con el mismo token»; reenvío → informe persistido) no cambian: quedan
  fijados, criterio a criterio, en `tests/test_vinculacion_resultado_pg.py`. No hay migración.

- **`DELETE /api/series/{id}` solo borra una serie que no tiene nada colgando** (#114, I4). Antes borraba
  en cascada sus números, sus deseados y sus alias y dejaba sin vincular sus archivos, sin avisar;
  lo único que lo frenaba era una asignación en curso. Ahora responde `409` y **no cambia nada** si
  hay una asignación de archivos en curso (el mismo texto de siempre, y se comprueba primero), si algún
  archivo está vinculado a un número de la serie (`tiene_archivos`), si tiene números (`tiene_numeros`)
  o si tiene deseados o una política de búsqueda activa (`tiene_deseados`). Los `409` nuevos llevan
  `detail` = `{"codigo", "mensaje"}`; el de la asignación en curso sigue siendo un texto. Con una serie
  vacía, borra la serie **y sus alias y géneros**; los comprobantes de alta y los informes de
  vinculación **se conservan**. **Nunca toca los archivos del disco.** No hay pantalla para borrar
  series: es una operación de la API. Si tenías un script que borraba series con contenido, ahora
  recibirá un `409` y tendrás que vaciar antes lo que cuelga de ella.
- **Crear una serie desde Descubrir ahora es en dos pasos: «Revisar» y «Crear»** (#114, I2). Antes un
  solo clic creaba la serie con datos que reenviaba el navegador, con la tradición ya marcada y
  sin avisar de series parecidas. Ahora: eliges la **tradición tú** (la sugerencia de la fuente
  es solo un texto), pulsas **Revisar** y ves exactamente qué pasaría **sin que se escriba
  nada**: si ya tienes esa serie (se usa tal cual, sin modificarla), si hay **series parecidas**
  (eliges si es una de ellas o es distinta) o que se creará una serie vacía. Al pulsar **Crear**
  se ejecuta lo que viste, queda un comprobante y puedes **Deshacer** mientras nada dependa de
  la serie. Lo que viaja del navegador es un token que firmó ZascArr al buscar, no los datos de
  la serie: la creación en un clic **ya no existe** (`POST /ui/descubrir/crear` ahora solo
  acepta el token de la vista previa). Si aparece una serie parecida entre «Revisar» y «Crear»,
  no se crea nada en silencio: se te avisa. Las series ya creadas no cambian.
- **«Por revisar» dice con claridad que asignar mueve y renombra el archivo** (#114, I8).
  Asignar un archivo a una serie desde «Por revisar» **siempre ha movido el archivo a la
  carpeta de la serie y le ha cambiado el nombre**; el botón de la sugerencia decía «Sí, es
  esta» y el de los resultados de búsqueda «Confirmar», sin avisarlo. Ahora los botones
  dicen «Sí, organizar» y «Organizar» y, debajo, una línea visible: «Mueve y renombra el
  archivo» (también en el móvil, donde no hay ayuda al pasar el ratón). **Solo cambia el
  texto**: la acción, los campos y el servicio son los mismos. Vincular un archivo en su
  sitio, sin moverlo, es otro camino (`POST /api/revision/vinculacion`) que todavía no tiene
  pantalla.
- **`PATCH /api/series/{id}` avisa si el cambio de título, tradición o año choca con otra
  serie** (#114, I5). Renombrar una serie hasta que se parezca a otra ya no evita la
  detección que sí hace el alta: si el cambio **modifica de verdad** alguno de esos tres
  campos y hay series parecidas (mismo título normalizado, año ±1, misma tradición),
  responde `409` con `{"codigo": "serie_parecida", "parecidas": [...]}` y **no cambia
  nada**. Para seguir adelante, repite la petición con los identificadores de esas series
  en `vistas` (por ejemplo `{"title": "…", "vistas": ["<id>"]}`); si han aparecido otras
  desde entonces vuelve a avisar. Con más de 100 parecidas responde `422
  demasiadas_parecidas` **a propósito** (es el mismo tope que el alta: `vistas` admite como
  mucho 100 y no hay forma de revisar tantas desde aquí); el mensaje dice cuántas son —
  `GET /api/series?search=…` permite verlas— y hay que resolver los duplicados antes. Repetir
  el valor que ya tiene, un cuerpo vacío o con solo `vistas` (operación vacía, `200`, como
  ya era `PATCH {}`) y el resto de campos (descripción, portada, estado, política de
  búsqueda…) **no cambian**.
- **Un Inicio que te dice qué hacer (V4).** En lugar de «5 series · 0 % · 0 pendientes», el Inicio te
  guía paso a paso según lo que ZascArr ha visto de verdad: registrar tu biblioteca (mirar tu disco y
  registrarla son dos cosas distintas, y las dos son acciones tuyas), revisar los tebeos sin clasificar
  con su número real, elegir series que seguir y, si quieres, conectar cómo descargar. Hay **una sola
  acción principal** y lo opcional va marcado. Las cifras dicen de dónde salen («encontrados al mirar tu
  disco el 3 de octubre» o «registrados»). **Ya no se enseña un «0 %» cuando no hay catálogo**, y la
  completitud solo cuenta las series con recuento de números de Comic Vine (con cuántas series se
  calculó y cuántas no). «Buscar una serie» te lleva a Descubrir con la búsqueda ya hecha. Desaparece la
  tarjeta «Actualizadas recientemente», que contaba una lista, no actualizaciones.
- **Menú nuevo (V3).** La barra superior pasa a un menú lateral agrupado —*Mi colección* (Inicio, Por revisar,
  Biblioteca, Duplicados), *Añadir* (Descubrir, Deseados) y *Sistema* (Estado, Ajustes)— y, en el móvil, a una barra
  inferior con *Inicio, Revisar, Deseados, Estado* y *Más*, donde está el resto. Las direcciones de siempre no
  cambian. Algunas pantallas cambian de nombre para coincidir con el menú: *Pendientes* → **Por revisar**,
  *Lista de deseos* → **Deseados**, *Mi biblioteca* → **Duplicados**, *Dashboard* → **Inicio**. El menú muestra
  cuántos archivos hay por revisar y cuántos deseos tienes, y marca **Estado** si ZascArr está abierto sin
  contraseña; los números se cargan aparte, así que una base de datos caída no rompe el menú ni te echa de la
  página. Hay un enlace «Saltar al contenido» para el teclado y el lector de pantalla.
- **Textos legibles en cualquier pantalla y en los dos temas (V1).** El gris de los textos secundarios,
  el azul, el verde y el rojo usados como texto, y el foco no llegaban al contraste mínimo (4,5:1); en el
  tema oscuro los botones amarillos («Guardar», «Buscar»…) llevaban el texto casi ilegible (1,2:1) y las
  insignias verdes y rojas tampoco llegaban. Se corrigen esos pares y los demás que la medición
  identificó; una prueba comprueba 4,5:1 en los pares de color que la hoja declara, en claro y oscuro (no
  certifica todo el renderizado: se complementa con la revisión en navegador). El texto mínimo es de 14 px,
  los campos y botones miden al menos 40 px y las casillas 24 px. «Lo tienes» en la
  ficha de serie lleva ✓ además del color. La paleta y la tipografía no cambian; solo se separa el color de
  relleno del de texto. La prueba nueva (`tests/test_web_css_contraste.py`) también falla si alguien
  vuelve a usar un color de relleno como texto o deja un color que no sabe resolver.
- La regla de contraseña (mínimo 12, aviso por debajo de 15) pasa de Ajustes a un
  servicio compartido con el instalador. Sin cambios de comportamiento en Ajustes.

### Eliminado

- **Redis ya no forma parte del stack** ([ADR 0011](docs/adr/0011-retirar-redis.md)). Ningún código lo usaba (ni
  hoy ni en el histórico) y ocupaba un contenedor y hasta 128 MB en una Pi compartida; publicado en el host, otro proceso
  del equipo lo adoptó hasta dejarlo en bucle de reinicios. Se quitan el servicio, `REDIS_URL`, las dependencias
  `redis` y `arq`, y los campos `redis_url` y `redis_cache_ttl`. **Al actualizar**, `update.sh` retira el contenedor
  `zascarr-cache` de la instalación anterior; la carpeta `redis/` de datos no se borra sola. Los documentos que decían que
  el refresco o la caché de Comic Vine usaban Redis se corrigen: no era cierto.

### Obsoleto

- **`POST /api/series` queda obsoleto** (fase 1 de su retirada, #114): sigue funcionando
  exactamente igual, pero aparece marcado como obsoleto en la documentación de la API y
  **no ofrece las garantías del alta por token** (sin vista previa ni confirmación,
  tradición `american` si no se indica, sin detección de series con el mismo título,
  sin procedencia ni «deshacer»). El alta por token (`POST /api/revision/serie/previsualizar`
  y `POST /api/revision/serie`) ofrece esas garantías, pero **parte de una carpeta con
  archivos pendientes**; para crear una serie vacía **sin carpeta** el sustituto es
  `POST /api/revision/serie/sin-carpeta/previsualizar` (ver «Añadido»). Se retirará en una
  versión posterior, con aviso; si tienes un script que lo usa, pásate al sustituto o cuéntalo
  antes de que se retire.

### Corregido

- **Las candidatas de Comic Vine ya no parecen un fallo de ZascArr** (#311). En el asistente de una carpeta la
  descripción salía con su HTML crudo (`<p>… <a href=…>`): ahora se ve como texto, igual que en Descubrir, y se limpia
  **antes** de recortarla (recortar primero dejaba etiquetas partidas o nada visible). Y la imagen de relleno que Comic
  Vine devuelve cuando una serie no tiene portada («Blank!») ya no se enseña como si fuera la portada del tebeo: se ve el
  hueco propio, no se guarda como portada nueva al enriquecer y, si una serie ya la tenía guardada, no se descarga. Una
  portada de relleno que ya estuviera en la caché de disco se rehará con BL-PORT1 (#300).
- **La vista previa de la vinculación ya no emite un cursor de página que ella misma rechaza** (#143). En un grupo de más de
  100 archivos, si el último de una página tenía un nombre válido muy largo con caracteres de control (255 bytes), el enlace
  a la página siguiente medía 2.100 caracteres y la petición lo rechazaba (`422`): no se podía seguir recorriendo el grupo.
  Reproducido por HTTP. Ahora el cursor es compacto y siempre cabe en el límite; el recorrido no omite, repite ni reordena
  archivos (mismo orden por nombre e id), sigue valiendo si el archivo se vincula entre peticiones y un cursor truncado,
  alterado o inventado da un error claro en vez de una página. Los cursores de la versión anterior se siguen aceptando, salvo
  los que ya no cabían en la petición. Sin migraciones y sin cambios en el límite de la petición.

- **Redis ya no se publica en el host.** El `docker-compose.yml` lo exponía en `127.0.0.1:6379`, y en una instalación
  real otro proceso del equipo lo adoptó y guardó ~160 MB en él; al aplicarse el tope de memoria (128 MB) el contenedor
  entraba en bucle de reinicios. ZascArr no usa ese puerto (llega por la red interna), así que se quita. Si ya tenías
  ese contenedor en bucle, mira «Actualizar» en el BACKLOG, «Redis adoptado por otro proceso del host».

- **La lista de deseos ya no se sale de la pantalla en el móvil.** Cada fila no podía partirse en varias
  líneas, así que título, estado y botones desbordaban (la página llegaba a 731 px de ancho en un móvil de
  390 px). Ahora lo que no cabe pasa a la línea siguiente, sin ocultar nada: a 390 y a 320 px la página
  ya no desborda. Las demás pantallas con desborde (ficha de serie, texto del aviso legal) quedan para la
  revisión del móvil (V13).

- **`BASE_URL` y `ALLOWED_HOSTS` puestos en el `.env` ahora llegan a la aplicación.**
  Desde la 1.15.0 el changelog y `SECURITY.md` indican «añade `raspberrypi.local` a
  `ALLOWED_HOSTS` en el `.env`», pero el contenedor no lee el `.env` y el compose no
  pasaba esas dos variables: ponerlas no tenía ningún efecto. Era un callejón sin
  salida real, porque `ALLOWED_HOSTS` **no se puede cambiar desde Ajustes**: quien
  entraba por un nombre de equipo sin contraseña recibía `403` en todo y solo podía
  arreglarlo editando `docker-compose.yml` a mano. Si ya las habías puesto en el
  `.env`, empiezan a valer al volver a levantar el contenedor
  (`docker compose up -d`). Una prueba nueva compara `.env.example`, el compose y
  `Settings` para que no vuelva a pasar con otra variable.

## [1.15.1] — 2026-10-01

Dos arreglos de la primera prueba con una biblioteca real (160 GB en una unidad de
red). **No hay migraciones ni nada que hacer al actualizar**: ni cambios de datos
ni de configuración, ni hace falta volver a iniciar sesión.

### Corregido

- **La aplicación ya no se queda sin responder mientras analiza una biblioteca
  grande.** Encontrado en el primer ensayo con una biblioteca real (160 GB en una
  unidad de red SMB): la auditoría inicial recorría y hasheaba los ficheros en el
  mismo hilo que atiende la web, así que durante minutos `/api/health` no
  contestaba y el contenedor pasaba a `unhealthy`. Lo mismo ocurría, fichero a
  fichero, al **adoptar** la biblioteca y al **importar** (el hash de cada fichero
  se calculaba sin soltar el hilo). Ahora ese trabajo de disco va a un hilo aparte
  y la interfaz sigue respondiendo. Sin cambios de comportamiento ni de datos.
- **Importar o adoptar un `.cbz` muy grande ya no tumba el contenedor.** Encontrado
  en el mismo ensayo: la biblioteca real tiene `.cbz` de más de 400 MB (el mayor,
  un integral de 1,2 GB) y el análisis de cada fichero cargaba el `.cbz` **entero
  en memoria** para leerlo una sola vez. Con el límite de 512 MB por contenedor el
  sistema operativo mataba el proceso (código 137) al llegar a ellos, y en una
  Raspberry Pi esa memoria se comparte con Transmission, aMule, Prowlarr y Kavita.
  Ahora el hash se calcula leyendo por trozos y el `.cbz` se abre desde su ruta:
  el mismo fichero de 1,2 GB se analiza con unos 22 MB de memoria. El resultado
  del análisis (hash, `ComicInfo.xml`, portada) no cambia.

## [1.15.0] — 2026-10-01

Versión grande: seguridad de acceso, integridad de ficheros, política de búsqueda
por serie y escritura de `ComicInfo.xml`. Esta lista es lo que conviene saber
**antes** de actualizar; el detalle viene después.

### Antes de actualizar

- **Tendrás que iniciar sesión una vez** si usas contraseña: las cookies del
  formato anterior dejan de valer (no se pierde ningún dato).
- **Dos migraciones nuevas** (`0015` política de búsqueda, `0016`
  `original_sha256`). `scripts/update.sh` las aplica solo; si actualizas a mano,
  ejecuta `alembic upgrade head`. Ambas son aditivas y no reescriben datos.
- **Si entras por un nombre de equipo** (`raspberrypi.local`, `pi`…), añádelo a
  `ALLOWED_HOSTS` en el `.env`, o recibirás `403` en todo.
- **Si accedes detrás de un proxy inverso**, define `BASE_URL`; sin ella los
  `POST` (incluido guardar en Ajustes) darán `403`.
- **Un script que llame a `/ui/*` sin cabecera `Origin`** deja de funcionar
  (`/api/*` no cambia).

### Cambiado (arranque degradado)

- **Con la base de datos no disponible no se arrancan los trabajos de fondo**
  (auditoría, importación, enriquecimiento y orquestación). Antes la interfaz se
  degradaba pero los ciclos seguían intentándolo cada intervalo, fallando y
  llenando el log. El arranque queda, literalmente, en modo diagnóstico; al
  reiniciar con la base arreglada vuelven solos.

### Cambiado (avisos de importación, E4)

- **El aviso ya no incluye los nombres de los ficheros por defecto**: lleva solo
  el recuento. Incluirlos es una casilla explícita en Ajustes. En un tema público
  de ntfy.sh (o cualquier destino compartido) esos nombres los lee cualquiera y
  revelan qué se está descargando.
- **Un tipo de aviso desconocido ya no se envía como «URL genérica»**: se
  registra el nombre y no se manda nada, y en Ajustes se rechaza al guardar. Un
  tipo guardado antes de este cambio deja de convertirse en otra cosa en
  silencio.
- **La URL del aviso se valida**: tiene que ser `http`/`https` y llevar host.
- **Nuevo botón «Enviar aviso de prueba»** en Ajustes → Avisos. Prueba lo que hay
  en el formulario (guardado o no) y, si falla, dice la causa: el código HTTP o
  la clase del error, nunca la URL ni el token.

### Seguridad

- **La cookie de sesión lleva ahora firmada una `auth_session_version`.** Sube al
  cambiar la contraseña, el nombre de usuario o el modo de autenticación, así
  que **cambiar la contraseña cierra de verdad las sesiones abiertas** (antes
  una cookie emitida seguía valiendo hasta 30 días). Quien cambia la contraseña
  conserva su propia sesión; se cierran las demás. El rehasheo automático al
  subir las iteraciones de PBKDF2 **no** invalida sesiones.
- **Al actualizar tendrás que iniciar sesión una vez**: las cookies del formato
  anterior (sin versión) dejan de valer. Es un cierre de sesión, no una pérdida
  de datos.
- **PBKDF2 ya no bloquea la aplicación**: corre en un ejecutor propio (2 hilos,
  acotado), y el nombre de usuario se compara en bytes UTF-8 (un nombre con
  tilde o `ñ` daba error). Se rehashea la contraseña al iniciar sesión si venía
  de un contador de iteraciones anterior.
- **PBKDF2 sube a 600.000 iteraciones**, decidido por **medición en una Raspberry
  Pi 5 real** (2026-10-01), no solo por la recomendación de OWASP: mediana
  individual 0,172 s y mediana de dos verificaciones simultáneas 0,175 s, muy por
  debajo del umbral de 0,8 s. **No cierra sesiones ni necesita migración**: el
  hash guarda su contador, así que los antiguos siguen validando y se regeneran
  al iniciar sesión.
- **Los intentos fallidos de contraseña se retrasan de forma progresiva**, con
  tope (hasta 8 s). El retraso **no bloquea por sí mismo**: una credencial
  correcta entra tras la espera, y la espera no congela el resto de la
  aplicación. El contador es de la **cuenta**, no de la IP (OWASP): rotar
  direcciones no lo esquiva, y los intentos se **serializan** con un candado
  para que una ráfaga en paralelo no lo salte.
- **Si hay demasiados intentos a la vez** (más de tres en vuelo), se responde
  `429` con `Retry-After` en vez de encolar sin límite. Un rechazo por este
  motivo **no cuenta como intento fallido**. Aviso honesto: quien mantenga
  ocupadas esas plazas puede dejar los **nuevos inicios de sesión en 429** de
  forma sostenida — quien ya tiene la sesión abierta o Basic en caché no se ve
  afectado, y la salida práctica es cortar el ataque en el cortafuegos o el
  proxy, no esperar a que cese solo.
- **Basic Auth cachea los aciertos** (60 s, tamaño acotado): un script con
  credenciales válidas no repite PBKDF2 en cada petición. Un fallo nunca se
  cachea, y cambiar la contraseña vacía la caché.
- **La contraseña debe tener al menos 12 caracteres** (OWASP recomienda 15 sin
  segundo factor): por debajo de 12 no se guarda, y entre 12 y 14 se avisa. Un
  mensaje en español lo explica al guardar en Ajustes.

### Cambiado (rompe scripts que llamen a la UI sin `Origin`)

- **Los `POST`/`PUT`/`PATCH`/`DELETE` a `/ui/*` sin cabecera `Origin` (ni
  `Referer`) ahora reciben `403`.** Es la defensa CSRF del middleware: un
  navegador siempre manda `Origin` en un POST, así que la UI no se ve afectada,
  pero un script que llame a un endpoint de la UI sin `Origin` dejará de
  funcionar. **`/api/*` sin `Origin` sigue permitido** (pensado para
  `curl`/Basic Auth). Además se rechazan `Origin: null`, `Sec-Fetch-Site:
  cross-site`, y un `Origin`/`Referer` que no coincida con el `Host` ni con
  `base_url`. Si accedes detrás de un proxy inverso que no conserva `Host`
  (nginx lo cambia por defecto) y no has definido `BASE_URL`, verás `403` en
  todos los POST incluido el de Ajustes: define `BASE_URL` en el `.env` (o en
  Ajustes) con tu dominio público — el propio `403` te lo dice en español.

### Cambiado (rompe a quien entra por el nombre del equipo)

- **Con `auth_mode="none"`, el middleware valida el `Host` en TODAS las
  peticiones, no solo en las que cambian estado.** Un ataque de DNS rebinding
  permite *leer* respuestas (biblioteca, wishlist, ajustes), no solo
  escribirlas. Se aceptan `localhost`, cualquier IP literal (IPv4 o IPv6) y el
  host de `BASE_URL`; **un nombre como `raspberrypi.local` o `pi` tiene que
  estar en `ALLOWED_HOSTS`** — lista separada por comas en el `.env`, por
  ejemplo `ALLOWED_HOSTS=raspberrypi.local,pi` — o recibirás `403` en todo,
  lecturas incluidas. El `403` lo dice con el nombre recibido y esta salida.

### Añadido

- **Política de búsqueda por serie (D8).** Cada serie decide si ZascArr busca
  por su cuenta los números que le faltan (`faltantes`) o nada (`ninguno`, el
  valor por defecto: nada cambia hasta que lo actives). Cambiar la política
  reactiva o retira los elementos que ella generó, **sin tocar lo que pediste a
  mano**. Migración `0015`: `Series.wishlist_policy`,
  `Wishlist.origen`/`numero` y el estado `retirado`.
- **Escritura segura de `ComicInfo.xml` dentro del CBZ (B6).** Comando
  administrativo (`scripts/etiquetar.sh`) con **vista previa (dry-run)**: ejecuta
  exactamente el mismo plan que enseña. Respeta lo que hayas editado a mano
  (solo sobrescribe lo que ZascArr escribió antes) y reescribe el CBZ de forma
  atómica.
- **Fuentes de metadatos activables desde Ajustes (B8).** Comic Vine, AniList,
  Tebeosfera y GCD (este último solo en «Descubrir»). Apagada = **cero
  peticiones**, y no gasta el plazo de reintento de la serie.
- **Aviso al móvil al completar una importación (E4)**: webhook genérico,
  Gotify, ntfy o Telegram, **apagado por defecto**, de mejor esfuerzo (un fallo
  del aviso nunca revierte la importación).
- **`/api/health` distingue cuatro estados de base de datos (E6)**:
  `unreachable`, `migration_required`, `schema_incompatible` y `ok`, con texto y
  acción en español en `/estado`. Una tabla ausente en `/ui/*` degrada a `503`
  con enlace a `/estado`, no a un traceback.
- **El instalador avisa si biblioteca y descargas se solapan (A9)** y hay un
  **diagnóstico de la red Docker/UFW (A10)** de solo lectura
  (`scripts/diagnostico-red.sh`) que nunca aplica nada.

### Corregido

- **Huecos de una serie: salen del disco y del formato (C2).** La vista decía
  que faltaba todo porque restaba un campo (`Issue.sort_order`) que ningún código
  escribía. Ahora cuenta los números que de verdad están en disco y solo compara
  contra un total expresado en grapas; si no se puede calcular, lo dice en vez
  de inventar una resta.
- **Una recopilación ya no se enlaza a una grapa del mismo número (B15).**
  En la asignación manual se rechaza (queda en Pendientes con el motivo) y el
  importador automático solo enlaza cuando la evidencia alcanza.
- **El mismo tebeo etiquetado ya no se reimporta como duplicado (integridad).**
  `File.original_sha256` (migración `0016`) guarda el hash del fichero tal como
  llegó; el dedupe lo compara también, ya no revienta con dos filas del mismo
  hash, y un fichero que reaparece tras haber desaparecido se reenlaza en vez de
  duplicarse.
- **El desinstalador resuelve las rutas como `docker compose`.** Con
  `ZASCARR_DATA_DIR="/var/lib/zascarr"` (entre comillas) en el `.env` decía
  «datos borrados» sin borrar nada. Ahora usa lo que ve Compose y es idempotente.
- **«Astérix» y «Asterix» coinciden (M2).** La comparación de nombres de la
  política de búsqueda plegaba los acentos solo de un lado.
- **`/login` descarta un `next` con barra invertida** (variante de redirección
  abierta).

## [1.14.0] — 2026-09-26

### Corregido

- **`--purge` (A4) no validaba las rutas que iba a borrar, y podía afirmar "borrado" sin comprobarlo.** Encontrado en revisión de código externa: `"${ZASCARR_DATA_DIR:?}"` solo protegía contra una variable vacía, no contra una ruta peligrosa — la raíz, una carpeta del sistema, o la propia biblioteca/descargas por una mala edición manual del `.env`. Además, ninguna versión anterior leía `ZASCARR_DATA_DIR`/`HOST_DOWNLOADS_DIR`/`HOST_AMULE_INCOMING_DIR` del `.env`: en una instalación real, `--purge` habría abortado con "parameter null or not set" en vez de borrar nada. Corregido resolviendo cada ruta relevante (`readlink -f`) y rechazando `/`, carpetas del sistema, y cualquier solapamiento con la biblioteca o las descargas ANTES de construir ningún `rm -rf`; el resumen ahora muestra las rutas resueltas, no la cadena cruda del `.env`. Tras el intento de purga se comprueba desde el host que cada subcarpeta de verdad desapareció — si algo sigue ahí, el resumen final dice "completada con avisos" en vez de "completada" a secas, y nombra qué falta.

## [1.13.0] — 2026-09-26

### Añadido

- **Un tebeo borrado a mano del disco deja de contar como "lo tienes" (B7).** El ciclo periódico del importador (`Importer.scan_and_import()`) revisa, además de las descargas nuevas, todos los ficheros ya en biblioteca: el que ya no existe en disco se marca `is_missing`/`missing_since` (nunca se borra la fila) y se revierte solo si vuelve a aparecer — sin volver a avisar en cada ciclo mientras siga igual de ausente. Guardarraíles: si la carpeta de la biblioteca en sí parece inaccesible o está vacía (punto de montaje sin desmontar de verdad), o si desaparece una fracción anómala de golpe, no se marca nada ese ciclo — nunca confundir un problema de montaje con "he perdido toda la colección". Aviso en el mismo informe/log de siempre (`importer.cycle_done`), con un nuevo `disappeared_count` en el historial de ciclos, igual que los contadores ya existentes.

### Corregido

- **Marcar `is_missing` no bastaba por sí solo (B7).** Encontrado en revisión de código externa antes de mergear: ninguna consulta que decide "¿lo tengo?" respetaba todavía la nueva marca. `Orchestrator.check_completions()` podía dar por cumplida una descarga con un `File` ya desaparecido; el dashboard seguía contando ese archivo en sus métricas de completitud; la portada de una serie podía elegir ese mismo archivo e intentar (sin éxito) extraer de un CBZ que ya no existe. Las tres consultas ganan `is_missing = false`. Se añaden además dos guardarraíles al detector que el original no cubría: un punto de montaje desmontado a menudo deja atrás un directorio vacío pero accesible (indistinguible de una biblioteca real con solo `exists()`/`is_dir()`); y una desaparición masiva en un solo ciclo (más de la mitad de una biblioteca de al menos 10 ficheros) se trata como probable fallo de montaje, no como borrado real — se aborta y se registra como error en vez de marcar cientos de falsos positivos.

## [1.12.0] — 2026-09-26

### Corregido

- **"Buscar ahora" (D10) confiaba en el candidato que reenviara el propio formulario.** La confirmación de un candidato viajaba en campos ocultos (título, `download_url`, tamaño...) que el servidor recogía sin comprobar que vinieran de una búsqueda real hecha para ese item — un formulario manipulado a mano podía colar cualquier URL para cualquier item de la wishlist. Encontrado en una revisión de código externa, no en desarrollo. Corregido firmando el candidato entero junto al `item_id` y una caducidad de 10 minutos (HMAC-SHA256, mismas primitivas que ya firman la cookie de sesión de A6 — sin dependencias nuevas); el formulario solo reenvía ese token — firmado, no cifrado: el contenido es legible en base64 (no es secreto), pero cualquier alteración invalida la firma. Se añade además una reclamación atómica en BD (`UPDATE ... WHERE status IN (...)`) antes de tocar la red: el guardarraíl de estado por sí solo detenía un reenvío secuencial, pero no dos peticiones concurrentes que leyeran `WANTED`/`FAILED` antes de que ninguna terminara de enviar. Verificado en vivo contra Postgres real con token de otro item, token manipulado, y dos confirmaciones disparadas a la vez sobre el mismo item — solo una llega a llamar al backend de descarga, la otra pierde la reclamación sin tocar el resultado de la ganadora.

## [1.11.0] — 2026-09-26

### Añadido

- **Desinstalación limpia (A4).** `make uninstall` / `sudo bash scripts/uninstall.sh`: borra contenedores, red e imagen propia de ZascArr; conserva siempre `HOST_LIBRARY_DIR` (tu biblioteca) y tus carpetas de descargas — sin ninguna opción para desactivar esa garantía. Sin `--purge` también conserva los datos de la app (Postgres/Redis/portadas, `ZASCARR_DATA_DIR`) y el `.env`; `make uninstall-purge` los borra también, para quien quiera un reinicio completo de la app sin tocar su colección. Pide confirmación explícita antes de tocar nada y termina con un resumen claro de qué se borró y qué se quedó, con ruta exacta.

### Corregido

- **`--purge` no borraba de verdad los datos de Postgres.** Su directorio se crea con permisos `700` propiedad del usuario interno del contenedor (buena práctica de Postgres) — un `rm -rf` del usuario del host no puede tocarlo, y la primera versión del script silenciaba ese fallo y reportaba "borrado" sin haberlo estado. Encontrado verificando en vivo contra contenedores Docker reales (no solo revisando el script). Corregido borrando desde dentro de un contenedor con la misma imagen `postgres:15-alpine` que ya usa `docker-compose.yml`.

## [1.10.0] — 2026-09-26

### Añadido

- **Contraseña opcional para cuando ZascArr se ve fuera de esta máquina (A6).** Desde `/ui/ajustes` → Seguridad: sin contraseña (por defecto, sin cambios de comportamiento), solo contraseña, o usuario y contraseña. Cookie de sesión firmada (HMAC-SHA256, 30 días) para la interfaz web; HTTP Basic Auth para `/api/*`, así que `curl`/scripts siguen funcionando. Contraseña siempre PBKDF2-SHA256 (260.000 iteraciones), nunca en claro. `/api/health`, `/legal` y los estáticos quedan exentos a propósito. Sin dependencias nuevas — todo con `hmac`/`hashlib` de la stdlib.

  Guardarraíl explícito: activar un modo con contraseña sin poner ninguna (ni antes ni ahora) se rechaza en vez de guardarse — evita que el propio coleccionista se quede fuera de su instalación sin forma de deshacerlo.

### Corregido

- **Open redirect en `/login`.** El parámetro `next` (a dónde volver tras iniciar sesión) venía del query string sin validar — un enlace `/login?next=https://sitio-falso.example` habría redirigido tras un login correcto a un dominio ajeno. Ahora solo se acepta una ruta relativa de este mismo sitio.

## [1.9.0] — 2026-09-26

### Añadido

- **Búsqueda manual con confirmación explícita (D10).** Botón "Buscar ahora" en cada fila accionable de la wishlist: ejecuta la misma búsqueda que el ciclo automático (mismo ranking, mismo filtro de backends activos) pero se detiene antes de enviar nada — muestra fuente, formato, tamaño y seeders de cada candidato con un botón "Descargar este" por fila. Cancelar no toca Transmission/aMule; solo confirmar uno concreto lo hace. Con D1+D9+D10 juntas, el pipeline de descarga queda operable de punta a punta desde la UI: pedir, ver por qué no avanza, y decidir a mano cuando haga falta.

### Corregido

- **Un Transmission/aMule caído daba un 500 crudo al confirmar una descarga manual.** `Orchestrator._send` no capturaba errores de conexión — el ciclo automático lo enmascaraba (con un motivo impreciso, "error inesperado"), pero la confirmación manual nueva de D10 no tenía ningún `try/except` alrededor y el error de red se colaba tal cual hasta el navegador. Ahora ambos caminos dan `MOTIVO_CLIENTE_INACCESIBLE`, ninguno revienta.
- **Un item en revisión manual podía quedar invisible para siempre al ciclo automático.** Buscar candidatos a mano dejaba el item en estado `SEARCHING` (transitorio, pensado para que quien busca envíe algo enseguida); si el coleccionista cancelaba o cerraba la pestaña sin confirmar, el item nunca volvía a `WANTED`/`FAILED` — los únicos estados que el ciclo automático revisa. Corregido revirtiendo a `WANTED` en cuanto hay candidatos que mostrar y todavía no se ha enviado nada.

## [1.8.0] — 2026-09-26

### Añadido

- **Por qué una búsqueda de la wishlist no avanza (D9).** Hasta ahora, un item que se estancaba mostraba "Sin resultados" tanto si de verdad no había nada como si Prowlarr estaba caído, el cliente de descarga no respondía, o ningún backend estaba activo — un pozo de diagnóstico que obligaba a mirar `docker logs` para saber qué pasaba de verdad. Migración `0013`: `Wishlist.last_error` (texto en español, sin timestamp propio — se correlaciona con `last_searched_at`, ya existente), escrito por el orquestador distinguiendo: sin fuente activa, fuente inaccesible, sin resultados, candidato encontrado pero sin backend de descarga activo, cliente de descarga inaccesible, error inesperado. Visible junto al badge de estado en `/ui/wishlist`, y se limpia solo en cuanto una descarga arranca de verdad.

  El aviso legal pendiente queda aparte, como un banner global de la página (es un estado del sistema, no de una fila) — evita escribir el mismo motivo en cada item de la wishlist en cada ciclo saltado.

## [1.7.0] — 2026-09-26

### Cambiado

- **Omnigold/Integral/Tomo/Vol dejan de ir siempre a Pendientes (B15, parcial).** v1.5.3 decidió, correctamente, dejar de inventar una grapa a partir del tomo de una recopilación (RF-07) — pero el coste fue que esos archivos se quedaban en Pendientes para siempre, sin ningún sitio donde guardar ese número. Ahora `naming.py` vuelve a capturarlo como `issue_number`, pero etiquetado con un nuevo `edition_kind` (`"omnigold"/"integral"/"tomo"/"volumen"`) que nunca usa el matcher para decidir la serie — solo informa qué `Issue.format` corresponde. Al confirmar la asignación manual en Pendientes, el `Issue` se crea con `format=OMNIBUS` (Omnigold/Integral) o `TRADE_PAPERBACK` (Tomo/Vol) en vez del `SINGLE_ISSUE` por defecto, usando el campo `Issue.format` que ya existía en el modelo — sin migración nueva, a diferencia de lo previsto originalmente con un `collection_number` propio.

  La otra mitad de B15 ("una carpeta que NO es una serie no se trate como si lo fuera") sigue sin tocar — queda anotada en el backlog, más cerca de B14 (contexto de carpeta) que de esto.

## [1.6.0] — 2026-09-26

### Añadido

- **Orden de lectura descartado por evidencia de cohorte (`core/cohort.py`)**: un prefijo numérico suelto sin punto ni guion (`42 Brumalia...`, `65 Brumalia...`) es la MISMA forma que un título que empieza por cifra (`100 Balas...`) — ninguna regla local del parser puede distinguirlos sin inventar. Los propios datos del coleccionista sí: si el prefijo VARÍA entre ≥3 archivos con el resto del nombre estable, es orden de lectura suyo y se descarta; si es CONSTANTE en toda la cohorte, es parte del título y no se toca.

  Nunca crea una serie (solo informa si un token es número), nunca alimenta el alias local de B13 en silencio (eso sigue siendo solo del humano), y es determinista por ciclo (la cohorte se calcula una vez, al principio de cada `scan_and_import`/`adopt`, sobre la foto fija de esa pasada). Cada acierto queda registrado en `File.metadata_["cohorte"]` con la explicación y la evidencia que lo respalda.

### Corregido

- **La cifra de acierto del parser estaba sobre rutas, no sobre contenido.** 19 de 81 rutas de la muestra de medición eran copias duplicadas por descarga (mismo SHA256, sufijo `(1)`) — contaban el mismo hallazgo dos veces. La cifra oficial pasa a medirse sobre contenido único (deduplicado por hash). El punto ponderado apenas se movió, pero la potencia estadística real de la muestra baja de 81 a 62, y ahora se reporta correctamente.

### Medido

- Con la cohorte activa, sobre la muestra oficial (contenido único, n=62): **73%→83% clasifica solo, 76%→86% veraz**. Detalle completo, con la metodología y sus dos correcciones, en `scripts/medicion/README.md`.

## [1.5.3] — 2026-09-25

### Cambiado

- **Omnigold/Integral/Edición Integral ya no inventan un número de grapa.** `La Patrulla X Omnigold 5` daba `issue_number="5"` — pero el 5 es el tomo de la recopilación, no la grapa original, y afirmar la segunda a partir del primero es exactamente el tipo de dato falso que este proyecto lleva evitando desde v1.4.8. Decisión explícita del coleccionista (RF-07 de `REQUISITOS_PARSER.md`), con el argumento completo sobre la mesa: un número de grapa falso corrompe el cálculo de huecos/faltantes, que es una de las funciones centrales del producto.

  Ahora estos archivos van a Pendientes con un título más preciso (`"La Patrulla X Omnigold"`, no solo `"La Patrulla X"`) en vez de un número inventado. Coste medido y aceptado: el ratio de acierto del banco de 41 rutas reales baja de 28/41 a 26/41 — pero los **errores bajan de 1 a 0**. B15 (deuda ya conocida) sube a P0: es la pieza que, con un campo `collection_number` propio, revierte este aumento de trabajo manual sin volver a inventar números.

## [1.5.2] — 2026-09-25

### Corregido

- **Sufijo de letra en mayúscula no se reconocía en ningún patrón de número.** Solo se aceptaba minúscula (`123a`), nunca `123A`/`019B`/`22B`. El caso real más grave: `Flash v2 019B Dc Bonus Book 09` no perdía solo la letra — como `019B` no matcheaba, el parser seguía buscando y se quedaba con `09` (de "Bonus Book 09"), dando el número de una sub-numeración distinta. Ahora todos los patrones aceptan mayúscula y minúscula.
- **Rango escrito con palabra, no con guion, afirmaba un número suelto.** `Flash v2 210 a 211` y `Flash v2 170 al 173` se leían como `#210`/`#170`, cuando son un pack de dos y de cuatro números respectivamente. Mismo criterio que los rangos con guion (`210-211`): sin número, a Pendientes.
- **Prefijo de orden de lectura sin punto no se reconocía.** `01 - Irredeemable #1` (sin el punto de `01.-`) dejaba la serie en `"01"` — el guion se confundía con un separador de subtítulo y se quedaba con el primer trozo. Con sufijo de letra a la vez (`049b.- Hawkworld...`) tampoco se reconocía. Ahora el punto es opcional y el sufijo de letra se acepta.

### Añadido

- **`&amp;` en el propio nombre de archivo se decodifica a `&`.** No es un artefacto del navegador: el fichero en disco se llama así literalmente en buena parte de la escena en español.
- **Notación `[P{n}N{m}]` de partes de manga** (`GunSmith Cats[P2N9]...`): la parte va al volumen, el número de esa parte al número de grapa — sin esto la serie entera quedaba sin número.
- **Posición dentro de un arco (`1 de 4`) ya no puede confundirse con el número de grapa** aunque el "#" real esté ausente en algún archivo futuro.
- **Revisión de biblioteca (B16) ahora avisa de archivos que parecen tebeos pero no se tratan como tales**: `.rar`/`.7z` sueltos y dobles extensiones sin descomprimir (`....cbr.zip`), cada uno con el motivo. Nunca se amplía `COMIC_EXTS` para "solucionarlo" — un `.rar` cualquiera podría no ser un cómic, y abrir archivos dentro de archivos es justo la sorpresa que esta pantalla existe para evitar.

Este lote sale de un documento de requisitos funcionales (`REQUISITOS_PARSER.md`, aportado por el coleccionista) con 20 RF numerados. El detalle de cobertura — qué RF quedó hecho, cuál necesita B14, y un punto de conflicto real con una decisión ya tomada del proyecto (Omnigold como número vs. como tomo de colección aparte) — está en `docs/BACKLOG.md`.

## [1.5.1] — 2026-09-25

### Corregido

- **Cuatro patrones más, sacados de una segunda biblioteca real** (organizada por género/editorial/autor en vez de por tradición, lo que confirma que no hay una sola forma de ordenar una tebeoteca):
  - `Meseta Corp. - Integral 20 aniversario` se registraba como el **número 20**. Es una efeméride de la editorial, no un número de tebeo.
  - `EVENTOS - La Era de Zarpa` daba la serie `EVENTOS`: es una etiqueta de colección, como `Marvel Gold - X`.
  - `Mediodia (por Aruso) CRG 8º Aniversario` daba la serie `Mediodia CRG 8º Aniversario`, porque el crédito del uploader iba entre paréntesis y no se reconocía como tal.
  - `La liga de los hombres extraordinarios -La Tempestad 02` se quedaba con el subtítulo pegado: la escena también escribe el guion sin espacio detrás. El espacio *delante* sigue siendo obligatorio, que es lo que distingue el separador de un guion interno (`Spider-Man`).
- Verificado de paso que el sufijo `(1)` que deja el navegador al descargar dos veces (hay ~20 pares así en esa biblioteca) **no se confunde con el número 1** del tebeo.

## [1.5.0] — 2026-09-25

### Añadido

- **El reconocimiento automático de tebeos pasa de 13 a 28 de cada 41.** Medido sobre rutas reales de la tebeoteca del coleccionista, con el catálogo ya creado y contra PostgreSQL real — no sobre fixtures inventados. Ocho patrones nuevos, cada uno sacado de un fallo concreto del disco:

  | Lo que hay en el disco | Antes | Ahora |
  |---|---|---|
  | `JSA 81 (2006) (Lightray-DCP)` | serie `JSA 81`, sin número | `JSA` #81 |
  | `Patrulla-X, nº 03 (122)` | no entendía `nº` | `Patrulla X` #3 |
  | `WildCATS vol1 n║05` | no entendía el mojibake `n║` | `WildCATS` #5 |
  | `Superman Vol2 123a` | el sufijo de letra tumbaba el número | `Superman` #123a |
  | `Superman Vol2 Especial 2` | serie `Superman Especial` | `Superman` #2 |
  | `Promethea Vol1 11 por TheRockJR` | el crédito tapaba el número | `Promethea` #11 |
  | `La.Mazmorra..Integral.6.-.Sfar.&…` | arrastraba a los autores | `La Mazmorra` #6 |
  | `XIII 01 El Dia del Sol Negro` | el nombre entero como serie | `XIII` #1 |

  Y dos casos donde acertaba *las dos cosas mal a la vez*: `Delta 99 - 04` daba la serie `Delta` con el número 99 (ahora `Delta 99` #4), y `100 Balas — Integral … 02` daba la serie `Balas` con el número 100 (ahora `100 Balas` #2).

  Lo que sigue yendo a Pendientes es en su mayoría deliberado: packs con rango (`049-051a`), listas de lectura editoriales, crossovers con doble numeración y obras unitarias de carpetas de autor. Los `Tomo N` de las recopilaciones españolas esperan al campo propio de número de colección.

## [1.4.9] — 2026-09-25

### Añadido

- **Revisión de la biblioteca antes de adoptarla (B16, `/ui/auditoria`)**: ZascArr mira qué hay en el disco y te enseña, agrupado y en español llano, *el mismo tebeo dos veces* (archivos idénticos), *el mismo número en dos ediciones* (mismo título y número, archivo distinto — puede que los quieras los dos), *carpetas repetidas* y *carpetas sin ningún tebeo*. **No borra, no mueve, no renombra y no sugiere qué borrar**: las rutas se enseñan para que decidas tú en tu disco.

  Pensado para la Pi: solo se leen a fondo los archivos que coinciden en tamaño con algún otro — dos ficheros de distinto tamaño no pueden ser idénticos, así que el resto no se toca.

### Cambiado

- **La adopción de la biblioteca (B11) ya no se dispara sola en el primer arranque**; ahora el primer arranque hace la revisión, y adoptar es un botón con el informe delante. El motivo es concreto: en una biblioteca real había carpetas duplicadas enteras (~140 archivos la misma colección en dos rutas), y adoptar sin avisar significaba que el deduplicador se quedaba con una copia **eligiendo por orden alfabético**, sin que el coleccionista llegara a saber que había una decisión que tomar.

### Corregido

- **Ningún archivo `.cbr` tenía huella digital, así que los duplicados nunca se detectaban en ellos.** Encontrado verificando lo anterior contra Postgres real. El triaje salía antes de calcular el SHA256 para todo lo que no fuera `.cbz`, confundiendo dos cosas distintas: no poder *abrir* un RAR sin `unrar` (cierto, y sigue igual) y no poder *hashearlo* (falso — son los bytes del fichero, da igual el formato). Como una tebeoteca española típica es mayoritariamente CBR, **la detección de duplicados (B3) no funcionaba casi nunca, y en silencio**. Medido antes y después sobre la misma biblioteca de prueba: 21 archivos registrados con 0 duplicados detectados → 13 registrados con 8 duplicados. El test que cubría ese camino afirmaba el bug como comportamiento correcto; se corrigió separando las dos afirmaciones.

## [1.4.8] — 2026-09-25

### Corregido

- **El parser inventaba números de grapa a partir de fechas, prefijos de orden y rangos.** Encontrado midiendo el parser contra 44 rutas REALES de la tebeoteca del coleccionista (no contra fixtures inventados), a raíz de un análisis que predecía que "casi todo caería a Pendientes". La predicción era optimista: el fallo real no era quedarse corto, sino **afirmar datos falsos con confianza**, que es peor —
  - `JSA (2004-08) 62 (digital)...` → se registraba como **JSA #2004** (la fecha de publicación de los scans de DCP/Novus caía en el patrón genérico de 3-4 cifras). Ahora `(AAAA-MM)` se lee como año.
  - `247.- Wonder Woman v2 214...` → se registraba como **#247** (el prefijo numera la colección del coleccionista, no la grapa). Ahora da Wonder Woman #214, correcto.
  - `La Imposible Patrulla X (144-158)...` y `Superman Vol2 049-051a` → se quedaban con el primero del rango (**#144**, **#49**), inventando una pertenencia que el archivo no afirma. Ahora se quedan sin número y van a Pendientes, que es la respuesta honesta para un pack.

  El agravante que motivó tratarlo como urgente: con la sugerencia de un clic (B12, v1.4.6) el coleccionista confirmaba "¿Es esta serie? JSA — nº 2004" sin ver el error, y el alias local (B13, v1.4.7) **aprendía el patrón equivocado**. Los tres defectos son anteriores a B12/B13, pero esas dos funciones los convertían de ruido en corrupción persistente.

### Añadido

- **El número antes del subtítulo ya se extrae** (`Astérix (DI) 01 - Astérix el galo`, `AIDP 05 - La Llama Negra`, `Gideon Falls 01 - El Granero Negro`): es el idiom más común de la escena en español y se quedaba pegado al título (`"Astérix 01"`), con lo que ninguna serie igualaba nunca. En la muestra real son ~1 de cada 3 archivos.

## [1.4.7] — 2026-09-25

### Añadido

- **Alias local aprendido de asignaciones manuales (B13)**: si el coleccionista asigna a mano un archivo desde Pendientes a una serie, ZascArr recuerda el patrón (título que `naming.py` extrajo del nombre de archivo original) → esa serie, y deja de preguntar para el mismo patrón la próxima vez — `SeriesMatcher.decide()` consulta el alias ANTES del matcher fuzzy. Nueva tabla `local_aliases` (migración `0012`); alias estrictamente local a esta instalación, nunca una regla global (CLAUDE.md §5).

## [1.4.6] — 2026-09-25

### Añadido

- **Sugerencia de candidato con confirmación en Pendientes (B12)**: cuando el parser sí extrae título+número pero no hay serie que iguale con confianza suficiente (o hay empate ambiguo), `/ui/pendientes` ahora muestra el mejor candidato con su porcentaje de coincidencia y un botón "Sí, es esta" — un clic en vez de rebuscar a mano, reutilizando el mismo formulario de asignación ya existente (nunca autoasignación). `MatchResult.candidates` (ya existía en el matcher) se guarda en `File.metadata_` tanto en el importador de descargas como en `LibraryAdopter` (B11).

## [1.4.5] — 2026-09-25

### Añadido

- **Adopción automática de una biblioteca ya organizada (B11)**: si `library_path` ya tiene tebeos en disco y la base de datos está vacía de series, ZascArr los reconoce solo en el primer arranque — sin redescargar ni mover nada, como Sonarr al añadir una carpeta raíz con series existentes. `LibraryAdopter` (nuevo) escanea recursivamente, reutiliza el mismo triage+matcher que el importador de descargas (`_triage_and_match`, extraído y compartido para no duplicar lógica de negocio) pero **registra en BD sin mover ni renombrar** — el archivo se queda exactamente donde el coleccionista lo tenía. Corre una sola vez (marcador interno en `runtime_settings`, fuera de los ajustes editables desde la UI).

### Corregido

- **Bug encontrado verificando B11 en vivo, no en el plan original: la bandeja de Pendientes (`/ui/pendientes`) nunca mostraba archivos adoptados sin match.** `ReviewService.pending_files()` filtraba por vivir bajo `_Unsorted/` en disco, un atajo que solo es cierto para el importador de descargas (que sí mueve ahí lo que no reconoce); un archivo adoptado en su sitio real quedaba invisible para siempre pese a no tener serie asignada. Corregido consultando `match_status == 'unsorted'` directamente en los metadatos del archivo en vez de su ruta.

## [1.4.4] — 2026-09-25

### Corregido

- **Causa real (tercera ronda) de "no se pudo conectar" con Prowlarr/Transmission/aMule: `host.docker.internal` resolvía a la red Docker equivocada.** Tras descartar el bind (v1.4.1) y confirmar+corregir el cortafuegos (v1.4.2), el fallo persistió. Causa real, encontrada comparando `docker exec ... getent hosts host.docker.internal` (`172.17.0.1`, el puente `docker0` por defecto) contra `docker inspect ... Networks.*.Gateway` (`172.18.0.1`, la red `zascarr_zascarr-internal` que de verdad usa el contenedor) — el valor mágico `host-gateway` de Docker (usado en `docker-compose.yml`) no siempre acierta con redes personalizadas, y `docker-compose` siempre crea una. Reproducido de forma aislada en sandbox antes de escribir el fix (red Docker personalizada + `--add-host=host.docker.internal:host-gateway`, mismo resultado que en producción).

  Corregido en `docker-entrypoint.sh`: detecta la puerta de enlace real de la propia interfaz del contenedor (vía `/proc/net/route`, sin nueva dependencia — python3 ya es la propia app) y reescribe `/etc/hosts` en el arranque, antes de que arranque nada más. Bug encontrado a su vez verificando este mismo fix: `sed -i` sobre `/etc/hosts` falla con "Device or resource busy" (Docker lo monta como bind especial, no se puede renombrar encima) — corregido con truncar-y-escribir en vez de edición in-place por renombrado.

  Mensaje de "Probar conexión" y README ampliados con las tres causas encontradas en el proceso completo; regla de `ufw` recomendada ahora con `172.16.0.0/12` (todo el rango de Docker) en vez de una subred exacta, más robusta ante una futura reasignación de red.

## [1.4.3] — 2026-09-25

### Corregido

- **Placeholders engañosos y sin explicación en las URL de Prowlarr/Transmission/aMule de `/ui/ajustes`**, reportado ("la url parece la de Docker, no la de la Pi"): el placeholder decía `http://127.0.0.1:9696`, que es literalmente incorrecto — desde dentro del contenedor, `127.0.0.1` es el propio contenedor, no la Pi. Corregido a `http://host.docker.internal:9696` (el valor real por defecto), con una nota corta bajo cada campo explicando por qué no es "la IP de la Pi" sino "cómo el contenedor dice la máquina que me aloja" — el coleccionista no tiene por qué saber qué es un contenedor para entender por qué el campo no parece una URL normal.

## [1.4.2] — 2026-09-25

### Corregido

- **Diagnóstico de "no se pudo conectar" en `/ui/ajustes` corregido con datos reales de producción.** La v1.4.1 apuntaba solo a "el servicio escucha en 127.0.0.1, no en 0.0.0.0" — hipótesis razonable pero **descartada con evidencia real**: en la primera instalación que lo reportó, `ss -tlnp` mostró Prowlarr/Transmission/aMule escuchando correctamente en `0.0.0.0`/`*`. La causa real, confirmada con `sudo ufw status` + `ip addr show docker0`: un cortafuegos `ufw` con política `DROP` y reglas "solo LAN" para esos puertos — el puente de Docker no encajaba en ninguna subred permitida, así que ufw descartaba la conexión antes de llegar al servicio. No es un bug de ZascArr: es un contrato de red entre Docker y un firewall ya bien configurado para el resto de la suite *arr, que el proyecto no documentaba. El mensaje de "Probar conexión" ahora cubre ambas causas (ufw primero, bind después) con el comando `ufw allow` exacto; README ampliado igual.

## [1.4.1] — 2026-09-25

### Añadido

- **"Probar conexión" en `/ui/ajustes` explica el fallo de red más habitual**, reportado: Prowlarr/Transmission/aMule daban "no se pudo conectar" con URL y credenciales correctas, mientras Comic Vine (host externo real) funcionaba sin problema. Causa más común y documentada en todo el ecosistema *arr para este patrón exacto (contenedor Docker → servicio del mismo host): el servicio escucha solo en `127.0.0.1`, inalcanzable desde el contenedor vía `host.docker.internal` (llega por la puerta de enlace del puente de Docker, no por loopback — confirmado en sandbox: resuelve a `172.17.0.1`). Ahora, solo para fallos de conexión reales (no para un 401/500, que significa que SÍ se llegó al servicio), el mensaje sugiere comprobar el bind del servicio con `ss -tlnp`. Mismo aviso documentado en el README, junto a la tabla de integraciones.

## [1.4.0] — 2026-09-25

### Añadido

- **Pantalla de ajustes (`/ui/ajustes`, D11)**: conecta Comic Vine, Prowlarr, Transmission y aMule desde la interfaz, sin editar `.env` a mano ni reiniciar el contenedor. Cada integración tiene su formulario con "Guardar" (se aplica al instante) y "Probar conexión" (petición real con lo que haya en el formulario, guardado o no). Los secretos (claves de API, contraseñas) nunca se devuelven en claro: el campo llega siempre vacío, y guardarlo vacío significa "no cambiar", nunca "borrar".

  Diseño de mínimo impacto: `config.py`/`.env` siguen siendo la única declaración de campos/tipos/valores por defecto — una nueva tabla `runtime_settings` (fila única, JSONB) guarda los overrides, que se aplican MUTANDO el `Settings` ya cacheado por `get_settings()`. Como la app corre con un solo proceso (`--workers 1`), esto es visible al instante para todos los clientes existentes (Comic Vine, Prowlarr, Transmission, aMule, el orquestador, el descubrimiento de series) sin tocar una sola línea de esos ficheros. Los overrides también se cargan al arrancar, para sobrevivir a un reinicio real.

  Verificado en vivo contra Postgres real: guardar y activar Prowlarr se refleja al instante, confirmado tanto en la base de datos como en el HTML servido por una petición directa al servidor.

## [1.3.3] — 2026-09-25

### Añadido

- **Tarjetas visuales con portada en `/ui/descubrir`** (reportado con un pantallazo de referencia, estilo Sonarr): cada resultado ahora muestra la portada real, no solo texto. Nuevo proxy `/ui/descubrir/portada` — nunca hotlinking directo del navegador al CDN externo (regla permanente, §3.1.4): valida el host contra una lista blanca por fuente antes de descargar (si no, sería un proxy abierto de imágenes arbitrarias, SSRF real) y cachea en disco por hash de la URL, reutilizando `utils/cover.py` tal cual. Tras crear la serie, la confirmación pasa a usar el cascade de portadas ya existente (`/ui/series/{id}/portada`) en vez del proxy nuevo.

### Corregido

- **AniList dejaba `<br>` literal en la sinopsis** (visible en la propia captura de pantalla que motivó esta mejora) pese a pedir `description(asHtml: false)` — Jinja2 lo escapaba a `&lt;br&gt;` en vez de un salto de línea. Limpiado en el origen (`services/anilist.py`), con test de regresión.

## [1.3.2] — 2026-09-25

### Añadido

- **Grand Comics Database (GCD) como cuarta fuente en `/ui/descubrir`.** Reabre parcialmente ADR-0002: su premisa de 2026-09-23 ("GCD no tiene API pública") ya no es cierta — verificado en vivo, GCD publica una API REST anónima en `/api/`, datos bajo CC BY-SA 4.0 (atribución + enlace de vuelta, ya cumplido por el enlace a la ficha original). No cambia el alcance del enricher (B4 sigue igual: esa API no trae sinopsis ni portada a nivel de serie). Nueva columna `series.gcd_id` (migración `0010`).
- **Aviso visible cuando una fuente no participó en la búsqueda**, reportado ("sospecho que no está entrando en Comic Vine a buscar"): antes, sin `COMICVINE_API_KEY` configurada, Comic Vine se saltaba en silencio — indistinguible de "no hay resultados". Ahora `/ui/descubrir` muestra el motivo explícito.

### Corregido

- **GCD devolvía HTML en vez de JSON** (`Expecting value: line 5 column 1`), encontrado en la primera verificación en vivo del cliente nuevo: sin la cabecera `Accept: application/json`, Django REST Framework (lo que usa GCD) sirve su interfaz navegable HTML. Corregido añadiendo la cabecera; parseo envuelto en su propio manejo de errores, mismo criterio que Tebeosfera.

## [1.3.1] — 2026-09-25

### Añadido

- **Enlace a la ficha original en cada resultado de `/ui/descubrir`**, reportado tras la primera prueba en vivo: buscar "Thorgal" devuelve 10 ediciones españolas distintas (Distrinovel 1981, Zinco 1986, varias sub-colecciones de Norma) y no había forma de confirmar cuál era cuál antes de darla de alta. Cada resultado lleva ahora un enlace "↗" a su página real (Tebeosfera/Comic Vine/AniList, se abre en pestaña nueva) — no es hotlinking de imagen, es un enlace de texto de salida, igual que una cita. Comic Vine añade `site_detail_url` al `field_list` que ya pedía; AniList se construye con su patrón de URL estable (`anilist.co/manga/{id}`); Tebeosfera reutiliza el `href` real ya extraído del HTML.

## [1.3.0] — 2026-09-25

### Añadido

- **Descubrir y dar de alta series desde fuentes externas (C0)** — nueva pantalla `/ui/descubrir`, enlazada desde la navegación. Cierra un círculo vicioso real de producto, confirmado en una instalación nueva: con la tabla `series` vacía, Wishlist no tenía nada que buscar y el importador mandaba todo a `_Unsorted` aunque el nombre del archivo se extrajera perfecto — no eran bugs de ninguno de los dos, faltaba el paso de alta que los alimenta a ambos.

  `DiscoveryService` reutiliza los mismos clientes que ya usa el enricher (Comic Vine, AniList, Tebeosfera) solo para buscar — nunca los toca para nada de descarga —, con búsqueda concurrente y tolerante a que una fuente falle. Al elegir un candidato se crea la `Series` local (tradición editable, año, portada, descripción, ID externo) sin duplicar si ya existía; "Añadir a deseados" reutiliza tal cual el endpoint de wishlist ya existente, con su aviso legal intacto — dar de alta una serie en sí mismo NO lo exige, porque catalogar metadatos no es una acción de riesgo.

  Sin hotlinking en los resultados de búsqueda (solo texto hasta que la serie existe y el cascade de portadas ya existente entra en juego). Verificado en vivo contra Postgres real y una búsqueda real a Tebeosfera (sin API key): alta de una serie confirmada en la base de datos y visible de inmediato en la búsqueda local de Wishlist.

## [1.2.9] — 2026-09-25

### Cambiado

- **Las migraciones de Alembic ya no corren en el host — corren dentro del contenedor.** `bootstrap.sh` hacía `pip install --break-system-packages --ignore-installed -e .` y `alembic upgrade head` directamente sobre el Python del sistema de la Pi — origen de la clase de bugs más cara de esta sesión (conflicto `typing_extensions` de Debian/apt, M3, v1.2.2). Ahora: `docker compose build zascarr` (explícito, antes de migrar) seguido de `docker compose run --rm zascarr alembic upgrade head` — nada de pip en el host, `DATABASE_URL` lo resuelve el propio `docker-compose.yml` desde `.env` igual que para el servicio real (por nombre `postgres`, no `127.0.0.1`, eliminando de paso el parseo manual de `DB_PASSWORD` del `.env`, M6). El chequeo de "Python 3.11 o superior" en el host **desaparece entero**: ya no hace falta ningún Python fuera del contenedor.

  Verificado en Docker-en-Docker: instalación completa de punta a punta en un host **sin Python 3 instalado en ningún momento** (`command -v python3` confirmado ausente antes, durante y después del bootstrap) — migraciones (`0001` → `0009`) aplicadas dentro del contenedor, app arrancada y sana. Suite completa sin regresiones (262 tests).

## [1.2.8] — 2026-09-25

### Corregido

- **"Estado" seguía sin migas de pan y con un look distinto al resto de la app** tras el fix de v1.2.7 (que solo le añadió un enlace de vuelta): reportado de nuevo por un usuario. Causa real: era un fichero estático (`static/dashboard.html`) fuera de `base.html`, con su propio CSS inline y su propia paleta de colores — el enlace de vuelta no arreglaba la inconsistencia visual ni daba navegación real. Convertido en una vista Jinja2 más (`web/estado.py` + `templates/estado.html`), con el mismo `topnav` (que hace de navegación consistente en las 4 pantallas) y las mismas clases/tokens de `web.css` que el resto de la app — mismo `fetch()` a `/api/health` de siempre, sin JS nuevo. `static/dashboard.html` eliminado (muerto).

### Añadido

- **Parser de nombres de archivo (`naming.py`) ampliado para releases en español (CRG y similares)**, tras los 14 archivos reales de un usuario que quedaron en `_Unsorted` por no extraerse ni título ni número: tags de release entre corchetes (`[CRG]`, `[MQ]`, `[DI]`, `[ML]`) ahora se limpian como ruido (antes solo se limpiaba ruido entre paréntesis); líneas editoriales de reedición delante del nombre real ("Marvel Gold - La Patrulla-X Original 1.cbr") ya no se confunden con el título; "Omnigold N"/"Integral N"/"Edición Integral N" se reconocen como marcador de tomo; y un número suelto de 1-3 cifras al final del nombre (sin "#", sin "T", sin año) ya no se pierde. Alcance deliberadamente acotado a la extracción sintáctica (Fase 1 de un diseño en 3 fases): el matcher sigue sin crear series nuevas ni asignar con baja confianza — con la BD vacía, estos archivos seguirán en `_Unsorted`, correctamente, hasta que exista una `Series` con la que comparar (ver **C0** en `docs/BACKLOG.md`). Fases 2 (sugerencia con confirmación) y 3 (alias aprendidos localmente) quedan registradas como **B12**/**B13**, no implementadas en esta pasada. 8 fixtures existentes sin regresión + 4 nuevas con los nombres reales.

## [1.2.7] — 2026-09-25

### Corregido

- **"Estado" (E1) era un callejón sin salida — sin navegación, sin forma de volver.** Reportado por un usuario: es un fichero estático fuera de `base.html`/la barra de navegación a propósito (página única sin dependencias, ver docstring de `dashboard()`), pero eso significaba que quien entraba ahí se quedaba sin cómo salir salvo el botón "atrás" del navegador. Añadido un enlace "← Volver a la biblioteca" (`src/zascarr/static/dashboard.html`).
- **`http://.../` mandaba a Estado en vez de a la biblioteca.** La raíz servía directamente el panel de semáforos técnico (E1) — quien entra por primera vez espera ver su colección, no un panel de estado. Ahora `/` redirige (307) a `/ui/` (Biblioteca); Estado se muda a su propia URL, `/estado`, enlazada desde la navegación.

## [1.2.6] — 2026-09-25

### Corregido

- **Reejecutar `bootstrap.sh` tras un `git pull` (manual o autoactualizado) nunca aplicaba el código nuevo si el contenedor ya existía.** `docker compose up -d zascarr` sin `--build` reutiliza la imagen ya construida — Compose solo construye sola cuando la imagen todavía no existe. Encontrado mientras se preparaba la instrucción de actualización de v1.2.5: la recomendación de "haz `git pull` y vuelve a correr `bootstrap.sh`" dada para v1.2.4 no habría aplicado ese fix en una instalación ya existente. Corregido con `up -d --build zascarr`. Verificado en Docker-en-Docker: instalación limpia, luego un cambio de versión simulado + `git commit` + reejecución de `bootstrap.sh` sin tocar nada a mano — el contenedor queda con el código nuevo.

## [1.2.5] — 2026-09-25

### Corregido

- **`PermissionError: [Errno 13]` al importar tebeos reales, en cada archivo, siempre.** El contenedor corre fijo como UID 1000 desde el `Dockerfile`, pero `ZASCARR_USER` (por defecto `media`, desde v1.2.0) es un usuario de **sistema** creado con `useradd --system` — Debian le asigna el UID que tenga libre en su rango, casi nunca 1000. El importador podía **copiar** el archivo a la biblioteca (lectura vía "otros", el `.cbr` tiene `-rw-rw-r--`) pero no **borrar el original** en descargas: borrar exige permiso de escritura en el directorio, y ese directorio (`rwxrwsr-x`, propiedad de `media:media`) no se lo da a "otros". Confirmado en vivo contra la Pi real del usuario (usuario `media` con UID 996 en su sistema) — cada uno de sus 15 `.cbr` reales fallaba igual.

  Arreglo estructural, mismo patrón que usa toda imagen *arr de LinuxServer.io (**PUID/PGID**): `docker-entrypoint.sh` (nuevo) ajusta el UID/GID internos del contenedor en cada arranque con `usermod`/`groupmod` y baja privilegios con `runuser` antes de ejecutar la app — nunca corre como root. `bootstrap.sh` resuelve `PUID`/`PGID` automáticamente a partir del UID/GID real de `ZASCARR_USER`/`ZASCARR_GROUP` (`id -u`/`getent group`) y los escribe en `.env`; el coleccionista no tiene que saber qué es un UID. Los `chown` que ya hacía el instalador sobre sus propios directorios (subcarpetas nuevas de biblioteca, `covers`, descargas si las crea él) pasan de `1000:1000` fijo al UID/GID resuelto.

  Sin dependencia nueva: `usermod`/`groupmod` (paquete `passwd`) y `runuser` (paquete `util-linux`) ya vienen en `python:3.11-slim-bookworm`.

  Verificado en Docker-en-Docker desde cero: usuario de sistema `media` (UID 996/GID 995, igual que en la Pi real) dueño de una carpeta de descargas con los permisos exactos del caso real; tras el bootstrap, `/proc/<pid>/status` del proceso real de `uvicorn` confirma `Uid: 996 Gid: 995` (no root, no 1000); el `.cbr` de prueba se importa y el original desaparece de descargas sin error. Suite completa sin regresiones (257 tests).

## [1.2.4] — 2026-09-25

### Corregido

- **Bug de diseño real: el `.env` vive en `ZASCARR_ROOT` (el padre del
  repo), pero Docker Compose por defecto solo busca `.env` en el
  directorio desde el que se invoca** — cualquier `docker compose ...`
  manual ejecutado dentro del repo, sin `--env-file` explícito, lo
  ignoraba en silencio y arrancaba con los valores por defecto de
  `docker-compose.yml` (incluida la contraseña de la BD). Así es como un
  `docker compose down/up zascarr` manual dejó un contenedor real en
  bucle de reinicio. Arreglo estructural, no solo documentación:
  `bootstrap.sh` ahora crea un symlink `SCRIPT_DIR/.env -> ZASCARR_ROOT/.env`
  (no versionado, recreado en cada ejecución) para que el descubrimiento
  **por defecto** de Compose ya encuentre el `.env` real sin que nadie
  tenga que acordarse de `--env-file`; `scripts/_comun.sh` lo
  autorrepara en cada uso por si se pierde. Verificado en sandbox:
  `docker compose config` sin `--env-file` resuelve ya la contraseña
  real, no la de fábrica.
- **Ese symlink, a su vez, destapó un bug latente**: en cuanto
  `Settings()` empezó a ver el `.env` real (antes, ejecutándose con cwd
  en el repo, nunca lo encontraba), `pydantic-settings` reventaba con
  `Extra inputs are not permitted` — las variables de infraestructura
  del `.env` (`HOST_LIBRARY_DIR`, `ZASCARR_DATA_DIR`, `APP_LOCALE`, `TZ`)
  no son campos de `Settings`, y su comportamiento por defecto es
  rechazarlas, no ignorarlas. Corregido con `extra="ignore"` en
  `Settings.model_config` (`src/zascarr/config.py`): esas variables las
  consume `docker-compose.yml`, no la app Python.
- **`HOST_DOWNLOADS_DIR`/`HOST_AMULE_INCOMING_DIR` añadían `/downloads`
  y `/aMule/Incoming` a la ruta que daba el usuario**, asumiendo que
  siempre sería una raíz genérica para organizar debajo. Un usuario con
  Transmission/aMule ya apuntando sus descargas reales a esa carpeta (el
  caso normal, no la excepción — así lo reportó un usuario con ~15GB de
  cómics reales sin detectar) se encontraba con una subcarpeta nueva y
  vacía en vez de sus archivos. Ahora se usa la ruta exacta que da el
  usuario, tal cual, para las dos — el importador ya escanea de forma
  recursiva y no necesita subcarpetas concretas.
- **Ese mismo cambio expone un caso normal, no un edge case: si
  descargas y aMule comparten disco (una sola respuesta a la pregunta
  de descargas), el mismo archivo aparece bajo `/media/downloads` y
  `/media/incoming` — dos bind-mounts distintos del mismo inodo — y el
  importador lo escaneaba dos veces por ciclo**; la segunda pasada
  fallaba porque el archivo ya se había movido en la primera
  (`errores=1` confuso en cada ciclo, sin pérdida de datos pero
  ruidoso). La deduplicación existente comparaba rutas resueltas
  (`Path.resolve()`), que no detecta dos bind-mounts distintos del mismo
  disco; ahora compara `(st_dev, st_ino)` (`services/importer.py`).
  Regresión: `tests/test_importer.py::TestScanDedupePorInodo`
  (hard-link real entre dos directorios, sin symlinks, para reproducir
  el bind-mount).

Verificación: contenedor Docker-en-Docker desde cero (Debian 12, sin
Docker/git preinstalados, usuario `pi` con sudo real) — instalación
completa de punta a punta con un `.cbr` puesto directamente en la
carpeta de descargas (sin subcarpeta), confirmado `importer.imported
dest=.../\_Unsorted/... status=unsorted` en los logs del orquestador;
suite completa (257 tests, 20 skips esperados) sin regresiones.

## [1.2.3] — 2026-09-24

### Corregido

- **Reinvocar el instalador (`curl | sudo bash` de nuevo, o `sudo bash
  bootstrap.sh` directo sobre el clon ya existente) nunca traía las
  correcciones publicadas** — el script reutilizaba el clon en disco tal
  cual, sin actualizarlo, así que cualquiera que reintentara tras un fallo
  se quedaba viendo el mismo error ya corregido en GitHub, para siempre.
  Confirmado en vivo por un usuario: tres reintentos seguidos del bug de
  `typing_extensions` (ya corregido en v1.2.2) porque su clon en
  `/opt/zascarr/zascarr` nunca se actualizaba. Ahora el instalador se
  autoactualiza (fetch + merge `--ff-only`, el mismo patrón seguro que
  `scripts/update.sh`) tanto si se reinvoca desde cero como si se
  reejecuta el script ya clonado directamente — si hay una versión nueva,
  se reinicia solo con ella.
- **Esa autoactualización habría fallado en silencio por "dubious
  ownership"**: los `git` de `bootstrap.sh` corren como `root`, pero el
  repo pertenece a `media` (v1.2.0) — git rechaza tocar un repo de otro
  propietario salvo que se autorice explícitamente
  (`git config --global --add safe.directory`), igual que ya resolvían
  `scripts/update.sh`/`rollback.sh`. Corregido en el mismo commit que la
  autoactualización, antes de que llegara a publicarse sin esto.

## [1.2.2] — 2026-09-24

### Corregido

- **El instalador se paraba en "Corriendo migraciones Alembic..." en
  Raspberry Pi OS real** con `error: uninstall-no-record-file — Cannot
  uninstall typing_extensions... installed by debian`. Raspberry Pi OS trae
  paquetes Python instalados vía `apt` (sin fichero `RECORD` de pip); al
  intentar actualizarlos, `pip install -e .` aborta en vez de instalar por
  delante. Corregido con `--ignore-installed` (deuda **M3** en
  `docs/BACKLOG.md`: el parche mínimo es este flag, el cierre de fondo es
  mover la migración a un contenedor efímero en vez de instalar en el
  host).
- El mensaje de error de ese mismo paso, si aun así falla, ahora incluye
  el `cd` al directorio correcto — antes decía "ejecuta a mano" sin más,
  y ejecutarlo desde el directorio equivocado (p.ej. el `$HOME` del
  usuario) daba un segundo error distinto y confuso ("neither setup.py
  nor pyproject.toml found").

## [1.2.1] — 2026-09-24

### Corregido

- **El instalador fallaba en cascada si el shell que lo invocaba tenía un
  `cwd` borrado bajo los pies** (reportado por un usuario en una Raspberry
  Pi real: `cd ~/zascarr` + `rm -rf ~/zascarr` en el mismo terminal —
  exactamente lo que este mismo proyecto recomienda para reintentar una
  instalación fallida). `getcwd()` falla para cualquier proceso que lo
  resuelva en ese estado; reproducido en sandbox: no solo `git clone`
  abortaba (`fatal: Unable to read current working directory`), el propio
  instalador oficial de Docker también fallaba en cada paso (`sh: 0:
  getcwd() failed`). Corregido con un `cd /tmp` al principio del script,
  antes de cualquier otra cosa, para no heredar un `cwd` inválido del
  proceso padre.

## [1.2.0] — 2026-09-24

### Cambiado

- **Rutas de instalación coherentes con el resto de la suite *arr**
  (Sonarr/Radarr/Prowlarr...), a petición de un usuario que ya los tiene
  instalados así. Antes ZascArr vivía en el `HOME` del usuario que ejecutaba
  `sudo`; ahora:
  - **Código** en `ZASCARR_ROOT` (por defecto `/opt/zascarr`).
  - **Datos** de los contenedores (Postgres, Redis, portadas, estado VPN)
    en `ZASCARR_DATA_DIR`, **separados del código** (por defecto
    `/var/lib/zascarr`) — antes vivían mezclados dentro de `ZASCARR_ROOT`.
  - **Propietario** `ZASCARR_USER`/`ZASCARR_GROUP` (por defecto `media`,
    creado como usuario de sistema si no existe), no el usuario personal
    que invocó `sudo`.
  - Las tres son variables de entorno que se pueden fijar antes de instalar
    (`export ZASCARR_ROOT=... && curl ... | sudo -E bash`) para quien
    prefiera otra convención.
  - Verificado que Postgres/Redis no se ven afectados por este cambio: sus
    contenedores arrancan como root y se autocorrigen el propietario de su
    propio directorio de datos, así que el `chown` del host a `media` no
    interfiere. `config/covers` (y la biblioteca del usuario) siguen fijos
    en `uid 1000`: los escribe el contenedor de ZascArr, que corre como ese
    usuario sin privilegios para autocorregirse — restricción técnica, no
    parte de la convención `media`.

## [1.1.1] — 2026-09-24

### Corregido

- **El instalador de un solo comando rompía las 3 preguntas en instalación
  real** (reportado por un usuario en una Raspberry Pi limpia, reproducido
  en sandbox antes de corregir). Tras `curl -fsSL .../bootstrap.sh | sudo
  bash`, el proceso hace `exec` hacia el script ya clonado para continuar —
  pero heredaba el `stdin` original, que todavía podía tener restos sin
  consumir del propio código fuente del script (bash lee el pipe de curl
  por bloques). El primer `read` (la pregunta del idioma) se tragaba esos
  restos como si fueran la respuesta del usuario — en el caso real, un
  comentario del propio `bootstrap.sh` — y el `sed` posterior reventaba con
  `unknown option to 's'`. Corregido reconectando `stdin` a `/dev/tty`
  antes de relanzarse.

## [1.1.0] — 2026-09-24

### Añadido

- **Instalación de un solo comando de verdad**:
  `curl -fsSL .../bootstrap.sh | sudo bash` instala `git` y Docker si
  faltan, crea la carpeta de trabajo en el `HOME` del usuario real (no en
  `/root`), clona el repo y continúa con la configuración habitual — antes
  eran 3 pasos manuales (instalar Docker, `git clone`, `bootstrap.sh`), y
  el usuario tenía que teclear `git clone` sin que nadie le explicara qué
  es `git`.

### Corregido

- **`bootstrap.sh` fallaba en toda instalación real desde cero** en el
  paso de migraciones: la comprobación `python3 -c "import alembic"` daba
  siempre positivo (aunque `pip install` nunca se hubiera ejecutado) porque
  el cwd en ese punto es la raíz del repo, que tiene su propia carpeta
  `alembic/` (las migraciones) — Python la confundía con el paquete
  instalado. Corregido a `command -v alembic`. Encontrado y verificado
  ejecutando `bootstrap.sh` de verdad por primera vez, no solo el camino
  vía contenedor que ya se había probado en la 1.0.0.

### Cambiado

- **Renombrada toda la infraestructura de `tebeoteca` a `zascarr`**
  (proyecto Docker Compose, contenedores, red, base de datos, variable
  `TEBEOTECA_ROOT` → `ZASCARR_ROOT`): resto del nombre original del
  proyecto ("Tebeoteca Digital", anterior a SecuenciArr y a ZascArr) que
  sobrevivió a los dos renames previos sin que nadie lo tocara. Se hace
  ahora, el mismo día del primer release, porque no hay instalaciones
  reales todavía — después habría sido un cambio incompatible con
  `update.sh`.

## [1.0.0] — 2026-09-24

Primera release estable. Backend e interfaz web funcionales y verificados
end-to-end contra Docker + PostgreSQL reales (no solo contra la suite
unitaria con `FakeSession`) — ver `docs/TESTING_E2E.md` y
`docs/TESTING_NFR_Zascarr.md` para el runbook completo, y `docs/BACKLOG.md`
para el detalle de cada hallazgo y su corrección.

### Añadido

- **Instalador de un solo comando** (`bootstrap.sh`): 3 preguntas, sin
  terminal ni JSON para el usuario final; errores mapeados a causa y acción
  en español llano.
- **Importador automático**: organiza `/downloads` con matcher fuzzy
  (`pg_trgm`) y deduplicación por SHA256; nunca borra el original hasta
  verificar la copia (A3).
- **Enriquecimiento multi-fuente**: Comic Vine (grapa americana/británica),
  AniList (manga/manhwa/manhua), Tebeosfera (tebeo español/franco-belga),
  con caché negativa y rate limits corteses.
- **Biblioteca web** con filtros por tradición, editorial, personaje y saga;
  portadas en cascada (CBZ → URL externa cacheada → placeholder), **sin
  hotlinking**.
- **Ficha de serie con huecos** (`missing`) y **bandeja de pendientes**
  (clasificación manual con un clic).
- **Wishlist + orquestador**: búsqueda en cascada (Prowlarr → foro
  opcional), descarga vía Transmission/aMule, cierre automático del círculo
  "descargado → en tu biblioteca", con cooldown y reintento de candidato.
- **Dashboard de estado** con semáforos en español sobre `/api/health`.
- **Blindaje legal**: wizard de aceptación (`/ui/legal`) que custodia solo
  las acciones de riesgo (búsqueda/descarga); integraciones P2P
  deshabilitadas por defecto; `LEGAL.md` versionado por hash de contenido.
- **Backup + restore automatizados**: `scripts/backup.sh` (dump atómico
  verificado, con retención) y el ciclo `scripts/update.sh` /
  `scripts/rollback.sh` (referencias de rescate en git, backup obligatorio
  antes de cada actualización, `dropdb --force` + `ON_ERROR_STOP=1` en el
  rollback, verificación de esquema tras restaurar).

### Corregido (release-blocking, encontrado y cerrado el 2026-09-24)

Los cuatro hallazgos siguientes se encontraron en la primera ejecución real
de `docs/TESTING_E2E.md`/`docs/TESTING_NFR_Zascarr.md` contra Docker y
PostgreSQL reales — ninguno era visible en la suite unitaria porque ninguno
tiene cobertura de integración contra Docker/Postgres reales:

- **El `Dockerfile` no compilaba nunca**: el stage `builder` ejecutaba
  `pip install .` antes de copiar `src/` (layout `src`). Bloqueaba
  cualquier build desde el primer commit del repo.
- **El importador fallaba al 100%** con el `docker-compose.yml` real: dos
  bugs independientes — `safe_move()` no manejaba `EXDEV` entre bind mounts
  distintos con el mismo `st_dev`, y `HOST_DOWNLOADS_DIR`/
  `HOST_AMULE_INCOMING_DIR` estaban montados `:ro` (el importador necesita
  borrar el origen tras copiar, A3).
- **La restauración de cualquier backup fallaba siempre**: `pg_dump` vacía
  `search_path` en el restore, y `f_title_norm()` llamaba a `f_unaccent()`
  sin cualificar el esquema (migración `0009_fix_title_norm_search_path`).
  Verificado con el ciclo destructivo completo `update.sh` → `rollback.sh
  --forzar` con una conexión PostgreSQL concurrente abierta.
- **`GET /api/health` tardaba 60-90s** cuando Transmission/aMule no
  respondían rápido (llamadas secuenciales con timeout de 30s cada una),
  provocando `unhealthy` casi permanente en Docker. Ahora corren en
  paralelo con timeout de 3s.

### Conocido — deuda documentada, no bloqueante para este release

- **Sin autenticación (Épica A6, P1, pendiente).** ZascArr no tiene login ni
  contraseña. El modo por defecto (`127.0.0.1` únicamente, sin publicar en
  la LAN) es seguro sin ella, pero **cualquier despliegue accesible desde
  fuera de la Pi necesita un reverse proxy con su propia autenticación**
  delante — ver [`SECURITY.md`](SECURITY.md).
- Sin ejecutar por tiempo/recursos en esta pasada: carga sintética a escala,
  20 ciclos de restart, concurrencia/doble-procesamiento real, abuso con
  peticiones simultáneas, escaneo de dependencias/imagen (`trivy`/
  `pip-audit`), y portabilidad ARM64 explícita (validado en x86_64; el
  target de producción es Raspberry Pi 4/5, sin probar en este release).
  Detalle completo en `docs/BACKLOG.md`.
- 10 historias P1/P2 abiertas sin afectar al camino principal (desinstalar
  sin restos, escritura de `ComicInfo.xml`, detección de borrados manuales,
  toggle runtime de fuentes, marcar leído/puntuar, listas de lectura,
  completar serie con un botón, colecciones, novedades semanales, webhook
  de aviso) — ver `docs/BACKLOG.md` para el detalle y prioridad de cada una.

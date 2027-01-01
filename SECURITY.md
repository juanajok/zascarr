# Política de seguridad

ZascArr es una herramienta de **un solo operador**, pensada para correr en
tu propia Raspberry Pi. No implementa usuarios ni roles — un único par de
credenciales para toda la instalación, sin más ambición que esa (Épica
**A6**, hecha).

## Postura por defecto

- **Sin contraseña de fábrica** (`auth_mode="none"`): el aislamiento por
  defecto sigue siendo no exponer el puerto, igual que antes de A6 — activar
  una contraseña es una decisión tuya desde `/ui/ajustes` → Seguridad, nunca
  algo que la instalación te obligue a configurar de entrada.
- El contenedor solo publica `127.0.0.1:8000` en el host por defecto
  (`ZASCARR_BIND_ADDRESS` en el `.env`, ver abajo). Sin acción explícita tuya,
  ZascArr **no es alcanzable** desde tu LAN ni desde internet.
- PostgreSQL publica en `127.0.0.1`, nunca en `0.0.0.0`. (Redis ya no forma parte del stack: ADR 0011.)
- Las integraciones P2P (Prowlarr, Transmission, aMule, foro) nacen
  **desactivadas** y piden activación explícita.
- **amuleweb, en loopback o en una red de confianza.** Su protocolo de login exige enviar el MD5 de
  la contraseña por HTTP sin cifrar, y ese hash **equivale a la contraseña**: quien lo capture
  entra en aMule. No es una elección de ZascArr ni se puede cambiar sin romper aMule. Por eso
  `amule_url` apunta por defecto a `http://127.0.0.1:4711`. Si aMule corre en otra máquina,
  mantenlo en una red de confianza (nunca expuesto a internet). ZascArr no escribe el hash en
  los logs.
- **Sin contraseña de base de datos de fábrica.** El instalador genera una aleatoria (sin mostrarla) y la guarda en
  el `.env`; Docker Compose se niega a crear PostgreSQL con una ausente, vacía o de ejemplo, y la aplicación no abre
  ninguna conexión con una conocida. El `.env` es de `root` (modo 600) y el usuario de servicio —compartido con el
  resto de la suite *arr— no puede leerlo ni reemplazarlo, ni cambiar el código que `root` ejecuta. Si ya hay una base
  de datos y se pierde su contraseña, el instalador se detiene sin inventar otra. Contrato, matriz de identidades y
  recuperación: [ADR 0012](docs/adr/0012-credenciales-del-env.md). `sudo bash scripts/credenciales.sh comprobar` lo
  verifica sin mostrar valores.

- **Lector de `.cbr` (`unar`), riesgo aceptado.** Para sacar la portada de un `.cbr` que de verdad es RAR, ZascArr
  lanza `unar`/`lsar` por subproceso: un analizador de ficheros de terceros (C/Objective-C) sobre archivos que pueden
  llegar por P2P, ejecutado como el mismo usuario y en el mismo contenedor que la aplicación (con `DATABASE_URL` en su
  entorno). Debian trixie empaqueta `unar`/`lsar` `1.10.8+ds1-9` y `gnustep-base` `1.31.1-3` (base de la imagen desde
  la #528, 2026-11-09; antes bookworm traía el código de la v1.10.1); riesgo aceptado el 2026-11-07 y actualizado al cambiar
  la base. La base va por **tag mutable**: observado el 2026-11-09 (amd64) `python@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535`
  (`python:3.11-slim-trixie`, Python 3.11.18); **arm64 no verificado**. No hay análisis del código ni de RAR hostiles reales más allá de las pruebas
  de la CI. Mitigaciones: subproceso sin shell, grupo propio, tiempo, memoria, salida y bytes escritos acotados, un
  lector a la vez, extracción por índice verificada, `no-new-privileges` y un tope de procesos en el compose, sin los
  ejecutables de GNUstep en la imagen, y sin los ejecutables de herramienta de trixie que el runtime no usa
  (`dpkg-dev` salvo `dpkg-architecture` —GNUstep lo invoca en runtime—, `gnutls-bin`, `make`, `patch`, `binutils`,
  `graphviz` y utilidades de `perl`; se conservan `perl-base`/`libdpkg-perl`, que `dpkg-architecture` necesita). El
  `.dockerignore` deja fuera `.env`/`.env.*` (salvo `.env.example`), `.git`, cachés y scratch: probado con un `.env`
  centinela que no llega a la imagen. La CI exige `unar`/`lsar` 1.10.8 y el flag en la suite (runner fijado a
  `ubuntu-26.04`; si cambiara, el gate falla alto) y en la imagen, y un presupuesto de 750 MiB. La limpieza de
  ejecutables va en una **capa posterior**: **no reduce los bytes de la imagen** (medido 721.109.591 B antes /
  721.174.975 B después, ≈687,8 MiB), pero sí el sistema de ficheros en ejecución (~11 MB en `/usr`); el
  `.dockerignore` evita `.git`/scratch en el contexto (y en CI que `.git`, ≈51 MB, entre en la imagen). Se apaga sin
  reconstruir con `LECTOR_RAR_ENABLED=false` en el `.env`. El PO aceptó este riesgo por escrito:
  [ADR 0015](docs/adr/0015-lector-de-rar-con-unar.md).

- **Cambiar cómo se entra exige la contraseña actual.** Cambiar la contraseña, el usuario, el modo de acceso o la
  dirección pública en Ajustes pide «Tu contraseña actual», aunque ya hayas entrado: una sesión robada no basta para
  quedarse con la instalación. Tras 5 fallos en 15 minutos esa comprobación se bloquea 30 minutos (entrar por la pantalla
  de acceso sigue funcionando). Si olvidas la contraseña, se restablece con el instalador, **lo que exige poder ejecutar
  la herramienta en el equipo** (`docker compose run … zascarr`).

## Si quieres acceder desde fuera de la Pi

**La vía recomendada es el instalador** (A11): vuelve a ejecutar `bootstrap.sh`
y, en la pregunta «¿Quieres usarlo desde otros dispositivos?», elige «mi red
local» o «detrás de un proxy». Te pide la contraseña **antes** de abrir el
puerto —se fija después de migrar y antes de levantar la aplicación— y, si no
la consigue, **no abre nada**. Si ZascArr ya estaba instalado (abierto a la red o detrás de un proxy), el instalador
lo **para** hasta comprobarlo, y lo **recrea** al final para que una contraseña nueva
valga de inmediato. Detalle de la decisión en
[`docs/adr/0004-exposicion-de-red.md`](docs/adr/0004-exposicion-de-red.md) y
[`docs/design/benchmark-A11-exposicion.md`](docs/design/benchmark-A11-exposicion.md).

- **Mi red local** pone `ZASCARR_BIND_ADDRESS=0.0.0.0` en el `.env`: se publica el
  puerto de la **aplicación**; PostgreSQL sigue en `127.0.0.1` siempre.
  **No reenvíes el puerto 8000 en tu router hacia internet**: el instalador no
  puede comprobarlo.
- **Proxy inverso** deja el puerto en localhost (lo expuesto es el proxy), guarda
  `BASE_URL=https://…` y te enseña un ejemplo de Caddy. El proxy y el HTTPS los
  pones tú.
- Si se abre y **no hay contraseña** (por ejemplo, la quitas luego desde Ajustes),
  `/api/health` y `/estado` te lo avisan.

También puedes hacerlo a mano. Activa una contraseña en `/ui/ajustes` →
Seguridad antes de publicar el puerto 8000 en tu LAN o en internet — "Solo
contraseña" o "Usuario y contraseña", a elegir. La contraseña se guarda como hash PBKDF2-SHA256
(nunca en claro) y protege tanto la interfaz web (cookie de sesión, 30
días) como la API (HTTP Basic Auth, para `curl`/scripts). `/api/health`
queda exenta a propósito, para que un healthcheck de Docker o de
monitorización externa no necesite credenciales.

Sigue siendo buena práctica poner un reverse proxy (Caddy, nginx, Traefik)
delante si expones ZascArr fuera de tu LAN — TLS de verdad es su trabajo,
no el de esta contraseña —, pero ya no es la ÚNICA capa: sin activar nada
aquí, cualquiera con la URL puede leer tu biblioteca, activar integraciones
de descarga y disparar búsquedas.

**Condición para el proxy inverso:** ZascArr rechaza las peticiones que
cambian estado (`POST`/`PUT`/`PATCH`/`DELETE`) cuyo `Origin`/`Referer` no
coincida con su propio `Host` ni con `base_url` — es la defensa CSRF, porque
con `auth_mode="none"` no hay cookie que valga. Un proxy que **no conserve
`Host`** (nginx lo cambia por defecto) hace que `Origin` sea tu dominio
público y `Host` el interno, y sin nada más recibirías **403 en todos los
POST**, incluido el de Ajustes. Define `BASE_URL` en el `.env` (o en
Ajustes) con tu dominio público — es una de las vías pensadas para recuperar
el acceso sin depender de la interfaz. El 403 explica en español el origen
recibido y esta misma salida.

**Si entras por el nombre del equipo** (`raspberrypi.local`, `pi`, …) con
`auth_mode="none"`, añádelo a `ALLOWED_HOSTS` (lista separada por comas en el
`.env`): con la contraseña desactivada el middleware valida el `Host` en
**todas** las peticiones — también los `GET` —, porque un DNS rebinding
permitiría *leer* tu biblioteca o tus ajustes, no solo escribirlos. Se aceptan
siempre `localhost`, cualquier IP literal (IPv4 o IPv6) y el host de
`base_url`.

**Proxy con TLS que sí conserva `Host`:** si tu Caddy/nginx termina el TLS y
reenvía a ZascArr por HTTP interno, el navegador manda `Sec-Fetch-Site:
same-origin` (una cabecera que calcula el navegador y una página no puede
falsificar) y el middleware la acepta como señal positiva, así que no hace
falta `BASE_URL` para ese caso. Con `auth_mode="none"` la comprobación de
`Host` sigue aplicándose de todos modos — en un rebinding el navegador también
manda `same-origin`.

**Retraso progresivo:** los intentos fallidos de contraseña se castigan con un
retraso creciente (con tope de 8 s). El retraso **no bloquea por sí mismo** —
una credencial correcta entra tras la espera —, pero **no es una promesa de
disponibilidad**: quien mantenga ocupadas las tres plazas de intento en vuelo
puede dejar los **nuevos inicios de sesión en `429`** de forma sostenida. Quien
ya tiene la sesión abierta o Basic en caché no se ve afectado. Si eso ocurre, la
salida es **cortar el ataque en el cortafuegos o el proxy**, no esperar. El
contador es de la **cuenta**, no de la IP de origen (OWASP): rotar direcciones
no lo esquiva, y los intentos se **serializan** con un candado para que una
ráfaga en paralelo no lo salte. Requiere además una **contraseña de al menos 12
caracteres** (15 recomendado sin segundo factor): sin eso, el retraso no basta.

## Deuda de seguridad conocida (A6)

- **La cookie viaja sin `Secure`, decidido a propósito.** Con `secure=True` el navegador no enviaría la cookie por HTTP plano y el login en la LAN dejaría de funcionar, así que sin TLS activado rompería el caso de uso principal. Es la decisión correcta hoy, pero es deuda deliberada: cuando ZascArr viva tras un reverse proxy con TLS de verdad, ese flag debería activarse (o hacerse condicional a `base_url` empezando por `https://`). Entra de oficio con la futura historia de reverse proxy.
- **Aceptación de cobertura incompleta con `auth_mode="none"`:** el registro guarda `auth_mode`, pero sin contraseña cualquier usuario con acceso local/LAN puede aceptar los N ilegibles; si la instalación se expone, se recomienda activar contraseña.

## Reportar una vulnerabilidad

Abre un [security advisory privado](https://github.com/juanajok/zascarr/security/advisories/new)
en GitHub, o escribe a **juanajok@gmail.com**. No abras un issue público
para vulnerabilidades sin parchear.

Al reportar, incluye: versión afectada, pasos para reproducir, y el
impacto que ves (qué se puede leer, modificar o ejecutar).

## Qué SÍ está cubierto por diseño

- **Mass assignment**: todos los endpoints de escritura usan esquemas
  Pydantic con `extra="forbid"` — un campo no declarado en el body se
  rechaza con `422`, nunca se cuela al ORM.
- **Sin hotlinking**: las portadas siempre se sirven desde caché local o
  extracción del propio CBZ, nunca `src` externo directo.
- **XSS**: las plantillas Jinja2 escapan por defecto; `|safe` solo se usa
  para el Markdown del propio `LEGAL.md`, ya controlado.
- **CORS**: sin middleware CORS — UI y API viven en el mismo origen, cero
  peticiones cross-origin legítimas.
- **La sesión se cierra al cambiar las credenciales.** La cookie lleva, firmado,
  un `auth_session_version` que sube al cambiar la contraseña, el usuario o el
  modo de autenticación: las cookies emitidas antes dejan de valer y hay que
  volver a entrar. El rehasheo por subida de iteraciones **no** sube la versión
  (no debe cerrar sesiones a quien ya está dentro). Las cookies del formato
  anterior (sin versión) caducan al actualizar — un único inicio de sesión.
- **CSRF / Origen / Host**: las peticiones que cambian estado se rechazan con
  `403` si `Sec-Fetch-Site: cross-site`, si `Origin: null`, o si `Origin`/
  `Referer` no coinciden (esquema+host+puerto normalizados) con el `Host` de la
  petición ni con `base_url`. En `/ui/*` se bloquea además cuando no hay ni
  `Origin` ni `Referer` (un navegador siempre manda `Origin` en un POST); en
  `/api/*` se permite su ausencia, para scripts con `curl`/Basic. `Sec-Fetch-Site:
  same-origin` se acepta como señal positiva (cubre el proxy con TLS). Con
  `auth_mode="none"` se valida el `Host` en **todos** los métodos — un rebinding
  permite leer, no solo escribir — aceptando `localhost`, IP literal, el host de
  `base_url` y los nombres de `ALLOWED_HOSTS`.
- **Fuerza bruta**: los fallos de contraseña se castigan con un **retraso
  progresivo por cuenta** (con tope de 8 s) y los intentos se **serializan**
  para que una ráfaga en paralelo no lo salte. El retraso no bloquea por sí
  mismo, pero mantener ocupadas las plazas en vuelo puede dejar nuevos inicios
  de sesión en `429` (ver «Retraso progresivo» arriba: se corta en el
  cortafuegos/proxy). Un **tope de cola** responde `429` con `Retry-After` en
  vez de encolar sin límite (esos rechazos no cuentan como fallo), y una **caché
  de aciertos de Basic** con TTL corto y tamaño acotado se vacía al cambiar la
  contraseña. Se exige además una **longitud mínima de 12 caracteres**.
- **Backups**: `scripts/backup.sh` verifica cada dump (`gzip -t`) antes de
  darlo por bueno; un backup corrupto nunca se presenta como válido.
- **`ComicInfo.xml` de terceros (ETQ2, #538)**: se lee con `ElementTree` sin
  entidades externas, el XML está acotado a **1 MiB** y los campos `<Tags>`/
  `<Genre>` a **32 KiB**, **200 valores por campo**, **400 en total** y **64
  caracteres por valor**. Lo que excede se ignora con aviso en el informe de
  importación y nunca aborta el ciclo; no se escribe ni un byte del CBZ.

## «Hacer una copia ahora» (BL-OPS1, ADR 0021)

Es opcional y **no está activado por defecto**: lo instala quien opera el equipo con `sudo bash scripts/instalar_ops.sh`. Sin
él, Estado dice «No activado en este equipo» y no hay botón.

- **Qué puede hacer la app:** pedir **una** acción, `copia`, a un auxiliar del host que solo ordena a systemd iniciar
  `zascarr-backup.service`. No recibe rutas, argumentos ni scripts; el contenedor **no** tiene `docker.sock`, privilegios ni más
  que un volumen `ops` de solo lectura.
- **Canal:** socket Unix `root:<grupo del usuario de servicio>` `0660`, un proceso por conexión, petición de una línea de ≤ 512 B
  firmada con HMAC-SHA256 (clave de 32 bytes en `ops.key`, `0440`, creada por el instalador y nunca impresa). Caducidad de ±120 s,
  `id` de un solo uso, 300 s entre copias y 6 al día, y un único cerrojo de operaciones compartido con `update.sh`, `rollback.sh` y
  las restauraciones. La respuesta es un código de lista cerrada, nunca texto libre.
- **Grupo de las claves:** por defecto es el de la biblioteca (`PGID`), que suele compartirse con otros servicios del equipo.
  `sudo bash scripts/separar_grupo_ops.sh` pasa las claves y los sockets de copia y actualización a `zascarr-ops`, sin miembros, y
  crea claves nuevas.
- **Quién puede pedirla:** `POST /ui/copias/pedir` solo existe bajo `/ui` (nada en `/api/*`), con el mismo Origen/Sesión que el
  resto. **Sin contraseña en ZascArr, cualquiera que pueda abrir ZascArr puede pedir una copia**; una copia solo ocupa disco.
  Quien tenga el grupo del socket puede agotar el límite diario o saturar el socket: solo afecta a la disponibilidad de esta
  función; la copia nocturna sigue.
- **Límites conocidos:** root con acceso a systemd sigue siendo root. `CapabilityBoundingSet=` vacío y el endurecimiento de la
  unidad no se han comprobado en una Pi (hay que pasar `systemd-analyze security zascarr-ops@.service`). Si el contador diario
  queda ilegible, el auxiliar falla cerrado y nunca lo reinicia: el operador borra `/run/zascarr-ops/aceptadas` como root.
- **Registro:** el auxiliar escribe una línea por conexión (`accion`, `id`, `uid`, `resultado`, `codigo`, `ms`); nunca la clave,
  la firma, el cuerpo ni rutas.

## Restaurar una copia (BL-OPS2, ADR 0023)

Restaurar exige que la contraseña esté activada. La app muestra el botón solo para copias verificadas de la misma revisión,
pide la contraseña actual (reautenticación compartida con Ajustes) y una confirmación explícita. La petición va firmada al
auxiliar del host; la app **no** recibe Docker ni root y nunca sube un archivo.

- **Qué se conserva:** credenciales, `secret_key`, `base_url`, `auth_session_version+1`, `*_enabled`, webhook y
  `fuentes_heredadas` vigentes; las claves de integración vienen de la copia. Se relee y se compara antes de arrancar.
- **Copias = secretos:** un `.sql.gz` contiene hashes, `secret_key` y claves; quien lo obtenga puede falsificar cookies de esa
  versión. Restaurar conserva la `secret_key` vigente y cierra las sesiones anteriores.
- **Límites:** una restauración cada 30 min, 3/24 h y bloqueo de prueba durante 30 min desde el quinto fallo (5 en 15 min). Durante
  una operación no se ofrece otra. La recuperación usa la copia previa verificada; el diario no lleva rutas.
- **Cambio por renombrado:** la copia se carga en `<DB>_restaurando` con la app sirviendo y solo se cambia por `ALTER DATABASE … RENAME`
  cuando la base nueva, con la seguridad vigente reaplicada, ha pasado las comprobaciones; la vuelta atrás también es por renombrado y
  `_previa` no se borra hasta que el arranque responde. El estado por fases (`ops-restaurar.json`) y el aviso de `/login` no llevan
  secretos ni fechas. `_fallida`/`_previa` sobrantes no se borran solas (pueden ser la única copia) y bloquean la siguiente restauración.
- **Pendiente:** systemd real, restauración de punta a punta en la Pi y prueba C-10 con PostgreSQL real. **No desplegado.**

## Descargar un tebeo al dispositivo (BL-LEC11, #1588)

- **Quién puede:** quien entra en ZascArr. No hay enlaces públicos ni firmados. Con `AUTH_MODE=none`, cualquiera que
  llegue a la interfaz puede llevarse archivos completos, también los PDF, EPUB y CBR que el lector no abre.
- **Qué se entrega:** solo archivos de la base de datos vinculados a un número; la petición nunca lleva una ruta. El
  archivo se abre una vez, se comprueba que es normal y que no es un enlace simbólico, y se entrega ese mismo archivo
  abierto: cambiar lo que hay en su ruta no cambia lo que sale.
- **Límites:** una carpeta intermedia sí puede ser un enlace simbólico, igual que en el lector; aprovecharlo exige
  escribir en la biblioteca. Si otro programa modifica el archivo por dentro mientras se descarga, solo se detecta si
  se acorta: entonces la descarga se corta.

## Registros de acceso (#361)

El registro de acceso de uvicorn **no incluye la query** de las peticiones (`?clave=…&cursor=…&ref=…&q=…`): `zascarr.utils.log_acceso` deja método, ruta y estado, y sustituye lo demás por `?…`. En ZascArr la query puede llevar el nombre de una carpeta, un cursor que decodifica a un nombre de archivo, una referencia firmada al resultado (válida hasta 24 h desde que se firmó la vinculación) o lo que se busca. Tampoco se registra la query de una petición de `Upgrade` a WebSocket (la imagen arranca con `--ws none`, y la aplicación no tiene rutas WebSocket). Si una versión futura de uvicorn cambiara el formato del registro, el filtro **falla cerrado**: pierde esa línea en lugar de dejar pasar la query. Los registros de los contenedores rotan (`json-file`, 10 MB × 3 ficheros, 30 MB **nominales** por contenedor en disco; no es un límite global ni una medición); la rotación se aplica al recrear los contenedores (`update.sh` lo hace), y las líneas ya copiadas de `docker logs` antes siguen donde se copiaron.

**Límites:** la protección alcanza solo a ese registro. No acredita que otros registros, excepciones o el proxy inverso estén saneados. **Nota para quien opera el proxy:** si el proxy inverso registra la URI con su query, debe configurarse también para no hacerlo; ZascArr no puede comprobarlo desde dentro. (Pista: Caddy no registra el acceso salvo que se active la directiva `log`; si se activa, el codificador `filter` permite quitar la query.)

**Fuera de alcance de esta protección (historia aparte):** los registros estructurados de la aplicación (`structlog`) que escriben rutas de la biblioteca o mensajes de excepción, y las trazas de error 5xx cuyo mensaje puede llevar rutas.

- **Archivos compartidos por los programas de descargas (#488).** ZascArr no reescribe ni convierte un archivo
  mientras pueda estar compartido por Transmission o aMule: la vista previa y la escritura de ComicInfo consultan un
  único guardián (`services/compartidos.py`). Las carpetas que comparten esos programas se declaran en Ajustes
  («Archivos compartidos»). Sin carpetas declaradas y sin clientes encendidos, o si un cliente falla, una ruta no se
  puede traducir o aMule no expone sus compartidos, el guardián responde «no se sabe»: ZascArr **avisa y no escribe
  sin una confirmación explícita**; con ella sí puede escribir (el riesgo para la siembra es de la persona). En el
  comando de etiquetado la confirmación es `--forzar`. No usa el socket de Docker, ni root, ni modifica torrents o la
  configuración de los clientes.

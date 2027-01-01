# Especificación BL-INST1 — Instalar y reinstalar ZascArr sin terminal

> **Estado:** **aprobada por el PO el 2026-12-09** con las propuestas D1–D9 tal como están (§11).
> **Enmienda del 2026-12-09** (revisión de Confiraspa, antes de la primera prueba): R0 (orden de la fase
> de comprobación), R3 (valor guardado vacío y la clave de aMule) y R6 (nunca `fetch` ni `merge`). No
> cambia ninguna decisión: precisa cómo se cumplen R3, R6 y R8. La autoactualización va antes de la fase
> (R0), para no preguntar dos veces.
> **Base:** `main` en `d99647f6`. **Origen:** integración con Confiraspa (el aprovisionador de la Pi),
> revisada el 2026-12-09; sus ocho requisitos están en §9 con su respuesta.
> **Principio:** sin terminal no se adivina nada y nada se cambia en silencio. Lo que no se sabe o choca
> con lo instalado, se para **antes de tocar el disco**, con un código de salida propio.

## 1. Problema

`bootstrap.sh` está pensado para una persona delante de una terminal. Si lo llama otro instalador sin
terminal, hoy pasa esto:

| # | Qué pasa hoy sin terminal | Dónde | Consecuencia |
|---|---|---|---|
| P1 | Biblioteca, descargas e idioma toman el valor por defecto (`/media/library`, `/media/data`, `es`). No se pueden dar por entorno. | `bootstrap.sh:334-341` | Una instalación nueva apunta a carpetas que nadie eligió y **las crea** (`Comics/`, `Manga/`…) en el disco del sistema (`:481-488`). |
| P2 | En una **reejecución**, las rutas del `.env` previo no se leen y se **sobrescriben** con los valores por defecto. El usuario sí se conserva (`USUARIO_ANTERIOR`, `:351`). | `:334-341` | Tras un `curl \| sudo bash` sin terminal, ZascArr deja de ver la tebeoteca y las descargas. También es un fallo latente para personas. |
| P3 | El instalador se actualiza solo a `main` antes de seguir, también desde un checkout fijado en un tag o un SHA (el `merge --ff-only` mueve el `HEAD` separado). | `:140-150`, `:242-258` | Quien fija una versión no la obtiene, y nadie se lo dice. |
| P4 | Todos los fallos salen con `exit 1`. El 20 de las credenciales es un código **interno** (`asegurar_credenciales`) que acaba en `die` → `1`. | `die()` en `:37`, `:316-325` | Quien llama no puede distinguir una ruta solapada de un fallo de Docker. |
| P5 | No hay forma de saber qué haría sin hacerlo. | — | Un `--dry-run` del que llama solo puede decir «se ejecutaría el instalador». |

Lo que **ya** funciona sin terminal y no se toca: el solapamiento se interpreta como «no» y para
(`scripts/_rutas.sh:211-215`); la exposición se mantiene como estaba y no se abre sin contraseña
(`scripts/_exposicion.sh::asegurar_contrasena_de_acceso`); Docker no se reinstala si `docker compose` ya
existe (`instalar_docker_si_falta`).

## 2. Alcance

- **Dentro:**
  - Respuestas por entorno para las cuatro preguntas (D1).
  - Modo no interactivo explícito (D2).
  - Choque entre el entorno y el `.env`: parar, salvo petición explícita (D3).
  - Fijar el commit (`ZASCARR_REF`) sin autoactualización (D4).
  - Códigos de salida documentados (D5).
  - Modo de solo comprobación (D6).
- **Fuera:**
  - **Abrir a la red sin terminal** (D7): pasa a **BL-INST2**, con pasada de SecOps. Aquí queda su
    contrato propuesto (§8), para que no se invente otro.
  - Cambios en `instalar_backup.sh`, `instalar_ops.sh` y OPS4 (D8): su contrato actual basta; está en §7.
  - Cambiar cómo se instala Docker (D9).
  - `update.sh` desde un `HEAD` separado (pregunta abierta, §10).
  - Cualquier cambio en Confiraspa.

## 3. Interfaz

### 3.1 Opciones

| Opción | Variable equivalente | Efecto |
|---|---|---|
| `--no-interactivo` | `ZASCARR_NO_INTERACTIVO=1` | Nunca lee de la entrada, aunque haya terminal (R2). |
| `--cambiar-configuracion` | `ZASCARR_CAMBIAR_CONFIGURACION=1` | Permite que el entorno cambie un valor que ya está en el `.env` (R3). |
| `--comprobar` | — | Solo comprueba y enseña el plan; no escribe nada (R6). |

Hay opción **y** variable porque `sudo` no siempre deja pasar el entorno (mismo motivo que
`update.sh --rama`). Una variable vale `1` para activarse; cualquier otro valor la deja apagada. Una
opción desconocida sale con `2` antes de hacer nada. Las opciones sobreviven al relanzamiento (`"$@"`).

### 3.2 Variables de respuesta

| Variable | Pregunta (hoy) | Clave del `.env` | Validación |
|---|---|---|---|
| `ZASCARR_LIBRARY_DIR` | «¿Dónde están tus tebeos ya organizados?» (`:334`) | `HOST_LIBRARY_DIR` | Ruta absoluta, sin salto de línea. |
| `ZASCARR_DOWNLOADS_DIR` | «¿Dónde caen tus descargas ya completadas?» (`:337`) | `HOST_DOWNLOADS_DIR` (y `HOST_AMULE_INCOMING_DIR`, que hoy es la misma) | Ídem. |
| `ZASCARR_LOCALE` | «¿Idioma de la interfaz?» (`:340`) | `APP_LOCALE` | `es` o `en`. |
| `ZASCARR_USER` | «¿Usuario de servicio del sistema?» (`:355`) | `ZASCARR_USER` | La de hoy (`^[a-z_][a-z0-9_-]*$`). |
| `ZASCARR_GROUP` | (no se pregunta, se deduce) | `ZASCARR_GROUP` | Ídem. |
| `ZASCARR_REF` | — | — (no se guarda) | SHA completo de 40 caracteres hexadecimales. |

Las cinco primeras ya se llamaban así o las pidió Confiraspa; son del instalador, no de la app, y no van
a `config.py`. `ZASCARR_ROOT` y `ZASCARR_DATA_DIR` siguen como hoy.

## 4. Reglas

- **R0. Orden: primero se comprueba, después se toca.** Hoy las preguntas (`:334`) llegan **después** de
  instalar requisitos y Docker (`:281-282`), crear `ZASCARR_ROOT` (`:289`), `proteger_configuracion`
  (`:295`), copiar `.env.example` (`:303`) y `asegurar_credenciales` (`:313`). Con ese orden, una salida 30
  dejaría un `.env` nuevo con contraseña. Por eso se crea una **fase de comprobación** que va justo
  después de cargar los `scripts/_*.sh`, comprobar que se es root y la autoactualización (`:242`), y
  **antes** de todo lo anterior. La autoactualización va delante porque relanza el instalador con el
  código nuevo: si fuera detrás, la persona respondería dos veces y la comprobación la haría el código
  viejo. Solo mueve el checkout (no toca el `.env`, la colección ni Docker), y con `ZASCARR_REF` o
  `--comprobar` no se ejecuta (R5, R6). Esa fase:
  - lee el `.env` (`${ZASCARR_ROOT}/.env`) **solo para leer**; si no existe, cuenta como vacío;
  - resuelve R1 (incluidas las preguntas con terminal, que salen igual y en el mismo orden, pero ahora
    antes de instalar Docker), R3, R4, R5 y el solapamiento (33/34);
  - no escribe nada: ni `.env`, ni carpetas, ni usuarios, ni Git, ni Docker.

  Lo que tiene efecto se queda donde está y usa lo ya resuelto: `asegurar_usuario_servicio`, los
  `set_env_var`, la pregunta de la red (A11) y lo demás. **Excepción, el camino sin clon**
  (`curl | sudo bash`): el código de la fase vive en el repositorio, así que antes de clonar solo se
  comprueban las opciones (2) y el formato de `ZASCARR_REF` (31). Después se instalan Git, los requisitos
  y Docker, se clona y se relanza: la fase corre entonces como en un clon. Quien clona por su cuenta
  (Confiraspa) no pasa por ese camino.
- **R1. De dónde sale cada respuesta.** Para cada variable de §3.2 menos `ZASCARR_REF`, gana la primera
  que exista y no esté vacía:
  1. la variable de entorno (sujeta a R3 si ya hay `.env`);
  2. con terminal y sin modo no interactivo, lo que escriba la persona, a la que se le ofrece entre
     corchetes el valor del `.env` previo o, si no lo hay, el de hoy;
  3. sin terminal o en modo no interactivo, el valor del `.env` previo;
  4. si no hay ninguno: el idioma toma `es`; usuario y grupo, `media` y lo que se deduce hoy; una
     **ruta** que falte hace salir con **30** (R4).

  Si la respuesta viene del entorno, no se pregunta por ella, tampoco con terminal.
- **R2. Modo no interactivo.** Se activa con `--no-interactivo`/`ZASCARR_NO_INTERACTIVO=1`, o **solo**
  porque no haya terminal. En los dos casos se aplica lo mismo: no se lee la entrada y nunca se usa un
  valor por defecto para una ruta. La opción existe para que quien llama lo declare y no dependa de cómo
  se lance el proceso.
  Consecuencia: **las respuestas ya no se pueden pasar por una tubería** (`printf … | bootstrap.sh`). Hoy
  funciona a medias (una confirmación de solapamiento se traga la línea siguiente). A partir de ahora van
  por entorno; los escenarios de `tests/escenarios/` que lo hacían pasan a variables.
- **R3. Choque con lo instalado.** Si ya hay `.env` y una variable de entorno trae un valor **distinto**
  del guardado en él, el instalador sale con **32** antes de escribir nada y nombra la variable y los dos
  valores. Con `--cambiar-configuracion`, el entorno manda y se avisa del cambio. Si coinciden, no se hace
  nada distinto de hoy. Antes de comparar se quita la `/` final de las rutas. No se resuelven enlaces: el
  texto guardado es el que se monta en Compose. Lo que escribe una persona en la terminal es un cambio
  normal, como hoy.
  - Un valor guardado **vacío** (como deja `.env.example`) o ausente **no choca**: el entorno lo rellena.
  - `ZASCARR_DOWNLOADS_DIR` alimenta **dos** claves, `HOST_DOWNLOADS_DIR` y `HOST_AMULE_INCOMING_DIR`: para
    cada una que no esté vacía, choca si el valor que **recibiría** (según la regla de aMule de abajo) es
    distinto del guardado. El aviso de 32, y el de
    `--cambiar-configuracion`, nombra cada clave que cambia.
  - Si en el `.env` las dos claves se separaron a mano (son distintas y ninguna está vacía) y la ruta de
    descargas que se resuelve es la de `HOST_DOWNLOADS_DIR`, la de aMule **se conserva**. En cualquier
    otro caso, aMule recibe la misma ruta que las descargas, como hoy.
- **R4. Validación.** Un valor de entorno no válido (§3.2) sale con **31** antes de escribir nada. El
  idioma escrito a mano en la terminal sigue como hoy (aviso y `es`).
- **R5. Versión fijada.** Con `ZASCARR_REF=<sha>`:
  - no hay `fetch` ni `merge` en ninguno de los dos puntos de autoactualización;
  - **con clon previo**, `HEAD` tiene que ser ese SHA; si no lo es, se sale con **35** sin tocar nada. El
    instalador no cambia de versión: eso es de `update.sh`;
  - **sin clon** (`curl | sudo bash`), se clona y se hace `checkout --detach` de ese SHA; si no existe en
    el clon, se sale con **35**;
  - la imagen lleva ese SHA (`ZASCARR_BUILD_SHA`, como hoy), y `/estado` dirá si no es el último de `main`
    (ADR 0025). El instalador no exige que sea ancestro de `main`.

  Sin `ZASCARR_REF`, el instalador sigue `main` como hoy.
- **R6. Solo comprobar (`--comprobar`).** Es la fase de R0 y nada más. Da los mismos códigos: root,
  clon, R5, R1, R3, R4, la contraseña de la base de datos (20, solo lectura; añadido el 2027-01-01 tras la prueba
  con Confiraspa), solapamiento y si las rutas existen. **Nunca hace `fetch` ni `merge`**, con
  `ZASCARR_REF` o sin ella: mover el código ya es escribir en el disco, y el `HEAD` tiene que ser el mismo
  antes y después. Después enseña el plan y sale
  con **0** si una instalación real seguiría adelante. **No** instala paquetes ni Docker (dice si faltan),
  no escribe el `.env`, no crea carpetas, no genera credenciales, no levanta contenedores ni construye
  la imagen. Por eso no puede asegurar que el build, la migración o el arranque vayan a salir bien.
  Exige un clon: sin él, sale con **2**. El plan lleva las líneas de R7 y una línea «Haría: …» por cada
  paso con efecto.
- **R7. Qué se ve.** Las líneas `Biblioteca:`, `Descargas:`, `Idioma:` y `Usuario:` llevan el origen
  entre paréntesis cuando no lo escribió la persona: «(de la instalación anterior)» o «(indicada al
  instalar)». Nunca se muestra una credencial.
- **R8. Garantía A3 intacta.** Ningún camino nuevo borra, mueve ni cambia el propietario de lo que ya
  había. En un clon, las salidas 20 y 30–35 (y la 2) se producen en la fase de R0: **antes** de
  `instalar_requisitos_si_faltan`, `instalar_docker_si_falta`, `mkdir`,
  `proteger_configuracion`, la copia de `.env.example`, `asegurar_credenciales`, `env_escribir` y `docker`.

## 5. Códigos de salida

| Código | Significa | Cuándo |
|---|---|---|
| 0 | Instalado (o, con `--comprobar`, seguiría adelante) | — |
| 1 | Cualquier otro fallo (Docker, build, migración, arranque…), con el mensaje de hoy | sin cambios |
| 2 | Uso incorrecto | opción desconocida; `--comprobar` sin clon |
| 20 | Hay una base de datos y no está su contraseña en el `.env` | el caso de hoy (`:316`); **pasa a ser código de salida** |
| 30 | Falta una ruta obligatoria sin terminal | R1.4 |
| 31 | Valor de entorno no válido | R4 |
| 32 | El entorno choca con el `.env` y no se pidió cambiarlo | R3 |
| 33 | Biblioteca y descargas se solapan y no hay terminal para confirmarlo | hoy sale con 1 |
| 34 | No se pueden comprobar las rutas (enlace roto, sin permiso) | hoy sale con 1 (`ESTADO_RUTAS=2`) |
| 35 | `ZASCARR_REF` no coincide con el checkout o no existe | R5 |

Los códigos de §5 son **contrato**: una prueba los fija, y cambiarlos exige cambiar antes esta
especificación. `die` sigue saliendo con 1; los nuevos usan una función con el código explícito.

## 6. Textos visibles

Una línea por cada clave del `.env` que cambiaría ({CLAVE}: `HOST_LIBRARY_DIR`, `HOST_DOWNLOADS_DIR`,
`HOST_AMULE_INCOMING_DIR`, `APP_LOCALE`, `ZASCARR_USER`, `ZASCARR_GROUP`).

| Caso | Texto |
|---|---|
| 30, biblioteca | «No sé dónde están tus tebeos y no hay terminal para preguntártelo. No he tocado nada. Vuelve a ejecutarlo con terminal o indica la carpeta con ZASCARR_LIBRARY_DIR=/ruta/a/tus/tebeos.» |
| 30, descargas | «No sé dónde caen tus descargas y no hay terminal para preguntártelo. No he tocado nada. Vuelve a ejecutarlo con terminal o indica la carpeta con ZASCARR_DOWNLOADS_DIR=/ruta/a/tus/descargas.» |
| 31, ruta | «La carpeta de {VARIABLE} no es una ruta completa (tiene que empezar por /). No he tocado nada.» |
| 31, idioma | «El idioma de ZASCARR_LOCALE tiene que ser es o en. No he tocado nada.» |
| 31, usuario o grupo | «El valor de {VARIABLE} no es válido. Usa minúsculas, números, «_» o «-». No he tocado nada.» |
| 31, `ZASCARR_REF` | «ZASCARR_REF tiene que ser un commit completo (40 caracteres). Un tag o una rama pueden moverse. No he tocado nada.» |
| 32 | «{VARIABLE} dice {nuevo}, pero tu instalación usa {guardado} en {CLAVE}. No lo cambio sin que me lo pidas: vuelve a ejecutarlo con --cambiar-configuracion si quieres cambiarlo, o quita la variable para conservar lo que hay.» |
| 32, con `--cambiar-configuracion` (aviso) | «Cambio {CLAVE}: {guardado} → {nuevo}, porque lo has pedido.» |
| 33 (se añade a la parada de hoy) | «Sin terminal no te puedo preguntar: revisa ZASCARR_LIBRARY_DIR y ZASCARR_DOWNLOADS_DIR.» |
| 35 | «Tu instalación está en {sha7} y ZASCARR_REF pide {sha7}. No cambio de versión al instalar: para eso está update.sh. No he tocado nada.» |
| R5, información | «No actualizo el código: instalo {sha7}, como pide ZASCARR_REF.» |
| Sin terminal (sustituye a `:187`) | «Sin terminal: uso lo que me indiques al instalar y lo que ya tenías; si falta algo importante, me paro.» |
| R6, cabecera | «Solo compruebo: no voy a cambiar nada.» |

Las rutas y el usuario se muestran porque no son credenciales; el `.env` nunca se vuelca.

## 7. Contrato de lo que se instala aparte (sin cambios en esta historia)

| Script | Qué instala | Sin terminal | Repetible | Destino por variable |
|---|---|---|---|---|
| `scripts/instalar_backup.sh` | Copia diaria de la BD y restauración de comprobación (timers systemd `zascarr-backup` y `zascarr-restore`, `/etc/default/zascarr`) | `--yes` (sin él y sin terminal, sale con 1) | Sí, pero **cada ejecución** hace otra copia y otra restauración de comprobación | `BACKUP_OFFSITE_DIR` (por defecto `/media/Backup/zascarr/postgres`), `BACKUP_OFFSITE_MOUNT` (`/media/Backup`, tiene que estar montado o sale con 1), `BACKUP_DIR`, `RETENTION_DAYS`; `--dry-run` |
| `scripts/instalar_ops.sh` | Auxiliar del botón «Hacer una copia ahora» de Estado (BL-OPS1): socket systemd, clave HMAC propia | `--yes` | Sí | — ; `--dry-run`, `--quitar` |
| `scripts/instalar_actualizacion_ops4.sh` | Auxiliar de «Actualizar» desde la interfaz (OPS4, #443 B). **No habilitado ni desplegado** (§3.2 de `CLAUDE.md`) | — | — | **No se instala desde un aprovisionador**: queda fuera hasta que se habilite |

Recomendación para quien aprovisiona: instalar la copia solo si `systemctl is-enabled zascarr-backup.timer`
no dice `enabled`, para no repetir copias en cada ejecución. `instalar_ops.sh` es opcional (solo hace
falta para el botón de Estado), y `update.sh` refresca los dos (ADR 0030).

## 8. Contrato propuesto para BL-INST2 (abrir a la red sin terminal) — no se implementa aquí

- `ZASCARR_EXPOSICION=local|red|proxy` (equivale a las opciones 1, 2 y 3 de `_exposicion.sh`), y
  `ZASCARR_BASE_URL` para `proxy`, validada con `url_publica_valida`.
- La contraseña, **nunca por variable** (acabaría en `/proc/<pid>/environ` y en los registros):
  `ZASCARR_PASSWORD_FILE=<ruta>`, un fichero normal (no un enlace), de root y en modo `600`. Se lee una
  vez y se pasa por la entrada a `cli_seguridad fijar-contrasena`, como hoy. Ni se copia ni se muestra. Se
  rechaza con código propio si no cumple.
- Todo pasa por `_exposicion.sh` y `verificar_exposicion_efectiva`; se fija la contraseña **antes** de
  publicar el puerto (ADR 0004).
- Pasada de SecOps sobre el SHA final antes de fusionar.

Mientras no exista, en INST1 la exposición sin terminal se **mantiene** como hoy, y una
`ZASCARR_EXPOSICION` presente sale con **31** («Abrir a la red sin terminal todavía no se puede…»), para
que nadie crea que se aplicó.

## 9. Respuesta a los requisitos de Confiraspa

| # | Pedido | En esta especificación |
|---|---|---|
| 1 | Variables para las cuatro preguntas | §3.2 y R1 |
| 2 | Modo no interactivo explícito; si falta una obligatoria, fallar | `--no-interactivo` (R2); salida 30 (R1.4). También sin la opción, si no hay terminal |
| 3 | Choque con el `.env`: fallar salvo petición explícita; si coinciden, nada | R3, salida 32, `--cambiar-configuracion` |
| 4 | `ZASCARR_REF=<sha>` apaga la autoactualización; vacío = `main` | R5; además verifica que el checkout es ese SHA (35) |
| 5 | Exposición por `_exposicion.sh` y contraseña en fichero | Contrato en §8; se implementa en BL-INST2 |
| 6 | Códigos de salida documentados | §5; el 20 pasa a ser código de salida real |
| 7 | Copia sin terminal, repetible y con destino por variable | Ya existe (§7): `--yes` y `BACKUP_OFFSITE_DIR`/`BACKUP_OFFSITE_MOUNT`. OPS1 es opcional y aparte; OPS4, no |
| 8 | `--comprobar` | R6 |

## 10. Criterios de aceptación y pruebas

Las pruebas van en `tests/test_bootstrap_desatendido.py`. La lógica se aísla en un fichero nuevo,
`scripts/_respuestas.sh` (cargado como `_rutas.sh` y `_exposicion.sh`); la fase de R0 es una función de
ese fichero, `fase_de_comprobacion`, que se prueba en un `bash` de
verdad, sin root ni Docker, con un `.env` y un repositorio Git temporales, como `tests/test_exposicion_bash.py`. El orden respecto a `mkdir`/`env_escribir`/`docker` se
comprueba sobre el texto de `bootstrap.sh`, como `tests/test_bootstrap_usuario.py`. La suite se pasa
también con `--basetemp` en el disco raíz (§8 de `CLAUDE.md`).

| CA | Criterio | Prueba |
|---|---|---|
| CA1 | El entorno gana a la terminal y no se pregunta. | `test_entorno_gana_y_no_pregunta` |
| CA2 | Con terminal, el valor ofrecido es el del `.env` previo. | `test_con_terminal_ofrece_el_valor_del_env_previo` |
| CA3 | Sin terminal, una reejecución conserva las rutas, el idioma y el usuario del `.env` (regresión de P2). | `test_reejecucion_sin_terminal_no_pisa_las_rutas_del_env` |
| CA4 | `--no-interactivo` no lee la entrada aunque haya terminal. | `test_no_interactivo_no_lee_la_entrada` |
| CA5 | Sin ruta y sin terminal: 30. La fase de R0 va antes de `instalar_requisitos_si_faltan`, `instalar_docker_si_falta`, `proteger_configuracion`, la copia de `.env.example` y `asegurar_credenciales`; sin `.env` previo, la fase no lo crea. | `test_sin_ruta_sale_30`, `test_fase_de_comprobacion_va_antes_de_tocar_nada` y `test_fase_sin_env_no_lo_crea` |
| CA6 | Sin terminal y sin idioma, `es`. | `test_sin_terminal_idioma_por_defecto_es` |
| CA7 | Valor de entorno no válido: 31 (parametrizada por variable). | `test_entorno_invalido_sale_31` |
| CA8 | Entorno distinto del `.env`: 32 y nombra la variable; igual: sigue; con `--cambiar-configuracion`: cambia y avisa. Guardado vacío: no choca. Descargas contra las dos claves; aMule separada a mano se conserva. | `test_choque_con_env_sale_32`, `test_valor_igual_al_env_no_choca`, `test_cambiar_configuracion_permite_el_cambio`, `test_valor_guardado_vacio_no_choca`, `test_descargas_choca_tambien_con_amule`, `test_amule_separada_a_mano_se_conserva` |
| CA9 | Solapamiento sin terminal: 33 y nombra las variables. Ruta no comprobable: 34. | `test_solapamiento_sin_terminal_sale_33`, `test_ruta_no_comprobable_sale_34` |
| CA10 | `ZASCARR_REF`: sin `fetch` ni `merge`; checkout distinto: 35; sin clon, `checkout --detach`. | `test_ref_no_toca_git_remoto`, `test_ref_distinto_del_head_sale_35`, `test_ref_en_clon_nuevo_fija_el_commit` (repo Git temporal) |
| CA11 | BD sin contraseña en el `.env`: sale con 20. | `test_credenciales_perdidas_sale_20` |
| CA12 | `--comprobar` no escribe nada (ni `.env`, ni carpetas, ni Docker), no mueve el `HEAD` ni hace `fetch` (con o sin `ZASCARR_REF`) y da los mismos códigos. | `test_comprobar_no_escribe`, `test_comprobar_no_toca_git_sin_ref` y `test_comprobar_mismos_codigos` |
| CA13 | `ZASCARR_EXPOSICION` presente: 31. | `test_exposicion_por_entorno_aun_no_se_acepta` |
| CA14 | El resumen dice el origen y no muestra credenciales. | `test_resumen_dice_el_origen_sin_credenciales` |
| CA15 | Con terminal y sin variables ni opciones, mismas preguntas en el mismo orden que hoy. | `test_con_terminal_sin_variables_pregunta_como_hoy` |
| CA16 | La tabla de §5 coincide con el código. | `test_codigos_de_salida_son_contrato` |

**Puerta M1 (manual, en la Pi, con autorización del PO):** en la instalación de la Pi, con
`--comprobar --no-interactivo`, `ZASCARR_REF=<HEAD actual>` y las rutas de su `.env`, el instalador sale
con 0 y no cambia nada (se comparan el hash del `.env` y el `HEAD`, antes y después). Con una ruta
distinta, sale con 32.

## 11. Decisiones para el PO

| # | Propuesta | Alternativa descartada |
|---|---|---|
| D1 | Nombres de §3.2 (los pidió Confiraspa; prefijo de `ZASCARR_USER`). | Reutilizar `HOST_LIBRARY_DIR`: mezcla «lo que pide el instalador» con «lo que lee Compose». |
| D2 | El modo no interactivo se activa con la opción **o** por falta de terminal, y en ambos casos una ruta que falte para (30). | Mantener `/media/library` sin terminal: crea carpetas que nadie eligió (P1). |
| D3 | Choque con el `.env` = 32 salvo `--cambiar-configuracion`; comparación por texto, sin resolver enlaces. | Que el entorno gane siempre: un aprovisionador mal configurado reapuntaría la tebeoteca sin avisar. |
| D4 | `ZASCARR_REF` solo SHA completo; con clon, solo **verifica**; sin clon, fija el commit del clon nuevo. | Que haga `checkout` también en una instalación existente: sería un segundo `update.sh`, sin copia previa ni registro. |
| D5 | Códigos 30–35, más el 20 hecho real; el resto sigue en 1. | Un código por cada `die`: demasiada superficie para mantener como contrato. |
| D6 | `--comprobar` dentro de esta historia, sin build ni Docker. | Dejarlo para después: es barato si la resolución ya está aislada en `_respuestas.sh`. |
| D7 | Red sin terminal → BL-INST2 con SecOps; aquí, 31 si se intenta. | Meterla aquí: mezcla la frontera de la contraseña con una historia de instalación. |
| D8 | Sin cambios en `instalar_backup.sh` ni OPS; contrato en §7. | Añadir un modo «sin primera copia»: la comprobación de `is-enabled` en quien llama ya evita repetirla. |
| D9 | Docker no cambia. | Instalarlo desde el repositorio apt en el propio instalador: es otra historia. |

## 12. Preguntas abiertas (no bloquean)

- `update.sh --rama main` desde un `HEAD` separado en un SHA (lo que deja R5): ¿avanza a `main` o se
  para? Hay que comprobarlo antes de que una instalación fijada se actualice.
- Con un SHA fijado, el aviso de versión de `/estado` dirá que no es el último de `main` hasta que se
  actualice. Es lo esperado.

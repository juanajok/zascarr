#!/usr/bin/env bash
# =============================================================================
# _respuestas.sh — BL-INST1: de dónde salen las respuestas del instalador y qué
# se comprueba antes de tocar nada.
#
# NO se ejecuta solo: se carga con `source`, después de `_rutas.sh` y `_credenciales.sh`. La fase de
# comprobación (`fase_de_comprobacion`) NO escribe nada: ni el .env, ni
# carpetas, ni usuarios, ni Git, ni Docker. Lee el .env solo para leer y, si
# algo falta o choca con lo instalado, devuelve un código de salida propio
# (contrato en docs/design/especificacion-BL-INST1.md §5).
#
# Entrada (variables del que llama): ENV_FILE, ZASCARR_DATA_DIR, SCRIPT_DIR, INTERACTIVO (1/0),
# CAMBIAR_CONFIGURACION (1/0), COMPROBAR (1/0) y las del entorno ZASCARR_*.
# Salida: LIBRARY, DOWNLOADS_ROOT, HOST_AMULE_INCOMING_DIR, APP_LOCALE,
# ZASCARR_USER, ZASCARR_GROUP y el origen de cada respuesta (ORIGEN_*).
# =============================================================================

# ── Códigos de salida (contrato: cambiarlos exige cambiar antes la especificación) ──
SALIDA_USO=2
SALIDA_CREDENCIALES=20
SALIDA_FALTA=30
SALIDA_INVALIDO=31
SALIDA_CHOQUE=32
SALIDA_SOLAPAMIENTO=33
SALIDA_RUTAS=34
SALIDA_REF=35

# El instalador ya define estas; las pruebas cargan el fichero sin él.
declare -F info >/dev/null || info() { echo "→ $*"; }
declare -F warn >/dev/null || warn() { echo "⚠  $*"; }
declare -F success >/dev/null || success() { echo "✓ $*"; }

_fallo() { echo -e "${R:-}✗${N:-} $*" >&2; }

# salir CÓDIGO MENSAJE — error en español llano con un código del contrato.
salir() {
    local codigo="$1"
    shift
    _fallo "$*"
    exit "${codigo}"
}

# modo_interactivo — 0 si se puede preguntar: hay terminal y no se pidió --no-interactivo.
modo_interactivo() {
    if [[ "${ZASCARR_NO_INTERACTIVO:-}" == "1" ]]; then
        return 1
    fi
    [[ -t 0 ]]
}

# linea_resumen ETIQUETA VALOR ORIGEN — una línea del resumen, con el origen si no lo escribió la persona.
linea_resumen() {
    local sufijo=""
    case "${3:-}" in
        entorno) sufijo=" (indicada al instalar)" ;;
        env) sufijo=" (de la instalación anterior)" ;;
    esac
    printf '%-11s %s%s\n' "$1" "$2" "${sufijo}"
}

_leer_guardado() {
    grep -m1 "^${1}=" "${ENV_FILE}" 2>/dev/null | cut -d= -f2- || true
}

_sin_barra_final() {
    local ruta="$1"
    while [[ "${ruta}" == */ && "${ruta}" != "/" ]]; do
        ruta="${ruta%/}"
    done
    printf '%s' "${ruta}"
}

_ruta_valida() {
    [[ "$1" == /* && "$1" != *$'\n'* ]]
}

_nombre_valido() {
    [[ "$1" =~ ^[a-z_][a-z0-9_-]*$ ]]
}

_sha_completo() {
    [[ "$1" =~ ^[0-9a-fA-F]{40}$ ]]
}

# _choque VARIABLE CLAVE GUARDADO NUEVO — 0 si no hay choque (o se pidió cambiar), 32 si lo hay.
# Un valor guardado vacío no choca: el entorno lo rellena.
_choque() {
    local variable="$1" clave="$2" guardado="$3" nuevo="$4"
    if [[ -z "${guardado}" ]] || [[ "$(_sin_barra_final "${guardado}")" == "$(_sin_barra_final "${nuevo}")" ]]; then
        return 0
    fi
    if [[ "${CAMBIAR_CONFIGURACION:-0}" == "1" ]]; then
        warn "Cambio ${clave}: ${guardado} → ${nuevo}, porque lo has pedido."
        return 0
    fi
    _fallo "${variable} dice ${nuevo}, pero tu instalación usa ${guardado} en ${clave}. No lo cambio sin que me lo pidas: vuelve a ejecutarlo con --cambiar-configuracion si quieres cambiarlo, o quita la variable para conservar lo que hay."
    return "${SALIDA_CHOQUE}"
}

# _resolver ENTORNO GUARDADO PREGUNTA DEFECTO [CORCHETES] — deja RESPUESTA y ORIGEN.
#   entorno > lo que escribe la persona (si se puede preguntar) > .env previo > valor por defecto.
#   La pregunta se escribe a mano por stderr (como `read -p`) para que se vea igual sin terminal real.
_resolver() {
    local entorno="$1" guardado="$2" pregunta="$3" defecto="$4" corchetes="${5:-}"
    local ofrecido="${guardado:-${defecto}}" ans=""
    if [[ -n "${entorno}" ]]; then
        RESPUESTA="${entorno}"
        ORIGEN="entorno"
        return 0
    fi
    if [[ "${INTERACTIVO:-0}" == "1" ]]; then
        printf '%s [%s]: ' "${pregunta}" "${corchetes:-${ofrecido}}" >&2
        read -r ans || true
        if [[ -n "${ans}" ]]; then
            RESPUESTA="${ans}"
            ORIGEN="persona"
            return 0
        fi
        RESPUESTA="${ofrecido}"
    elif [[ -n "${guardado}" ]]; then
        RESPUESTA="${guardado}"
    else
        RESPUESTA="${defecto}"
    fi
    if [[ -n "${guardado}" && "${RESPUESTA}" == "${guardado}" ]]; then
        ORIGEN="env"
    else
        ORIGEN="defecto"
    fi
}

# _comprobar_ref — R5: con ZASCARR_REF, el checkout tiene que ser ese commit.
_comprobar_ref() {
    local ref="${ZASCARR_REF:-}" head
    [[ -n "${ref}" ]] || return 0
    if ! _sha_completo "${ref}"; then
        _fallo "ZASCARR_REF tiene que ser un commit completo (40 caracteres). Un tag o una rama pueden moverse. No he tocado nada."
        return "${SALIDA_INVALIDO}"
    fi
    head="$(git -c safe.directory="${SCRIPT_DIR}" -C "${SCRIPT_DIR}" rev-parse HEAD 2>/dev/null || true)"
    if [[ "${head,,}" != "${ref,,}" ]]; then
        _fallo "Tu instalación está en ${head:0:7} y ZASCARR_REF pide ${ref:0:7}. No cambio de versión al instalar: para eso está update.sh. No he tocado nada."
        return "${SALIDA_REF}"
    fi
    return 0
}

# _validar_entorno — R4: lo que llega por entorno se valida antes de usarlo.
_validar_entorno() {
    local var
    for var in ZASCARR_LIBRARY_DIR ZASCARR_DOWNLOADS_DIR; do
        if [[ -n "${!var:-}" ]] && ! _ruta_valida "${!var}"; then
            _fallo "La carpeta de ${var} no es una ruta completa (tiene que empezar por /). No he tocado nada."
            return "${SALIDA_INVALIDO}"
        fi
    done
    if [[ -n "${ZASCARR_LOCALE:-}" && "${ZASCARR_LOCALE}" != "es" && "${ZASCARR_LOCALE}" != "en" ]]; then
        _fallo "El idioma de ZASCARR_LOCALE tiene que ser es o en. No he tocado nada."
        return "${SALIDA_INVALIDO}"
    fi
    for var in ZASCARR_USER ZASCARR_GROUP; do
        if [[ -n "${!var:-}" ]] && ! _nombre_valido "${!var}"; then
            _fallo "El valor de ${var} no es válido. Usa minúsculas, números, «_» o «-». No he tocado nada."
            return "${SALIDA_INVALIDO}"
        fi
    done
    if [[ -n "${ZASCARR_EXPOSICION:-}" ]]; then
        _fallo "Abrir a la red sin terminal todavía no se puede: quita ZASCARR_EXPOSICION y, para abrirlo, vuelve a ejecutar el instalador con terminal. No he tocado nada."
        return "${SALIDA_INVALIDO}"
    fi
    return 0
}

# _amule_para DESCARGAS GUARDADO_DESCARGAS GUARDADO_AMULE — la ruta que recibe la entrada de aMule.
#   Se conserva la separada a mano si las descargas no cambian; si no, la misma que las descargas.
_amule_para() {
    local descargas="$1" g_desc="$2" g_amule="$3"
    if [[ -n "${g_desc}" && -n "${g_amule}" ]] \
        && [[ "$(_sin_barra_final "${g_desc}")" != "$(_sin_barra_final "${g_amule}")" ]] \
        && [[ "$(_sin_barra_final "${descargas}")" == "$(_sin_barra_final "${g_desc}")" ]]; then
        printf '%s' "${g_amule}"
    else
        printf '%s' "${descargas}"
    fi
}

# mensaje_credenciales_perdidas FICHERO DATOS — el mismo texto en la fase y en la barrera del instalador.
mensaje_credenciales_perdidas() {
    local fichero="$1" datos="$2"
    printf '%s' "Ya existe una base de datos de ZascArr en ${datos}/postgres, pero no encuentro su contraseña
  en ${fichero} (falta, está vacía o conserva el valor de ejemplo).
  No he cambiado ninguna contraseña ni he tocado la base: inventar otra la dejaría inaccesible.
  Qué hacer (detalle en docs/adr/0012-credenciales-del-env.md):
    · Si tienes copia del .env, restáurala en ${fichero} y vuelve a ejecutar el instalador.
    · Si no hay datos que conservar, aparta (no la borro yo) la carpeta ${datos}/postgres y vuelve a
      ejecutar el instalador: se creará una base nueva con una contraseña nueva."
}

# fase_de_comprobacion — R0. Devuelve 0 o un código del contrato; no escribe nada.
fase_de_comprobacion() {
    local rc=0 g_lib g_desc g_amule g_locale g_user g_group defecto_user estado_rutas=0

    _comprobar_ref || return $?
    _validar_entorno || return $?
    # CA11 y CA12: sin esto, `--comprobar` daba por buena una instalación que se pararía más adelante.
    if credenciales_perdidas "${ENV_FILE}" "${ZASCARR_DATA_DIR:-/var/lib/zascarr}"; then
        _fallo "$(mensaje_credenciales_perdidas "${ENV_FILE}" "${ZASCARR_DATA_DIR:-/var/lib/zascarr}")"
        return "${SALIDA_CREDENCIALES}"
    fi

    g_lib="$(_leer_guardado HOST_LIBRARY_DIR)"
    g_desc="$(_leer_guardado HOST_DOWNLOADS_DIR)"
    g_amule="$(_leer_guardado HOST_AMULE_INCOMING_DIR)"
    g_locale="$(_leer_guardado APP_LOCALE)"
    g_user="$(_leer_guardado ZASCARR_USER)"
    g_group="$(_leer_guardado ZASCARR_GROUP)"

    # R3: lo que llega por entorno no cambia en silencio lo instalado.
    if [[ -n "${ZASCARR_LIBRARY_DIR:-}" ]]; then
        _choque ZASCARR_LIBRARY_DIR HOST_LIBRARY_DIR "${g_lib}" "${ZASCARR_LIBRARY_DIR}" || rc=$?
    fi
    if [[ -n "${ZASCARR_DOWNLOADS_DIR:-}" ]]; then
        _choque ZASCARR_DOWNLOADS_DIR HOST_DOWNLOADS_DIR "${g_desc}" "${ZASCARR_DOWNLOADS_DIR}" || rc=$?
        _choque ZASCARR_DOWNLOADS_DIR HOST_AMULE_INCOMING_DIR "${g_amule}" \
            "$(_amule_para "${ZASCARR_DOWNLOADS_DIR}" "${g_desc}" "${g_amule}")" || rc=$?
    fi
    if [[ -n "${ZASCARR_LOCALE:-}" ]]; then
        _choque ZASCARR_LOCALE APP_LOCALE "${g_locale}" "${ZASCARR_LOCALE}" || rc=$?
    fi
    if [[ -n "${ZASCARR_USER:-}" ]]; then
        _choque ZASCARR_USER ZASCARR_USER "${g_user}" "${ZASCARR_USER}" || rc=$?
    fi
    if [[ -n "${ZASCARR_GROUP:-}" ]]; then
        _choque ZASCARR_GROUP ZASCARR_GROUP "${g_group}" "${ZASCARR_GROUP}" || rc=$?
    fi
    [[ "${rc}" -eq 0 ]] || return "${rc}"

    # R1: las preguntas de siempre, en el mismo orden; sin terminal, lo que ya había.
    if [[ "${INTERACTIVO:-0}" == "1" ]]; then
        echo -e "${B:-}Configuración inicial${N:-} (pulsa Intro para aceptar el valor por defecto)\n"
        local defecto_lib="/media/library" defecto_desc="/media/data"
    else
        info "Sin terminal: uso lo que me indiques al instalar y lo que ya tenías; si falta algo importante, me paro."
        local defecto_lib="" defecto_desc=""
    fi

    _resolver "${ZASCARR_LIBRARY_DIR:-}" "${g_lib}" "¿Dónde están tus tebeos ya organizados?" "${defecto_lib}"
    LIBRARY="${RESPUESTA}"
    ORIGEN_LIBRARY="${ORIGEN}"
    if [[ -z "${LIBRARY}" ]]; then
        _fallo "No sé dónde están tus tebeos y no hay terminal para preguntártelo. No he tocado nada. Vuelve a ejecutarlo con terminal o indica la carpeta con ZASCARR_LIBRARY_DIR=/ruta/a/tus/tebeos."
        return "${SALIDA_FALTA}"
    fi

    _resolver "${ZASCARR_DOWNLOADS_DIR:-}" "${g_desc}" \
        "¿Dónde caen tus descargas ya completadas (la carpeta exacta, no una raíz)?" "${defecto_desc}"
    DOWNLOADS_ROOT="${RESPUESTA}"
    ORIGEN_DOWNLOADS="${ORIGEN}"
    if [[ -z "${DOWNLOADS_ROOT}" ]]; then
        _fallo "No sé dónde caen tus descargas y no hay terminal para preguntártelo. No he tocado nada. Vuelve a ejecutarlo con terminal o indica la carpeta con ZASCARR_DOWNLOADS_DIR=/ruta/a/tus/descargas."
        return "${SALIDA_FALTA}"
    fi
    HOST_AMULE_INCOMING_DIR="$(_amule_para "${DOWNLOADS_ROOT}" "${g_desc}" "${g_amule}")"

    _resolver "${ZASCARR_LOCALE:-}" "${g_locale}" "¿Idioma de la interfaz?" "es" \
        "es/en, por defecto ${g_locale:-es}"
    APP_LOCALE="${RESPUESTA}"
    ORIGEN_LOCALE="${ORIGEN}"
    if [[ "${APP_LOCALE}" != "es" && "${APP_LOCALE}" != "en" ]]; then
        warn "Idioma '${APP_LOCALE}' no reconocido, uso 'es'."
        APP_LOCALE="es"
    fi

    # A7: usuario de servicio. El grupo se deduce como siempre: el del entorno manda; si no, el de la
    # instalación anterior SOLO si el usuario no cambia (un grupo viejo no se arrastra a otro usuario).
    defecto_user="${g_user:-media}"
    _resolver "${ZASCARR_USER:-}" "${g_user}" "¿Usuario de servicio del sistema?" "media" "${defecto_user}"
    ZASCARR_USER="${RESPUESTA}"
    ORIGEN_USER="${ORIGEN}"
    if ! _nombre_valido "${ZASCARR_USER}"; then
        _fallo "El usuario '${ZASCARR_USER}' no es válido. Usa minúsculas, números, '_' o '-' y empieza por letra o '_'."
        return 1
    fi
    if [[ -n "${ZASCARR_GROUP:-}" ]]; then
        :
    elif [[ "${ZASCARR_USER}" == "${g_user}" && -n "${g_group}" ]]; then
        ZASCARR_GROUP="${g_group}"
    elif getent passwd "${ZASCARR_USER}" >/dev/null 2>&1; then
        ZASCARR_GROUP="$(id -gn "${ZASCARR_USER}")"
    else
        ZASCARR_GROUP="${ZASCARR_USER}"
    fi
    if ! _nombre_valido "${ZASCARR_GROUP}"; then
        _fallo "El grupo '${ZASCARR_GROUP}' no es válido. Usa minúsculas, números, '_' o '-'."
        return 1
    fi

    # A9: ¿la biblioteca y la cola de entrada se solapan? Sobre la ruta efectiva; no se cambia nada.
    info "Comprobando las rutas efectivas (siguiendo symlinks)..."
    comprobar_solapamiento "${LIBRARY}" "${DOWNLOADS_ROOT}" "${HOST_AMULE_INCOMING_DIR}" || estado_rutas=$?
    if [[ "${estado_rutas}" -eq 2 ]]; then
        _fallo "No he podido comprobar las rutas de arriba (el motivo está justo antes).
  Suele ser un symlink roto o una carpeta sin permiso de lectura para root.
  Arréglalo y vuelve a ejecutar el instalador — no he tocado ninguna de tus
  carpetas."
        return "${SALIDA_RUTAS}"
    elif [[ "${estado_rutas}" -eq 1 ]]; then
        echo ""
        warn "Se solapan. En .env se guarda lo que escribiste, y las dos carpetas
  se montan tal cual en el contenedor, así que el importador mirará como
  «cola de entrada» algo que ya es tu tebeoteca organizada. El dedupe por
  SHA256 evita volver a importar el mismo fichero, pero la distinción entre
  «ya organizado» y «por importar» deja de existir — y una importación
  futura puede reorganizar lo que ya tenías ordenado."
        echo ""
        echo "  Lo normal es una de estas dos cosas:"
        echo "    · la biblioteca está DENTRO de la carpeta de descargas"
        echo "      (p.ej. biblioteca=/media/data/tebeos, descargas=/media/data);"
        echo "    · o las dos apuntan a la misma carpeta por caminos distintos."
        echo ""
        if [[ "${INTERACTIVO:-0}" != "1" ]]; then
            _fallo "Instalación detenida sin tocar tus carpetas (ni rutas, ni permisos, ni montajes).
  Sin terminal no te puedo preguntar: revisa ZASCARR_LIBRARY_DIR y ZASCARR_DOWNLOADS_DIR."
            return "${SALIDA_SOLAPAMIENTO}"
        fi
        echo "  No cambio ninguna ruta por ti: vuelve a ejecutarlo con otras si te has"
        echo "  equivocado, o confirma aquí si de verdad quieres que compartan carpeta."
        if ! pedir_confirmacion_solapamiento; then
            _fallo "Instalación detenida sin tocar tus carpetas (ni rutas, ni permisos,
  ni montajes). Vuelve a ejecutar el instalador dando una biblioteca y unas
  descargas que no se solapen."
            return 1
        fi
        warn "Sigues adelante con las rutas solapadas, a propósito."
    fi
    return 0
}

# autoactualizar_codigo DIR — sigue `main` como siempre, salvo con ZASCARR_REF o --comprobar (R5, R6).
#   Devuelve 10 si el código cambió (el que llama se relanza), 0 en cualquier otro caso.
autoactualizar_codigo() {
    local dir="$1" antes despues
    if [[ "${COMPROBAR:-0}" == "1" ]]; then
        return 0
    fi
    if [[ -n "${ZASCARR_REF:-}" ]]; then
        info "No actualizo el código: instalo ${ZASCARR_REF:0:7}, como pide ZASCARR_REF."
        return 0
    fi
    if ! git -C "${dir}" diff --quiet 2>/dev/null || ! git -C "${dir}" diff --cached --quiet 2>/dev/null; then
        return 0
    fi
    git -C "${dir}" fetch -q origin main 2>/dev/null || return 0
    antes="$(git -C "${dir}" rev-parse HEAD 2>/dev/null || true)"
    git -C "${dir}" merge -q --ff-only origin/main 2>/dev/null || return 0
    despues="$(git -C "${dir}" rev-parse HEAD 2>/dev/null || true)"
    if [[ -n "${despues}" && "${antes}" != "${despues}" ]]; then
        success "Código actualizado (${antes:0:7} → ${despues:0:7}). Reiniciando con la nueva versión..."
        return 10
    fi
    return 0
}

# imprimir_plan — R6: lo que haría una instalación real, sin hacerlo.
imprimir_plan() {
    local -a faltan=() carpetas=()
    local cmd dir
    echo ""
    echo "Solo compruebo: no voy a cambiar nada."
    linea_resumen "Biblioteca:" "${LIBRARY}" "${ORIGEN_LIBRARY:-}"
    linea_resumen "Descargas:" "${DOWNLOADS_ROOT}" "${ORIGEN_DOWNLOADS:-}"
    linea_resumen "Idioma:" "${APP_LOCALE}" "${ORIGEN_LOCALE:-}"
    linea_resumen "Usuario:" "${ZASCARR_USER}:${ZASCARR_GROUP}" "${ORIGEN_USER:-}"
    for cmd in git curl jq; do
        command -v "${cmd}" >/dev/null 2>&1 || faltan+=("${cmd}")
    done
    if [[ ${#faltan[@]} -gt 0 ]]; then
        echo "Haría: instalar ${faltan[*]}."
    fi
    if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
        echo "Haría: instalar Docker."
    fi
    if ! getent passwd "${ZASCARR_USER}" >/dev/null 2>&1; then
        echo "Haría: crear el usuario de servicio ${ZASCARR_USER}."
    fi
    if [[ -f "${ENV_FILE}" ]]; then
        echo "Haría: guardar estas respuestas en ${ENV_FILE} (la contraseña de la base de datos no se toca si es válida)."
    else
        echo "Haría: crear ${ENV_FILE} con una contraseña nueva para la base de datos (no se muestra)."
    fi
    for dir in "Comics" "Comics/_Specials" "Comics/_Omnibus" "Manga" "BD" "Tebeos" "Fumetti" "Manhwa" \
               "Graphic Novels" "_Unsorted"; do
        [[ -d "${LIBRARY}/${dir}" ]] || carpetas+=("${dir}")
    done
    if [[ ${#carpetas[@]} -gt 0 ]]; then
        echo "Haría: crear en ${LIBRARY} las carpetas que faltan (${#carpetas[@]}), sin tocar lo que ya hay."
    fi
    for dir in "${DOWNLOADS_ROOT}" "${HOST_AMULE_INCOMING_DIR}"; do
        [[ -d "${dir}" ]] || echo "Haría: crear ${dir}."
    done
    echo "Haría: construir la imagen, migrar la base de datos y arrancar ZascArr (unos minutos, con el servicio parado mientras tanto)."
    echo "Todo en orden: una instalación real seguiría adelante."
}

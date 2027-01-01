#!/usr/bin/env bash
# instalar_ops.sh — instala el auxiliar de «Hacer una copia ahora» (BL-OPS1, FR-26/27).
#
# Idempotente. Con --dry-run enseña lo que haría sin escribir nada; con --yes no pregunta.
#   --refrescar   (lo usa update.sh) si el auxiliar YA está instalado, copia de nuevo el auxiliar y las
#                 unidades solo si cambiaron y reinicia el socket; si no está instalado, no instala nada.
#   --quitar      retira unidades y auxiliar; conserva la clave. Con --borrar-clave también la borra.
# Solo toca OPS_DIR, /usr/local/lib/zascarr, las unidades systemd y tmpfiles.d; no toca la base de datos
# ni la biblioteca. La clave (ops.key) se crea solo si no existe y NUNCA se imprime.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ZASCARR_ROOT="${ZASCARR_ROOT:-$(cd "${REPO_DIR}/.." && pwd)}"
ENV_FILE="${ENV_FILE:-${ZASCARR_ROOT}/.env}"

# Destinos: fijos en producción; las pruebas los desvían con ZASCARR_PRUEBAS=1.
DEST_AUXILIAR="/usr/local/lib/zascarr/zascarr-ops"
DEST_RESTAURAR="/usr/local/lib/zascarr/restaurar-produccion"
DEST_UNIDADES="/etc/systemd/system"
DEST_TMPFILES="/etc/tmpfiles.d/zascarr-ops.conf"
if [[ "${ZASCARR_PRUEBAS:-}" == "1" ]]; then
    DEST_AUXILIAR="${OPS_DEST_AUXILIAR:-${DEST_AUXILIAR}}"
    DEST_UNIDADES="${OPS_DEST_UNIDADES:-${DEST_UNIDADES}}"
    DEST_TMPFILES="${OPS_DEST_TMPFILES:-${DEST_TMPFILES}}"
fi
DEST_RESTAURAR="${OPS_DEST_RESTAURAR:-${DEST_AUXILIAR%/*}/restaurar-produccion}"

# Recarga de systemd pendiente (FR-38c): existe desde antes de sustituir el primer fichero hasta que
# systemd ha recargado, para que un fallo a medias se complete en la siguiente pasada.
MARCA="${DEST_AUXILIAR%/*}/ops1-sincronizacion-pendiente"

DRY_RUN=0
YES=0
MODO="instalar"
BORRAR_CLAVE=0
for arg in "$@"; do
    case "${arg}" in
        --dry-run) DRY_RUN=1 ;;
        --yes|-y) YES=1 ;;
        --refrescar) MODO="refrescar" ;;
        --quitar) MODO="quitar" ;;
        --borrar-clave) BORRAR_CLAVE=1 ;;
        -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
        *) echo "Opción desconocida: ${arg}" >&2; exit 2 ;;
    esac
done
if (( BORRAR_CLAVE )) && [[ "${MODO}" != "quitar" ]]; then
    echo "--borrar-clave solo se usa con --quitar." >&2; exit 2
fi

say() { printf '%s\n' "$*"; }
run() {
    if (( DRY_RUN )); then
        printf '[dry-run] %s\n' "$*"
    else
        "$@"
    fi
}

if (( ! DRY_RUN )) && [[ "${ZASCARR_PRUEBAS:-}" != "1" ]]; then
    [[ "$(id -u)" -eq 0 ]] || { echo "Ejecútalo con sudo." >&2; exit 1; }
fi

# ── Dónde vive el estado y qué grupo lo lee ──────────────────────────────────────────────────────
leer_env() { [[ -f "${ENV_FILE}" ]] && sed -n "s/^$1=//p" "${ENV_FILE}" | tail -1 | tr -d "\"'" || true; }

DATA_DIR="${ZASCARR_DATA_DIR:-$(leer_env ZASCARR_DATA_DIR)}"
DATA_DIR="${DATA_DIR:-/var/lib/zascarr}"
OPS_DIR="${DATA_DIR}/ops"
BACKUP_STATUS_DIR="${BACKUP_STATUS_DIR:-${DATA_DIR}/backup-status}"
# La unidad de restauración necesita escribir la copia previa en `BACKUP_DIR` (con `ProtectSystem=strict`).
# Mismo valor por defecto que `_comun.sh`/`instalar_backup.sh`; si el `.env` lo fija, se usa ese. Sin esto, el
# marcador `@BACKUP_DIR@` se sustituía por vacío y el script no podía crear `rollback-safety_<TS>` (F-16/QA).
BACKUP_DIR="${BACKUP_DIR:-$(leer_env BACKUP_DIR)}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/zascarr/postgres}"

# El grupo es el del usuario de servicio (PGID del .env): nunca root por defecto, y si no existe se aborta
# antes de crear nada.
resolver_grupo() {
    local gid grupo
    if [[ -n "${OPS_GROUP:-}" ]]; then
        getent group "${OPS_GROUP}" >/dev/null 2>&1 && { printf '%s' "${OPS_GROUP}"; return 0; }
        return 1
    fi
    # #1420: con el grupo propio ya puesto (separar_grupo_ops.sh), se conserva.
    if [[ "$(stat -c %G "${OPS_DIR}" 2>/dev/null)" == "zascarr-ops" ]]; then
        printf 'zascarr-ops'
        return 0
    fi
    gid="$(leer_env PGID)"
    gid="${gid:-1000}"
    grupo="$(getent group "${gid}" | cut -d: -f1)"
    [[ -n "${grupo}" ]] || return 1
    printf '%s' "${grupo}"
}

sustituir() {
    # Sustitución con expansión de bash (no `sed`): ningún carácter de la ruta hace de delimitador ni de `&`.
    shopt -u patsub_replacement 2>/dev/null || true
    local texto
    texto="$(cat "$1" && printf x)" || return 1
    texto="${texto%x}"
    texto="${texto//@ZASCARR_DATA_DIR@/${DATA_DIR}}"
    texto="${texto//@GRUPO@/${GRUPO}}"
    texto="${texto//@BACKUP_STATUS_DIR@/${BACKUP_STATUS_DIR}}"
    texto="${texto//@BACKUP_DIR@/${BACKUP_DIR}}"
    if [[ "${texto}" =~ @[A-Z_]+@ ]]; then
        echo "La unidad $1 deja marcadores sin sustituir; no se instala." >&2
        return 1
    fi
    printf '%s' "${texto}"
}

# Ficheros que se instalan: «origen relativo al repo|destino|modo».
artefactos() {
    printf '%s\n' \
        "deploy/ops/zascarr_ops.py|${DEST_AUXILIAR}|0755" \
        "deploy/ops/restaurar-produccion.sh|${DEST_RESTAURAR}|0755" \
        "deploy/systemd/zascarr-restaurar@.service|${DEST_UNIDADES}/zascarr-restaurar@.service|0644" \
        "deploy/systemd/zascarr-ops@.service|${DEST_UNIDADES}/zascarr-ops@.service|0644" \
        "deploy/systemd/zascarr-ops.socket|${DEST_UNIDADES}/zascarr-ops.socket|0644" \
        "deploy/systemd/zascarr-ops.tmpfiles.conf|${DEST_TMPFILES}|0644"
}

# Deja en `preparado` el contenido definitivo de `origen`. Falla si no es un fichero normal, no se puede
# leer o escribir entero, deja marcadores o queda vacío (FR-38a).
preparar() {
    local origen="$1" preparado="$2"
    [[ -f "${origen}" && ! -L "${origen}" ]] || return 1
    if [[ "${origen}" == *.service || "${origen}" == *.socket ]]; then
        sustituir "${origen}" > "${preparado}" || return 1
    else
        cat "${origen}" > "${preparado}" || return 1
        cmp -s "${origen}" "${preparado}" || return 1
    fi
    [[ -s "${preparado}" ]]
}

# Sustituye `destino` de forma atómica: temporal en el mismo directorio y `mv` (FR-38b). Cada paso se
# comprueba a mano porque se llama dentro de un `if`, donde `set -e` no actúa.
sustituir_fichero() {
    local preparado="$1" destino="$2" modo="$3" tmp
    mkdir -p "${destino%/*}" || return 1
    tmp="$(mktemp "${destino%/*}/.${destino##*/}.XXXXXX")" || return 1
    if ! cat "${preparado}" > "${tmp}" \
        || ! cmp -s "${preparado}" "${tmp}" \
        || ! chmod "${modo}" "${tmp}" \
        || ! mv -f "${tmp}" "${destino}"; then
        rm -f "${tmp}"
        return 1
    fi
}

instalado() { [[ -f "${DEST_AUXILIAR}" && -f "${DEST_UNIDADES}/zascarr-ops.socket" ]]; }

if [[ "${MODO}" == "quitar" ]]; then
    say "Quitando «Hacer una copia ahora»..."
    run systemctl disable --now zascarr-ops.socket 2>/dev/null || true
    run rm -f "${DEST_UNIDADES}/zascarr-ops.socket" "${DEST_UNIDADES}/zascarr-ops@.service" \
        "${DEST_UNIDADES}/zascarr-restaurar@.service" "${DEST_TMPFILES}" \
        "${DEST_AUXILIAR}" "${DEST_RESTAURAR}" "${MARCA}"
    run systemctl daemon-reload
    # FR-37: las instalaciones anteriores dejaban el fichero de socket al pararlo. Solo se borra si de
    # verdad es un socket: nunca un fichero normal, un directorio ni un enlace.
    if [[ -S "${OPS_DIR}/ops.sock" && ! -L "${OPS_DIR}/ops.sock" ]]; then
        run rm -f "${OPS_DIR}/ops.sock"
    fi
    if (( BORRAR_CLAVE )); then
        run rm -f "${OPS_DIR}/ops.key"
        say "Clave borrada."
    else
        say "La clave se conserva (${OPS_DIR}/ops.key); bórrala con --quitar --borrar-clave."
    fi
    exit 0
fi

if [[ "${MODO}" == "refrescar" ]] && ! instalado; then
    say "Puedes activar «Hacer una copia ahora»: sudo bash scripts/instalar_ops.sh"
    exit 0
fi

# ── Requisitos: se comprueban todos antes de escribir nada ───────────────────────────────────────
command -v systemctl >/dev/null 2>&1 || { echo "No encuentro systemctl." >&2; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "No encuentro docker: el auxiliar lo necesita para comprobar la contraseña." >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "No encuentro python3 (hace falta 3.9 o superior)." >&2; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' \
    || { echo "Hace falta python3 3.9 o superior." >&2; exit 1; }
GRUPO="$(resolver_grupo)" || {
    echo "No encuentro el grupo del usuario de servicio (PGID del .env, o OPS_GROUP). No se instala nada." >&2
    exit 1
}

# Se preparan y comprueban TODOS los ficheros antes de sustituir ninguno (FR-38a).
PREPARACION="$(mktemp -d)"
trap 'rm -rf "${PREPARACION}"' EXIT
CAMBIO=0
n=0
while IFS='|' read -r origen destino modo; do
    n=$((n + 1))
    if ! preparar "${REPO_DIR}/${origen}" "${PREPARACION}/${n}"; then
        echo "No se instala nada: ${origen} falta, está vacío o no se pudo preparar (¿disco lleno?)." >&2
        exit 1
    fi
    if [[ ! -f "${destino}" ]] || ! cmp -s "${PREPARACION}/${n}" "${destino}"; then
        CAMBIO=1
    fi
done < <(artefactos)
# SECURITY: la marca nunca se sigue si es un enlace.
if [[ -L "${MARCA}" ]]; then
    echo "No se instala nada: ${MARCA} es un enlace; bórralo y vuelve a ejecutarlo." >&2
    exit 1
fi

say "Repo: ${REPO_DIR}"
say "Carpeta del canal: ${OPS_DIR} (grupo ${GRUPO})"
say "Estado de la copia: ${BACKUP_STATUS_DIR}"

if [[ "${MODO}" == "instalar" ]] && (( ! YES && ! DRY_RUN )); then
    read -r -p "¿Instalar «Hacer una copia ahora»? [s/N] " respuesta
    [[ "${respuesta}" == "s" || "${respuesta}" == "S" ]] || { echo "Cancelado."; exit 1; }
fi

run install -d -m 0750 -o root -g "${GRUPO}" "${OPS_DIR}"

# La clave: solo si no existe. 32 bytes aleatorios en hexadecimal; escritura atómica; nunca se imprime.
if [[ ! -f "${OPS_DIR}/ops.key" ]]; then
    if (( DRY_RUN )); then
        say "[dry-run] crear ${OPS_DIR}/ops.key (0440 root:${GRUPO})"
    else
        tmpkey="$(umask 077; mktemp "${OPS_DIR}/.ops.key.XXXXXX")"
        python3 -c 'import secrets; print(secrets.token_hex(32))' > "${tmpkey}"
        chown "root:${GRUPO}" "${tmpkey}"
        chmod 0440 "${tmpkey}"
        mv -n "${tmpkey}" "${OPS_DIR}/ops.key"
        rm -f "${tmpkey}"
        say "Clave creada."
    fi
else
    say "La clave ya existe: se conserva."
fi

if (( CAMBIO && ! DRY_RUN )) && ! { mkdir -p "${MARCA%/*}" && : > "${MARCA}"; }; then
    echo "No se instala nada: no se pudo anotar la recarga pendiente de systemd (${MARCA})." >&2
    exit 1
fi
n=0
while IFS='|' read -r origen destino modo; do
    n=$((n + 1))
    if [[ -f "${destino}" ]] && cmp -s "${PREPARACION}/${n}" "${destino}"; then
        continue
    fi
    if (( DRY_RUN )); then
        say "[dry-run] instalar ${destino} (${modo})"
    elif ! sustituir_fichero "${PREPARACION}/${n}" "${destino}" "${modo}"; then
        echo "La instalación se detuvo: no se pudo escribir ${destino} (¿disco lleno?)." >&2
        echo "No se ha recargado systemd; vuelve a ejecutarlo cuando haya espacio." >&2
        exit 1
    fi
done < <(artefactos)

PENDIENTE=0
if (( CAMBIO )) || [[ -f "${MARCA}" ]]; then
    PENDIENTE=1
fi
if (( PENDIENTE )) || [[ "${MODO}" == "instalar" ]]; then
    if (( PENDIENTE )); then
        run systemctl daemon-reload
    fi
    # `/run` es tmpfs: el directorio de ids vistos hay que crearlo ya, no esperar al arranque (M-4a).
    run systemd-tmpfiles --create "${DEST_TMPFILES}"
    run systemctl enable --now zascarr-ops.socket
    if (( PENDIENTE )) && [[ "${MODO}" == "refrescar" ]]; then
        run systemctl restart zascarr-ops.socket
    fi
    run rm -f "${MARCA}"
fi

if (( CAMBIO )); then
    say "Listo: «Hacer una copia ahora» queda instalado y actualizado."
elif (( PENDIENTE )); then
    say "Sin cambios en los ficheros; se completó la recarga de systemd pendiente."
else
    say "Sin cambios: ya estaba al día."
fi

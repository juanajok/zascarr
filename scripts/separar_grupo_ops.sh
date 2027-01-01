#!/usr/bin/env bash
# separar_grupo_ops.sh — da un grupo propio a las claves de mantenimiento (#1420, punto 1).
#
# «Hacer una copia ahora» y «Actualizar ZascArr» firman sus peticiones con dos claves. Hasta ahora las podía leer el
# grupo de la biblioteca (`media`), que comparten Transmission, Plex y otros. Este guion las pasa al grupo
# `zascarr-ops`, sin miembros, crea claves nuevas y reinicia ZascArr (unos segundos sin servicio).
#
#     sudo bash scripts/separar_grupo_ops.sh [--dry-run] [--yes]
#
# Se puede repetir: si ya está hecho, no cambia nada. Especificación: docs/design/especificacion-ops-grupo-propio.md
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ZASCARR_ROOT="${ZASCARR_ROOT:-$(cd "${REPO_DIR}/.." && pwd)}"
ENV_FILE="${ENV_FILE:-${ZASCARR_ROOT}/.env}"
# shellcheck source=scripts/_cerrojo.sh
source "${SCRIPT_DIR}/_cerrojo.sh"

GRUPO_OPS="zascarr-ops"
CONTENEDOR="zascarr-orquestador"
UNIDADES="/etc/systemd/system"
[[ "${ZASCARR_PRUEBAS:-}" == "1" ]] && UNIDADES="${OPS_DEST_UNIDADES:-${UNIDADES}}"

DRY_RUN=0
YES=0
for arg in "$@"; do
    case "${arg}" in
        --dry-run) DRY_RUN=1 ;;
        --yes|-y) YES=1 ;;
        -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
        *) echo "Opción desconocida: ${arg}" >&2; exit 2 ;;
    esac
done

say() { printf '%s\n' "$*"; }
die() { printf '%s\n' "$*" >&2; exit 1; }

if [[ "${ZASCARR_PRUEBAS:-}" != "1" && "$(id -u)" -ne 0 ]]; then
    die "Ejecútalo con sudo."
fi

# Mismo criterio que instalar_ops.sh: entorno, .env y, si no, el valor por defecto.
DATA_DIR="${ZASCARR_DATA_DIR:-}"
if [[ -z "${DATA_DIR}" && -f "${ENV_FILE}" ]]; then
    DATA_DIR="$(sed -n 's/^ZASCARR_DATA_DIR=//p' "${ENV_FILE}" | tail -1 | tr -d "\"'")"
fi
DATA_DIR="${DATA_DIR:-/var/lib/zascarr}"
OPS_DIR="${DATA_DIR}/ops"

# ── 1. Comprobaciones, sin cambiar nada ──────────────────────────────────────────────────────────
OPS1=0; OPS4=0
[[ -f "${UNIDADES}/zascarr-ops.socket" ]] && OPS1=1
[[ -f "${UNIDADES}/zascarr-actualizar.socket" ]] && OPS4=1
if (( ! OPS1 && ! OPS4 )); then
    say "No hay nada que separar: ni la copia ni la actualización desde la interfaz están instaladas."
    exit 0
fi
[[ -d "${OPS_DIR}" && ! -L "${OPS_DIR}" ]] || die "No encuentro la carpeta ${OPS_DIR}. No se ha cambiado nada."
for orden in systemctl docker getent groupadd python3; do
    command -v "${orden}" >/dev/null 2>&1 || die "No encuentro ${orden}. No se ha cambiado nada."
done

if [[ "$(docker inspect "${CONTENEDOR}" --format '{{.State.Running}}' 2>/dev/null)" != "true" ]]; then
    die "ZascArr no está en marcha: arráncalo antes. No se ha cambiado nada."
fi
# Una versión anterior no adoptaría el grupo nuevo y se quedaría sin los dos botones.
docker exec "${CONTENEDOR}" grep -q adoptar_grupo_ops /entrypoint.sh 2>/dev/null \
    || die "La versión de ZascArr instalada no conoce este cambio. Actualiza antes: sudo bash scripts/update.sh --rama main. No se ha cambiado nada."

# SECURITY: un grupo con miembros, o principal de alguna cuenta, volvería a compartir las claves.
if linea="$(getent group "${GRUPO_OPS}")"; then
    gid="$(cut -d: -f3 <<<"${linea}")"
    if [[ -n "$(cut -d: -f4 <<<"${linea}")" ]] \
        || getent passwd | cut -d: -f4 | grep -qxF -- "${gid}"; then
        die "El grupo ${GRUPO_OPS} ya existe y lo usa alguna cuenta. Quítale los miembros antes. No se ha cambiado nada."
    fi
fi

claves() {
    (( OPS1 )) && printf '%s\n' "${OPS_DIR}/ops.key"
    (( OPS4 )) && printf '%s\n' "${OPS_DIR}/actualizar.key"
    return 0
}

ficheros_separados() {
    local ruta
    [[ "$(stat -c %G "${OPS_DIR}")" == "${GRUPO_OPS}" ]] || return 1
    while IFS= read -r ruta; do
        [[ -f "${ruta}" && "$(stat -c %G "${ruta}")" == "${GRUPO_OPS}" ]] || return 1
    done < <(claves)
    for ruta in "${UNIDADES}/zascarr-ops.socket" "${UNIDADES}/zascarr-actualizar.socket"; do
        [[ ! -f "${ruta}" ]] || grep -qx "SocketGroup=${GRUPO_OPS}" "${ruta}" || return 1
    done
    if (( OPS4 )); then
        grep -qx "Group=${GRUPO_OPS}" "${UNIDADES}/zascarr-actualizar@.service" || return 1
    fi
}

# ¿Tiene el grupo el PROCESO de la app, y no solo la cuenta? Se mira en /proc: la cuenta ya lo tendría aunque
# la app hubiera arrancado antes del cambio.
app_con_grupo() {
    local gid
    gid="$(getent group "${GRUPO_OPS}" | cut -d: -f3)"
    [[ "${gid}" =~ ^[0-9]+$ ]] || return 1
    # shellcheck disable=SC2016  # se expande dentro del contenedor
    docker exec "${CONTENEDOR}" sh -c '
        uid="$(id -u zascarr)"
        for estado in /proc/[0-9]*/status; do
            grep -qE "^Uid:[[:space:]]+${uid}[[:space:]]" "${estado}" 2>/dev/null || continue
            grep -qE "^Groups:(.*[[:space:]])?$1([[:space:]]|\$)" "${estado}" && exit 0
        done
        exit 1' _ "${gid}"
}

SEPARADOS=0
if ficheros_separados; then SEPARADOS=1; fi
if (( SEPARADOS )) && app_con_grupo; then
    say "Sin cambios: las claves de mantenimiento ya tienen su propio grupo."
    exit 0
fi

if (( DRY_RUN )); then
    if (( ! SEPARADOS )); then
        say "[dry-run] parar los sockets y crear el grupo ${GRUPO_OPS}, sin miembros"
        say "[dry-run] dar ${OPS_DIR} a root:${GRUPO_OPS} y crear claves nuevas: $(claves | tr '\n' ' ')"
        say "[dry-run] refrescar las unidades de systemd"
    fi
    say "[dry-run] reiniciar ${CONTENEDOR} y volver a arrancar los sockets"
    exit 0
fi
if (( ! YES )); then
    say "Se crearán claves de mantenimiento nuevas y ZascArr se reiniciará (unos segundos sin servicio)."
    read -r -p "¿Seguir? [s/N] " respuesta
    [[ "${respuesta}" == "s" || "${respuesta}" == "S" ]] || die "Cancelado."
fi

# ── 2. Ninguna otra operación a la vez ───────────────────────────────────────────────────────────
tomar_cerrojo_operaciones || exit $?

# ── 3. Sockets parados mientras cambian las claves ───────────────────────────────────────────────
ACTIVOS=()
HECHO=0
al_salir() {
    local codigo=$? socket
    trap - EXIT
    for socket in "${ACTIVOS[@]}"; do
        if ! systemctl is-active --quiet "${socket}" && ! systemctl start "${socket}"; then
            echo "No se pudo arrancar ${socket}. Hazlo con: sudo systemctl start ${socket}" >&2
            codigo=1
        fi
    done
    if (( ! HECHO )); then
        (( codigo != 0 )) || codigo=1
        echo "No ha terminado. Vuelve a ejecutarlo: sudo bash scripts/separar_grupo_ops.sh" >&2
    fi
    exit "${codigo}"
}
trap al_salir EXIT

if (( ! SEPARADOS )); then
    for socket in zascarr-ops.socket zascarr-actualizar.socket; do
        if systemctl is-active --quiet "${socket}"; then
            ACTIVOS+=("${socket}")
            systemctl stop "${socket}"
        fi
    done
    vivas="$(systemctl list-units --all --state=active,activating,deactivating,reloading --no-legend \
        'zascarr-ops@*' 'zascarr-restaurar@*' 'zascarr-actualizar*')"
    [[ -z "${vivas}" ]] || die "Hay una tarea de mantenimiento en marcha; espera a que termine. Las claves no han cambiado."

    # ── 4. Grupo, carpeta y claves ───────────────────────────────────────────────────────────────
    getent group "${GRUPO_OPS}" >/dev/null || groupadd --system "${GRUPO_OPS}"
    chown "root:${GRUPO_OPS}" "${OPS_DIR}"
    chmod 0750 "${OPS_DIR}"
    while IFS= read -r clave; do
        # SECURITY: el temporal nace 0600 y recibe el grupo nuevo antes de tomar el nombre definitivo, así que el
        # grupo anterior no puede leer la clave nueva en ningún momento. Nunca se imprime ni va en argumentos.
        tmp="$(umask 077; mktemp "${OPS_DIR}/.${clave##*/}.XXXXXX")"
        if ! python3 -c 'import secrets; print(secrets.token_hex(32))' > "${tmp}" \
            || [[ "$(stat -c %s "${tmp}")" != 65 ]] \
            || ! chown "root:${GRUPO_OPS}" "${tmp}" \
            || ! chmod 0440 "${tmp}" \
            || ! mv -f "${tmp}" "${clave}"; then
            rm -f "${tmp}"
            die "No se pudo crear la clave nueva ${clave##*/} (¿disco lleno?)."
        fi
    done < <(claves)
    for estado in "${OPS_DIR}"/*.json; do
        [[ -f "${estado}" && ! -L "${estado}" ]] || continue
        chgrp -h "${GRUPO_OPS}" "${estado}"
    done

    # ── 5. Unidades: los instaladores toman el grupo de la carpeta ───────────────────────────────
    if (( OPS1 )); then bash "${SCRIPT_DIR}/instalar_ops.sh" --refrescar; fi
    if (( OPS4 )); then bash "${SCRIPT_DIR}/instalar_actualizacion_ops4.sh" --refrescar; fi
    ficheros_separados || die "Los ficheros no han quedado como se esperaba."
fi

# ── 6. La app adopta el grupo al arrancar ────────────────────────────────────────────────────────
say "Reiniciando ZascArr..."
docker restart "${CONTENEDOR}" >/dev/null
salud=""
for _ in $(seq 60); do
    salud="$(docker inspect "${CONTENEDOR}" --format '{{.State.Health.Status}}')"
    [[ "${salud}" != "healthy" ]] || break
    sleep 2
done
[[ "${salud}" == "healthy" ]] || die "ZascArr no ha vuelto a estar listo a tiempo."
app_con_grupo || die "ZascArr ha arrancado sin el grupo ${GRUPO_OPS}."

HECHO=1
say "Listo: las claves de mantenimiento son nuevas y solo las leen root y ZascArr."

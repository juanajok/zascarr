#!/usr/bin/env bash
# instalar_actualizacion_ops4.sh — provisiona OPS4 sin habilitarlo por defecto.
#
# Crea clave dedicada y registro durable, copia auxiliar/módulos/unidades y,
# solo con --activar, habilita el socket. No cambia la UI ni la bandera
# OPS4_ACTUALIZACION_HABILITADA. Con --dry-run no escribe; --quitar retira
# unidades y binarios, conservando clave/datos salvo --borrar-clave.
# --refrescar (lo usa update.sh, ADR 0030): si ya está instalado, copia lo que
# cambió y, solo entonces, recarga systemd y reinicia el socket si estaba activo. No
# toma el cerrojo de operaciones (lo hereda de update.sh): a mano, úsalo solo
# sin ninguna operación en curso.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ZASCARR_ROOT="${ZASCARR_ROOT:-$(cd "${REPO_DIR}/.." && pwd)}"
ENV_FILE="${ENV_FILE:-${ZASCARR_ROOT}/.env}"
DATA_DIR="${OPS4_DATA_DIR:-${ZASCARR_DATA_DIR:-/var/lib/zascarr}}"
BACKUP_DIR="${ZASCARR_BACKUP_DIR:-/var/backups/zascarr/postgres}"
DEST_TMPFILES="/etc/tmpfiles.d"
OPS_DIR="${DATA_DIR}/ops"
OPS4_DIR="${DATA_DIR}/ops4"
DEST_AUX="/usr/local/lib/zascarr/zascarr-actualizar-aux"
DEST_LIB="/usr/local/lib/zascarr"
DEST_SBIN="/usr/local/sbin"
DEST_UNITS="/etc/systemd/system"
leer_env() { [[ -f "${ENV_FILE}" ]] && sed -n "s/^$1=//p" "${ENV_FILE}" | tail -1 | tr -d "\"'" || true; }
GRUPO="${OPS4_GROUP:-${OPS_GROUP:-}}"
# #1420: con el grupo propio ya puesto (separar_grupo_ops.sh), se conserva.
if [[ -z "${GRUPO}" && "$(stat -c %G "${OPS_DIR}" 2>/dev/null)" == "zascarr-ops" ]]; then
    GRUPO="zascarr-ops"
fi
if [[ -z "${GRUPO}" ]]; then
    gid="$(leer_env PGID)"; gid="${gid:-1000}"
    GRUPO="$(getent group "${gid}" 2>/dev/null | cut -d: -f1 || true)"
fi
if [[ -z "${GRUPO}" ]] || ! getent group "${GRUPO}" >/dev/null 2>&1; then
    echo "No se pudo resolver el grupo de servicio (PGID/.env u OPS4_GROUP); no se instala nada." >&2
    exit 1
fi
if [[ "${DATA_DIR}${REPO_DIR}${BACKUP_DIR}" == *[[:space:]]* ]]; then
    echo "Las rutas de datos, repo y copias no pueden contener espacios ni saltos de línea." >&2
    exit 1
fi
if [[ "${ZASCARR_PRUEBAS:-}" == "1" ]]; then
    DEST_AUX="${OPS4_DEST_AUX:-${DEST_AUX}}"
    DEST_LIB="${OPS4_DEST_LIB:-${DEST_LIB}}"
    DEST_SBIN="${OPS4_DEST_SBIN:-${DEST_SBIN}}"
    DEST_UNITS="${OPS4_DEST_UNIDADES:-${DEST_UNITS}}"
    DEST_TMPFILES="${OPS4_DEST_TMPFILES:-${DEST_TMPFILES}}"
fi

DRY_RUN=0; YES=0; ACTIVAR=0; SIN_SYSTEMD=0; QUITAR=0; BORRAR_CLAVE=0; REFRESCAR=0
for arg in "$@"; do
    case "${arg}" in
        --dry-run) DRY_RUN=1 ;;
        --yes|-y) YES=1 ;;
        --activar) ACTIVAR=1 ;;
        --sin-systemd) SIN_SYSTEMD=1 ;;
        --quitar) QUITAR=1 ;;
        --borrar-clave) BORRAR_CLAVE=1 ;;
        --refrescar) REFRESCAR=1 ;;
        -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
        *) echo "Opción desconocida: ${arg}" >&2; exit 2 ;;
    esac
done
if (( BORRAR_CLAVE )) && (( ! QUITAR )); then
    echo "--borrar-clave solo se usa con --quitar." >&2; exit 2
fi
if (( REFRESCAR )) && (( QUITAR || ACTIVAR || BORRAR_CLAVE || DRY_RUN )); then
    echo "--refrescar no se combina con --quitar, --activar, --borrar-clave ni --dry-run." >&2
    exit 2
fi
if (( ! DRY_RUN )) && [[ "${ZASCARR_PRUEBAS:-}" != "1" ]]; then
    [[ "$(id -u)" -eq 0 ]] || { echo "Ejecútalo con sudo." >&2; exit 1; }
fi
if ! getent group "${GRUPO}" >/dev/null 2>&1; then
    echo "No existe el grupo ${GRUPO}; no se instala nada." >&2; exit 1
fi

say() { printf '%s\n' "$*"; }
run() {
    if (( DRY_RUN )); then
        printf '[dry-run] %s\n' "$*"
    else
        "$@"
    fi
}
sustituir() {
    shopt -u patsub_replacement 2>/dev/null || true
    local texto
    texto="$(cat "$1"; printf x)"
    texto="${texto%x}"
    texto="${texto//@ZASCARR_DATA_DIR@/${DATA_DIR}}"
    texto="${texto//@GRUPO@/${GRUPO}}"
    texto="${texto//@REPO@/${REPO_DIR}}"
    texto="${texto//@BACKUP_DIR@/${BACKUP_DIR}}"
    if [[ "${texto}" =~ @[A-Z_]+@ ]]; then
        echo "Marcadores sin sustituir en $1" >&2; return 1
    fi
    printf '%s' "${texto}"
}
copiar() {
    local origen="$1" destino="$2" modo="$3" tmp
    tmp="$(mktemp)"
    if [[ "${origen}" == *.service || "${origen}" == *.socket ]]; then
        sustituir "${origen}" > "${tmp}"
    else
        cat "${origen}" > "${tmp}"
    fi
    run install -D -m "${modo}" "${tmp}" "${destino}"
    rm -f "${tmp}"
}
crear_dirs() {
    local d
    for d in "${DATA_DIR}/update-home" "${DATA_DIR}/update-docker"; do
        if [[ -L "${d}" ]]; then
            echo "${d} es un enlace; no se instala nada." >&2; exit 1
        fi
    done
    if [[ -L "${DATA_DIR}/update-home/.gitconfig" ]]; then
        echo "La configuración de Git es un enlace; no se instala nada." >&2; exit 1
    fi
    run install -d -m 0750 "${OPS_DIR}"
    run install -d -m 0700 "${OPS4_DIR}"
    run install -d -m 0700 "${OPS4_DIR}/consumidos"
    run install -d -m 0700 "${OPS4_DIR}/intentos"
    run install -d -m 0700 "${DATA_DIR}/update-home"
    run install -d -m 0700 "${DATA_DIR}/update-docker"
    if [[ ! -f "${DATA_DIR}/update-home/.gitconfig" ]]; then
        run install -m 0600 /dev/null "${DATA_DIR}/update-home/.gitconfig"
    fi
    if (( ! DRY_RUN )) && [[ "${ZASCARR_PRUEBAS:-}" != "1" ]]; then
        chown root:root "${DATA_DIR}/update-home" "${DATA_DIR}/update-docker" \
            "${DATA_DIR}/update-home/.gitconfig"
        chmod 0700 "${DATA_DIR}/update-home" "${DATA_DIR}/update-docker"
        chmod 0600 "${DATA_DIR}/update-home/.gitconfig"
    fi
    run install -d -m 0700 "${BACKUP_DIR}"
    # H-5: la app (PUID:PGID, montaje ro) debe leer el estado 0640 root:<grupo>;
    # el grupo del fichero lo toma el escritor del directorio. Si no se puede
    # fijar el dueño, se aborta: un estado ilegible es "sin noticias" permanente.
    if (( ! DRY_RUN )) && [[ "${ZASCARR_PRUEBAS:-}" != "1" ]]; then
        chown "root:${GRUPO}" "${OPS_DIR}"
    fi
}
crear_clave() {
    local key="${OPS_DIR}/actualizar.key" tmp
    if [[ -f "${key}" ]]; then say "Clave existente: se conserva."; return; fi
    if (( DRY_RUN )); then say "[dry-run] crear ${key} (0440 root:${GRUPO})"; return; fi
    tmp="$(umask 077; mktemp "${OPS_DIR}/.actualizar.key.XXXXXX")"
    python3 -c 'import secrets; print(secrets.token_hex(32))' > "${tmp}"
    chmod 0440 "${tmp}"
    if [[ "${ZASCARR_PRUEBAS:-}" != "1" ]]; then chown "root:${GRUPO}" "${tmp}"; fi
    mv -n "${tmp}" "${key}"
    rm -f "${tmp}"
    say "Clave de actualización creada."
}

# Artefactos de OPS4: «origen relativo al repo|destino|modo».
artefactos_ops4() {
    local modulo unidad
    printf '%s\n' \
        "deploy/ops/zascarr_actualizar_aux.py|${DEST_AUX}|0755" \
        "deploy/ops/estado_actualizar_ops4.py|${DEST_LIB}/zascarr-estado-actualizar-ops4|0755" \
        "deploy/ops/zascarr_actualizar_entrada.py|${DEST_LIB}/zascarr-actualizar-entrada|0755" \
        "deploy/ops/reconciliador_reserva_ops4.py|${DEST_LIB}/zascarr-reconciliar-reserva-ops4|0755"
    for modulo in protocolo_actualizar_v4_ops4.py verificador_autorizacion_ops4.py \
                  registro_repeticiones_ops4.py admision_ops4.py \
                  escritor_estado_actualizar_ops4.py; do
        printf '%s\n' "deploy/ops/${modulo}|${DEST_LIB}/${modulo}|0644"
    done
    for unidad in zascarr-actualizar.socket zascarr-actualizar@.service \
                  zascarr-actualizar.service zascarr-actualizar-trabajo@.service; do
        printf '%s\n' "deploy/systemd/${unidad}|${DEST_UNITS}/${unidad}|0644"
    done
    printf '%s\n' "deploy/systemd/zascarr-ops.tmpfiles.conf|${DEST_TMPFILES}/zascarr-ops.conf|0644"
}

# Sustituye `destino` por el fichero ya preparado si su contenido difiere, de
# forma atómica: temporal en el mismo directorio y `mv -f` (rename). No usa
# `install`, que borra y recrea. Devuelve 0 si escribió, 1 si ya estaba igual y
# 2 si falló algún paso (disco lleno…): entonces borra el temporal y deja el
# destino como estaba. Cada paso se comprueba a mano porque la función se llama
# dentro de un `if`, donde `set -e` no actúa (dictamen SecOps, H5).
copiar_si_cambia() {
    local preparado="$1" destino="$2" modo="$3" directorio tmp
    if [[ -f "${destino}" ]] && cmp -s "${preparado}" "${destino}"; then
        return 1
    fi
    directorio="$(dirname "${destino}")"
    mkdir -p "${directorio}" || return 2
    tmp="$(mktemp "${directorio}/.$(basename "${destino}").XXXXXX")" || return 2
    if ! cat "${preparado}" > "${tmp}" \
        || ! cmp -s "${preparado}" "${tmp}" \
        || ! chmod "${modo}" "${tmp}" \
        || ! mv -f "${tmp}" "${destino}"; then
        rm -f "${tmp}"
        return 2
    fi
    return 0
}

# ── --refrescar (ADR 0030): mismo modelo que OPS1 (FR-27). Sin guarda de unidades
# vivas: puede correr dentro del propio trabajo de actualización, y la exclusión
# la da el cerrojo de operaciones que ya tiene update.sh. No toca clave ni datos
# y nunca instala ni activa. Antes de sustituir nada prepara TODOS los orígenes:
# si falta uno o queda un marcador, no se instala nada (dictamen SecOps, H1).
if (( REFRESCAR )); then
    if [[ ! -e "${DEST_AUX}" ]]; then
        say "Puedes activar la actualización desde la interfaz: sudo bash scripts/instalar_actualizacion_ops4.sh"
        exit 0
    fi
    PREPARACION="$(mktemp -d)"
    trap 'rm -rf "${PREPARACION}"' EXIT
    n=0
    while IFS='|' read -r origen destino modo; do
        n=$((n + 1))
        if [[ -L "${REPO_DIR}/${origen}" || ! -f "${REPO_DIR}/${origen}" ]]; then
            echo "No se refresca nada: falta ${origen} en el repositorio." >&2; exit 1
        fi
        if [[ "${origen}" == *.service || "${origen}" == *.socket ]]; then
            if ! sustituir "${REPO_DIR}/${origen}" > "${PREPARACION}/${n}"; then
                echo "No se refresca nada: ${origen} no se pudo preparar." >&2; exit 1
            fi
        elif ! cat "${REPO_DIR}/${origen}" > "${PREPARACION}/${n}"; then
            echo "No se refresca nada: ${origen} no se pudo leer." >&2; exit 1
        fi
    done < <(artefactos_ops4)
    # RF-5: la sincronización con systemd pendiente se recuerda con una marca que
    # se crea ANTES de sustituir el primer fichero y se borra solo cuando
    # daemon-reload y try-restart han ido bien. Así un fallo se repite en la
    # siguiente pasada sin reiniciar el socket en cada update.sh.
    MARCA="${DEST_LIB}/ops4-sincronizacion-pendiente"
    # N1 (SecOps): la marca nunca se sigue si es un enlace.
    if [[ -L "${MARCA}" ]]; then
        echo "No se refresca nada: ${MARCA} es un enlace; bórralo y vuelve a ejecutarlo." >&2
        exit 1
    fi
    DIFIERE=0
    n=0
    while IFS='|' read -r origen destino modo; do
        n=$((n + 1))
        if [[ ! -f "${destino}" ]] || ! cmp -s "${PREPARACION}/${n}" "${destino}"; then
            DIFIERE=1
        fi
    done < <(artefactos_ops4)
    if (( DIFIERE )) && [[ ! -f "${MARCA}" ]]; then
        if ! { mkdir -p "${DEST_LIB}" && : > "${MARCA}"; } 2>/dev/null; then
            echo "No se refresca nada: no se pudo anotar la recarga pendiente de systemd (${MARCA})." >&2
            exit 1
        fi
    fi
    CAMBIO=0
    n=0
    while IFS='|' read -r origen destino modo; do
        n=$((n + 1))
        resultado=0
        copiar_si_cambia "${PREPARACION}/${n}" "${destino}" "${modo}" || resultado=$?
        case "${resultado}" in
            0) CAMBIO=1 ;;
            1) ;;
            *) echo "El refresco se detuvo: no se pudo escribir ${destino} (¿disco lleno?). No se ha recargado systemd; vuelve a ejecutarlo cuando haya espacio." >&2
               exit 1 ;;
        esac
    done < <(artefactos_ops4)
    PENDIENTE=0
    if [[ -f "${MARCA}" ]] && (( ! SIN_SYSTEMD )); then
        PENDIENTE=1
        systemctl daemon-reload
        systemctl try-restart zascarr-actualizar.socket
        rm -f "${MARCA}"
    fi
    if (( CAMBIO )); then
        say "OPS4 actualizado: ficheros copiados del repositorio."
    elif (( PENDIENTE )); then
        say "Sin cambios en los ficheros; se completó la recarga de systemd pendiente."
    else
        say "Sin cambios: la actualización desde la interfaz ya estaba al día."
    fi
    exit 0
fi

# La retirada tampoco puede ejecutarse con unidades o trabajos vivos. Con
# --quitar, el socket se para ANTES de comprobar (RT-1): así no entra una
# conexión nueva entre la comprobación y la retirada. Si queda otra unidad viva,
# se vuelve a arrancar y no se toca nada (RT-2).
if (( ! DRY_RUN && ! SIN_SYSTEMD )); then
    if ! command -v systemctl >/dev/null 2>&1; then
        echo "No se pudo consultar systemd; no se toca OPS4." >&2; exit 1
    fi
    SOCKET_PARADO=0
    if (( QUITAR )) && systemctl is-active --quiet zascarr-actualizar.socket; then
        systemctl stop zascarr-actualizar.socket
        SOCKET_PARADO=1
    fi
    rearrancar_socket() {
        # N2 (SecOps): si no vuelve a arrancar queda parado (falla cerrado), pero se dice.
        if (( SOCKET_PARADO )) && ! systemctl start zascarr-actualizar.socket; then
            echo "No se pudo volver a arrancar el socket de OPS4: queda parado. Arráncalo con: sudo systemctl start zascarr-actualizar.socket" >&2
        fi
    }
    if ! activas="$(systemctl list-units --all \
        --state=active,activating,deactivating,reloading \
        --no-legend 'zascarr-actualizar*' 2>/dev/null)"; then
        rearrancar_socket
        echo "No se pudo consultar las unidades OPS4; no se toca OPS4." >&2; exit 1
    fi
    if (( QUITAR )); then
        activas="$(grep -v -E '(^|[[:space:]])zascarr-actualizar\.socket[[:space:]]' \
            <<<"${activas}" || true)"
    fi
    if [[ -n "${activas}" ]]; then
        rearrancar_socket
        echo "Hay una unidad OPS4 viva; detén y drena antes de continuar." >&2
        exit 1
    fi
    if ! trabajos="$(systemctl list-jobs --no-legend 2>/dev/null)"; then
        rearrancar_socket
        echo "No se pudo consultar los trabajos de systemd; no se toca OPS4." >&2; exit 1
    fi
    if grep -q 'zascarr-actualizar' <<<"${trabajos}"; then
        rearrancar_socket
        echo "Hay trabajos OPS4 encolados; no se toca OPS4." >&2; exit 1
    fi
fi

if (( QUITAR )); then
    say "Retirando OPS4..."
    if (( ! SIN_SYSTEMD )); then
        run systemctl disable --now zascarr-actualizar.socket 2>/dev/null || true
    fi
    run rm -f "${DEST_UNITS}/zascarr-actualizar.socket" \
        "${DEST_UNITS}/zascarr-actualizar@.service" \
        "${DEST_UNITS}/zascarr-actualizar.service" \
        "${DEST_UNITS}/zascarr-actualizar-trabajo@.service" \
        "${DEST_AUX}" "${DEST_LIB}/protocolo_actualizar_v4_ops4.py" \
        "${DEST_LIB}/verificador_autorizacion_ops4.py" \
        "${DEST_LIB}/registro_repeticiones_ops4.py" \
        "${DEST_LIB}/admision_ops4.py" \
        "${DEST_LIB}/zascarr-actualizar-entrada" \
        "${DEST_LIB}/escritor_estado_actualizar_ops4.py" \
        "${DEST_LIB}/zascarr-estado-actualizar-ops4" \
        "${DEST_LIB}/reconciliador_reserva_ops4.py" \
        "${DEST_LIB}/zascarr-reconciliar-reserva-ops4" \
        "${DEST_SBIN}/zascarr-reconciliar-reserva-ops4" \
        "${DEST_LIB}/ops4-sincronizacion-pendiente"
    if (( ! SIN_SYSTEMD )); then run systemctl daemon-reload || true; fi
    # RT-4: las instalaciones anteriores dejaban el fichero de socket al pararlo. Solo se borra
    # si de verdad es un socket: nunca un fichero normal, un directorio ni un enlace.
    if [[ -S "${OPS_DIR}/actualizar.sock" && ! -L "${OPS_DIR}/actualizar.sock" ]]; then
        run rm -f "${OPS_DIR}/actualizar.sock"
    fi
    if (( BORRAR_CLAVE )); then run rm -f "${OPS_DIR}/actualizar.key"; say "Clave borrada."; else
        say "Se conserva ${OPS_DIR}/actualizar.key."
    fi
    exit 0
fi

# La sustitución de unidades con trabajos vivos no es segura. Se exige una
# consulta correcta a systemd y cero unidades/jobs de OPS4; en caso de duda,
# no se escribe nada. Las actualizaciones posteriores usan --refrescar (ADR 0030).
if (( ! DRY_RUN && ! SIN_SYSTEMD )); then
    if ! command -v systemctl >/dev/null 2>&1; then
        echo "No se pudo consultar systemd; no se instala nada." >&2; exit 1
    fi
    if ! activas="$(systemctl list-units --all --state=active,activating,deactivating,reloading \
        --no-legend 'zascarr-actualizar*' 2>/dev/null)"; then
        echo "No se pudo consultar las unidades OPS4; no se instala nada." >&2; exit 1
    fi
    if [[ -n "${activas}" ]]; then
        echo "Hay una unidad OPS4 activa; detén y drena antes de instalar." >&2
        exit 1
    fi
    if ! trabajos="$(systemctl list-jobs --no-legend 2>/dev/null)"; then
        echo "No se pudo consultar los trabajos de systemd; no se instala nada." >&2
        exit 1
    fi
    if grep -q 'zascarr-actualizar' <<<"${trabajos}"; then
        echo "Hay trabajos OPS4 encolados; no se instala nada." >&2
        exit 1
    fi
fi

say "Repo: ${REPO_DIR}"
say "Datos OPS4: ${OPS4_DIR}"
say "Socket auxiliar: ${OPS_DIR}/actualizar.sock"
if (( ! YES && ! DRY_RUN )); then
    read -r -p "¿Provisionar OPS4 (sin habilitar la UI)? [s/N] " respuesta
    [[ "${respuesta}" == "s" || "${respuesta}" == "S" ]] || { echo "Cancelado."; exit 1; }
fi

crear_dirs
crear_clave
copiar "${REPO_DIR}/deploy/ops/zascarr_actualizar_aux.py" "${DEST_AUX}" 0755
copiar "${REPO_DIR}/deploy/ops/estado_actualizar_ops4.py" \
    "${DEST_LIB}/zascarr-estado-actualizar-ops4" 0755
copiar "${REPO_DIR}/deploy/ops/zascarr_actualizar_entrada.py" \
    "${DEST_LIB}/zascarr-actualizar-entrada" 0755
copiar "${REPO_DIR}/deploy/ops/reconciliador_reserva_ops4.py" \
    "${DEST_LIB}/zascarr-reconciliar-reserva-ops4" 0755
for modulo in protocolo_actualizar_v4_ops4.py verificador_autorizacion_ops4.py \
              registro_repeticiones_ops4.py admision_ops4.py \
              escritor_estado_actualizar_ops4.py; do
    copiar "${REPO_DIR}/deploy/ops/${modulo}" "${DEST_LIB}/${modulo}" 0644
done
# El comando de operador es el nombre fijo de `sbin`; el cuerpo vive en `lib`
# para que encuentre sus módulos y no dependa del PATH de quien lo invoca.
run install -d -m 0755 "${DEST_SBIN}"
run ln -sfn "${DEST_LIB}/zascarr-reconciliar-reserva-ops4" \
    "${DEST_SBIN}/zascarr-reconciliar-reserva-ops4"
for unidad in zascarr-actualizar.socket zascarr-actualizar@.service \
              zascarr-actualizar.service zascarr-actualizar-trabajo@.service; do
    copiar "${REPO_DIR}/deploy/systemd/${unidad}" "${DEST_UNITS}/${unidad}" 0644
done
if (( ! DRY_RUN )); then
    run install -d -m 0755 "${DEST_TMPFILES}"
    run install -m 0644 "${REPO_DIR}/deploy/systemd/zascarr-ops.tmpfiles.conf" \
        "${DEST_TMPFILES}/zascarr-ops.conf"
    if (( ! SIN_SYSTEMD )); then
        run systemd-tmpfiles --create "${DEST_TMPFILES}/zascarr-ops.conf"
    fi
fi

if (( ! SIN_SYSTEMD )); then
    run systemctl daemon-reload
    if (( ACTIVAR )); then
        run systemctl start zascarr-actualizar.socket
        say "Socket iniciado (no persistente). La unidad fija puede ejecutar update.sh si recibe una petición válida."
        say "La bandera de UI depende de OPS4_ACTUALIZACION_HABILITADA (por defecto false)."
    else
        say "Unidades instaladas, NO activadas. Usa --activar para iniciar el socket."
    fi
else
    say "Instalación de archivos completada; systemd omitido (--sin-systemd)."
fi
say "La bandera de UI es OPS4_ACTUALIZACION_HABILITADA (por defecto false)."
say "Reconciliador manual de reservas (solo root, no automático): zascarr-reconciliar-reserva-ops4"

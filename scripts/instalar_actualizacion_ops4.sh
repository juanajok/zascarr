#!/usr/bin/env bash
# instalar_actualizacion_ops4.sh — provisiona OPS4 sin habilitarlo por defecto.
#
# Crea clave dedicada y registro durable, copia auxiliar/módulos/unidades.
# --activar está desactivado; no cambia la UI ni su bandera. Con --dry-run
# no escribe; --quitar con efectos está desactivado hasta aprobar un protocolo
# de retirada segura.
set -euo pipefail
# Los rangos de las validaciones deben ser ASCII, independientemente del locale.
export LC_ALL=C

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
# Estos valores se interpolan literalmente en unidades systemd; restringirlos
# evita inyectar separadores, escapes o especificadores como %n.
for ruta in "${DATA_DIR}" "${REPO_DIR}" "${BACKUP_DIR}"; do
    if [[ ! "${ruta}" =~ ^/[A-Za-z0-9_./-]+$ || "${ruta}" == *//* || \
          "${ruta}" == */./* || "${ruta}" == */../* || \
          "${ruta}" == */. || "${ruta}" == */.. || "${ruta}" == */ ]]; then
        echo "Las rutas deben ser absolutas, normalizadas y aptas para systemd." >&2
        exit 1
    fi
done
if [[ ! "${GRUPO}" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]]; then
    echo "El grupo no se puede interpolar de forma segura en systemd." >&2
    exit 1
fi
if [[ "${ZASCARR_PRUEBAS:-}" == "1" ]]; then
    DEST_AUX="${OPS4_DEST_AUX:-${DEST_AUX}}"
    DEST_LIB="${OPS4_DEST_LIB:-${DEST_LIB}}"
    DEST_SBIN="${OPS4_DEST_SBIN:-${DEST_SBIN}}"
    DEST_UNITS="${OPS4_DEST_UNIDADES:-${DEST_UNITS}}"
    DEST_TMPFILES="${OPS4_DEST_TMPFILES:-${DEST_TMPFILES}}"
fi

DRY_RUN=0; YES=0; ACTIVAR=0; SIN_SYSTEMD=0; QUITAR=0; BORRAR_CLAVE=0
SOLO_MIGRADOR=0
MODULOS=(protocolo_actualizar_v4_ops4.py verificador_autorizacion_ops4.py
         registro_repeticiones_ops4.py admision_ops4.py
         escritor_estado_actualizar_ops4.py ejecutor_ops4.py
         servicios_ops4.py plan_ops4.py catalogo_ops4.py
         reentrada_ops4.py manifiesto_ops4.py guarda_ops4.py
         origenes_ops4.py firma_ops4.py
         migracion_ops4.py identidad_ops4.py ficheros_ops4.py
         render_ops4.py neutralizar_ops4.py sustitucion_ops4.py
         verificacion_ops4.py systemctl_ops4.py cerrojo_ops4.py
         archivar_ops4.py)
for arg in "$@"; do
    case "${arg}" in
        --dry-run) DRY_RUN=1 ;;
        --yes|-y) YES=1 ;;
        --activar) ACTIVAR=1 ;;
        --sin-systemd) SIN_SYSTEMD=1 ;;
        --quitar) QUITAR=1 ;;
        --borrar-clave) BORRAR_CLAVE=1 ;;
        --solo-migrador) SOLO_MIGRADOR=1 ;;
        -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
        *) echo "Opción desconocida: ${arg}" >&2; exit 2 ;;
    esac
done
if (( ACTIVAR )); then
    echo "--activar no está disponible: OPS4 aún no tiene aprobación operativa." >&2
    exit 1
fi
if (( SOLO_MIGRADOR )); then
    echo "--solo-migrador no está disponible: puede sobrescribir módulos de una generación existente." >&2
    exit 1
fi
if (( BORRAR_CLAVE )) && (( ! QUITAR )); then
    echo "--borrar-clave solo se usa con --quitar." >&2; exit 2
fi
if (( SIN_SYSTEMD && ! DRY_RUN )) && [[ "${ZASCARR_PRUEBAS:-}" != "1" ]]; then
    echo "--sin-systemd solo se permite para pruebas aisladas o simulación." >&2
    exit 1
fi
if (( QUITAR && ! DRY_RUN )); then
    echo "--quitar no está disponible: no hay retirada concurrente segura aprobada." >&2
    exit 1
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
    texto="$(cat "$1" && printf x)" || return 1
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
copiar() (
    local origen="$1" destino="$2" modo="$3" tmp
    if (( DRY_RUN )); then
        if [[ "${origen}" == *.service || "${origen}" == *.socket ]]; then
            sustituir "${origen}" >/dev/null
        else
            [[ -f "${origen}" && -r "${origen}" ]] || return 1
        fi
        run install -D -m "${modo}" "${origen}" "${destino}"
        return
    fi
    tmp="$(mktemp)"
    trap 'rm -f -- "${tmp}"' EXIT
    if [[ "${origen}" == *.service || "${origen}" == *.socket ]]; then
        sustituir "${origen}" > "${tmp}"
    else
        cat "${origen}" > "${tmp}"
    fi
    run install -D -m "${modo}" "${tmp}" "${destino}"
    rm -f "${tmp}"
)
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
crear_clave() (
    local key="${OPS_DIR}/actualizar.key" tmp
    if [[ -e "${key}" || -L "${key}" ]]; then
        echo "Hay una clave OPS4 previa; no se acredita ni se modifica en bootstrap." >&2
        return 1
    fi
    if (( DRY_RUN )); then say "[dry-run] crear ${key} (0440 root:${GRUPO})"; return; fi
    tmp="$(umask 077; mktemp "${OPS_DIR}/.actualizar.key.XXXXXX")"
    trap 'rm -f -- "${tmp}"' EXIT
    python3 -c 'import secrets; print(secrets.token_hex(32))' > "${tmp}"
    chmod 0440 "${tmp}"
    if [[ "${ZASCARR_PRUEBAS:-}" != "1" ]]; then chown "root:${GRUPO}" "${tmp}"; fi
    if ! ln -T -- "${tmp}" "${key}"; then
        rm -f "${tmp}"
        echo "No se pudo publicar la clave nueva sin reemplazar otra existente." >&2
        return 1
    fi
    rm -f "${tmp}"
    say "Clave de actualización creada."
)

# La retirada tampoco puede ejecutarse con unidades o trabajos vivos.
if (( ! DRY_RUN && ! SIN_SYSTEMD )); then
    if ! command -v systemctl >/dev/null 2>&1; then
        echo "No se pudo consultar systemd; no se toca OPS4." >&2; exit 1
    fi
    if ! activas="$(systemctl list-units --all \
        --state=active,activating,deactivating,reloading \
        --no-legend 'zascarr-actualizar*' 2>/dev/null)"; then
        echo "No se pudo consultar las unidades OPS4; no se toca OPS4." >&2; exit 1
    fi
    if [[ -n "${activas}" ]]; then
        echo "Hay una unidad OPS4 viva; detén y drena antes de continuar." >&2
        exit 1
    fi
    if ! trabajos="$(systemctl list-jobs --no-legend 2>/dev/null)"; then
        echo "No se pudo consultar los trabajos de systemd; no se toca OPS4." >&2; exit 1
    fi
    if grep -q 'zascarr-actualizar' <<<"${trabajos}"; then
        echo "Hay trabajos OPS4 encolados; no se toca OPS4." >&2; exit 1
    fi
fi

if (( QUITAR )); then
    # No destruir evidencia ni abrir la admisión en una migración pendiente.
    # También se rechazan enlaces simbólicos, incluso si su destino no existe.
    if [[ -e "${OPS4_DIR}/migracion.json" || -L "${OPS4_DIR}/migracion.json" || \
          -e "${OPS4_DIR}/admision-cerrada.json" || -L "${OPS4_DIR}/admision-cerrada.json" ]]; then
        echo "Hay estado de migración o admisión cerrada; no se retira OPS4." >&2
        echo "Conserva el estado y consulta el procedimiento de recuperación." >&2
        exit 1
    fi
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
        "${DEST_LIB}/zascarr-reabrir-admision-ops4" \
        "${DEST_SBIN}/zascarr-reabrir-admision-ops4" \
        "${DEST_LIB}/zascarr-migrar-ops4" \
        "${DEST_SBIN}/zascarr-migrar-ops4" \
        "${DEST_LIB}/ejecutor_ops4.py" \
        "${DEST_LIB}/servicios_ops4.py" \
        "${DEST_LIB}/plan_ops4.py" \
        "${DEST_LIB}/catalogo_ops4.py" \
        "${DEST_LIB}/reentrada_ops4.py" \
        "${DEST_LIB}/manifiesto_ops4.py" \
        "${DEST_LIB}/origenes_ops4.py" \
        "${DEST_LIB}/firma_ops4.py" \
        "${DEST_LIB}/guarda_ops4.py" \
        "${DEST_LIB}/migracion_ops4.py" \
        "${DEST_LIB}/identidad_ops4.py" \
        "${DEST_LIB}/ficheros_ops4.py" \
        "${DEST_LIB}/render_ops4.py" \
        "${DEST_LIB}/neutralizar_ops4.py" \
        "${DEST_LIB}/sustitucion_ops4.py" \
        "${DEST_LIB}/verificacion_ops4.py" \
        "${DEST_LIB}/systemctl_ops4.py" \
        "${DEST_LIB}/cerrojo_ops4.py" \
        "${DEST_LIB}/archivar_ops4.py"
    for sufijo in zascarr-actualizar.service zascarr-actualizar.socket \
                   zascarr-actualizar@.service zascarr-actualizar-trabajo@.service; do
        run rm -f "${DEST_UNITS}/${sufijo}.d/zz-ops4-guarda.conf"
        run rmdir "${DEST_UNITS}/${sufijo}.d" 2>/dev/null || true
    done
    if (( ! SIN_SYSTEMD )); then run systemctl daemon-reload || true; fi
    if (( BORRAR_CLAVE )); then run rm -f "${OPS_DIR}/actualizar.key"; say "Clave borrada."; else
        say "Se conserva ${OPS_DIR}/actualizar.key."
    fi
    exit 0
fi

# La sustitución de unidades con trabajos vivos no es segura. Se exige una
# consulta correcta a systemd y cero unidades/jobs de OPS4; en caso de duda,
# no se escribe nada. Es un prototipo: la migración sigue pendiente.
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
# Un bootstrap no debe reemplazar ni siquiera una instalación parcial.
DESTINOS_EXISTENTES=(
    "${DEST_AUX}" "${DEST_TMPFILES}/zascarr-ops.conf"
    "${DEST_UNITS}/zascarr-actualizar.service"
    "${DEST_UNITS}/zascarr-actualizar.socket"
    "${DEST_UNITS}/zascarr-actualizar@.service"
    "${DEST_UNITS}/zascarr-actualizar-trabajo@.service"
    "${DEST_LIB}/zascarr-estado-actualizar-ops4"
    "${DEST_LIB}/zascarr-actualizar-entrada"
    "${DEST_LIB}/zascarr-reconciliar-reserva-ops4"
    "${DEST_LIB}/zascarr-reabrir-admision-ops4"
    "${DEST_LIB}/zascarr-migrar-ops4"
    "${DEST_SBIN}/zascarr-reconciliar-reserva-ops4"
    "${DEST_SBIN}/zascarr-reabrir-admision-ops4"
    "${DEST_SBIN}/zascarr-migrar-ops4"
)
for modulo in "${MODULOS[@]}"; do
    DESTINOS_EXISTENTES+=("${DEST_LIB}/${modulo}")
done
for destino in "${DESTINOS_EXISTENTES[@]}"; do
    if [[ -e "${destino}" || -L "${destino}" ]]; then
        echo "Ya hay una generación OPS4 instalada o parcial (A o B)." >&2
        echo "No hay una vía de entrega del migrador aprobada todavía." >&2
        exit 1
    fi
done

if (( ! YES && ! DRY_RUN )); then
    read -r -p "¿Provisionar OPS4 (sin habilitar la UI)? [s/N] " respuesta
    [[ "${respuesta}" == "s" || "${respuesta}" == "S" ]] || { echo "Cancelado."; exit 1; }
fi

if [[ -e "${OPS4_DIR}/migracion.json" || -L "${OPS4_DIR}/migracion.json" || \
      -e "${OPS4_DIR}/admision-cerrada.json" || -L "${OPS4_DIR}/admision-cerrada.json" ]]; then
    echo "Hay una generación OPS4 viva (D5 o D3); el instalador es solo bootstrap." >&2
    echo "Conserva el estado y consulta el procedimiento pendiente de revisión." >&2
    exit 1
fi
if [[ -e "${OPS_DIR}/actualizar.key" || -L "${OPS_DIR}/actualizar.key" ]]; then
    echo "Hay una clave OPS4 previa; no se acredita ni se modifica en bootstrap." >&2
    exit 1
fi
for directorio in "${OPS4_DIR}" "${DATA_DIR}/update-home" "${DATA_DIR}/update-docker"; do
    if [[ -e "${directorio}" || -L "${directorio}" ]]; then
        echo "Hay un directorio OPS4 previo; no se acredita ni se modifica en bootstrap." >&2
        exit 1
    fi
done

crear_dirs
crear_clave
copiar "${REPO_DIR}/deploy/ops/zascarr_actualizar_aux.py" "${DEST_AUX}" 0755
copiar "${REPO_DIR}/deploy/ops/estado_actualizar_ops4.py" \
    "${DEST_LIB}/zascarr-estado-actualizar-ops4" 0755
copiar "${REPO_DIR}/deploy/ops/zascarr_actualizar_entrada.py" \
    "${DEST_LIB}/zascarr-actualizar-entrada" 0755
copiar "${REPO_DIR}/deploy/ops/reconciliador_reserva_ops4.py" \
    "${DEST_LIB}/zascarr-reconciliar-reserva-ops4" 0755
copiar "${REPO_DIR}/deploy/ops/reabrir_admision_ops4.py" \
    "${DEST_LIB}/zascarr-reabrir-admision-ops4" 0755
copiar "${REPO_DIR}/deploy/ops/zascarr_migrar_ops4.py" \
    "${DEST_LIB}/zascarr-migrar-ops4" 0755
for modulo in "${MODULOS[@]}"; do
    copiar "${REPO_DIR}/deploy/ops/${modulo}" "${DEST_LIB}/${modulo}" 0644
done
# El comando de operador es el nombre fijo de `sbin`; el cuerpo vive en `lib`
# para que encuentre sus módulos y no dependa del PATH de quien lo invoca.
run install -d -m 0755 "${DEST_SBIN}"
run ln -sfn "${DEST_LIB}/zascarr-reconciliar-reserva-ops4" \
    "${DEST_SBIN}/zascarr-reconciliar-reserva-ops4"
run ln -sfn "${DEST_LIB}/zascarr-reabrir-admision-ops4" \
    "${DEST_SBIN}/zascarr-reabrir-admision-ops4"
run ln -sfn "${DEST_LIB}/zascarr-migrar-ops4" \
    "${DEST_SBIN}/zascarr-migrar-ops4"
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
    say "Unidades instaladas, NO activadas. --activar está bloqueado."
else
    say "Instalación de archivos completada; systemd omitido (--sin-systemd)."
fi
say "La bandera de UI es OPS4_ACTUALIZACION_HABILITADA (por defecto false)."
say "Reconciliador manual de reservas (solo root, no automático): zascarr-reconciliar-reserva-ops4"
say "Diagnóstico de admisión: zascarr-reabrir-admision-ops4 --seco (--si bloqueado)."
say "Migrador OPS4: migración nueva bloqueada hasta acreditar la barrera."

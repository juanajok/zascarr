#!/usr/bin/env bash
# Anota una fase del trabajador OPS4; best-effort, nunca aborta update.sh.
anotar_fase() {
    local fase="$1"
    [[ "${ZASCARR_ACTUALIZAR_UNIDAD:-}" == "1" ]] || return 0
    [[ -n "${ZASCARR_ACTUALIZAR_INTENTO:-}" ]] || return 0
    local programa="${ZASCARR_ESTADO_PROGRAMA:-/usr/local/lib/zascarr/zascarr-estado-actualizar-ops4}"
    [[ -x "${programa}" ]] || return 0
    local ruta="${ZASCARR_OPS_DIR:-/var/lib/zascarr/ops}/actualizar-status.json"
    local sha_destino="${2:-}" sha_actual="${3:-}"
    local argumentos=(--ruta "${ruta}" --fase "${fase}" \
        --intento "${ZASCARR_ACTUALIZAR_INTENTO}")
    [[ -n "${sha_destino}" ]] && argumentos+=(--sha-destino "${sha_destino}")
    [[ -n "${sha_actual}" ]] && argumentos+=(--sha-actual "${sha_actual}")
    "${programa}" "${argumentos[@]}" >/dev/null 2>&1 || true
}

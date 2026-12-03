#!/usr/bin/env bash
# Arnés de pruebas P1/P7/P12 en una VM DESECHABLE. No ejecutar en la Pi.
# Requiere ZASCARR_VM=1, root, systemd y zascarr-migrar-ops4 instalado.
set -euo pipefail

if [[ "${ZASCARR_VM:-}" != "1" ]]; then
    echo "Solo VM desechable: exporta ZASCARR_VM=1. Abortado." >&2
    exit 2
fi
if (( EUID != 0 )); then
    echo "Ejecutar como root en la VM." >&2
    exit 2
fi
for orden in systemctl zascarr-migrar-ops4 git; do
    command -v "${orden}" >/dev/null || { echo "Falta ${orden}." >&2; exit 2; }
done

export ZASCARR_REPO="${ZASCARR_REPO:?exporta ZASCARR_REPO}"
export ZASCARR_SHA_ORIGEN="${ZASCARR_SHA_ORIGEN:-$(git -C "${ZASCARR_REPO}" rev-parse HEAD)}"
export ZASCARR_OPS_DIR="${ZASCARR_OPS_DIR:-/var/lib/zascarr/ops}"
export ZASCARR_OPS4_DIR="${ZASCARR_OPS4_DIR:-/var/lib/zascarr/ops4}"
export ZASCARR_DATA_DIR="${ZASCARR_DATA_DIR:-/var/lib/zascarr}"
export ZASCARR_BACKUP_DIR="${ZASCARR_BACKUP_DIR:-/var/backups/zascarr/postgres}"
export ZASCARR_GRUPO="${ZASCARR_GRUPO:?exporta ZASCARR_GRUPO}"
export ZASCARR_MANIFIESTO="${ZASCARR_MANIFIESTO:?exporta ZASCARR_MANIFIESTO}"
export ZASCARR_MANIFIESTO_FIRMA="${ZASCARR_MANIFIESTO_FIRMA:?exporta ZASCARR_MANIFIESTO_FIRMA}"
unset ZASCARR_MANIFIESTO_SHA256
# Los orígenes admitidos están en deploy/ops/origenes_ops4.py (no en el entorno).
unset ZASCARR_ORIGEN_ADMITIDO

EVIDENCIA="${EVIDENCIA:-/root/ops4-evidencia-$(date +%s)}"
install -d -m 0700 "${EVIDENCIA}"
MARCADOR="${ZASCARR_OPS4_DIR}/admision-cerrada.json"
REGISTRO="${ZASCARR_OPS4_DIR}/migracion.json"

fallo() { echo "FALLO: $*" >&2; exit 1; }
guardar() { tee "${EVIDENCIA}/$1"; }

comprobar_inactivas() {
    local unidad estado
    for unidad in zascarr-actualizar.service zascarr-actualizar.socket; do
        estado=$(systemctl show --property=LoadState --property=ActiveState -- "${unidad}") || fallo "no se pudo consultar ${unidad}"
        case "${estado}" in
            $'LoadState=loaded\nActiveState=inactive'|$'ActiveState=inactive\nLoadState=loaded') ;;
            *) fallo "${unidad} no está cargada e inactiva" ;;
        esac
    done
}

comprobar_inicial() {
    [[ ! -e "${MARCADOR}" && ! -L "${MARCADOR}" ]] || fallo "ya hay marcador; recuperar antes"
    [[ ! -e "${REGISTRO}" && ! -L "${REGISTRO}" ]] || fallo "ya hay registro; recuperar antes"
    comprobar_inactivas
}

ejecutar() {
    local nombre="$1"; shift
    set +e
    "$@" 2>&1 | guardar "${nombre}.json"
    local -a estados=("${PIPESTATUS[@]}")
    set -e
    local codigo="${estados[0]}"
    [[ "${estados[1]}" == 0 ]] || fallo "no se pudo guardar la evidencia de ${nombre}"
    echo "${codigo}" > "${EVIDENCIA}/${nombre}.codigo" || fallo "no se pudo guardar el código de ${nombre}"
    printf '%s: codigo %s\n' "${nombre}" "${codigo}"
    return "${codigo}"
}

echo "Evidencia en ${EVIDENCIA}"
comprobar_inicial

# P1: seco correcto, sin marcador ni registro.
ejecutar p1-seco zascarr-migrar-ops4 --seco || fallo "P1 (seco) falló"
[[ ! -e "${MARCADOR}" && ! -L "${MARCADOR}" ]] || fallo "P1 creó el marcador"
[[ ! -e "${REGISTRO}" && ! -L "${REGISTRO}" ]] || fallo "P1 creó el registro"

# P7: migración completa.
ejecutar p7-si zascarr-migrar-ops4 --si || fallo "P7 (migración) falló"
[[ -e "${REGISTRO}" ]] || fallo "P7 no dejó registro"
grep -q '"fase":"migrada"' "${REGISTRO}" || fallo "P7 no publicó migrada"
[[ ! -e "${MARCADOR}" && ! -L "${MARCADOR}" ]] || fallo "P7 no retiró el marcador"
comprobar_inactivas
cp "${REGISTRO}" "${EVIDENCIA}/p7-migracion.json"

# P12: reentrada verificada tras P7: no-op sin cambios.
ejecutar p12-reentrada zascarr-migrar-ops4 --si || fallo "P12 (reentrada) falló"
grep -q '"motivo":"sin_cambios"' "${EVIDENCIA}/p12-reentrada.json" || fallo "P12 esperaba sin_cambios"
cmp -s "${REGISTRO}" "${EVIDENCIA}/p7-migracion.json" || fallo "P12 reescribió el registro"
[[ ! -e "${MARCADOR}" && ! -L "${MARCADOR}" ]] || fallo "P12 recreó el marcador"

cat <<'FIN'
P1, P7 y P12 correctos. Los casos P2–P6 y P8–P11 requieren pasos manuales
(usuario no root, B1 activo, cerrojo ocupado, identidad/shim alterados,
kill -9 por fase y socket pendiente). Sigue el plan
docs/design/ops4-pruebas-vm.md y guarda la evidencia en el mismo directorio.
FIN

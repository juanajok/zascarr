#!/bin/sh
# =============================================================================
# docker-entrypoint.sh — ajusta el UID/GID del contenedor antes de arrancar.
#
# Bug real (reportado): el contenedor corre fijo como UID 1000 desde el
# Dockerfile, pero el usuario de servicio del host (ZASCARR_USER, por
# defecto "media") es un usuario de SISTEMA creado con `useradd --system`
# — Debian le asigna el UID que tenga libre en su rango de sistema, casi
# nunca 1000. El importador podía COPIAR los archivos del usuario (lectura
# via "otros"), pero no BORRAR el original tras importarlo: borrar exige
# permiso de escritura en el directorio, que "otros" no tiene sobre una
# carpeta `rwxrwsr-x` propiedad de `media:media`.
#
# Mismo patrón que usa toda imagen *arr de LinuxServer.io: PUID/PGID
# ajustan el usuario interno del contenedor en el arranque para que
# coincida con el usuario real del host que ya es dueño de los discos.
# bootstrap.sh resuelve PUID/PGID automáticamente a partir de
# ZASCARR_USER/ZASCARR_GROUP — no hace falta que el coleccionista sepa
# qué es un UID.
# =============================================================================
set -e

# Bug real de producción, confirmado con datos reales (2026-09-25): el
# valor mágico "host-gateway" de extra_hosts (docker-compose.yml) puede
# resolver a la puerta de enlace del puente POR DEFECTO (docker0,
# 172.17.0.1 en el caso real) en vez de a la de la red PERSONALIZADA que
# de verdad usa este contenedor (docker-compose siempre crea una propia,
# p.ej. zascarr_zascarr-internal, gateway 172.18.0.1 en ese mismo caso) —
# host.docker.internal apuntaba a una red que este contenedor ni
# siquiera usa, así que Prowlarr/Transmission/aMule (baremetal en el
# host) eran inalcanzables aunque el firewall y el servicio estuvieran
# bien configurados. Se corrige aquí con la puerta de enlace REAL de la
# propia interfaz del contenedor (vía /proc/net/route, sin depender de
# `ip`/iproute2 — no es una dependencia del Dockerfile; python3 sí lo es
# siempre, es la propia app).
GATEWAY_REAL="$(python3 -c "
import struct, socket
with open('/proc/net/route') as f:
    for line in f.readlines()[1:]:
        campos = line.split()
        if campos[1] == '00000000':
            print(socket.inet_ntoa(struct.pack('<L', int(campos[2], 16))))
            break
" 2>/dev/null || true)"
if [ -n "${GATEWAY_REAL}" ]; then
    # /etc/hosts es un bind-mount especial de Docker: "sed -i" falla con
    # "Device or resource busy" porque reemplaza por renombrado, y no se
    # puede renombrar ENCIMA de un bind-mount (bug real, encontrado en la
    # propia verificación de este fix). Truncar-y-escribir sí funciona.
    grep -v '[[:space:]]host\.docker\.internal$' /etc/hosts > /tmp/hosts.nuevo 2>/dev/null || true
    echo "${GATEWAY_REAL}	host.docker.internal" >> /tmp/hosts.nuevo
    cat /tmp/hosts.nuevo > /etc/hosts
    rm -f /tmp/hosts.nuevo
fi

PUID="${PUID:-1000}"
PGID="${PGID:-1000}"

if [ "$(id -u zascarr)" != "${PUID}" ] || [ "$(id -g zascarr)" != "${PGID}" ]; then
    groupmod -o -g "${PGID}" zascarr
    usermod -o -u "${PUID}" zascarr
    # Solo lo que es del propio contenedor (código y caché de portadas), no
    # los discos del usuario (biblioteca/descargas) — esos los controla el
    # propietario real del host, igual que H5 en bootstrap.sh.
    chown -R zascarr:zascarr /app /config/covers 2>/dev/null || true
fi

# #1420: las claves de mantenimiento pueden tener un grupo propio, distinto del de la biblioteca (PGID). Se toma de
# la carpeta montada. No vale `group_add` en Compose: `setpriv --init-groups` (abajo) descarta los grupos de Docker.
# SECURITY: solo si la carpeta es de root, que es quien elige el grupo; nunca el de root.
adoptar_grupo_ops() {
    [ -d "$1" ] && [ ! -L "$1" ] && [ "$(stat -c %u "$1")" = 0 ] || return 0
    GID_OPS="$(stat -c %g "$1")"
    { [ "${GID_OPS}" != 0 ] && [ "${GID_OPS}" != "${PGID}" ]; } || return 0
    if getent group zascarr-ops >/dev/null 2>&1; then
        groupmod -o -g "${GID_OPS}" zascarr-ops
    else
        groupadd -o -g "${GID_OPS}" zascarr-ops
    fi && usermod -aG zascarr-ops zascarr
}
adoptar_grupo_ops "${OPS_DIR_MONTADO:-/run/zascarr-ops}" || \
    echo "Aviso: ZascArr no puede usar las claves de mantenimiento; la copia y la actualización desde la web no estarán disponibles." >&2

# Si una carpeta montada no existe en el host, Docker la crea como root y la app (que no lo es) no puede
# escribir en ella. Se le cede solo si es de root y está VACÍA, como la deja Docker. Con algo dentro, o de otra
# persona, es de quien la preparó: no se toca y la app explica qué pasa.
# $1 carpeta · $2 permisos · $3 aviso si no se puede (sin la ruta)
ceder_si_la_creo_docker() {
    if [ -d "$1" ] && [ ! -L "$1" ] \
        && [ "$(stat -c %u "$1")" = 0 ] \
        && CONTENIDO="$(ls -A "$1")" && [ -z "${CONTENIDO}" ]; then
        { chown zascarr:zascarr "$1" && chmod "$2" "$1"; } 2>/dev/null || echo "Aviso: $3" >&2
    fi
}
# BL-EXP1: sin esto, exportar a Kavita fallaba.
ceder_si_la_creo_docker "${EXPORT_PATH:-/media/export}" 2775 \
    "no se pudo dar a ZascArr la carpeta de exportación; exportar a Kavita puede fallar."
# #1696: sin esto, los registros no se guardaban en disco. Solo los lee ZascArr (700, como `registro_archivo.py`).
ceder_si_la_creo_docker "${LOG_DIR:-/config/logs}" 700 \
    "no se pudo dar a ZascArr la carpeta de registros; los registros no se guardarán en disco."

# Permisos de lo que ZascArr crea en la biblioteca: con la umask 022 por defecto las carpetas nacían
# 2755 y dueño zascarr, y el coleccionista (otro usuario del mismo grupo, p. ej. por Samba) no podía
# mover ni borrar series enteras desde el PC. Con 002 nacen 2775 / 664: el grupo escribe. La app
# hereda la umask. No toca lo que ya existe (eso lo arregla el operador una vez, ver docs/design).
umask 002

# `setpriv` cambia de usuario y se SUSTITUYE por la app. `runuser` se quedaba como padre y, al parar el
# contenedor, la mataba a los 2 s aunque Docker esperase más (BL-LEC11-D2). A diferencia de él, no fija
# estas variables; `--reset-env` no vale: borraría la configuración que pasa Compose.
export HOME=/home/zascarr USER=zascarr LOGNAME=zascarr
# `runuser` también dejaba en 1024 los archivos y conexiones abiertos; `setpriv` hereda lo que dé Docker,
# que puede ser muchísimo más (H1 de SecOps). Si el máximo de Docker es menor, se queda el suyo.
ulimit -Sn 1024 2>/dev/null || true
exec setpriv --reuid zascarr --regid zascarr --init-groups -- "$@"

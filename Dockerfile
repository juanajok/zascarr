# =============================================================================
# ZascArr — Dockerfile (fix C1 del peer review)
# =============================================================================
# Cambio: uvicorn escucha en 0.0.0.0 dentro del contenedor.
#
# Antes (bug): --host 127.0.0.1 + bridge network SIN ports: publicado en el
# compose => la API quedaba 100% inalcanzable salvo desde dentro del propio
# contenedor (el HEALTHCHECK pasaba, dando falsa sensación de salud).
#
# Ahora: uvicorn en 0.0.0.0 + "127.0.0.1:8000:8000" en el compose. La
# decisión de seguridad ("no exponer a LAN") vive en el lado del host del
# mapeo de puertos, donde es verificable con `ss -tlnp`, no dentro del
# contenedor donde era ciega.
# =============================================================================

FROM python:3.11-slim-trixie AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential libpq-dev libxml2-dev libxslt-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
# `uv.lock` es la única fuente de versiones y hashes. `uv export` genera el
# requirements con hashes que consume pip; así la imagen conserva el mismo
# layout (/usr/local) y las comprobaciones de CI (`pip check`, `pip-audit`)
# sin depender de un venv de uv dentro del contenedor.
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/
COPY pyproject.toml uv.lock ./
RUN uv export --locked --no-dev --no-emit-project --quiet --output-file /tmp/requirements-runtime.txt \
    && pip install --no-cache-dir --prefix=/install --require-hashes -r /tmp/requirements-runtime.txt
COPY src ./src
RUN pip install --no-cache-dir --prefix=/install --no-deps .

FROM python:3.11-slim-trixie AS runtime

# Valor explícito del checkout construido; nunca se deduce de app_version ni del .git.
ARG ZASCARR_BUILD_SHA=""
ENV BUILD_SHA=${ZASCARR_BUILD_SHA}

# BL-LEC7 (ADR 0029): libarchive viene de Debian forky (CVE-2026-14164 corregida; trixie la deja `no-dsa`). Las
# preferencias dejan forky a prioridad 1 salvo `libarchive13t64`, `libarchive-tools` y `libxml2-16` (990). La
# construcción FALLA si libarchive es menor que 3.8.11-1 (D2: mínima, no exacta) o si queda instalado de forky
# cualquier otro paquete (D1). `apt list` nombra forky por su archivo, «testing»; un paquete que también está en
# trixie con la misma versión sale «stable,testing» y no cuenta.
COPY docker/apt/forky.sources /etc/apt/sources.list.d/forky.sources
COPY docker/apt/forky-libarchive.pref /etc/apt/preferences.d/forky-libarchive.pref
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq5 libxml2 libxslt1.1 tini unar libarchive-tools \
    && dpkg --compare-versions "$(dpkg-query -W -f '${Version}' libarchive13t64)" ge 3.8.11-1 \
    && dpkg --compare-versions "$(dpkg-query -W -f '${Version}' libarchive-tools)" ge 3.8.11-1 \
    && DE_FORKY_ESPERADO="libarchive-tools libarchive13t64 libxml2-16" \
    && DE_FORKY="$(apt list --installed 2>/dev/null | awk -F'[/ ]' '$2 == "testing,now" {print $1}' | sort | xargs)" \
    && if [ "${DE_FORKY}" != "${DE_FORKY_ESPERADO}" ]; then \
           echo "BL-LEC7: de forky se esperaba «${DE_FORKY_ESPERADO}» y hay «${DE_FORKY}»" >&2; exit 1; \
       fi \
    && rm -rf /var/lib/apt/lists/* \
    && rm -f /usr/bin/bsdcat /usr/bin/bsdcpio /usr/bin/bsdunzip
# BL-LEC6 (ADR 0028): `bsdtar` (libarchive-tools) es el segundo lector de RAR, solo cuando `unar` no puede
# extraer un archivo (RAR 5 como AIDP 18–21). Del paquete se deja únicamente `bsdtar`: `bsdcat`, `bsdcpio` y
# `bsdunzip` no se usan y se borran por la misma razón que los ejecutables de GNUstep (superficie).
# `unar` (con `lsar`) lee la portada de los .cbr que son RAR (#418): solo en `runtime`, el
# `builder` no lo necesita. Se lanza a demanda por subproceso, así que no cambia el arranque.
# Base Debian trixie (#528): trae `unar`/`lsar` 1.10.8, que conoce `-json-skip-solid-information`.
# Es el flag que evita que un sólido grande repita ~29 KB por entrada y supere el tope de salida.
# `gnustep-base-runtime` es dependencia DURA de `unar` (`--no-install-recommends` no evita sus ejecutables):
# trae demonios de objetos distribuidos (`gdomap`, `gdnc`) y sus ficheros de servicio, y una veintena de
# herramientas (`defaults`, `pl*`, `xmlparse`, `cvtenc`…) que nadie usa aquí y que ampliarían la superficie
# de la imagen (ADR 0015, dictamen SecOps A-1 y C-3). Se borran TODOS los ejecutables y scripts de servicio
# del paquete, por su lista de ficheros y por nombre (trixie añade `gdomap-helper`, `gdomap.service` y
# `gdomap_probes`; `gpbs` no existe en trixie). `lsar`/`unar` solo necesitan las bibliotecas. El job de Docker
# de la CI lo comprueba dentro de la imagen y que los fixtures RAR se siguen leyendo.
RUN dpkg -L gnustep-base-runtime \
        | grep -E '^/(usr/bin|usr/sbin|etc/init\.d|etc/default)/[^/]+$' | xargs -r rm -f \
    && find /usr /etc /var/lib/systemd -type f \( -name 'gdomap*' -o -name gdnc -o -name gpbs -o -name 'gpbs*' \) -delete
# usermod/groupmod (paquete "passwd") y setpriv (paquete "util-linux") ya
# vienen en python:3.11-slim-trixie — sin dependencia nueva.
# #530 C2: trixie arrastra por `gnustep-base-runtime` y sus dependencias herramientas de
# construcción (dpkg-dev, make, patch, binutils, perl) y utilidades que el runtime no usa
# (gnutls-bin, graphviz). Se borran sus ejecutables/scripts; las bibliotecas se conservan (son
# dependencias duras o las carga `unar`). DOS excepciones obligatorias:
#   · `dpkg-architecture`: GNUstep lo invoca EN RUNTIME para DEB_HOST_MULTIARCH; sin él
#     `lsar`/`unar` abortan (SIGABRT). No se borra.
#   · `perl-base` + `libdpkg-perl` + `perl-modules-5.40`: `dpkg-architecture` es un script Perl y
#     necesita el intérprete y sus módulos. Solo se limpian las utilidades del paquete `perl`, no
#     el intérprete. (Sin esta excepción, `lsar`/`unar` dejan de funcionar y la verificación de la
#     imagen lo detecta.)
# Verificado con `lsar`/`unar`, los fixtures y los hostiles en `scripts/comprobar_imagen_rar.py`;
# la CI tiene un presupuesto de 750 MiB.
RUN for paquete in gnutls-bin make patch binutils "binutils-$(dpkg-architecture -qDEB_HOST_GNU_TYPE)" graphviz perl; do \
        dpkg -L "$paquete" 2>/dev/null \
            | grep -E '^/(usr/bin|usr/sbin|etc/init\.d|etc/default|usr/libexec)/[^/]+$' \
            | xargs -r rm -f; \
    done \
    && dpkg -L dpkg-dev 2>/dev/null \
        | grep -E '^/(usr/bin|usr/sbin|etc/init\.d|etc/default|usr/libexec)/[^/]+$' \
        | grep -v '^/usr/bin/dpkg-architecture$' \
        | xargs -r rm -f

RUN groupadd -g 1000 zascarr && \
    useradd -u 1000 -g zascarr -m -s /bin/bash zascarr

# Actualizar las herramientas incluidas en la base: también forman parte del
# inventario que se audita en la imagen de producción.
RUN python -m pip install --no-cache-dir "pip==26.3" "setuptools==84.1.0"
COPY --from=builder /install /usr/local

WORKDIR /app
COPY --chown=zascarr:zascarr alembic.ini .env.example LICENSE ./
COPY --chown=zascarr:zascarr alembic ./alembic
COPY --chown=zascarr:zascarr scripts/comprobar_imagen_rar.py ./scripts/
COPY docker-entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD python -c "import httpx; r = httpx.get('http://localhost:8000/api/health'); r.raise_for_status()"

# Se queda como root a propósito: /entrypoint.sh ajusta PUID/PGID y hace
# `setpriv` a zascarr antes de ejecutar el CMD real — nunca corre la app
# como root. Ver docker-entrypoint.sh para el porqué (bug real de permisos
# entre el UID fijo del contenedor y el usuario de servicio del host).
ENTRYPOINT ["tini", "--", "/entrypoint.sh"]

# 0.0.0.0 ES INTENCIONAL: ver cabecera. La exposición real la decide el
# compose ("127.0.0.1:8000:8000" = solo loopback del host).
# Al parar, las peticiones en curso tienen 5 s; después se cortan y la app se cierra
# (BL-LEC11-D2). Debe quedar bastante por debajo de `stop_grace_period` del compose.
CMD ["python", "-m", "uvicorn", \
     "zascarr.main:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--workers", "1", \
     "--loop", "zascarr.bucle:crear", \
     "--ws", "none", \
     "--log-level", "info", \
     "--timeout-graceful-shutdown", "5"]

EXPOSE 8000

#!/usr/bin/env bash
# Base de datos y contenedor efímeros, sin puertos publicados ni volúmenes del host.
set -euo pipefail

imagen="${1:?Indica la imagen de ZascArr}"
red="zascarr-ci-$$"
db="${red}-db"
app="${red}-app"
clave='prueba@local%:/#?'

docker network create "$red" >/dev/null
limpiar() {
    docker rm -f "$app" "$db" >/dev/null 2>&1 || true
    docker network rm "$red" >/dev/null
}
trap limpiar EXIT

esperar() {
    local intento
    for ((intento=0; intento<30; intento++)); do
        if "$@" >/dev/null 2>&1; then
            return
        fi
        sleep 1
    done
    printf 'No se cumplió la condición: %s\n' "$*" >&2
    docker logs "$app" >&2 || true
    return 1
}

docker run -d --name "$db" --network "$red" --network-alias postgres \
    -e POSTGRES_USER=comics_admin -e POSTGRES_DB=zascarr -e "POSTGRES_PASSWORD=$clave" \
    postgres:15-alpine >/dev/null
esperar docker exec "$db" pg_isready -h 127.0.0.1 -U comics_admin -d zascarr

docker run -d --name "$app" --network "$red" --security-opt no-new-privileges:true \
    --pids-limit 256 --ulimit nofile=65536:65536 -e "ZASCARR_DB_PASSWORD=$clave" "$imagen" >/dev/null
esperar docker exec "$app" python -c '
import httpx
base = "http://127.0.0.1:8000"
assert httpx.get(base + "/api/health").json()["checks"]["database"] == "migration_required"
assert httpx.get(base + "/api/series").status_code == 503
'

docker exec -e "ZASCARR_DB_PASSWORD=$clave" "$app" alembic upgrade head
docker exec -e 'DATABASE_URL=postgresql+asyncpg://comics_admin:prueba%40local%25%3A%2F%23%3F@postgres:5432/zascarr' \
    "$app" alembic current
esperar docker exec "$app" python -c '
import httpx
base = "http://127.0.0.1:8000"
assert httpx.get(base + "/api/health").json()["checks"]["database"] == "ok"
httpx.get(base + "/api/series", follow_redirects=True).raise_for_status()
'
registro="$(docker logs "$app" 2>&1)"
test "$(grep -c 'zascarr.db_recuperada' <<< "$registro")" = 1
if grep -Fq -- "$clave" <<< "$registro"; then
    echo "La contraseña de prueba apareció en los registros" >&2
    exit 1
fi
test "$(docker inspect "$app" --format '{{.RestartCount}}')" = 0

# --- BL-LEC11-D2: usuario, entorno y apagado ordenado -------------------------------------------
fallo() {
    docker logs "$app" 2>&1 | tail -30 >&2
    printf 'FALLO: %s\n' "$*" >&2
    exit 1
}

# El proceso de la app: usuario y grupo pedidos, sin capacidades, con su HOME, colgando de tini y con 1.024
# archivos abiertos como mucho aunque Docker dé más (H1).
comprobar_proceso() {
    docker exec -u zascarr "$app" python -c '
import pathlib, sys
uid, gid = sys.argv[1:]
for p in pathlib.Path("/proc").glob("[0-9]*"):
    try:
        orden = (p / "cmdline").read_bytes().split(b"\0")
    except OSError:
        continue
    if orden[:3] == [b"python", b"-m", b"uvicorn"]:
        break
else:
    sys.exit("no encuentro el proceso de la app")
estado = dict(l.split(":", 1) for l in (p / "status").read_text().splitlines())
entorno = dict(v.split("=", 1) for v in (p / "environ").read_text().split("\0") if "=" in v)
nofile = next(l.split()[3:5] for l in (p / "limits").read_text().splitlines()
              if l.startswith("Max open files"))
visto = (estado["Uid"].split(), estado["Gid"].split(), estado["Groups"].split(), estado["PPid"].strip(),
         int(estado["CapPrm"], 16), int(estado["CapEff"], 16),
         entorno["HOME"], entorno.get("USER"), entorno.get("LOGNAME"), nofile)
esperado = ([uid] * 4, [gid] * 4, [gid], "1", 0, 0, "/home/zascarr", "zascarr", "zascarr",
            ["1024", "65536"])
if visto != esperado:
    sys.exit(f"proceso de la app: {visto}, esperado {esperado}")
' "$1" "$2" || fallo "La app no corre como debe"
}

# Para la app y exige que haya cerrado ella: $1, segundos máximos; $2, cierres vistos hasta ahora.
parar_bien() {
    local inicio=$SECONDS codigo
    docker stop -t 20 "$app" >/dev/null
    codigo="$(docker inspect "$app" --format '{{.State.ExitCode}}')"
    [ "$codigo" != 137 ] || fallo "Docker tuvo que matar la app"
    [ $((SECONDS - inicio)) -le "$1" ] || fallo "La app tardó $((SECONDS - inicio)) s en parar"
    [ "$(docker logs "$app" 2>&1 | grep -c 'Application shutdown complete')" = "$2" ] \
        || fallo "La app no terminó su cierre ordenado"
}

comprobar_proceso 1000 1000
# #1703: el socket de escucha lleva el límite de las conexiones paradas (lo que dice el sistema, no el código).
grep -q '"event": "red.limite_conexion_parada".*"segundos": 360' <<< "$(docker logs "$app" 2>&1)" \
    || fallo "La app no limita las conexiones paradas"
parar_bien 4 1

# Con una descarga lenta en curso (archivo disperso: no ocupa disco).
docker start "$app" >/dev/null
esperar docker exec "$app" python -c '
import httpx
httpx.get("http://127.0.0.1:8000/api/health").raise_for_status()'
docker exec "$app" sh -c 'mkdir -p /media/library && truncate -s 200M /media/library/n1.cbz'
docker exec -u zascarr "$app" python -c '
import asyncio
from uuid import UUID
from zascarr.database import async_session_factory
from zascarr.models import ComicTradition, File, FileFormat, Issue, IssueFormat, Series

async def sembrar():
    async with async_session_factory() as s:
        for fila in (
            Series(id=UUID(int=1), title="Prueba", tradition=ComicTradition.TEBEO),
            Issue(id=UUID(int=2), series_id=UUID(int=1), issue_number="1", format=IssueFormat.SINGLE_ISSUE),
            File(id=UUID(int=3), issue_id=UUID(int=2), file_path="/media/library/n1.cbz", file_name="n1.cbz",
                 file_format=FileFormat.CBZ, file_size_bytes=200 * 1024 * 1024),
        ):
            s.add(fila)
            await s.flush()
        await s.commit()

asyncio.run(sembrar())'
docker exec -d "$app" python -c '
import pathlib, time
from uuid import UUID
import httpx
with httpx.Client(base_url="http://127.0.0.1:8000", timeout=60) as c:
    with c.stream("GET", f"/ui/archivos/{UUID(int=3)}/descargar") as r:
        r.raise_for_status()
        for i, _ in enumerate(r.iter_raw(65536)):
            if i == 5:
                pathlib.Path("/tmp/descargando").touch()
            time.sleep(0.1)'
esperar docker exec "$app" test -e /tmp/descargando
parar_bien 12 2

# Con el usuario de servicio del host: otro UID y otro GID (PUID/PGID). La carpeta de exportación nace como la deja
# Docker cuando no existe: de root, 0755 y vacía (BL-EXP1).
docker rm -f "$app" >/dev/null
docker run -d --name "$app" --network "$red" --security-opt no-new-privileges:true \
    --tmpfs /media/export:mode=0755 \
    --pids-limit 256 --ulimit nofile=65536:65536 -e PUID=1234 -e PGID=1235 -e "ZASCARR_DB_PASSWORD=$clave" "$imagen" >/dev/null
esperar docker exec "$app" python -c '
import httpx
httpx.get("http://127.0.0.1:8000/api/health").raise_for_status()'
comprobar_proceso 1234 1235
docker exec -u zascarr "$app" sh -c '[ "$(stat -c %a:%u:%g /media/export)" = 2775:1234:1235 ] && mkdir /media/export/prueba' \
    || fallo "ZascArr no puede escribir en la carpeta de exportación"

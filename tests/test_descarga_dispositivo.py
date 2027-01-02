"""BL-LEC11: descargar un tebeo al dispositivo (archivos sintéticos en `tmp_path`)."""
from __future__ import annotations

import asyncio
import gc
import http.client
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote
from uuid import uuid4

import pytest
import uvicorn
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from tests.test_pendientes import FakeSession, use_fake_session
from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.main import app
from zascarr.models import File, FileFormat
from zascarr.services import auth as auth_mod

DATOS = bytes(range(256)) * 1200  # ~300 KB: varios tramos de 64 KiB
NO_DISPONIBLE = ("No se puede descargar este archivo. Puede que ya no esté en el disco o que "
                 "no esté vinculado a un número.")


@pytest.fixture(autouse=True)
def _auth_none(monkeypatch):
    ajustes = get_settings().model_copy(update={"auth_mode": "none"})
    monkeypatch.setattr(auth_mod, "get_settings", lambda: ajustes)


def _file(ruta: Path, **extra) -> File:
    campos = {"id": uuid4(), "issue_id": uuid4(), "file_path": str(ruta), "file_name": ruta.name,
              "file_format": FileFormat.CBZ, "is_missing": False, "metadata_": {}}
    return File(**{**campos, **extra})


def _en_disco(tmp_path: Path, nombre: str = "Thorgal 03.cbz", **extra) -> File:
    ruta = tmp_path / nombre
    ruta.write_bytes(DATOS)
    return _file(ruta, **extra)


def _pedir(f: File, **cabeceras: str):
    with use_fake_session(FakeSession(get_map={(File, f.id): f})) as c:
        return c.get(f"/ui/archivos/{f.id}/descargar", headers=cabeceras)


def _nombre(r) -> str:
    valor = r.headers["content-disposition"]
    assert valor.startswith("attachment; ")
    if "filename*=" in valor:
        return unquote(valor.split("filename*=utf-8''", 1)[1])
    return valor.split('filename="', 1)[1].rstrip('"')


def test_descarga_devuelve_los_bytes_del_disco(tmp_path):
    r = _pedir(_en_disco(tmp_path))
    assert r.status_code == 200 and r.content == DATOS
    assert r.headers["content-type"] == "application/octet-stream"
    assert r.headers["content-length"] == str(len(DATOS))
    assert r.headers["accept-ranges"] == "bytes"
    assert r.headers["cache-control"] == "private, no-cache"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["etag"] and r.headers["last-modified"]
    assert _nombre(r) == "Thorgal 03.cbz"
    assert str(tmp_path) not in str(r.headers)


@pytest.mark.parametrize("formato", list(FileFormat))
def test_descarga_admite_todos_los_formatos(tmp_path, formato):
    """El contenido no es un tebeo válido: el lector no lo abriría, pero se descarga igual."""
    r = _pedir(_en_disco(tmp_path, f"x.{formato.value}", file_format=formato))
    assert r.status_code == 200 and r.content == DATOS
    assert _nombre(r) == f"x.{formato.value}"


def test_descarga_por_tramos(tmp_path):
    f = _en_disco(tmp_path)
    r = _pedir(f, Range="bytes=100-70000")
    assert r.status_code == 206 and r.content == DATOS[100:70001]
    assert r.headers["content-range"] == f"bytes 100-70000/{len(DATOS)}"
    assert _pedir(f, Range=f"bytes={len(DATOS)}-").status_code == 416


def test_descarga_no_mezcla_versiones(tmp_path):
    f = _en_disco(tmp_path)
    etag = _pedir(f).headers["etag"]
    seguir = {"Range": "bytes=100-", "If-Range": etag}
    assert _pedir(f, **seguir).status_code == 206
    nuevo = b"otro" * 1000
    Path(f.file_path).write_bytes(nuevo)
    r = _pedir(f, **seguir)
    assert r.status_code == 200 and r.content == nuevo


def test_descarga_no_se_comprime(tmp_path):
    r = _pedir(_en_disco(tmp_path), **{"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert "content-encoding" not in r.headers
    assert r.headers["content-length"] == str(len(DATOS))


@pytest.mark.asyncio
async def test_descarga_libera_la_bd_antes_de_enviar(tmp_path):
    """Una descarga lenta no puede retener una de las pocas conexiones del grupo."""
    f = _en_disco(tmp_path)
    pasos: list[str] = []

    async def _get_db():
        yield FakeSession(get_map={(File, f.id): f})
        pasos.append("bd cerrada")

    peticion = [{"type": "http.request", "body": b"", "more_body": False}]

    async def recibir():
        if peticion:
            return peticion.pop()
        return await asyncio.Event().wait()  # el cliente sigue conectado

    async def enviar(mensaje):
        if mensaje["type"] == "http.response.start":
            pasos.append(str(mensaje["status"]))

    ruta = f"/ui/archivos/{f.id}/descargar"
    app.dependency_overrides[get_db] = _get_db
    try:
        await app({"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
                   "method": "GET", "scheme": "http", "path": ruta, "raw_path": ruta.encode(),
                   "root_path": "", "query_string": b"", "headers": [(b"host", b"localhost")],
                   "client": ("127.0.0.1", 1), "server": ("localhost", 80)}, recibir, enviar)
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert pasos == ["bd cerrada", "200"]


def test_descarga_no_disponible_da_404_sin_ruta(tmp_path):
    bueno = _en_disco(tmp_path)
    ruta = Path(bueno.file_path)
    enlace = tmp_path / "enlace.cbz"
    enlace.symlink_to(ruta)
    carpeta = tmp_path / "carpeta.cbz"
    carpeta.mkdir()
    tuberia = tmp_path / "tuberia.cbz"
    os.mkfifo(tuberia)
    casos = {
        "sin número": _file(ruta, issue_id=None),
        "desaparecido": _file(ruta, is_missing=True),
        "ausente del disco": _file(tmp_path / "no-esta.cbz"),
        "carpeta": _file(carpeta),
        "tubería": _file(tuberia),
        "enlace simbólico": _file(enlace),
    }
    if os.geteuid() != 0:
        cerrado = _en_disco(tmp_path, "cerrado.cbz")
        Path(cerrado.file_path).chmod(0)
        casos["sin permiso"] = cerrado
    respuestas = {caso: _pedir(f) for caso, f in casos.items()}
    with use_fake_session(FakeSession()) as c:
        respuestas["inexistente"] = c.get(f"/ui/archivos/{uuid4()}/descargar")
        assert c.get("/ui/archivos/no-es-uuid/descargar").status_code == 422
    for caso, r in respuestas.items():
        assert r.status_code == 404, caso
        assert NO_DISPONIBLE in r.text, caso
        assert r.headers["cache-control"] == "no-store", caso
        assert "content-disposition" not in r.headers, caso
        assert str(tmp_path) not in r.text, caso


@pytest.mark.parametrize(("guardado", "esperado"), [
    ("Astérix y Obélix.cbz", "Astérix y Obélix.cbz"),
    ('El "jefe".cbz', 'El "jefe".cbz'),
    ("uno\r\nX-Mala: 1.cbz", "unoX-Mala: 1.cbz"),
    ("../../etc/uno.cbz", "uno.cbz"),
    (r"C:\tebeos\uno.cbz", "uno.cbz"),
    (chr(0x202E) + "zbc.uno.cbz", "zbc.uno.cbz"),  # invierte el texto y disfraza la extensión
    ("", "tebeo.cbz"),
    ("..", "tebeo.cbz"),
])
def test_nombre_de_descarga_seguro(tmp_path, guardado, esperado):
    r = _pedir(_en_disco(tmp_path, file_name=guardado))
    assert r.status_code == 200
    assert _nombre(r) == esperado
    assert "x-mala" not in r.headers


def test_descarga_exige_sesion(tmp_path, monkeypatch):
    from zascarr.services.auth import hash_password
    ajustes = get_settings().model_copy(update={
        "auth_mode": "password", "auth_password_hash": hash_password("pw"),
        "secret_key": "s", "auth_session_version": 0})
    monkeypatch.setattr(auth_mod, "get_settings", lambda: ajustes)
    f = _en_disco(tmp_path)
    r = TestClient(app).get(f"/ui/archivos/{f.id}/descargar", follow_redirects=False)
    assert r.status_code in (302, 303, 307)
    assert r.headers["location"].startswith("/login")
    assert DATOS[:256] not in r.content


def test_descarga_no_modifica_nada(tmp_path):
    f = _en_disco(tmp_path)
    antes = Path(f.file_path).stat()
    db = FakeSession(get_map={(File, f.id): f})
    anadidos: list[object] = []
    db.add = anadidos.append
    with use_fake_session(db) as c:
        assert c.get(f"/ui/archivos/{f.id}/descargar").status_code == 200
    despues = Path(f.file_path).stat()
    assert (antes.st_size, antes.st_mtime_ns) == (despues.st_size, despues.st_mtime_ns)
    assert f.is_missing is False and not anadidos
    db.flush.assert_not_awaited()
    db.commit.assert_not_awaited()
    assert [p.name for p in tmp_path.iterdir()] == ["Thorgal 03.cbz"]


@pytest.mark.parametrize(("host", "base_url", "se_explica"), [
    ("192.168.1.10", "", True),
    ("tebeos.local", None, True),
    ("192.168.1.10", "http://192.168.1.10:8000", True),
    ("192.168.1.10", "https://tebeos.example.org", False),
    ("192.168.1.10", "  HTTPS://tebeos.example.org", False),
    ("localhost", "", False),
    ("LOCALHOST", "", False),
    ("127.0.0.1", "", False),
    ("::1", "", False),
    (None, "", True),
])
def test_cuando_se_explica_el_aviso_de_http(host, base_url, se_explica):
    from zascarr.services.descarga_dispositivo import explicar_aviso_de_http

    assert explicar_aviso_de_http(host, base_url) is se_explica


# ── #1588: se entrega el mismo archivo que se comprobó ────────────────────────────────────────


@pytest.fixture
def al_comprobar(monkeypatch):
    """Ejecuta algo justo después de comprobar el archivo y antes de entregarlo; guarda lo que
    devolvió la comprobación."""
    from zascarr.web import descarga_dispositivo as web
    real = web.preparar_descarga
    preparadas: list = []

    def _usar(accion=lambda: None):
        async def _preparar(db, file_id):
            preparadas.append(await real(db, file_id))
            accion()
            return preparadas[-1]
        monkeypatch.setattr(web, "preparar_descarga", _preparar)
        return preparadas
    return _usar


def _sustituir(f: File) -> None:
    nuevo = Path(f.file_path).with_suffix(".nuevo")
    nuevo.write_bytes(b"AJENO" * 60_000)
    nuevo.replace(f.file_path)


@pytest.mark.parametrize("cambio", [_sustituir, lambda f: Path(f.file_path).unlink()],
                         ids=["sustituido", "borrado"])
@pytest.mark.parametrize("cabeceras", [{}, {"Range": "bytes=100-70000"}], ids=["entero", "tramo"])
def test_descarga_entrega_lo_comprobado_aunque_cambie_la_ruta(
        tmp_path, al_comprobar, cambio, cabeceras):
    f = _en_disco(tmp_path)
    al_comprobar(lambda: cambio(f))
    r = _pedir(f, **cabeceras)
    assert r.status_code == (206 if cabeceras else 200)
    assert r.content == (DATOS[100:70001] if cabeceras else DATOS)


@pytest.mark.parametrize(("rango", "estado"), [
    (None, 200), ("bytes=0-9", 206), ("bytes=0-9,500-509", 206),
    (f"bytes={len(DATOS)}-", 416), ("paginas=1-2", 400),
])
def test_descarga_cierra_el_archivo_al_terminar(tmp_path, al_comprobar, rango, estado):
    preparadas = al_comprobar()
    r = _pedir(_en_disco(tmp_path), **({"Range": rango} if rango else {}))
    assert r.status_code == estado
    assert [d.archivo.closed for d in preparadas] == [True]


def test_descarga_que_no_llega_a_entregarse_tampoco_deja_el_archivo_abierto(tmp_path):
    from zascarr.services.descarga_dispositivo import preparar_descarga
    f = _en_disco(tmp_path)
    descarga = asyncio.run(preparar_descarga(FakeSession(get_map={(File, f.id): f}), f.id))
    fd = descarga.archivo.fileno()
    assert os.readlink(f"/proc/self/fd/{fd}") == f.file_path
    del descarga
    gc.collect()
    assert not any(_apunta_a(n, f.file_path) for n in os.listdir("/proc/self/fd"))


def _apunta_a(fd: str, ruta: str) -> bool:
    try:
        return os.readlink(f"/proc/self/fd/{fd}") == ruta
    except OSError:
        return False


def test_descarga_sigue_una_carpeta_enlazada_pero_no_un_archivo_enlazado(tmp_path):
    """D1: la misma regla que el lector."""
    otro_disco = tmp_path / "otro disco"
    otro_disco.mkdir()
    real = _en_disco(otro_disco)
    (tmp_path / "Serie").symlink_to(otro_disco, target_is_directory=True)
    assert _pedir(_file(tmp_path / "Serie" / Path(real.file_path).name)).content == DATOS
    (tmp_path / "enlace.cbz").symlink_to(real.file_path)
    assert _pedir(_file(tmp_path / "enlace.cbz")).status_code == 404


def test_descarga_con_varios_tramos(tmp_path):
    r = _pedir(_en_disco(tmp_path), Range="bytes=0-9,500-519")
    assert r.status_code == 206
    tipo, marca = r.headers["content-type"].split("; boundary=")
    assert tipo == "multipart/byteranges"
    assert int(r.headers["content-length"]) == len(r.content)
    partes = r.content.split(f"--{marca}".encode())
    assert partes[0] == b"" and partes[-1] == b"--" and len(partes) == 4
    for parte, (inicio, fin) in zip(partes[1:3], [(0, 9), (500, 519)], strict=True):
        cabecera, datos = parte.split(b"\r\n\r\n", 1)
        assert f"Content-Range: bytes {inicio}-{fin}/{len(DATOS)}".encode() in cabecera
        assert datos == DATOS[inicio:fin + 1] + b"\r\n"


def test_descarga_de_un_archivo_vacio(tmp_path):
    f = _en_disco(tmp_path)
    Path(f.file_path).write_bytes(b"")
    r = _pedir(f)
    assert r.status_code == 200 and r.content == b"" and r.headers["content-length"] == "0"
    assert _pedir(f, Range="bytes=0-").status_code == 416


@contextmanager
def _servidor(f: File, **opciones):
    """uvicorn de verdad: quien corta una respuesta incompleta es él, no la aplicación."""
    async def _get_db():
        yield FakeSession(get_map={(File, f.id): f})

    servidor = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=0, lifespan="off", log_config=None, ws="none",
        **opciones))
    app.dependency_overrides[get_db] = _get_db
    hilo = threading.Thread(target=servidor.run, daemon=True)
    hilo.start()
    try:
        limite = time.monotonic() + 10
        while not servidor.started:
            assert time.monotonic() < limite and hilo.is_alive(), "uvicorn no arrancó"
            time.sleep(0.02)
        yield servidor.servers[0].sockets[0].getsockname()[1]
    finally:
        servidor.should_exit = True
        hilo.join(10)
        app.dependency_overrides.pop(get_db, None)


def test_descarga_cierra_el_archivo_si_el_cliente_se_va(tmp_path, al_comprobar):
    preparadas = al_comprobar()
    f = _en_disco(tmp_path)
    os.truncate(f.file_path, 64 * 1024 * 1024)
    with _servidor(f) as puerto:
        cliente = http.client.HTTPConnection("127.0.0.1", puerto, timeout=10)
        cliente.request("GET", f"/ui/archivos/{f.id}/descargar")
        r = cliente.getresponse()
        r.read(1000)
        assert [d.archivo.closed for d in preparadas] == [False]
        r.close()
        cliente.close()
        limite = time.monotonic() + 10
        while not preparadas[0].archivo.closed and time.monotonic() < limite:
            time.sleep(0.02)
        assert preparadas[0].archivo.closed


@pytest.mark.asyncio
async def test_la_respuesta_cierra_el_archivo_si_falla_el_envio(tmp_path):
    from zascarr.services.descarga_dispositivo import preparar_descarga
    from zascarr.web.descarga_dispositivo import RespuestaDeArchivo
    f = _en_disco(tmp_path)
    descarga = await preparar_descarga(FakeSession(get_map={(File, f.id): f}), f.id)

    async def enviar(_mensaje):
        raise OSError("se cortó la red")

    with pytest.raises(OSError, match="se cortó la red"):
        await RespuestaDeArchivo(descarga)(
            {"type": "http", "method": "GET", "headers": [],
             "asgi": {"version": "3.0", "spec_version": "2.4"}}, None, enviar)
    assert descarga.archivo.closed


def test_descarga_de_un_archivo_que_se_acorta_no_parece_completa(tmp_path):
    """D2: si se acorta a mitad, el cliente ve una descarga rota, no un tebeo entero."""
    f = _en_disco(tmp_path)
    total = 64 * 1024 * 1024
    os.truncate(f.file_path, total)       # hueco: no ocupa disco y no cabe en los búferes de red
    with _servidor(f) as puerto:
        cliente = http.client.HTTPConnection("127.0.0.1", puerto, timeout=10)
        cliente.request("GET", f"/ui/archivos/{f.id}/descargar")
        r = cliente.getresponse()
        assert r.status == 200 and r.getheader("content-length") == str(total)
        r.read(1000)
        os.truncate(f.file_path, 1000)
        with pytest.raises((http.client.IncompleteRead, ConnectionError)):
            r.read()
        cliente.close()


def _con_contrasena(monkeypatch) -> str:
    from zascarr.services.auth import hash_password
    ajustes = get_settings().model_copy(update={
        "auth_mode": "password", "auth_password_hash": hash_password("pw"),
        "secret_key": "s", "auth_session_version": 0})
    monkeypatch.setattr(auth_mod, "get_settings", lambda: ajustes)
    return ajustes.auth_username


def test_descarga_con_autenticacion_basic(tmp_path, monkeypatch):
    usuario = _con_contrasena(monkeypatch)
    f = _en_disco(tmp_path)
    with use_fake_session(FakeSession(get_map={(File, f.id): f})) as c:
        url = f"/ui/archivos/{f.id}/descargar"
        assert c.get(url, auth=(usuario, "pw")).content == DATOS
        mala = c.get(url, auth=(usuario, "otra"), follow_redirects=False)
    assert mala.status_code == 303 and mala.headers["location"].startswith("/login")
    assert mala.content == b""


def test_descarga_rechaza_un_host_no_permitido(tmp_path):
    r = _pedir(_en_disco(tmp_path), Host="malo.example")
    assert r.status_code == 403
    assert DATOS[:256] not in r.content and "content-disposition" not in r.headers


def test_descarga_sin_base_de_datos_da_un_error_claro(tmp_path):
    f = _en_disco(tmp_path)
    db = FakeSession()

    async def _caida(*_a):
        raise OperationalError("SELECT 1", {}, OSError("connection refused"))

    db.get = _caida
    with use_fake_session(db) as c:
        r = c.get(f"/ui/archivos/{f.id}/descargar", headers={"Accept": "text/html"})
    assert r.status_code == 503 and "no puede conectar con su base de datos" in r.text
    assert "content-disposition" not in r.headers and str(tmp_path) not in r.text


def test_descarga_con_zascarr_arrancado_sin_base_de_datos(tmp_path, monkeypatch):
    """#1733: aquí responde `AuthMiddleware`, antes de llegar a la ruta."""
    monkeypatch.setattr(app.state, "db_degraded", True, raising=False)
    r = _pedir(_en_disco(tmp_path), Accept="text/html")
    assert r.status_code == 503
    assert DATOS[:256] not in r.content and "content-disposition" not in r.headers
    assert str(tmp_path) not in r.text


def test_descarga_cierra_el_archivo_si_falla_el_commit(tmp_path, al_comprobar):
    """#1733: la respuesta ya existe, pero no llega a ejecutarse. `preparadas` la mantiene viva:
    si se cierra, no es por el recolector."""
    preparadas = al_comprobar()
    f = _en_disco(tmp_path)

    async def _get_db():
        yield FakeSession(get_map={(File, f.id): f})
        raise OperationalError("COMMIT", {}, OSError("connection reset"))

    app.dependency_overrides[get_db] = _get_db
    try:
        r = TestClient(app).get(f"/ui/archivos/{f.id}/descargar", headers={"Accept": "text/html"})
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 503 and "content-disposition" not in r.headers
    assert [d.archivo.closed for d in preparadas] == [True]


@pytest.mark.asyncio
async def test_descarga_cierra_el_archivo_si_se_cancela_en_el_commit(tmp_path, al_comprobar):
    """#1733: cancelar no lanza una `Exception`; capturar solo esas dejaría el archivo abierto.
    FastAPI deja acabar el `commit` y cancela después."""
    preparadas = al_comprobar()
    f = _en_disco(tmp_path)
    en_commit, acabar_commit = asyncio.Event(), asyncio.Event()
    enviados: list = []

    async def _get_db():
        yield FakeSession(get_map={(File, f.id): f})
        en_commit.set()
        await acabar_commit.wait()

    async def recibir():
        return await asyncio.Event().wait()

    async def enviar(mensaje):
        enviados.append(mensaje)

    ruta = f"/ui/archivos/{f.id}/descargar"
    app.dependency_overrides[get_db] = _get_db
    peticion = asyncio.create_task(app(
        {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1",
         "method": "GET", "scheme": "http", "path": ruta, "raw_path": ruta.encode(),
         "root_path": "", "query_string": b"", "headers": [(b"host", b"localhost")],
         "client": ("127.0.0.1", 1), "server": ("localhost", 80)}, recibir, enviar))
    try:
        await asyncio.wait_for(en_commit.wait(), timeout=10)
        assert [d.archivo.closed for d in preparadas] == [False]
        peticion.cancel()
        await asyncio.sleep(0.05)         # que la cancelación llegue antes de acabar el `commit`
        acabar_commit.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(peticion, timeout=10)
    finally:
        acabar_commit.set()
        peticion.cancel()
        app.dependency_overrides.pop(get_db, None)
    assert enviados == []
    assert [d.archivo.closed for d in preparadas] == [True]


def test_lo_que_se_rechaza_no_se_queda_abierto(tmp_path):
    from zascarr.services.descarga_dispositivo import abrir_comprobado
    with pytest.raises(OSError, match="no es un archivo normal"):
        abrir_comprobado(str(tmp_path))
    assert not any(_apunta_a(n, str(tmp_path)) for n in os.listdir("/proc/self/fd"))


def test_descarga_solo_admite_get(tmp_path):
    f = _en_disco(tmp_path)
    with use_fake_session(FakeSession(get_map={(File, f.id): f})) as c:
        assert c.head(f"/ui/archivos/{f.id}/descargar").status_code == 405

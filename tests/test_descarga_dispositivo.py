"""BL-LEC11: descargar un tebeo al dispositivo (archivos sintéticos en `tmp_path`)."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path
from urllib.parse import unquote
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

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

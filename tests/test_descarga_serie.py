"""BL-LEC13: descargar una serie entera al dispositivo (archivos sintéticos en `tmp_path`)."""
from __future__ import annotations

import asyncio
import io
import os
import re
import time
import traceback
import unicodedata
import zipfile
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from tests.test_pendientes import FakeSession, use_fake_session
from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.main import app
from zascarr.models import ComicTradition, File, FileFormat, Issue, IssueFormat, Series
from zascarr.services import auth as auth_mod

DATOS = bytes(range(256)) * 1200  # ~300 KB: varios tramos de 64 KiB


@pytest.fixture(autouse=True)
def _auth_none(monkeypatch):
    ajustes = get_settings().model_copy(update={"auth_mode": "none"})
    monkeypatch.setattr(auth_mod, "get_settings", lambda: ajustes)


class _Res:
    def __init__(self, filas):
        self._filas = filas

    def all(self):
        return self._filas

    def scalars(self):
        return self


class Biblioteca:
    """Una serie con números y archivos en disco, y la sesión falsa que los devuelve."""

    def __init__(self, tmp_path: Path, titulo: str = "Thorgal"):
        self.carpeta = tmp_path
        self.serie = Series(id=uuid4(), title=titulo, tradition=ComicTradition.FRANCO_BELGIAN)
        self.filas: list[tuple[File, Issue]] = []

    def numero(self, numero: str | None, *archivos, preferido: int | None = None) -> list[File]:
        """Cada archivo: `(nombre, datos)` más, si se quiere, un dict con campos de `File`."""
        issue = Issue(id=uuid4(), series_id=self.serie.id, issue_number=numero, metadata_={},
                      format=IssueFormat.SINGLE_ISSUE)
        nuevos = []
        for nombre, datos, *extra in archivos:
            ruta = self.carpeta / f"{uuid4().hex}"
            ruta.write_bytes(datos)
            campos = {"id": uuid4(), "issue_id": issue.id, "file_path": str(ruta), "file_name": nombre,
                      "file_format": FileFormat(nombre.rsplit(".", 1)[-1]), "is_missing": False,
                      "file_size_bytes": len(datos), "metadata_": {}}
            nuevos.append(File(**{**campos, **(extra[0] if extra else {})}))
        if preferido is not None:
            issue.metadata_ = {"lector_archivo": str(nuevos[preferido].id)}
        self.filas += [(f, issue) for f in nuevos]
        return nuevos

    def sesion(self) -> FakeSession:
        vivos = sorted((f for f, _ in self.filas if not f.is_missing), key=lambda f: f.file_name)
        issues = list({i.id: i for _, i in self.filas}.values())
        return FakeSession(get_map={(Series, self.serie.id): self.serie},
                           exec_queue=[_Res(self.filas), _Res(vivos), _Res(issues), _Res([])])

    @property
    def url(self) -> str:
        return f"/ui/series/{self.serie.id}/descargar"

    def pantalla(self, host: str = "localhost"):
        with use_fake_session(self.sesion()) as c:
            return c.get(self.url, headers={"Host": host})

    def enlaces(self) -> list[str]:
        return re.findall(rf'href="({self.url}/\d+\?v=[0-9a-f]+)"', self.pantalla().text)

    def pedir(self, enlace: str, **cabeceras: str):
        with use_fake_session(self.sesion()) as c:
            return c.get(enlace, headers=cabeceras)


@pytest.fixture
def bib(tmp_path) -> Biblioteca:
    return Biblioteca(tmp_path)


def _zip(r) -> zipfile.ZipFile:
    assert r.status_code == 200, r.text
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert z.testzip() is None
    return z


def _nombre(r) -> str:
    valor = r.headers["content-disposition"]
    assert valor.startswith("attachment; ")
    if "filename*=" in valor:
        return unquote(valor.split("filename*=utf-8''", 1)[1])
    return valor.split('filename="', 1)[1].rstrip('"')


def _texto(html: str) -> str:
    principal = html.split("<main", 1)[1].split("<footer", 1)[0]
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", principal))


async def _asgi(bib: Biblioteca, enlace: str, al_enviar=None, cortar: asyncio.Event | None = None,
                al_cerrar_bd=None):
    """Pide `enlace` a la app completa; devuelve `(mensajes, error)`."""
    async def _get_db():
        yield bib.sesion()
        if al_cerrar_bd:
            al_cerrar_bd()

    peticion = [{"type": "http.request", "body": b"", "more_body": False}]
    mensajes: list[dict] = []

    async def recibir():
        if peticion:
            return peticion.pop()
        await (cortar or asyncio.Event()).wait()
        return {"type": "http.disconnect"}

    async def enviar(mensaje):
        mensajes.append(mensaje)
        if al_enviar:
            await al_enviar(mensaje)

    ruta, _, consulta = enlace.partition("?")
    app.dependency_overrides[get_db] = _get_db
    error = None
    try:
        await app({"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
                   "method": "GET", "scheme": "http", "path": ruta, "raw_path": ruta.encode(),
                   "root_path": "", "query_string": consulta.encode(),
                   "headers": [(b"host", b"localhost")],
                   "client": ("127.0.0.1", 1), "server": ("localhost", 80)}, recibir, enviar)
    except Exception as exc:  # noqa: BLE001 — un corte a mitad puede salir como excepción
        error = exc
    finally:
        app.dependency_overrides.pop(get_db, None)
    return mensajes, error


def _cuerpo(mensajes) -> bytes:
    return b"".join(m.get("body", b"") for m in mensajes if m["type"] == "http.response.body")


def test_serie_zip_contiene_los_originales(bib):
    bib.numero("1", ("uno.cbz", DATOS))
    bib.numero("2", ("dos.cbr", DATOS[::-1]))
    bib.numero("3", ("vacío.cbz", b""))
    (enlace,) = bib.enlaces()
    z = _zip(bib.pedir(enlace))
    assert z.namelist() == ["uno.cbz", "dos.cbr", "vacío.cbz"]
    assert [z.read(n) for n in z.namelist()] == [DATOS, DATOS[::-1], b""]
    assert all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist())


def test_serie_zip_anuncia_su_tamano_exacto(tmp_path):
    bib = Biblioteca(tmp_path, "Astérix")
    bib.numero("1", ("Astérix y Obélix ñ.cbz", DATOS))
    bib.numero("2", ("dos.cbz", DATOS))
    r = bib.pedir(bib.enlaces()[0], **{"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and "content-encoding" not in r.headers
    assert r.headers["content-length"] == str(len(r.content))
    assert r.headers["content-type"] == "application/octet-stream"
    assert r.headers["accept-ranges"] == "none"
    assert r.headers["cache-control"] == "private, no-store"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert _nombre(r) == "Astérix.zip"
    assert str(tmp_path).encode() not in r.content and str(tmp_path) not in str(r.headers)


def test_serie_se_reparte_en_partes(bib, monkeypatch):
    from zascarr.services import descarga_serie as servicio

    monkeypatch.setattr(servicio, "LIMITE_PARTE", 250)
    for n in ("10", "2", "1", "3", "4"):  # el orden es el de lectura, no el de llegada
        bib.numero(n, (f"n{n}.cbz", n.encode() * (100 // len(n))))
    enlaces = bib.enlaces()
    respuestas = [bib.pedir(e) for e in enlaces]
    assert [_zip(r).namelist() for r in respuestas] == [
        ["n1.cbz", "n2.cbz"], ["n3.cbz", "n4.cbz"], ["n10.cbz"]]
    assert [_nombre(r) for r in respuestas] == [f"Thorgal ({i} de 3).zip" for i in (1, 2, 3)]


def test_serie_archivo_grande_va_aparte(bib, monkeypatch):
    from zascarr.services import descarga_serie as servicio

    monkeypatch.setattr(servicio, "LIMITE_PARTE", 250)
    bib.numero("1", ("uno.cbz", b"a" * 250))
    (grande,) = bib.numero("2", ("tomo.cbz", b"b" * 251))
    (sin_tamano,) = bib.numero("3", ("raro.cbz", b"c", {"file_size_bytes": None}))
    html = bib.pantalla().text
    (enlace,) = bib.enlaces()
    assert _zip(bib.pedir(enlace)).namelist() == ["uno.cbz"]
    for f in (grande, sin_tamano):
        assert f'href="/ui/archivos/{f.id}/descargar"' in html
    assert re.search(r"tomo\.cbz \([^)]+\) se descarga aparte", _texto(html))
    assert "raro.cbz se descarga aparte" in _texto(html)


def test_serie_elige_un_archivo_por_numero(bib):
    bib.numero("1", ("a.cbz", b"a"), ("b.cbz", b"b"), preferido=1)
    bib.numero("2", ("c.cbz", b"c"), ("d.cbz", b"d"))
    bib.numero("3", ("f.epub", b"f"), ("e.pdf", b"e"))
    bib.numero("4", ("g.cbz", b"g", {"is_missing": True}), ("h.cbz", b"h"))
    bib.numero("5", ("i.cbz", b"i", {"is_missing": True}))
    bib.numero(None, ("especial.cbz", b"s"))
    nombres = _zip(bib.pedir(bib.enlaces()[0])).namelist()
    assert sorted(nombres) == ["b.cbz", "c.cbz", "e.pdf", "especial.cbz", "h.cbz"]
    assert "1 número no se incluye porque su archivo quizá no esté en el disco." in _texto(bib.pantalla().text)


def test_serie_nombres_dentro_del_zip(tmp_path):
    bib = Biblioteca(tmp_path, "Blanco/Negro\r\nX: 1")
    for i, nombre in enumerate(("Uno.cbz", "uno.CBZ", "uno (2).cbz", "../../etc/x.cbz", r"C:\t\y.cbz", "..")):
        bib.numero(str(i), ("z.cbz", b"%d" % i, {"file_name": nombre}))
    r = bib.pedir(bib.enlaces()[0])
    nombres = _zip(r).namelist()
    assert nombres == ["Uno.cbz", "uno (2).CBZ", "uno (2) (2).cbz", "x.cbz", "y.cbz", "tebeo.cbz"]
    assert len({n.casefold() for n in nombres}) == len(nombres)
    assert _nombre(r) == "Blanco-NegroX: 1.zip"


def test_serie_errores_antes_de_enviar(bib, tmp_path):
    (f, ) = bib.numero("1", ("uno.cbz", DATOS))
    bib.numero("2", ("dos.cbz", DATOS))
    (enlace,) = bib.enlaces()
    with use_fake_session(FakeSession()) as c:
        assert c.get(f"/ui/series/{uuid4()}/descargar").status_code == 404
        assert c.get(f"/ui/series/{uuid4()}/descargar/1?v=0").status_code == 404
    assert bib.pedir(enlace.replace("/1?", "/2?")).status_code == 404
    assert bib.pedir(enlace.replace("/1?", "/0?")).status_code == 404

    vieja = bib.pedir(f"{bib.url}/1?v=0123")
    assert vieja.status_code == 409 and "Vuelve a abrirla para descargarla." in vieja.text
    assert bib.pedir(f"{bib.url}/1").status_code == 409

    ruta = Path(f.file_path)
    ruta.write_bytes(DATOS + b"x")
    cambiado = bib.pedir(enlace)
    ruta.unlink()
    perdido = bib.pedir(enlace)
    ruta.symlink_to(tmp_path / "otro")
    (tmp_path / "otro").write_bytes(DATOS)
    enlazado = bib.pedir(enlace)
    for r in (cambiado, perdido, enlazado):
        assert r.status_code == 409 and "Usa «Actualizar la biblioteca»" in r.text
    for r in (vieja, cambiado, perdido, enlazado):
        assert r.headers["cache-control"] == "no-store" and "content-disposition" not in r.headers
        assert str(tmp_path) not in r.text


@pytest.mark.asyncio
@pytest.mark.parametrize("cambio", ["acorta", "sustituye", "desaparece", "crece", "carpeta"])
async def test_serie_fallo_a_mitad_no_parece_completo(bib, tmp_path, monkeypatch, cambio):
    from zascarr.services import descarga_serie as servicio

    avisos: list[tuple] = []
    monkeypatch.setattr(servicio, "logger", SimpleNamespace(
        warning=lambda *a, **k: avisos.append((a, k))))
    (primero,) = bib.numero("1", ("uno.cbz", DATOS * 4))
    (segundo,) = bib.numero("2", ("dos.cbz", DATOS))
    enlace = bib.enlaces()[0]
    hecho = []

    async def al_enviar(mensaje):
        if mensaje["type"] == "http.response.body" and mensaje.get("body") and not hecho:
            hecho.append(1)
            if cambio == "acorta":
                with open(primero.file_path, "r+b") as f:
                    f.truncate(1000)
            elif cambio == "crece":
                with open(primero.file_path, "ab") as f:
                    f.write(b"x")
            elif cambio == "sustituye":
                nuevo = tmp_path / "nuevo"
                nuevo.write_bytes(b"OTRO" * (len(DATOS) // 4))
                nuevo.replace(segundo.file_path)
            else:
                Path(segundo.file_path).unlink()
                if cambio == "carpeta":
                    Path(segundo.file_path).mkdir()

    mensajes, error = await _asgi(bib, enlace, al_enviar)
    anunciado = int(dict(mensajes[0]["headers"])[b"content-length"])
    assert mensajes[0]["status"] == 200 and hecho
    assert len(_cuerpo(mensajes)) < anunciado
    assert error is not None  # uvicorn corta la conexión al recibirla
    assert b"OTRO" not in _cuerpo(mensajes)
    # La traza completa es lo que el servidor escribe en su registro.
    assert str(tmp_path) not in "".join(traceback.format_exception(error)) and len(avisos) == 1
    assert str(tmp_path) not in repr(avisos) and str(bib.serie.id) in repr(avisos)
    assert not servicio.HUECO.ocupado
    abiertos = [os.readlink(p) for p in Path("/proc/self/fd").iterdir() if p.is_symlink()]
    assert not [a for a in abiertos if a.startswith(str(tmp_path))]


@pytest.mark.asyncio
async def test_serie_parada_se_corta_y_lenta_no(bib, monkeypatch):
    from zascarr.services.descarga_serie import HUECO
    from zascarr.web import descarga_serie as web

    monkeypatch.setattr(web, "SIN_AVANCE", 0.5)
    bib.numero("1", ("uno.cbz", DATOS * 4))
    bib.numero("2", ("dos.cbz", DATOS))
    enlace = bib.enlaces()[0]

    async def lento(mensaje):
        await asyncio.sleep(0.05)

    reloj = asyncio.get_running_loop().time
    antes = reloj()
    mensajes, error = await _asgi(bib, enlace, lento)
    assert reloj() - antes > 0.5  # más que el límite en total, pero avanzando
    assert error is None and zipfile.ZipFile(io.BytesIO(_cuerpo(mensajes))).testzip() is None

    empezada, seguir = asyncio.Event(), asyncio.Event()

    async def parar(mensaje):
        if mensaje.get("body"):
            empezada.set()
            await seguir.wait()

    tarea = asyncio.create_task(_asgi(bib, enlace, parar))
    await asyncio.wait_for(empezada.wait(), 5)
    assert HUECO.ocupado
    await asyncio.sleep(1.5)
    assert not HUECO.ocupado  # sin que el cliente haya hecho nada
    seguir.set()
    mensajes, error = await asyncio.wait_for(tarea, 5)
    assert error is not None
    assert len(_cuerpo(mensajes)) < int(dict(mensajes[0]["headers"])[b"content-length"])


@pytest.mark.asyncio
async def test_serie_dos_a_la_vez_solo_envia_una():
    """Las dos han pasado ya la comprobación previa: decide la toma del hueco al enviar."""
    from fastapi.responses import PlainTextResponse

    from zascarr.services.descarga_serie import HUECO
    from zascarr.web.descarga_serie import RespuestaZip

    seguir = asyncio.Event()
    estados: list[int] = []

    async def recibir():
        return await asyncio.Event().wait()

    async def enviar(mensaje):
        if mensaje["type"] == "http.response.start":
            estados.append(mensaje["status"])
        elif mensaje.get("body") == b"zip":
            await seguir.wait()

    ambito = {"type": "http", "asgi": {"version": "3.0"}, "method": "GET", "headers": []}
    tareas = [asyncio.create_task(RespuestaZip(
        (b for b in [b"zip"]), PlainTextResponse("ocupada", 429), serie="x")(ambito, recibir, enviar))
        for _ in range(2)]
    await asyncio.sleep(0.2)
    assert sorted(estados) == [200, 429] and HUECO.ocupado
    seguir.set()
    await asyncio.wait_for(asyncio.gather(*tareas), 5)
    assert not HUECO.ocupado


def test_serie_nombres_repetidos_por_acentos_y_en_cantidad():
    from zascarr.services.descarga_serie import Elemento, _sin_repetir

    def parte(*nombres):
        return [e.nombre for e in _sin_repetir([Elemento("i", "/x", n, 1, "1") for n in nombres]).elementos]

    compuesta, descompuesta = (unicodedata.normalize(f, "Astérix.cbz") for f in ("NFC", "NFD"))
    assert parte(compuesta, descompuesta) == [
        compuesta, descompuesta.replace(".cbz", " (2).cbz")]
    antes = time.perf_counter()
    muchos = parte(*["a.cbz"] * 10_000)
    assert time.perf_counter() - antes < 5  # con el recuento desde 2 cada vez eran ~20 s
    assert len(set(muchos)) == 10_000 and muchos[-1] == "a (10000).cbz"


@pytest.mark.asyncio
async def test_serie_una_descarga_a_la_vez(bib):
    from zascarr.services.descarga_serie import HUECO

    bib.numero("1", ("uno.cbz", DATOS * 4))
    bib.numero("2", ("dos.cbz", DATOS))
    enlace = bib.enlaces()[0]
    empezada, seguir, cortar = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def parar(mensaje):
        if mensaje.get("body"):
            empezada.set()
            await seguir.wait()

    primera = asyncio.create_task(_asgi(bib, enlace, parar))
    await asyncio.wait_for(empezada.wait(), 5)
    assert HUECO.ocupado
    segunda, _ = await _asgi(bib, enlace)
    assert segunda[0]["status"] == 429
    assert dict(segunda[0]["headers"])[b"cache-control"] == b"no-store"
    assert "Ya se está descargando otra serie." in _cuerpo(segunda).decode()
    assert HUECO.ocupado  # el rechazo no libera el hueco de la primera
    seguir.set()
    mensajes, error = await asyncio.wait_for(primera, 5)
    assert error is None and zipfile.ZipFile(io.BytesIO(_cuerpo(mensajes))).testzip() is None
    assert not HUECO.ocupado

    # El navegador corta con el envío parado: también se libera.
    empezada.clear()
    seguir.clear()
    tercera = asyncio.create_task(_asgi(bib, enlace, parar, cortar))
    await asyncio.wait_for(empezada.wait(), 5)
    cortar.set()
    seguir.set()
    await asyncio.wait_for(tercera, 5)
    assert not HUECO.ocupado


@pytest.mark.asyncio
async def test_serie_libera_la_bd_antes_de_enviar(bib):
    bib.numero("1", ("uno.cbz", DATOS))
    bib.numero("2", ("dos.cbz", DATOS))
    enlace = bib.enlaces()[0]
    pasos: list[str] = []

    async def al_enviar(mensaje):
        if mensaje["type"] == "http.response.start":
            pasos.append(str(mensaje["status"]))

    await _asgi(bib, enlace, al_enviar, al_cerrar_bd=lambda: pasos.append("bd cerrada"))
    assert pasos == ["bd cerrada", "200"]


@pytest.mark.asyncio
async def test_serie_no_acumula_en_memoria(bib, monkeypatch):
    """Con el cliente parado se deja de leer el disco, en vez de llenar la memoria."""
    from zascarr.services import descarga_serie as servicio

    leidos: list[int] = []
    leer = servicio._leer

    def contar(f, n):
        datos = leer(f, n)
        leidos.append(len(datos))
        return datos

    monkeypatch.setattr(servicio, "_leer", contar)
    bib.numero("1", ("uno.cbz", bytes(65536 * 100)))
    bib.numero("2", ("dos.cbz", DATOS))
    enlace = bib.enlaces()[0]
    empezada, seguir = asyncio.Event(), asyncio.Event()

    async def parar(mensaje):
        if mensaje.get("body"):
            assert len(mensaje["body"]) < 2 * 65536
            empezada.set()
            await seguir.wait()

    tarea = asyncio.create_task(_asgi(bib, enlace, parar))
    await asyncio.wait_for(empezada.wait(), 5)
    await asyncio.sleep(0.3)
    parado = len(leidos)
    seguir.set()
    _, error = await asyncio.wait_for(tarea, 10)
    assert error is None and parado <= 8 and len(leidos) > 100


def test_serie_exige_sesion(bib, monkeypatch):
    from zascarr.services.auth import hash_password

    bib.numero("1", ("uno.cbz", DATOS))
    bib.numero("2", ("dos.cbz", DATOS))
    enlace = bib.enlaces()[0]
    ajustes = get_settings().model_copy(update={
        "auth_mode": "password", "auth_password_hash": hash_password("pw"),
        "secret_key": "s", "auth_session_version": 0})
    monkeypatch.setattr(auth_mod, "get_settings", lambda: ajustes)
    for url in (bib.url, enlace):
        r = TestClient(app).get(url, follow_redirects=False)
        assert r.status_code in (302, 303, 307) and r.headers["location"].startswith("/login")
        assert DATOS[:256] not in r.content


def test_serie_no_modifica_nada(bib):
    archivos = bib.numero("1", ("uno.cbz", DATOS)) + bib.numero("2", ("dos.cbz", DATOS))
    enlace = bib.enlaces()[0]

    def estado():
        return [(p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(bib.carpeta.iterdir())]

    antes = estado()
    db = bib.sesion()
    anadidos: list[object] = []
    db.add = anadidos.append
    with use_fake_session(db) as c:
        assert c.get(enlace).status_code == 200
    assert estado() == antes and len(antes) == len(archivos)
    assert not anadidos
    db.flush.assert_not_awaited()
    db.commit.assert_not_awaited()


AYUDA = ("Cada descarga es un ZIP. Descomprímelo en tu dispositivo antes de abrir los tebeos con tu app. "
         "Lo que leas fuera no se marca en ZascArr.")
AVISO_CBR = "Si tu app no abre CBR, usa antes «Convertir los CBR» en la ficha de la serie."
AVISO_HTTP = "Si el navegador avisa de que la descarga no es segura"
PARTES = "partes para que, si se corta, no tengas que empezar de cero."


def test_serie_pantalla_de_descarga(tmp_path, monkeypatch):
    from zascarr.services import descarga_serie as servicio

    monkeypatch.setattr(get_settings(), "base_url", "")
    bib = Biblioteca(tmp_path)
    vacia = bib.pantalla()
    assert vacia.status_code == 200 and vacia.headers["cache-control"] == "no-store"
    assert "Ahora mismo no hay archivos de esta serie que se puedan descargar." in _texto(vacia.text)
    assert AYUDA not in _texto(vacia.text)

    # Un solo número: su descarga directa, sin ZIP.
    (f,) = bib.numero("1", ("uno.cbz", DATOS))
    html = bib.pantalla("192.168.1.10:8000").text
    assert f'href="/ui/archivos/{f.id}/descargar"' in html and not bib.enlaces()
    assert "Thorgal: 1 número, " in _texto(html) and AYUDA not in _texto(html)
    assert _texto(html).count(AVISO_HTTP) == 1

    bib.numero("2", ("dos.cbz", DATOS))
    html = bib.pantalla().text
    texto = _texto(html)
    assert "Thorgal: 2 números, " in texto and "Se descargan los archivos originales." in texto
    assert AYUDA in texto and PARTES not in texto and AVISO_CBR not in texto and AVISO_HTTP not in texto
    assert len(re.findall(r'class="btn primary"', html)) == 1
    assert " download" not in re.search(r"<a [^>]*/descargar/1[^>]*>", html).group(0)

    bib.numero("3", ("tres.cbr", DATOS))
    bib.numero(None, ("especial.cbz", DATOS))
    monkeypatch.setattr(servicio, "LIMITE_PARTE", len(DATOS) * 2)
    html = bib.pantalla().text
    texto = _texto(html)
    assert f"Va en 2 {PARTES}" in texto and AVISO_CBR in texto
    assert "Descargar la parte 1" in texto and "Descargar la parte 2" in texto
    assert "números 1 a 2 · " in texto and "número 3 · " in texto
    assert 'class="btn primary"' not in html
    assert str(tmp_path) not in html


def test_ficha_de_serie_ofrece_la_descarga():
    from jinja2 import Environment

    plantilla = Path("src/zascarr/web/templates/series_detail.html").read_text(encoding="utf-8")
    trozo = re.search(r"{% if hay_descargables %}(.*?){% endif %}", plantilla, re.S)
    assert trozo
    sid = uuid4()
    html = Environment(autoescape=True).from_string(trozo.group(0)).render(
        hay_descargables=True, series=SimpleNamespace(id=sid))
    assert f'<a class="btn sm" href="/ui/series/{sid}/descargar">Descargar la serie al dispositivo</a>' in html

    from zascarr.web.series import hay_algo_que_descargar
    def numero(*faltas):
        return SimpleNamespace(archivos=[SimpleNamespace(falta_en_disco=f) for f in faltas])
    assert hay_algo_que_descargar([numero(True), numero(True, False)])
    assert not hay_algo_que_descargar([numero(True)]) and not hay_algo_que_descargar([])

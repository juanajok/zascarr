"""BL-BIB6: subir, revisar y confirmar una lista CBL."""
from __future__ import annotations

import re
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from tests._cbl import cbl, libro
from zascarr.core.matcher import normalize_title
from zascarr.database import get_db
from zascarr.main import app
from zascarr.models import ReadingList, ReadingListItem
from zascarr.services import listas_cbl, listas_lectura
from zascarr.services.listas_cbl import Fila

SUBIR = "/ui/listas/importar"
CONFIRMAR = "/ui/listas/importar/confirmar"


class Resultado:
    def __init__(self, filas):
        self._filas = list(filas)

    def scalars(self):
        return self

    def all(self):
        return self._filas


class FakeSession:
    def __init__(self, get_map=None, cola=()):
        self.get_map = dict(get_map or {})
        self.cola = list(cola)
        self.nuevas: list = []
        self.commits = 0

    async def get(self, modelo, ident):
        return self.get_map.get((modelo, ident))

    async def execute(self, _statement, *_a):
        return self.cola.pop(0)

    def add(self, objeto):
        if isinstance(objeto, ReadingList):
            objeto.id = objeto.id or uuid4()
        self.nuevas.append(objeto)

    async def flush(self):
        pass

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        pass


def pedir(db, metodo, url, **kw):
    async def _get_db():
        yield db

    app.dependency_overrides[get_db] = _get_db
    try:
        return TestClient(app).request(metodo, url, follow_redirects=False, **kw)
    finally:
        app.dependency_overrides.pop(get_db, None)


def fila(issue, titulo="Aquaman", anio=None, numero="1", cv_numero=None):
    return Fila(issue_id=str(issue), serie_id=str(uuid4()), serie=titulo, start_year=anio,
                volume=None, numero=numero, clave=numero, titulo_norm=normalize_title(titulo),
                cv_numero=cv_numero, cv_serie=None)


@pytest.fixture
def biblioteca(monkeypatch):
    """Sustituye solo las lecturas de la BD; la casación y las plantillas son las reales."""
    filas: list = []

    async def _filas(_db, entradas):
        return filas, {e.numero: e.numero for e in entradas if e.numero}

    monkeypatch.setattr(listas_cbl, "buscar_filas", _filas)
    monkeypatch.setattr(listas_lectura, "listar", AsyncMock(return_value=[]))
    return filas


def subir(db, datos, **campos):
    return pedir(db, "POST", SUBIR, files={"fichero": ("x.cbl", datos, "text/plain")},
                 data=campos)


def test_subir_cbl_muestra_vista_previa_sin_escribir(biblioteca):
    """CA-1, R-1."""
    uuids = [uuid4() for _ in range(3)]
    biblioteca.extend(fila(u, numero=str(n), cv_numero=n) for n, u in enumerate(uuids, 1))
    db = FakeSession()
    r = subir(db, cbl(*(libro(numero=str(n), cv_numero=n) for n in (1, 2, 3))))
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert ("De 3 números del fichero: 3 encontrados, 0 por confirmar y 0 no están en tu "
            "biblioteca.") in r.text
    assert r.text.count("Mismo número en Comic Vine") == 3
    for n, u in enumerate(uuids, 1):
        assert f'name="issue_{n}" value="{u}" checked' in r.text
    assert not db.nuevas and db.commits == 0


def test_vista_previa_textos_y_accesibilidad(biblioteca):
    """CA-20, CA-7, CA-12."""
    a, b, c = uuid4(), uuid4(), uuid4()
    biblioteca.extend([fila(a, numero="1"), fila(b, "Mera", numero="2"),
                       fila(c, "Mera", numero="2")])
    r = subir(FakeSession(), cbl(libro(numero="1"), libro(numero="1"),
                                 libro("Mera", "2", 1986), libro("Nada", "9"),
                                 libro("Nada", None), nombre="N" * 200))
    t = r.text
    assert "<h1>Importar una lista</h1>" in t
    assert "Revisa cómo encaja cada número del fichero con tu biblioteca" in t
    assert 'role="status"' in t
    assert "1 encontrados, 1 por confirmar y 2 no están en tu biblioteca." in t
    assert "1 repetidos solo se añaden una vez." in t
    assert "Repetido: ya aparece antes en el fichero." in t
    assert "<fieldset" in t and "<legend>Mera (1986) #2</legend>" in t
    assert "Ninguno: no añadirlo" in t
    assert re.search(r'type="radio" name="issue_3" value="" checked', t)
    assert "(falta la serie o el número en el fichero)" in t
    assert "No se añaden a la lista. ZascArr no los busca ni los descarga." in t
    assert "No se crean series ni se descarga nada: solo se ordena lo que ya" in t
    assert "Crear una lista nueva" in t and f'value="{"N" * 120}"' in t
    assert 'name="no_estan" value="2"' in t
    assert len(re.findall(r'class="[^"]*\bprimary\b', t)) == 1
    assert "Guardar la lista" in t
    cuerpo = t.split("<main", 1)[1].split("</main>")[0]
    visible = re.sub(r"<[^>]*>", " ", cuerpo).lower()
    assert not re.search(r"\b(issue|match|token)\b", visible)


def test_vista_previa_explica_el_identificador_que_contradice(biblioteca):
    """CA-22, R-12 (R3)."""
    uno = uuid4()
    biblioteca.append(fila(uno, cv_numero=999))
    t = subir(FakeSession(), cbl(libro(cv_numero=111))).text
    assert "0 encontrados, 1 por confirmar" in t
    assert "Mismo nombre y número, pero en Comic Vine figura como otro." in t
    assert re.search(r'type="radio" name="issue_1" value="" checked', t)
    assert f'type="radio" name="issue_1" value="{uno}">' in t
    assert 'type="checkbox"' not in t.split("<main", 1)[1].split("</main>")[0]


def test_subir_cbl_con_destino(biblioteca):
    """§2.4: con destino no hay radios de lista."""
    lista = ReadingList(id=uuid4(), name="Crisis")
    r = subir(FakeSession(get_map={(ReadingList, lista.id): lista}), cbl(libro()),
              destino=str(lista.id))
    assert "Se añadirán al final de «Crisis»." in r.text
    assert f'name="destino" value="{lista.id}"' in r.text
    r = subir(FakeSession(), cbl(libro()), destino=str(uuid4()))
    assert r.status_code == 400 and "La lista ya no existe." in r.text


@pytest.mark.parametrize("datos,texto", [
    (b"", "Elige un fichero CBL."),
    (b"no es xml", "No se puede leer el fichero: no parece una lista CBL."),
    (b"<ComicInfo/>", "No se puede leer el fichero: no parece una lista CBL."),
    (b"<ReadingList><Books/></ReadingList>", "El fichero no trae ningún número."),
    (b"<ReadingList><Books>" + b"<Book/>" * 2001 + b"</Books></ReadingList>",
     "La lista tiene más de 2.000 números. Divídela en partes más pequeñas."),
])
def test_subir_cbl_ilegible_da_error_legible(biblioteca, datos, texto):
    """CA-10, CA-11."""
    r = subir(FakeSession(), datos)
    assert r.status_code == 400 and texto in r.text
    assert "ExpatError" not in r.text and not re.search(r"line \d", r.text)


def test_subir_sin_fichero(biblioteca):
    """§2.7."""
    r = pedir(FakeSession(), "POST", SUBIR, data={"destino": ""})
    assert r.status_code == 400 and "Elige un fichero CBL." in r.text


def test_subir_cbl_grande_da_error_legible(biblioteca):
    """CA-10, R-3: 240 KiB + 1 byte."""
    r = subir(FakeSession(), b"a" * (240 * 1024 + 1))
    assert r.status_code == 400
    assert "El fichero pasa de 240 KB. Divide la lista en partes más pequeñas." in r.text


def test_subir_cbl_inseguro_da_error_de_seguridad(biblioteca):
    """CA-9."""
    r = subir(FakeSession(), b'<!DOCTYPE ReadingList [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
                             b"<ReadingList><Name>&x;</Name></ReadingList>")
    assert r.status_code == 400
    assert "Este fichero trae declaraciones internas que no se aceptan por seguridad." in r.text
    assert "root:" not in r.text


def confirmar(db, **campos):
    return pedir(db, "POST", CONFIRMAR, data=campos)


def _posiciones(db):
    return [(UUID(str(x.issue_id)), x.position) for x in db.nuevas
            if isinstance(x, ReadingListItem)]


def test_confirmar_crea_lista_en_orden_del_fichero():
    """CA-13, R-8: el orden lo da la posición, no el de llegada de los campos."""
    ids = [uuid4() for _ in range(4)]
    db = FakeSession(cola=[Resultado(list(reversed(ids)))])
    r = confirmar(db, destino="nueva", name="Evento", description="", no_estan="1",
                  issue_10=str(ids[3]), issue_2=str(ids[1]), issue_1=str(ids[0]),
                  issue_3=str(ids[2]), issue_4="", otro="ignorado")
    assert r.status_code == 303
    lista = next(x for x in db.nuevas if isinstance(x, ReadingList))
    assert lista.name == "Evento" and db.commits == 1
    assert r.headers["location"] == f"/ui/listas/{lista.id}?guardado=importada&n=4&f=1"
    assert _posiciones(db) == [(u, n) for n, u in enumerate(ids, 1)]


def test_confirmar_en_lista_existente_anade_al_final():
    """CA-14."""
    uno, dos, tres = uuid4(), uuid4(), uuid4()
    lista = ReadingList(id=uuid4(), name="Crisis")
    db = FakeSession(get_map={(ReadingList, lista.id): lista},
                     cola=[Resultado([uno, dos, tres]), Resultado([(dos, 5)])])
    r = confirmar(db, destino=str(lista.id), issue_1=str(uno), issue_2=str(dos),
                  issue_3=str(tres), issue_4=str(uno))
    assert r.headers["location"] == f"/ui/listas/{lista.id}?guardado=importada&n=2&f=0"
    assert _posiciones(db) == [(uno, 6), (tres, 7)]


def test_confirmar_salta_numeros_borrados():
    """CA-15."""
    vivo, borrado = uuid4(), uuid4()
    db = FakeSession(cola=[Resultado([vivo])])
    r = confirmar(db, destino="nueva", name="E", issue_1=str(borrado), issue_2=str(vivo),
                  issue_3="no-es-un-id", no_estan="999999")
    assert r.headers["location"].endswith("&n=1&f=2000")
    assert _posiciones(db) == [(vivo, 1)]


def test_confirmar_sin_numeros_o_con_lista_borrada_o_sin_nombre(monkeypatch):
    """§2.7."""
    monkeypatch.setattr(listas_lectura, "listar", AsyncMock(return_value=[]))
    r = confirmar(FakeSession(), destino="nueva", name="E", issue_1="")
    assert r.status_code == 400 and "No hay ningún número que añadir." in r.text
    uno = uuid4()
    r = confirmar(FakeSession(cola=[Resultado([uno])]), destino=str(uuid4()), issue_1=str(uno))
    assert r.status_code == 400 and "La lista ya no existe." in r.text
    db = FakeSession(cola=[Resultado([uno])])
    r = confirmar(db, destino="nueva", name="  ", issue_1=str(uno))
    assert r.status_code == 400 and "El nombre de la lista no puede estar vacío." in r.text
    assert db.commits == 0


def test_confirmar_admite_dos_mil_campos():
    """R1: Starlette corta en 1.000 campos por defecto."""
    ids = [uuid4() for _ in range(2000)]
    db = FakeSession(cola=[Resultado(ids)])
    r = confirmar(db, destino="nueva", name="Grande",
                  **{f"issue_{n}": str(u) for n, u in enumerate(ids, 1)})
    assert r.status_code == 303 and len(_posiciones(db)) == 2000


def test_confirmar_con_demasiados_campos_pinta_la_pagina():
    """CA-25, R4: el tope de campos no devuelve el JSON en inglés de Starlette."""
    campos = {f"issue_{n}": "" for n in range(1, 2102)}
    r = pedir(FakeSession(), "POST", CONFIRMAR,
              data={"destino": "nueva", "name": "E", **campos})
    assert r.status_code == 400
    assert "La lista trae demasiados campos de una vez. Divídela en partes más pequeñas." in r.text
    assert "Too many fields" not in r.text


def test_importar_no_crea_series_ni_hace_peticiones(biblioteca, monkeypatch):
    """CA-16, R-9."""
    import httpx

    async def _prohibido(*_a, **_k):
        raise AssertionError("ninguna petición saliente")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", _prohibido)
    uno = uuid4()
    biblioteca.append(fila(uno))
    db = FakeSession(cola=[Resultado([uno])])
    assert subir(db, cbl(libro(cv_numero=5), libro("Nueva", "1"))).status_code == 200
    assert confirmar(db, destino="nueva", name="E", issue_1=str(uno)).status_code == 303
    assert {type(x) for x in db.nuevas} == {ReadingList, ReadingListItem}


@pytest.mark.parametrize("query,avisos", [
    ("n=4&f=1", ["Lista importada: 4 números añadidos.",
                 "1 no estaba en tu biblioteca y no se añadió."]),
    ("n=1&f=0", ["Lista importada: 1 número añadido."]),
    ("n=abc&f=1", []),
    ("n=999999&f=1", []),
])
def test_aviso_final_en_la_ficha(monkeypatch, query, avisos):
    """§2.5, CA-13."""
    lista = ReadingList(id=uuid4(), name="Crisis")
    monkeypatch.setattr(listas_lectura, "detalle", AsyncMock(return_value={
        "lista": lista, "items": [], "total": 0, "leidos": 0}))
    r = pedir(FakeSession(), "GET", f"/ui/listas/{lista.id}?guardado=importada&{query}")
    for aviso in avisos:
        assert aviso in r.text
    if not avisos:
        assert "Lista importada" not in r.text
    assert f'href="/ui/listas/{lista.id}/exportar.cbl"' in r.text and "Exportar a CBL" in r.text
    assert f'href="/ui/listas?destino={lista.id}#importar"' in r.text
    assert "Añadir desde un fichero CBL" in r.text


def test_formulario_de_subida_en_listas(monkeypatch):
    """§2.1, CA-20."""
    monkeypatch.setattr(listas_lectura, "listar", AsyncMock(return_value=[]))
    t = pedir(FakeSession(), "GET", "/ui/listas").text
    assert 'action="/ui/listas/importar"' in t and 'enctype="multipart/form-data"' in t
    assert '<label for="cbl-fichero">' in t and 'accept=".cbl,.xml"' in t
    assert "Importar una lista" in t
    destino = uuid4()
    t = pedir(FakeSession(), "GET", f"/ui/listas?destino={destino}").text
    assert f'name="destino" value="{destino}"' in t
    t = pedir(FakeSession(), "GET", "/ui/listas?destino=%22%3E%3Cx").text
    assert "<x" not in t and 'name="destino"' not in t


@pytest.mark.sin_origen
def test_post_cross_site_se_rechaza():
    """§8: CSRF/origen como el resto de formularios."""
    for url in (SUBIR, CONFIRMAR):
        db = FakeSession()
        r = pedir(db, "POST", url, data={"destino": "nueva"},
                  headers={"Sec-Fetch-Site": "cross-site"})
        assert r.status_code == 403 and db.commits == 0

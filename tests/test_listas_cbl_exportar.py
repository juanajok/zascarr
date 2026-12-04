"""BL-BIB6 §2.6: exportar una lista a CBL."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import date
from uuid import uuid4

from fastapi.testclient import TestClient

from tests.test_web_listas_cbl import FakeSession, Resultado
from zascarr.core.cbl import leer_cbl
from zascarr.core.matcher import normalize_title
from zascarr.database import get_db
from zascarr.main import app
from zascarr.models import Issue, ReadingList, Series
from zascarr.services.listas_cbl import ENCONTRADO, Fila, casar


def _datos(nombre="Evento"):
    lista = ReadingList(id=uuid4(), name=nombre)
    con = Series(id=uuid4(), title='Aqua "man" & Mera', start_year=1962, comic_vine_id=2050)
    sin = Series(id=uuid4(), title="Sin año")
    filas = [
        (Issue(id=uuid4(), series_id=con.id, issue_number="40", comic_vine_id=137570,
               release_date=date(1968, 3, 1)), con),
        (Issue(id=uuid4(), series_id=sin.id, issue_number="2"), sin),
    ]
    return lista, filas


def _exportar(lista, filas):
    db = FakeSession(get_map={(ReadingList, lista.id): lista}, cola=[Resultado(filas)])

    async def _get_db():
        yield db

    app.dependency_overrides[get_db] = _get_db
    try:
        return TestClient(app).get(f"/ui/listas/{lista.id}/exportar.cbl")
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_exportar_cbl_campos_y_orden():
    """CA-17, R-10."""
    lista, filas = _datos()
    r = _exportar(lista, filas)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/xml; charset=utf-8"
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["content-disposition"] == 'attachment; filename="Evento.cbl"'
    assert r.content.startswith(b"<?xml")
    raiz = ET.fromstring(r.content)
    assert (raiz.tag, raiz.findtext("Name"), raiz.findtext("NumIssues")) == (
        "ReadingList", "Evento", "2")
    assert raiz.find("Matchers") is not None
    uno, dos = raiz.findall("Books/Book")
    assert uno.attrib == {"Series": 'Aqua "man" & Mera', "Number": "40", "Volume": "1962",
                          "Year": "1968"}
    assert uno.find("Database").attrib == {"Name": "cv", "Series": "2050", "Issue": "137570"}
    assert dos.attrib == {"Series": "Sin año", "Number": "2"}
    assert dos.find("Database") is None
    for issue, _ in filas:
        assert str(issue.id) not in r.text


def test_exportar_cbl_escapa_nombre_y_sanea_filename():
    """CA-18, R-11."""
    lista, filas = _datos('a";\r\nb<&>\x01\x0bz' + "x" * 100)
    r = _exportar(lista, filas)
    nombre = ET.fromstring(r.content).findtext("Name")
    assert "<&>" in nombre and "\x01" not in nombre and "\x0b" not in nombre
    archivo = re.fullmatch(r'attachment; filename="([A-Za-z0-9 _-]{1,80})\.cbl"',
                           r.headers["content-disposition"])
    assert archivo
    lista.name = "«¿?»"
    assert 'filename="lista-zascarr.cbl"' in _exportar(lista, filas).headers[
        "content-disposition"]


def test_exportar_lista_inexistente():
    """§2.6."""
    lista, _ = _datos()
    db = FakeSession()

    async def _get_db():
        yield db

    app.dependency_overrides[get_db] = _get_db
    try:
        r = TestClient(app).get(f"/ui/listas/{lista.id}/exportar.cbl")
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 404 and "La lista ya no existe." in r.text


def test_exportar_e_importar_da_lo_mismo():
    """CA-19, R-10: ida y vuelta, todos encontrados y en el mismo orden."""
    lista, filas = _datos()
    entradas = leer_cbl(_exportar(lista, filas).content).entradas
    biblioteca = [
        Fila(issue_id=str(i.id), serie_id=str(s.id), serie=s.title, start_year=s.start_year,
             volume=None, numero=i.issue_number, clave=i.issue_number,
             titulo_norm=normalize_title(s.title), cv_numero=i.comic_vine_id,
             cv_serie=s.comic_vine_id)
        for i, s in filas]
    resultado = casar(entradas, biblioteca, {e.numero: e.numero for e in entradas})
    assert [c.estado for c in resultado] == [ENCONTRADO, ENCONTRADO]
    assert [c.candidatos[0].issue_id for c in resultado] == [str(i.id) for i, _ in filas]

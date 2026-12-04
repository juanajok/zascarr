"""BL-BIB5: «Guardar esta búsqueda», la lista y la pantalla de gestión."""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from structlog.testing import capture_logs

from zascarr.database import get_db
from zascarr.main import app
from zascarr.models import LibrarySavedView

BASE = "/ui/biblioteca/busquedas"
HTMX = {"HX-Request": "true", "Sec-Fetch-Site": "same-origin"}
MISMO = {"Sec-Fetch-Site": "same-origin"}


class Filas:
    def __init__(self, filas):
        self._filas = filas

    def scalars(self):
        return self

    def all(self):
        return list(self._filas)


class FakeSession:
    def __init__(self, filas=(), error: Exception | None = None):
        self.filas = list(filas)
        self.error = error
        self.nuevas: list = []
        self.borradas: list = []
        self.commits = 0

    async def execute(self, _statement):
        if self.error is not None:
            raise self.error
        return Filas(sorted(self.filas, key=lambda f: f.name.lower()))

    async def get(self, _modelo, ident):
        if self.error is not None:
            raise self.error
        return next((f for f in self.filas if f.id == ident), None)

    def add(self, objeto):
        objeto.id = objeto.id or uuid4()
        self.nuevas.append(objeto)
        self.filas.append(objeto)

    async def delete(self, objeto):
        self.borradas.append(objeto)
        self.filas.remove(objeto)

    async def flush(self):
        pass

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        pass


def fila(nombre="Manga sin leer", query="tradition=manga&leido=no"):
    ahora = datetime.now(UTC)
    return LibrarySavedView(id=uuid4(), name=nombre, query=query,
                            created_at=ahora, updated_at=ahora)


def pedir(db, metodo, url, **kw):
    async def _get_db():
        yield db

    app.dependency_overrides[get_db] = _get_db
    try:
        return TestClient(app).request(metodo, url, follow_redirects=False, **kw)
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_guardar_con_htmx_devuelve_aviso_y_lista_fuera_de_banda():
    """CA-3, R-2."""
    db = FakeSession()
    r = pedir(db, "POST", BASE, headers=HTMX,
              data={"nombre": "Manga sin leer", "consulta": "tradition=manga&leido=no"})
    assert r.status_code == 200
    assert r.headers["Cache-Control"] == "no-store"
    assert ("Búsqueda guardada como «Manga sin leer». La tienes en «Búsquedas guardadas»."
            in r.text)
    assert 'id="guardar-busqueda"' in r.text
    assert 'id="busquedas-guardadas"' in r.text and 'hx-swap-oob="outerHTML"' in r.text
    assert 'href="/ui/biblioteca?tradition=manga&amp;leido=no&amp;page=1"' in r.text
    assert db.commits == 1 and len(db.nuevas) == 1


def test_guardar_sin_htmx_redirige_a_gestion():
    """CA-4."""
    db = FakeSession()
    r = pedir(db, "POST", BASE, headers=MISMO,
              data={"nombre": "Manga", "consulta": "tradition=manga"})
    assert r.status_code == 303
    assert r.headers["location"] == BASE + "?guardado=creada"


def test_guardar_no_confia_en_la_consulta_del_formulario():
    """CA-5, R-3, §8."""
    for consulta in ("q=&tradition=manga&page=1", "page=1", "x" * 5000, "next=/otro", "q=a\r\nb"):
        db = FakeSession()
        r = pedir(db, "POST", BASE, headers=HTMX, data={"nombre": "N", "consulta": consulta})
        assert r.status_code == 200
        assert "Esta búsqueda no se puede guardar. Vuelve a filtrar y prueba otra vez." in r.text
        assert not db.nuevas and db.commits == 0


def test_error_de_validacion_conserva_lo_escrito():
    """CA-6, CA-7, R-4: 200 con el formulario abierto, el error y el nombre escrito."""
    db = FakeSession([fila()])
    r = pedir(db, "POST", BASE, headers=HTMX,
              data={"nombre": "MANGA SIN LEER", "consulta": "tradition=tebeo"})
    assert r.status_code == 200
    assert "Ya tienes una búsqueda guardada con ese nombre." in r.text
    assert 'value="MANGA SIN LEER"' in r.text and 'value="tradition=tebeo"' in r.text
    assert "<details" in r.text and " open" in r.text


def test_error_de_bd_al_guardar_lo_dice():
    """§2.5."""
    r = pedir(FakeSession(error=SQLAlchemyError("secreto")), "POST", BASE, headers=HTMX,
              data={"nombre": "N", "consulta": "tradition=manga"})
    assert r.status_code == 200
    assert "No se pudo guardar la búsqueda. Vuelve a intentarlo." in r.text
    assert "secreto" not in r.text


def test_lista_revalida_la_consulta_guardada_al_pintar():
    """CA-9, R-7, R-8: nunca la cadena de la BD sin pasar por la validación; el GET no escribe."""
    vieja = fila("Vieja", "tradition=manga&orden=inexistente")
    rara = fila("Rara", "x=1")
    db = FakeSession([vieja, rara])
    r = pedir(db, "GET", BASE + "/lista")
    assert 'href="/ui/biblioteca?tradition=manga&amp;page=1"' in r.text
    assert 'href="/ui/biblioteca?page=1"' in r.text
    assert r.text.count("Algún filtro ya no existe; se abrirá sin él.") == 2
    assert "inexistente" not in r.text
    assert vieja.query == "tradition=manga&orden=inexistente"
    assert db.commits == 0 and not db.nuevas and not db.borradas


def test_lista_vacia_sin_texto_y_con_filas_en_desplegable():
    """§2.2 b."""
    r = pedir(FakeSession(), "GET", BASE + "/lista")
    assert r.text.strip() == '<div id="busquedas-guardadas"></div>'
    r = pedir(FakeSession([fila("b", "tradition=manga"), fila("A", "tradition=tebeo")]),
              "GET", BASE + "/lista")
    assert "<summary>Búsquedas guardadas (2)</summary>" in r.text
    assert r.text.index(">A</a>") < r.text.index(">b</a>")
    assert f'href="{BASE}">Cambiar nombres o borrar</a>' in r.text
    assert "Algún filtro ya no existe" not in r.text


def test_lista_con_error_de_bd_deja_el_enlace_de_respaldo():
    """§2.2 b."""
    r = pedir(FakeSession(error=SQLAlchemyError()), "GET", BASE + "/lista")
    assert r.status_code == 200
    assert f'href="{BASE}">Búsquedas guardadas</a>' in r.text
    assert "(0)" not in r.text and "no tienes" not in r.text.lower()


def test_el_enlace_abre_la_biblioteca_en_la_primera_pagina():
    """CA-10: la URL de apertura es canónica para la ruta de la Biblioteca."""
    from zascarr.web.library import consulta_canonica_de_biblioteca

    r = pedir(FakeSession([fila()]), "GET", BASE + "/lista")
    destino = r.text.split('href="/ui/biblioteca?')[1].split('"')[0].replace("&amp;", "&")
    assert destino == "tradition=manga&leido=no&page=1"
    assert consulta_canonica_de_biblioteca(destino) == destino


def test_pagina_de_gestion_y_estado_vacio():
    """§2.3."""
    r = pedir(FakeSession(), "GET", BASE)
    assert "Aún no has guardado ninguna búsqueda" in r.text
    publica = fila("De Planeta", f"publisher_id={uuid4()}&leido=no")
    r = pedir(FakeSession([publica]), "GET", BASE + "?guardado=renombrada")
    assert "<h1>Búsquedas guardadas</h1>" in r.text
    assert "Vuelve a una búsqueda de tu biblioteca, cámbiale el nombre o bórrala." in r.text
    assert "Editorial elegida" in r.text and "Sin leer" in r.text
    assert "Nombre cambiado." in r.text
    assert "Nombre cambiado." not in pedir(FakeSession([publica]), "GET",
                                           BASE + "?guardado=otra").text


def test_renombrar_con_y_sin_htmx():
    """CA-11, R-9."""
    f = fila()
    r = pedir(FakeSession([f]), "POST", f"{BASE}/{f.id}/nombre", headers=HTMX,
              data={"nombre": "Nuevo"})
    assert f'id="busqueda-{f.id}"' in r.text and "Nombre cambiado." in r.text
    assert f.name == "Nuevo"
    r = pedir(FakeSession([f]), "POST", f"{BASE}/{f.id}/nombre", headers=MISMO,
              data={"nombre": "Otro"})
    assert (r.status_code, r.headers["location"]) == (303, BASE + "?guardado=renombrada")
    r = pedir(FakeSession([f]), "POST", f"{BASE}/{f.id}/nombre", headers=MISMO,
              data={"nombre": ""})
    assert r.status_code == 200 and "Escribe un nombre para la búsqueda." in r.text


def test_borrar_pide_confirmacion_integrada_y_cancelar_no_borra():
    """CA-12, R-10: sin diálogo nativo; el foco entra y vuelve por la opción segura."""
    f = fila()
    db = FakeSession([f])
    r = pedir(db, "GET", f"{BASE}/{f.id}/borrar/confirmar", headers=HTMX)
    assert "¿Borrar «Manga sin leer»?" in r.text
    assert "Solo se borra la búsqueda guardada. Tus series y tus archivos no cambian." in r.text
    assert "Sí, borrar" in r.text and "Volver sin borrar" in r.text and "autofocus" in r.text
    assert "hx-confirm" not in r.text and "<html" not in r.text
    entera = pedir(db, "GET", f"{BASE}/{f.id}/borrar/confirmar")
    assert "<html" in entera.text
    assert f'method="post" action="{BASE}/{f.id}/borrar"' in entera.text
    r = pedir(db, "GET", f"{BASE}/{f.id}/borrar/cancelar", headers=HTMX)
    boton = r.text.split(f'href="{BASE}/{f.id}/borrar/confirmar"')[1].split(">")[0]
    assert "autofocus" in boton
    assert not db.borradas and db.commits == 0


def test_borrar_confirmado_solo_borra_la_busqueda():
    """CA-13."""
    f, otra = fila(), fila("Otra", "tradition=tebeo")
    db = FakeSession([f, otra])
    r = pedir(db, "POST", f"{BASE}/{f.id}/borrar", headers=HTMX)
    assert "Búsqueda «Manga sin leer» borrada." in r.text
    assert db.borradas == [f] and db.filas == [otra] and db.commits == 1
    r = pedir(FakeSession([otra]), "POST", f"{BASE}/{otra.id}/borrar", headers=MISMO)
    assert (r.status_code, r.headers["location"]) == (303, BASE + "?guardado=borrada")


def test_renombrar_o_borrar_una_inexistente_lo_dice():
    """CA-14."""
    ident = uuid4()
    for metodo, sufijo in (("POST", "nombre"), ("POST", "borrar"),
                           ("GET", "borrar/confirmar"), ("GET", "borrar/cancelar")):
        for cabeceras in (HTMX, MISMO):
            r = pedir(FakeSession(), metodo, f"{BASE}/{ident}/{sufijo}", headers=cabeceras,
                      data={"nombre": "X"} if sufijo == "nombre" else None)
            assert r.status_code == 200 and "Esa búsqueda ya no existe." in r.text


def test_nombre_con_html_se_escapa_en_lista_y_avisos():
    """CA-16, §8."""
    malo = '<script>"x"</script>'
    f = fila(malo, "tradition=manga")
    for url in (BASE + "/lista", BASE, f"{BASE}/{f.id}/borrar/confirmar"):
        texto = pedir(FakeSession([f]), "GET", url).text
        assert "<script>\"x\"" not in texto and "&lt;script&gt;" in texto
    r = pedir(FakeSession(), "POST", BASE, headers=HTMX,
              data={"nombre": malo, "consulta": "tradition=manga"})
    assert "<script>\"x\"" not in r.text and "&lt;script&gt;" in r.text


@pytest.mark.sin_origen
def test_post_cross_site_se_rechaza():
    """CA-17."""
    f = fila()
    for url in (BASE, f"{BASE}/{f.id}/nombre", f"{BASE}/{f.id}/borrar"):
        for cabeceras in ({}, {"Sec-Fetch-Site": "cross-site"}):
            db = FakeSession([f])
            r = pedir(db, "POST", url, headers=cabeceras,
                      data={"nombre": "N", "consulta": "tradition=tebeo"})
            assert r.status_code == 403
            assert db.commits == 0


def test_get_no_escribe_ni_registra_nombre_o_consulta():
    """R-12."""
    f = fila("NOMBRE-CENTINELA", "q=consulta-centinela")
    with capture_logs() as registros:
        for url in (BASE, BASE + "/lista", f"{BASE}/{f.id}/borrar/confirmar"):
            db = FakeSession([f])
            pedir(db, "GET", url)
            assert db.commits == 0 and not db.nuevas and not db.borradas
        roto = FakeSession(error=SQLAlchemyError("NOMBRE-CENTINELA consulta-centinela"))
        pedir(roto, "GET", BASE + "/lista")
        pedir(roto, "POST", BASE, headers=HTMX,
              data={"nombre": "NOMBRE-CENTINELA", "consulta": "q=consulta-centinela"})
    assert registros
    assert "centinela" not in str(registros).lower()


def test_la_superficie_no_habla_de_consultas_ni_url():
    """CA-19, U20."""
    import re

    f = fila("N", "tradition=manga")
    for url in (BASE, BASE + "/lista", f"{BASE}/{f.id}/borrar/confirmar"):
        texto = pedir(FakeSession([f]), "GET", url).text
        principal = texto.split("<main", 1)[-1].split("</main>")[0]
        visible = re.sub(r"<[^>]*>", " ", principal).lower()
        assert not re.search(r"\b(consulta|url|query|vista)\b", visible), url

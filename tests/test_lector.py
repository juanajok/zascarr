"""Lector CBZ (BL-LEC1): servicio de páginas, progreso y pantalla."""
from __future__ import annotations

import io
import re
import zipfile
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from PIL import Image

from tests.test_pendientes import FakeExecResult, FakeSession, use_fake_session
from zascarr.core.importer_triage import parse_comic_info
from zascarr.main import app
from zascarr.models import File, FileFormat, Issue, ReadingStatus, Series
from zascarr.services import lector


def _jpeg(color=(200, 30, 30)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 60), color).save(buf, format="JPEG")
    return buf.getvalue()


def _cbz(tmp_path):
    ruta = tmp_path / "lectura.cbz"
    with zipfile.ZipFile(ruta, "w") as z:
        for i in (2, 1, 10):
            z.writestr(f"{i:03d}.jpg", _jpeg((i * 20, 30, 30)))
    return ruta


def _file(tmp_path):
    return File(id=uuid4(), issue_id=uuid4(), file_path=str(_cbz(tmp_path)),
                file_name="lectura.cbz", file_format=FileFormat.CBZ, metadata_={})


@pytest.mark.asyncio
async def test_listado_natural_y_pagina_por_indice(tmp_path):
    f = _file(tmp_path)
    db = FakeSession(get_map={(File, f.id): f})
    assert await lector.total_paginas(db, f.id) == 3
    p1 = await lector.pagina(db, f.id, 1)
    p2 = await lector.pagina(db, f.id, 2)
    assert p1.content_type == "image/jpeg" and p1.etag != p2.etag
    assert len(p1.datos) > 0 and p1.datos != p2.datos


@pytest.mark.asyncio
async def test_pagina_fuera_de_rango_y_archivo_no_zip(tmp_path):
    f = _file(tmp_path)
    db = FakeSession(get_map={(File, f.id): f})
    with pytest.raises(lector.PaginaFueraDeRangoError):
        await lector.pagina(db, f.id, 0)
    f2 = File(id=uuid4(), issue_id=uuid4(), file_path=str(tmp_path / "x.pdf"),
              file_name="x.pdf", file_format=FileFormat.PDF, metadata_={})
    db2 = FakeSession(get_map={(File, f2.id): f2})
    with pytest.raises(lector.ArchivoNoLegibleError):
        await lector.pagina(db2, f2.id, 1)


@pytest.mark.asyncio
async def test_archivos_legibles_por_db(tmp_path):
    f = _file(tmp_path)
    cbr = File(id=uuid4(), issue_id=f.issue_id, file_path=str(tmp_path / "x.cbr"),
               file_name="x.cbr", file_format=FileFormat.CBR, metadata_={})
    db = FakeSession(exec_queue=[FakeExecResult([f, cbr])])
    filas = await lector.archivos_legibles(db, f.issue_id)
    assert [a.id for a in filas] == [str(f.id), str(cbr.id)]


def test_el_lector_reabre_en_la_pagina_guardada_tras_restaurar(tmp_path, monkeypatch):
    """T-07-05/R-02: tras restaurar catálogo + archivos, el lector abre en la página guardada.

    `reading_progress.current_page=3` no es un dato de pantalla que se pueda inventar: la ruta
    lo lee de la base y lo pinta en `data-pagina`, en el contador y en el `src` de la imagen.
    Es la comprobación de que la reapertura sobrevive al backup y a la restauración.
    """
    from zascarr.services.lector import SIN_SIGUIENTE, Siguiente
    from zascarr.web import lector as wlector

    async def _sin(*_a, **_k):
        return Siguiente(SIN_SIGUIENTE)

    async def _ack(*_a, **_k):
        return True

    monkeypatch.setattr(wlector, "siguiente_numero", _sin)
    monkeypatch.setattr(wlector, "is_acknowledged", _ack)
    f = _file(tmp_path)
    issue = SimpleNamespace(id=f.issue_id, issue_number="1", series_id=uuid4())
    serie = SimpleNamespace(id=issue.series_id, title="Serie", metadata_={},
                            tradition=SimpleNamespace(value="american"))
    progreso = SimpleNamespace(current_page=3, status=ReadingStatus.READING)
    db = FakeSession(get_map={(File, f.id): f, (Issue, issue.id): issue,
                              (Series, serie.id): serie},
                     exec_queue=[FakeExecResult([progreso])])
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
        assert r.status_code == 200
        assert 'data-pagina="3"' in r.text and 'data-total="3"' in r.text
        assert f'src="/ui/leer/{f.id}/pagina/3"' in r.text
        assert "Página 3 de 3" in r.text
        # La página guardada se sirve de verdad, no solo se anuncia en el HTML.
        p = client.get(f"/ui/leer/{f.id}/pagina/3")
        assert p.status_code == 200 and p.headers["content-type"].startswith("image/jpeg")


def test_pantalla_y_pagina(tmp_path, monkeypatch):
    from zascarr.services.lector import SIN_SIGUIENTE, Siguiente
    from zascarr.web import lector as wlector

    async def _sin(*_a, **_k):
        return Siguiente(SIN_SIGUIENTE)

    async def _ack(*_a, **_k):
        return True

    monkeypatch.setattr(wlector, "siguiente_numero", _sin)
    monkeypatch.setattr(wlector, "is_acknowledged", _ack)
    f = _file(tmp_path)
    issue = SimpleNamespace(id=f.issue_id, issue_number="1", series_id=uuid4())
    serie = SimpleNamespace(id=issue.series_id, title="Serie", metadata_={},
                            tradition=SimpleNamespace(value="american"))
    db = FakeSession(get_map={(File, f.id): f, (Issue, issue.id): issue,
                              (Series, serie.id): serie},
                     exec_queue=[FakeExecResult([None])])
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
        assert r.status_code == 200
        assert 'data-total="3"' in r.text and "/pagina/1" in r.text
        p = client.get(f"/ui/leer/{f.id}/pagina/1")
        assert p.status_code == 200 and p.headers["content-type"].startswith("image/jpeg")
        assert p.headers["x-content-type-options"] == "nosniff"
        r304 = client.get(f"/ui/leer/{f.id}/pagina/1",
                          headers={"If-None-Match": p.headers["etag"]})
        assert r304.status_code == 304
        assert client.get(f"/ui/leer/{f.id}/pagina/0").status_code == 404
        assert client.get(f"/ui/leer/{f.id}/pagina/99").status_code == 404


def test_guardar_progreso_recorta_y_marca_leyendo(tmp_path):
    f = _file(tmp_path)
    añadidos = []

    class Db(FakeSession):
        def add(self, obj):
            añadidos.append(obj)

    db = Db(get_map={(File, f.id): f}, exec_queue=[FakeExecResult([])])
    import asyncio
    asyncio.run(lector.guardar_progreso(db, f.id, 99))
    assert db.commit.await_count == 1
    p = añadidos[0]
    assert p.current_page == 3 and p.file_id == f.id
    assert p.status.value == "reading"


def test_ruta_de_progreso_devuelve_204_y_guarda_la_pagina(tmp_path):
    f = _file(tmp_path)
    añadidos = []

    class Db(FakeSession):
        def add(self, obj):
            añadidos.append(obj)

    db = Db(get_map={(File, f.id): f}, exec_queue=[FakeExecResult([])])
    with use_fake_session(db):
        from fastapi.testclient import TestClient
        r = TestClient(app).post(f"/ui/leer/{f.id}/progreso", data={"pagina": "99"})
    assert r.status_code == 204 and añadidos[0].current_page == 3


def test_la_ficha_tiene_el_enlace_de_leer_sin_escribir():
    from pathlib import Path
    t = (Path(__file__).resolve().parents[1] / "src" / "zascarr" / "web"
         / "templates" / "issue_detail.html").read_text(encoding="utf-8")
    assert "lector_archivo" in t and "/ui/leer/" in t
    assert "Continuar (pág." in t


def test_la_leyenda_de_archivos_anuncia_la_misma_accion_que_el_boton():
    """U27: no se anuncia «Leer» si el botón real dice «Continuar (pág. N)»."""
    from pathlib import Path
    t = (Path(__file__).resolve().parents[1] / "src" / "zascarr" / "web"
         / "templates" / "issue_detail.html").read_text(encoding="utf-8")
    assert ('{% set accion_lectura = "Volver a leer" if releer else '
            '("Continuar" if lector_pagina > 1 else "Leer") %}') in t
    assert "El botón «{{ accion_lectura }}» abrirá" in t
    assert "Ahora «{{ accion_lectura }}» abrirá" in t
    assert "«{{ accion_lectura }}» abrirá {{ lector_archivo.nombre }}" in t
    assert "El botón «Leer» abrirá" not in t


def test_comicinfo_lee_manga():
    info = parse_comic_info(b'<ComicInfo><Manga>YesAndRightToLeft</Manga></ComicInfo>')
    assert info.manga == "YesAndRightToLeft"


@pytest.mark.asyncio
async def test_sentido_prioridad_serie_comicinfo_tradicion(tmp_path, monkeypatch):
    f = _file(tmp_path)
    issue = SimpleNamespace(id=f.issue_id, series_id=uuid4())
    serie = SimpleNamespace(id=issue.series_id, metadata_={},
                            tradition=SimpleNamespace(value="manga"))
    db = FakeSession(get_map={(File, f.id): f, (Issue, issue.id): issue,
                              (Series, serie.id): serie})
    monkeypatch.setattr(lector, "_manga_del_archivo", lambda _p: None)
    assert await lector.sentido_de_lectura(db, f.id) == ("rtl", "tradicion")
    monkeypatch.setattr(lector, "_manga_del_archivo",
                        lambda _p: "YesAndRightToLeft")
    assert await lector.sentido_de_lectura(db, f.id) == ("rtl", "comicinfo")
    serie.metadata_ = {"lector_sentido": "ltr"}
    assert await lector.sentido_de_lectura(db, f.id) == ("ltr", "serie")


@pytest.mark.asyncio
async def test_guardar_sentido_por_serie(tmp_path):
    f = _file(tmp_path)
    issue = SimpleNamespace(id=f.issue_id, series_id=uuid4())
    serie = SimpleNamespace(id=issue.series_id, metadata_={"otro": 1},
                            tradition=SimpleNamespace(value="american"))
    db = FakeSession(get_map={(File, f.id): f, (Issue, issue.id): issue,
                              (Series, serie.id): serie})
    await lector.guardar_sentido(db, f.id, "rtl")
    assert serie.metadata_ == {"otro": 1, "lector_sentido": "rtl"}
    assert db.commit.await_count == 1


def test_el_lector_usa_el_cascaron_inmersivo():
    from pathlib import Path
    plantilla = (Path(__file__).resolve().parents[1] / "src" / "zascarr" / "web"
                 / "templates" / "lector.html").read_text(encoding="utf-8")
    for pieza in (
        'class="lector lector-escena',
        'id="lector-barra"',
        'class="lector-flecha lector-flecha-anterior"',
        'class="lector-flecha lector-flecha-siguiente"',
        'Ver el final',
        'Página anterior',
        'id="lector-menu-boton"',
        'href="/legal"',
        '<kbd>h</kbd>',
        'id="lector-brillo"',
        'id="lector-contraste"',
        'id="lector-sepia"',
        'id="lector-invertir"',
        'id="lector-imagen-reset"',
    ):
        assert pieza in plantilla, pieza

def test_opciones_lleva_su_propio_cierre_fijo_dentro_del_panel():
    """#1118: con el panel más alto que la pantalla, «Opciones» sale de la vista al desplazarlo;
    el cierre vive dentro del panel, en una cabecera fija, y los botones de modo se piden acotados
    (la raíz también lleva data-modo y cerraba Opciones al abrirla)."""
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[1] / "src" / "zascarr"
    plantilla = (raiz / "web" / "templates" / "lector.html").read_text(encoding="utf-8")
    menu = plantilla.split('id="lector-menu"', 1)[1].split("</header>", 1)[0]
    assert 'id="lector-menu-cerrar"' in menu and "lector-menu-cabecera" in menu
    css = (raiz / "static" / "web.css").read_text(encoding="utf-8")
    cabecera = css.split(".lector-menu-cabecera {", 1)[1].split("}", 1)[0]
    assert "position: sticky" in cabecera and "top: 0" in cabecera
    js = (raiz / "static" / "lector.js").read_text(encoding="utf-8")
    assert 'querySelectorAll("[data-modo]")' not in js
    assert js.count("querySelectorAll(BOTONES_MODO)") == 2


def _cuerpo_de_regla(css: str, selector: str) -> str:
    m = re.search(rf"(?m)^\s*{re.escape(selector)}\s*\{{([^}}]*)\}}", css)
    assert m, f"no existe la regla {selector}"
    return " ".join(m.group(1).split())


def test_la_pagina_de_fin_ocupa_la_escena_y_no_es_una_tarjeta():
    """BL-LEC3 decisión D: `#fin` es una página (inset, z-index, overflow), no una tarjeta abajo."""
    from pathlib import Path
    css = (Path(__file__).resolve().parents[1] / "src" / "zascarr" / "static"
           / "web.css").read_text(encoding="utf-8")
    cuerpo = _cuerpo_de_regla(css, ".lector-fin")
    assert "position: absolute" in cuerpo
    assert "inset: 0" in cuerpo
    assert "z-index: 3" in cuerpo
    assert "overflow:" in cuerpo
    assert "background: var(--paper)" in cuerpo
    assert "bottom:" not in cuerpo and "translateX" not in cuerpo
    assert "top: 50%" not in cuerpo
    # La imagen y las flechas de la página se ocultan de verdad (display propio vence a [hidden]).
    assert ".lector-lienzo[hidden]" in css


def test_el_css_del_lector_oculta_el_marco_y_las_flechas_en_tactil():
    from pathlib import Path
    css = (Path(__file__).resolve().parents[1] / "src" / "zascarr" / "static"
           / "web.css").read_text(encoding="utf-8")
    for pieza in (
        "body:has(.lector-escena) .side",
        'data-chrome="oculto"',
        "@media (hover: none)",
        "lector-flecha",
        "100dvh",
    ):
        assert pieza in css, pieza

def test_el_chrome_no_se_oculta_con_el_foco_dentro():
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "src" / "zascarr" / "static"
          / "lector.js").read_text(encoding="utf-8")
    assert "focoEnChrome" in js
    assert "barra.contains(activo)" in js and "menu.contains(activo)" in js
    assert 'addEventListener("focusout"' in js


def test_los_controles_del_lector_tienen_foco_en_colores_forzados():
    from pathlib import Path
    css = (Path(__file__).resolve().parents[1] / "src" / "zascarr" / "static"
           / "web.css").read_text(encoding="utf-8")
    assert "CanvasText" in css
    assert ".lector-flecha:focus-visible" in css


def _declaraciones_de_las_flechas():
    """Cada selector de `web.css` que nombra una flecha, con sus declaraciones (también en `@media`)."""
    from pathlib import Path
    css = (Path(__file__).resolve().parents[1] / "src" / "zascarr" / "static"
           / "web.css").read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    for selectores, cuerpo in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        declaraciones = dict((clave.strip(), valor.strip()) for clave, _, valor in
                             (d.partition(":") for d in cuerpo.split(";")) if valor)
        for selector in selectores.split(","):
            if ".lector-flecha" in selector:
                yield selector.strip(), declaraciones


def test_ninguna_flecha_se_ve_sin_puntero_ni_foco():
    """BL-UX33 (E8): la flecha sin uso se veía sin el ratón encima, y la de avanzar no."""
    visibles = [s for s, d in _declaraciones_de_las_flechas() if float(d.get("opacity", "0")) > 0]
    assert visibles
    for selector in visibles:
        exigido = re.sub(r":not\([^)]*\)", "", selector)
        assert ":hover" in exigido or ":focus-visible" in exigido, selector


def test_la_flecha_sin_uso_se_atenua_con_el_puntero_encima():
    """BL-UX33: con el ratón encima sigue atenuada y sin clic; con el foco del teclado, entera."""
    atenuadas = [(s, d) for s, d in _declaraciones_de_las_flechas()
                 if ".lector-lienzo:hover" in s and '[aria-disabled="true"]' in s]
    assert len(atenuadas) == 1
    selector, declaraciones = atenuadas[0]
    assert ":not(:focus-visible)" in selector
    assert declaraciones.get("opacity") == ".25"
    assert declaraciones.get("pointer-events") == "none"


def test_js_lector_tiene_los_contratos_de_lec2():
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "src" / "zascarr" / "static"
          / "lector.js").read_text(encoding="utf-8")
    for pieza in ("localStorage", "Math.abs(dx) >= 50", "2 * Math.abs(dy)",
                  "requestFullscreen", "touch-action"):
        assert pieza in js or pieza in (Path(__file__).resolve().parents[1] / "src"
                                        / "zascarr" / "static" / "web.css").read_text()


def test_ruta_sentido_guarda_por_serie(tmp_path):
    f = _file(tmp_path)
    issue = SimpleNamespace(id=f.issue_id, series_id=uuid4())
    serie = SimpleNamespace(id=issue.series_id, metadata_={},
                            tradition=SimpleNamespace(value="american"))
    db = FakeSession(get_map={(File, f.id): f, (Issue, issue.id): issue,
                              (Series, serie.id): serie})
    with use_fake_session(db):
        from fastapi.testclient import TestClient
        r = TestClient(app).post(f"/ui/leer/{f.id}/sentido", data={"sentido": "rtl"})
    assert r.status_code == 204
    assert serie.metadata_["lector_sentido"] == "rtl"


@pytest.mark.asyncio
async def test_un_cbz_convertido_con_formato_viejo_es_legible(tmp_path):
    f = _file(tmp_path)
    f.metadata_ = {"conversion": {"estado": "convertida"},
                   "formato_contenido": {"firma": "rar", "contrato": 1}}
    db = FakeSession(exec_queue=[FakeExecResult([f])])
    filas = await lector.archivos_legibles(db, f.issue_id)
    assert [a.id for a in filas] == [str(f.id)]


def test_comicinfo_roto_no_tumba_el_lector(tmp_path):
    ruta = tmp_path / "roto.cbz"
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("ComicInfo.xml", b"<ComicInfo><Manga>YesAndRightToLeft")
        z.writestr("01.jpg", _jpeg())
    assert lector._manga_del_archivo(ruta) is None


def test_comicinfo_demasiado_grande_se_ignora(tmp_path):
    ruta = tmp_path / "grande.cbz"
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("ComicInfo.xml", b"<ComicInfo><Manga>YesAndRightToLeft</Manga></ComicInfo>"
                                   + b" " * (lector.MAX_COMICINFO_BYTES + 10))
        z.writestr("01.jpg", _jpeg())
    assert lector._manga_del_archivo(ruta) is None


def _rar_file(tmp_path):
    ruta = tmp_path / "lectura.cbr"
    ruta.write_bytes(b"Rar!\x1a\x07\x00" + b"x" * 20)
    return File(id=uuid4(), issue_id=uuid4(), file_path=str(ruta),
                file_name=ruta.name, file_format=FileFormat.CBR,
                metadata_={"formato_contenido": {"firma": "rar", "contrato": 1}})


def test_un_cbr_rar_es_legible_para_el_lector(tmp_path):
    f = _rar_file(tmp_path)
    assert lector._es_legible(f) is True


@pytest.mark.parametrize(("estado", "motivo", "status"), [
    pytest.param("preparando", "", 200, id="preparando"),
    pytest.param("error", "El archivo está protegido con contraseña; no se puede preparar.",
                 404, id="cifrado"),
    pytest.param("error", "El archivo necesita las demás partes del volumen; no se puede preparar.",
                 404, id="multivolumen"),
    pytest.param("error", "El archivo está dañado o no se puede leer.", 404, id="ilegible"),
    pytest.param("error", "El archivo no tiene páginas de imagen.", 404, id="sin-imagenes"),
    pytest.param("error", "Este tebeo es demasiado grande para prepararlo para leer.",
                 404, id="demasiado-grande"),
    pytest.param("error", "No hay espacio en la caché de lectura para preparar este tebeo.",
                 404, id="sin-espacio"),
    pytest.param("error", "El lector de CBR no está disponible en este equipo.",
                 404, id="sin-herramienta"),
])
def test_pantalla_rar_muestra_preparando(tmp_path, monkeypatch, estado, motivo, status):
    from zascarr.services.cache_lectura import Estado
    from zascarr.web import lector as wlector

    f = _rar_file(tmp_path)
    issue = SimpleNamespace(id=f.issue_id, issue_number="1", series_id=uuid4())
    serie = SimpleNamespace(id=issue.series_id, title="Serie", metadata_={},
                            tradition=SimpleNamespace(value="american"))

    class Cache:
        async def preparar(self, _f, *, reintentar=False):
            return Estado(estado, motivo)

    monkeypatch.setattr(wlector, "CACHE", Cache())
    db = FakeSession(get_map={(File, f.id): f, (Issue, issue.id): issue,
                              (Series, serie.id): serie})
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    assert r.status_code == status
    assert r.headers["Cache-Control"] == "no-store"
    if motivo:
        assert motivo in r.text
        assert 'data-error-inicial' in r.text
    else:
        assert "Preparando el tebeo" in r.text
    assert f"/ui/leer/{f.id}/estado" in r.text
    assert 'id="lector-reintentar"' in r.text
    assert 'id="lector-error" role="alert"' in r.text
    assert f'href="/ui/series/{serie.id}/numero/{issue.id}"' in r.text


def test_estado_llama_a_preparar_sin_reintentar(tmp_path, monkeypatch):
    """BL-LEC8, CA8 (R9): la consulta de estado lanza lo pendiente, sin borrar transitorios."""
    from zascarr.services.cache_lectura import Estado
    from zascarr.web import lector as wlector

    f = _rar_file(tmp_path)
    llamadas = []

    class Cache:
        async def preparar(self, _f, *, reintentar=False):
            llamadas.append(reintentar)
            return Estado("listo")

    monkeypatch.setattr(wlector, "CACHE", Cache())
    db = FakeSession(get_map={(File, f.id): f})
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}/estado")
    assert r.status_code == 200 and r.json() == {"estado": "listo", "motivo": ""}
    assert llamadas == [False]


def _pantalla_preparando(tmp_path, monkeypatch, llamadas):
    from zascarr.services.cache_lectura import Estado
    from zascarr.web import lector as wlector

    f = _rar_file(tmp_path)
    issue = SimpleNamespace(id=f.issue_id, issue_number="1", series_id=uuid4())
    serie = SimpleNamespace(id=issue.series_id, title="Serie", metadata_={},
                            tradition=SimpleNamespace(value="american"))

    class Cache:
        async def preparar(self, _f, *, reintentar=False):
            llamadas.append(reintentar)
            return Estado("preparando")

    monkeypatch.setattr(wlector, "CACHE", Cache())
    db = FakeSession(get_map={(File, f.id): f, (Issue, issue.id): issue,
                              (Series, serie.id): serie})
    with use_fake_session(db) as client:
        return client.get(f"/ui/leer/{f.id}")


def test_leer_llama_a_preparar_con_reintentar(tmp_path, monkeypatch):
    """BL-LEC8, CA8 (R8): abrir la página (y «Reintentar») borra un transitorio y relanza."""
    llamadas = []
    r = _pantalla_preparando(tmp_path, monkeypatch, llamadas)
    assert r.status_code == 200
    assert llamadas == [True]


def test_la_espera_lleva_el_presupuesto_del_servidor(tmp_path, monkeypatch):
    """BL-LEC8, CA9 (R1): 3 × lector_extraccion_timeout_s + 30 = 390 s con 120 s."""
    from zascarr.config import get_settings
    monkeypatch.setattr(get_settings(), "lector_extraccion_timeout_s", 120.0)
    r = _pantalla_preparando(tmp_path, monkeypatch, [])
    assert 'data-espera-s="390"' in r.text
    monkeypatch.setattr(get_settings(), "lector_extraccion_timeout_s", 10.5)
    r = _pantalla_preparando(tmp_path, monkeypatch, [])
    assert 'data-espera-s="62"' in r.text


def _pantalla_con_siguiente(tmp_path, monkeypatch, estado, legal=True, pagina=None, leido=False):
    from zascarr.services.lector import (
        FALTA,
        LEER,
        SIN_SIGUIENTE,
        ArchivoDeLectura,
        Siguiente,
    )
    from zascarr.web import lector as wlector

    f = _file(tmp_path)
    issue = SimpleNamespace(id=f.issue_id, issue_number="1", series_id=uuid4())
    serie = SimpleNamespace(id=issue.series_id, title="Serie", metadata_={},
                            tradition=SimpleNamespace(value="american"))
    if estado == LEER:
        siguiente = Siguiente(LEER, serie, 2, SimpleNamespace(id=uuid4()),
                              ArchivoDeLectura(str(uuid4()), "2.cbz", "CBZ"))
    elif estado == FALTA:
        siguiente = Siguiente(FALTA, serie, 2)
    else:
        siguiente = Siguiente(SIN_SIGUIENTE, serie=serie)

    async def _siguiente(*_a, **_k):
        return siguiente

    async def _ack(*_a, **_k):
        return legal

    monkeypatch.setattr(wlector, "siguiente_numero", _siguiente)
    monkeypatch.setattr(wlector, "is_acknowledged", _ack)
    progreso = None
    if pagina is not None:
        progreso = SimpleNamespace(
            current_page=pagina,
            status=ReadingStatus.COMPLETED if leido else ReadingStatus.READING,
        )
    db = FakeSession(get_map={(File, f.id): f, (Issue, issue.id): issue,
                              (Series, serie.id): serie},
                     exec_queue=[FakeExecResult([progreso])])
    return f, db


def test_tarjeta_final_leer_se_pinta_en_servidor(tmp_path, monkeypatch):
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "leer")
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    assert r.status_code == 200
    assert 'id="fin"' in r.text and "hidden" in r.text
    assert "Siguiente: <strong>#2</strong>" in r.text
    assert "Leer el #2" in r.text


def test_tarjeta_final_ofrece_marcar_leido(tmp_path, monkeypatch):
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "leer")
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    assert "Marcar como leído" in r.text
    assert f'hx-post="/ui/leer/{f.id}/leido"' in r.text
    assert "Guardado: Leído" not in r.text


def test_marcar_leido_desde_la_tarjeta_usa_el_servicio_y_pinta_deshacer(tmp_path, monkeypatch):
    from zascarr.web import lector as wlector

    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "leer")
    marcar = AsyncMock(return_value=None)
    monkeypatch.setattr(wlector, "marcar", marcar)
    with use_fake_session(db) as client:
        r = client.post(f"/ui/leer/{f.id}/leido", data={"operacion": "marcar"},
                        headers={"HX-Request": "true"})
    assert r.status_code == 200
    assert "Guardado: Leído" in r.text and "Deshacer" in r.text
    assert marcar.await_count == 1
    args = marcar.await_args.args
    assert args[2].value == "completed"
    assert marcar.await_args.kwargs["series_id"] is not None


def test_deshacer_leido_vuelve_a_leyendo(tmp_path, monkeypatch):
    from zascarr.web import lector as wlector

    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "leer")
    marcar = AsyncMock(return_value=None)
    monkeypatch.setattr(wlector, "marcar", marcar)
    with use_fake_session(db) as client:
        r = client.post(f"/ui/leer/{f.id}/leido", data={"operacion": "deshacer"},
                        headers={"HX-Request": "true"})
    assert r.status_code == 200
    assert "Marcar como leído" in r.text and "Guardado: Leído" not in r.text
    assert marcar.await_args.args[2] is ReadingStatus.READING


def test_marcar_leido_sin_htmx_redirige_a_la_lectura(tmp_path, monkeypatch):
    from zascarr.web import lector as wlector

    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "leer")
    monkeypatch.setattr(wlector, "marcar", AsyncMock(return_value=None))
    with use_fake_session(db) as client:
        r = client.post(f"/ui/leer/{f.id}/leido", data={"operacion": "marcar"},
                        follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == f"/ui/leer/{f.id}"


def test_tarjeta_final_falta_sin_legal_lleva_al_aviso(tmp_path, monkeypatch):
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "falta", legal=False)
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    assert "Te falta el" in r.text and "#2" in r.text
    # AC-10 (UATP-01): el enlace directo lleva el destino de vuelta al lector.
    assert f'href="/ui/legal?volver=%2Fui%2Fleer%2F{f.id}"' in r.text
    assert f'hx-post="/ui/leer/{f.id}/deseo"' not in r.text


def _bloque_fin(html: str) -> str:
    """El trozo de HTML de la página de fin, para no confundirla con el resto de la pantalla."""
    return html.split('id="fin"', 1)[1].split("</section>", 1)[0]


def _barra_lector(html: str) -> str:
    """La barra superior del lector, sin el bloque de fin."""
    return html.split('<header class="lector-barra"', 1)[1].split("</header>", 1)[0]


def test_el_fin_llega_en_el_html_oculto_sin_contenido_visible(tmp_path, monkeypatch):
    """FR-1/FR-28: el servidor pinta la página de fin oculta; solo el JS la abre con intención."""
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "leer", pagina=3)
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    assert r.status_code == 200
    assert 'id="fin"' in r.text
    assert 'class="lector-fin" hidden' in r.text
    fin = _bloque_fin(r.text)
    assert "Fin del número" in fin
    assert "Has llegado al final" not in fin


@pytest.mark.parametrize(("estado", "frase"), [
    pytest.param("leer", "Siguiente: <strong>#2</strong>", id="leer"),
    pytest.param("falta", "Te falta el <strong>#2</strong>", id="falta"),
    pytest.param("sin_siguiente", "No hay un número siguiente en tu biblioteca.",
                 id="sin_siguiente"),
])
def test_el_fin_se_pinta_oculto_en_los_tres_estados(tmp_path, monkeypatch, estado, frase):
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, estado)
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    assert r.status_code == 200
    assert 'class="lector-fin" hidden' in r.text
    assert frase in _bloque_fin(r.text)


def test_la_pagina_de_fin_no_es_un_dialogo(tmp_path, monkeypatch):
    """FR-23/AC-16: es contenido (`section` + `aria-labelledby`), sin diálogo ni trampa de foco."""
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "leer")
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    fin = _bloque_fin(r.text)
    assert '<section id="fin" class="lector-fin" hidden aria-labelledby="fin-titulo">' in r.text
    assert '<h2 id="fin-titulo"' in fin and 'tabindex="-1"' in fin
    assert 'class="titulo-frase"' not in fin
    assert 'role="dialog"' not in r.text
    assert "aria-modal" not in r.text


def test_el_control_de_avanzar_sigue_operativo_en_la_ultima_pagina(tmp_path, monkeypatch):
    """FR-2: en la última página el avance no está desactivado: abre el final y se llama
    «Ver el final»."""
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "leer", pagina=3)
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    avance = re.search(r'<button[^>]*id="lector-siguiente"[^>]*>', r.text).group(0)
    assert 'aria-disabled="false"' in avance
    assert 'aria-label="Ver el final"' in avance

    f2, db2 = _pantalla_con_siguiente(tmp_path, monkeypatch, "leer", pagina=1)
    with use_fake_session(db2) as client:
        r2 = client.get(f"/ui/leer/{f2.id}")
    retroceso = re.search(r'<button[^>]*id="lector-anterior"[^>]*>', r2.text).group(0)
    assert 'aria-disabled="true"' in retroceso
    assert 'aria-label="Página anterior"' in retroceso


def test_la_pagina_de_fin_conserva_la_vuelta_tras_cada_accion(tmp_path, monkeypatch):
    """FR-4/FR-15: «Quedarme» vive fuera de #fin-acciones y Deseados no borra la vuelta."""
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "falta", legal=True)
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    fin = _bloque_fin(r.text)
    assert "Quedarme en esta página" in fin
    assert 'id="fin-quedarme"' in fin
    assert "Volver a la serie" in fin
    assert fin.index('id="fin-quedarme"') > fin.index("Volver a la serie")
    assert 'id="fin-deseo"' in fin
    assert 'hx-target="#fin-deseo"' in fin
    assert 'hx-target="#fin-acciones"' not in fin.split('id="fin-deseo"', 1)[1]


def test_la_portada_del_siguiente_no_se_pide_al_llegar(tmp_path, monkeypatch):
    """FR-12: la portada se hidrata al abrir la página de fin; el HTML inicial no lleva `src`."""
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "leer")
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    fin = _bloque_fin(r.text)
    assert re.search(r'data-portada-url="/ui/series/[0-9a-f-]+/numero/[0-9a-f-]+/portada\.jpg"',
                     fin)
    portada = fin.split('id="fin-portada"', 1)[1].split("</div>", 1)[0]
    assert "<img" not in portada
    assert 'alt=""' not in portada


def test_fin_sin_siguiente_no_ofrece_deseados_ni_leer(tmp_path, monkeypatch):
    """FR-11/AC-9."""
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "sin_siguiente")
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    fin = _bloque_fin(r.text)
    assert "No hay un número siguiente en tu biblioteca." in fin
    assert "Leer el #" not in fin
    assert "Añadir a Deseados" not in fin
    assert "Marcar como leído" in fin
    assert "Volver a la serie" in fin


def test_fin_falta_conserva_la_puerta_legal(tmp_path, monkeypatch):
    """FR-10/AC-7/AC-8: sin aviso, enlace a la puerta legal; con aviso, formulario a #fin-deseo."""
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "falta", legal=False)
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    fin = _bloque_fin(r.text)
    assert f'href="/ui/legal?volver=%2Fui%2Fleer%2F{f.id}"' in fin
    assert f'hx-post="/ui/leer/{f.id}/deseo"' not in fin
    assert "Antes tienes que leer y aceptar el aviso legal" in fin

    f2, db2 = _pantalla_con_siguiente(tmp_path, monkeypatch, "falta", legal=True)
    with use_fake_session(db2) as client:
        r2 = client.get(f"/ui/leer/{f2.id}")
    fin2 = _bloque_fin(r2.text)
    assert f'hx-post="/ui/leer/{f2.id}/deseo"' in fin2
    assert 'hx-target="#fin-deseo"' in fin2
    assert "Antes tienes que leer y aceptar el aviso legal" not in fin2


def test_marcar_leido_desde_la_pagina_de_fin_sigue_siendo_explicito(tmp_path, monkeypatch):
    """D-LEC-2/FR-14: leer el final no marca nada; el botón explícito es el único camino."""
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "leer", pagina=3)
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    fin = _bloque_fin(r.text)
    assert "Marcar como leído" in fin
    assert "Guardado: Leído" not in fin
    assert db.commit.await_count == 0


def test_un_solo_principal_en_la_pagina_de_fin(tmp_path, monkeypatch):
    """D-LEC-8: «Leer el #K» (o Deseados) es el único principal; Marcar leído es neutro."""
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "leer")
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    fin = _bloque_fin(r.text)
    assert fin.count("btn primary") == 1
    assert "Leer el #2" in fin
    assert '<button type="submit" class="btn" data-lector-leido="false">' in fin

    f2, db2 = _pantalla_con_siguiente(tmp_path, monkeypatch, "falta", legal=False)
    with use_fake_session(db2) as client:
        r2 = client.get(f"/ui/leer/{f2.id}")
    fin2 = _bloque_fin(r2.text)
    assert fin2.count("btn primary") == 1
    assert "Añadir a Deseados" in fin2


def test_los_textos_de_la_pagina_de_fin_son_los_especificados(tmp_path, monkeypatch):
    """FR-13 y §5.2: los textos visibles de la tabla son literales."""
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "leer")
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    fin = _bloque_fin(r.text)
    for pieza in ("Fin del número", "Has terminado el #1. Siguiente: <strong>#2</strong>.",
                  "Leer el #2", "Quedarme en esta página", "Marcar como leído",
                  "Volver a la serie"):
        assert pieza in fin, pieza


def test_anadir_a_deseos_reutiliza_wishlist(tmp_path):
    from zascarr.services.legal import require_legal_acknowledgment

    f = _file(tmp_path)
    issue = SimpleNamespace(id=f.issue_id, issue_number="1", series_id=uuid4())
    db = FakeSession(get_map={(File, f.id): f, (Issue, issue.id): issue})
    app.dependency_overrides[require_legal_acknowledgment] = lambda: None
    try:
        with use_fake_session(db) as client:
            r = client.post(f"/ui/leer/{f.id}/deseo")
        assert r.status_code == 200 and "Añadido a Deseados" in r.text
        assert db.commit.await_count == 1
    finally:
        app.dependency_overrides.pop(require_legal_acknowledgment, None)


def test_deseo_sin_aviso_legal_da_403_y_no_escribe(tmp_path):
    f = _file(tmp_path)
    db = FakeSession(exec_queue=[FakeExecResult([])])
    with use_fake_session(db) as client:
        r = client.post(f"/ui/leer/{f.id}/deseo")
    assert r.status_code == 403
    assert r.headers["hx-redirect"] == "/ui/legal"
    assert r.headers["cache-control"] == "no-store"
    assert db.commit.await_count == 0


def test_guardar_progreso_rellena_page_count_solo_si_falta_y_un_archivo(tmp_path):
    f = _file(tmp_path)
    issue = Issue(id=f.issue_id, series_id=uuid4(), issue_number="1", volume=1,
                  page_count=None, metadata_={})

    class Db(FakeSession):
        def add(self, obj):
            pass

    db = Db(get_map={(File, f.id): f, (Issue, issue.id): issue},
            exec_queue=[FakeExecResult(1), FakeExecResult([])])
    import asyncio
    asyncio.run(lector.guardar_progreso(db, f.id, 2))
    assert issue.page_count == 3
    assert issue.metadata_["page_count_origen"] == "lector"


def test_guardar_progreso_no_pisa_page_count_ni_escribe_con_varios_archivos(tmp_path):
    f = _file(tmp_path)
    issue = Issue(id=f.issue_id, series_id=uuid4(), issue_number="1", volume=1,
                  page_count=7, metadata_={"page_count_origen": "comicinfo"})

    class Db(FakeSession):
        def add(self, obj):
            pass

    db = Db(get_map={(File, f.id): f, (Issue, issue.id): issue},
            exec_queue=[FakeExecResult([])])
    import asyncio
    asyncio.run(lector.guardar_progreso(db, f.id, 1))
    assert issue.page_count == 7
    assert issue.metadata_["page_count_origen"] == "comicinfo"

    issue2 = Issue(id=f.issue_id, series_id=uuid4(), issue_number="1", volume=1,
                   page_count=None, metadata_={})
    db2 = Db(get_map={(File, f.id): f, (Issue, issue2.id): issue2},
             exec_queue=[FakeExecResult(2), FakeExecResult([])])
    asyncio.run(lector.guardar_progreso(db2, f.id, 1))
    assert issue2.page_count is None and "page_count_origen" not in issue2.metadata_


class TestUatp03AsaYFoco:
    """UATP-03: asa descubrible, foco sin forzar, reapertura y RTL."""

    def test_el_asa_esta_en_el_html_con_aria_icono_y_oculto(self, tmp_path, monkeypatch):
        f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "sin_siguiente")
        with use_fake_session(db) as client:
            r = client.get(f"/ui/leer/{f.id}")
        assert r.status_code == 200
        assert 'id="lector-asa"' in r.text
        assert 'aria-label="Mostrar los controles"' in r.text
        assert 'aria-controls="lector-barra"' in r.text
        bloque = r.text.split('id="lector-asa"', 1)[1].split("</button>", 1)[0]
        assert "<svg" in bloque
        assert "hidden" in r.text.split('id="lector-asa"', 1)[1].split(">", 1)[0]

    def test_la_ayuda_menciona_la_lengueta_y_el_centro(self, tmp_path, monkeypatch):
        f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "sin_siguiente")
        with use_fake_session(db) as client:
            r = client.get(f"/ui/leer/{f.id}")
        assert "toca la lengüeta «Controles» o el centro de la página" in r.text

    def test_la_ayuda_menciona_tocar_los_lados(self, tmp_path, monkeypatch):
        f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "sin_siguiente")
        with use_fake_session(db) as client:
            r = client.get(f"/ui/leer/{f.id}")
        ayuda = r.text.split('<details class="lector-ayuda">', 1)[1].split("</details>", 1)[0]
        assert "Toca los lados" in ayuda

    def test_volver_al_numero_es_el_primer_control_y_no_desborda(self):
        from pathlib import Path

        html = Path("src/zascarr/web/templates/lector.html").read_text(encoding="utf-8")
        inicio = html.index('class="lector-barra"')
        volver = html.index('class="back-link lector-volver"', inicio)
        assert volver < html.index('class="lector-identidad"', inicio)
        assert volver < html.index('id="lector-zoom-menos"', inicio)
        assert volver < html.index('id="lector-menu-boton"', inicio)
        css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
        bloque = css.split(".lector-volver {", 1)[1].split("}", 1)[0]
        assert "min-height: 44px" in bloque
        assert "white-space: nowrap" not in bloque

    def test_css_del_asa_es_44x44_y_solo_con_chrome_oculto(self):
        from pathlib import Path

        css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
        bloque = css.split(".lector-asa {", 1)[1].split("}", 1)[0]
        assert "min-width: 44px" in bloque and "min-height: 44px" in bloque
        assert "z-index: 4" in bloque
        assert '[data-chrome="oculto"] .lector-asa' in css
        assert "body:has(.lector-escena) .skip" in css
        assert "[data-chrome=\"oculto\"] .lector-asa" in css

    def test_el_asa_sale_del_centro_y_el_rotulo_no_caduca_por_tiempo(self):
        """U27: «Controles» dejaba de verse a los 6 s aunque nadie hubiera interactuado. El
        control de 44×44 sigue en la esquina y el rótulo no se oculta por tiempo."""
        from pathlib import Path

        css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
        bloque = css.split(".lector-asa {", 1)[1].split("}", 1)[0]
        assert "top: var(--space-2)" in bloque
        assert "right: var(--space-2)" in bloque
        assert "left: 50%" not in bloque
        assert "color-mix(in srgb, var(--paper) 75%, transparent)" in bloque
        rotulo = css.split(".lector-asa-texto {", 1)[1].split("}", 1)[0]
        assert "position: absolute" in rotulo
        assert "right: calc(100% + 6px)" in rotulo
        assert "color-mix(in srgb, var(--paper) 75%, transparent)" in rotulo
        assert "animation" not in rotulo
        assert "lector-asa-rotulo" not in css


    def test_el_lector_tiene_la_pista_de_avance_tactil_sin_tapar_la_pagina(self):
        from pathlib import Path

        html = (Path(__file__).resolve().parents[1] / "src" / "zascarr" / "web"
                / "templates" / "lector.html").read_text(encoding="utf-8")
        css = (Path(__file__).resolve().parents[1] / "src" / "zascarr" / "static"
               / "web.css").read_text(encoding="utf-8")
        assert 'id="lector-ayuda-avance"' in html
        assert "Toca los lados o desliza para pasar de página." in html
        assert 'id="lector-ayuda-avance" hidden' in html
        regla = css.split(".lector-ayuda-avance {", 1)[1].split("}", 1)[0]
        assert "pointer-events: none" in regla
        assert "position: absolute" in regla

    @pytest.mark.parametrize(("guardada", "esperada"), [
        (None, "1"), (2, "2"), (99, "3"), (0, "1"), (-5, "1"),
    ])
    def test_reabrir_usa_la_pagina_guardada_acotada(
            self, tmp_path, monkeypatch, guardada, esperada):
        f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "sin_siguiente",
                                        pagina=guardada)
        with use_fake_session(db) as client:
            r = client.get(f"/ui/leer/{f.id}")
        assert r.status_code == 200
        assert f'data-pagina="{esperada}"' in r.text
        assert f"/pagina/{esperada}" in r.text
        assert f"Página {esperada} de 3" in r.text

    def test_render_rtl_tiene_sentido_etiquetas_y_origen(self, tmp_path, monkeypatch):
        from zascarr.web import lector as wlector

        async def _rtl(*_a, **_k):
            return "rtl", "serie"

        monkeypatch.setattr(wlector, "sentido_de_lectura", _rtl)
        f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "sin_siguiente")
        with use_fake_session(db) as client:
            r = client.get(f"/ui/leer/{f.id}")
        assert r.status_code == 200
        assert 'data-sentido="rtl"' in r.text
        assert 'aria-label="Página siguiente"' in r.text or 'aria-label="Ver el final"' in r.text
        assert "Sentido: derecha a izquierda" in r.text
        assert "Sentido guardado para esta serie." in r.text


def test_el_asa_dice_controles_y_la_barra_compacta_esconde_secundarios():
    from pathlib import Path

    html = Path("src/zascarr/web/templates/lector.html").read_text(encoding="utf-8")
    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    assert "lector-asa-texto" in html and ">Controles</span>" in html
    assert "@media (max-height: 420px)" in css
    assert ".lector-identidad { display: none; }" in css
    assert ".lector-identidad, .lector-zoom" not in css
    assert ".lector-zoom { display: none; }" not in css


def test_lector_lleva_la_serie_para_la_imagen(tmp_path, monkeypatch):
    """BL-LECUX12 CA-7: la raíz lleva `data-serie` y la ayuda de «Imagen» habla de la serie."""
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "sin_siguiente")
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    raiz = r.text.split("data-lector", 1)[1].split(">", 1)[0]
    assert 'data-serie="' in raiz
    assert "Solo afecta a la imagen y se guarda para esta serie en este dispositivo." in r.text


def test_ayuda_del_lector_menciona_la_rueda():
    """BL-LECUX11 R-6: «Cómo leer» cuenta que la rueda pasa página."""
    from pathlib import Path
    plantilla = (Path(__file__).resolve().parents[1] / "src" / "zascarr" / "web" / "templates"
                 / "lector.html").read_text(encoding="utf-8")
    ayuda = plantilla.split("<summary>Cómo leer</summary>", 1)[1].split("</details>", 1)[0]
    assert "la rueda del ratón o desliza para pasar página" in ayuda


def test_lector_tiene_el_formulario_ir_a_pagina(tmp_path, monkeypatch):
    """BL-LECUX10 CA-6: «Ir a la página» en «Opciones», con etiqueta, límites y ayuda."""
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "sin_siguiente")
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    menu = r.text.split('id="lector-menu"', 1)[1].split("</header>", 1)[0]
    assert '<form class="lector-ir" id="lector-ir" novalidate>' in menu
    assert '<label for="lector-ir-numero">Ir a la página</label>' in menu
    campo = menu.split('id="lector-ir-numero"', 1)[1].split(">", 1)[0]
    assert 'min="1"' in campo and 'max="3"' in campo and 'value="1"' in campo
    assert '>Ir</button>' in menu and "De 1 a 3." in menu


# --- BL-LECUX13: título completo en la pestaña (especificacion-BL-LECUX13-titulo-pestana.md)

def _titulo_pestana(tmp_path, monkeypatch, titulo, volumen=None, numero="1"):
    f, db = _pantalla_con_siguiente(tmp_path, monkeypatch, "sin_siguiente")
    for (modelo, _id), obj in db._get_map.items():
        if modelo is Series:
            obj.title, obj.volume = titulo, volumen
        if modelo is Issue:
            obj.issue_number = numero
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}")
    assert r.status_code == 200
    return r.text.split("<title>", 1)[1].split("</title>", 1)[0]


def test_titulo_de_la_pestana_lleva_serie_y_numero(tmp_path, monkeypatch):
    """CA-1: serie y número."""
    assert _titulo_pestana(tmp_path, monkeypatch, "Mortadelo y Filemón", numero="123") == \
        "Leer — Mortadelo y Filemón #123"


def test_titulo_de_la_pestana_anade_el_volumen(tmp_path, monkeypatch):
    """CA-2: con volumen que el título no menciona, «vol. V»."""
    assert _titulo_pestana(tmp_path, monkeypatch, "Batman", volumen=2, numero="12") == \
        "Leer — Batman vol. 2 #12"


def test_titulo_de_la_pestana_no_repite_el_volumen(tmp_path, monkeypatch):
    """CA-3: si el título ya lleva el volumen, no se repite."""
    assert _titulo_pestana(tmp_path, monkeypatch, "Batman Vol 2", volumen=2, numero="12") == \
        "Leer — Batman Vol 2 #12"


def test_titulo_de_la_pestana_sin_numero(tmp_path, monkeypatch):
    """CA-4: sin número, solo la serie."""
    assert _titulo_pestana(tmp_path, monkeypatch, "Akira", numero=None) == "Leer — Akira"


def test_titulo_de_la_pestana_se_escapa(tmp_path, monkeypatch):
    """CA-5: el título se escapa."""
    assert _titulo_pestana(tmp_path, monkeypatch, "Tom & <Jerry>", numero="1") == \
        "Leer — Tom &amp; &lt;Jerry&gt; #1"


# ── BL-LEC9: el «siguiente» sigue la lista de lectura ────────────────────────────────────────
def _lector_con_lista(tmp_path, monkeypatch, *, nombre="Crisis", siguientes=(("B", "7", True),),
                      ajena=False):
    """Lector de A #1 abierto desde la lista `nombre`, con el servicio real y FakeSession.

    `siguientes`: filas de la lista tras A #1, como (serie, número, ¿tiene archivo legible?).
    `ajena`: la lista no contiene A #1. Devuelve el archivo, la lista y una fábrica de sesiones
    (una por petición; `post=True` para la cola de «Marcar como leído»).
    """
    from zascarr.models import ReadingList
    from zascarr.services.lector import SIN_SIGUIENTE, Siguiente
    from zascarr.web import lector as wlector

    f = _file(tmp_path)
    serie_a = SimpleNamespace(id=uuid4(), title="A", metadata_={},
                              tradition=SimpleNamespace(value="american"))
    issue = SimpleNamespace(id=f.issue_id, issue_number="1", series_id=serie_a.id, metadata_={})
    lista = SimpleNamespace(id=uuid4(), name=nombre)
    series = {"A": serie_a}
    filas, archivos, numeros = [], [], []
    if not ajena:
        filas.append((SimpleNamespace(issue_id=issue.id, position=1), issue, serie_a))
    for posicion, (titulo, n, legible) in enumerate(siguientes, 2):
        serie = series.setdefault(titulo, SimpleNamespace(id=uuid4(), title=titulo))
        otro = SimpleNamespace(id=uuid4(), issue_number=n, series_id=serie.id, metadata_={})
        filas.append((SimpleNamespace(issue_id=otro.id, position=posicion), otro, serie))
        numeros.append(otro)
        if legible:
            archivos.append(File(id=uuid4(), issue_id=otro.id, file_path=f"/b/{n}.cbz",
                                 file_name=f"{n}.cbz", file_format=FileFormat.CBZ, metadata_={}))
    llamadas = []

    async def _serie(*_a, **_k):
        llamadas.append("serie")
        return Siguiente(SIN_SIGUIENTE, serie=serie_a)

    async def _ack(*_a, **_k):
        return True

    monkeypatch.setattr(wlector, "siguiente_numero", _serie)
    monkeypatch.setattr(wlector, "is_acknowledged", _ack)

    def sesion(*, post=False, con_lista=True):
        cola = [] if post else [FakeExecResult([None])]
        if con_lista:
            cola.append(FakeExecResult(filas))
            if numeros and not ajena:
                cola += [FakeExecResult(archivos), FakeExecResult(numeros), FakeExecResult([])]
        return FakeSession(get_map={(File, f.id): f, (Issue, issue.id): issue,
                                    (Series, serie_a.id): serie_a,
                                    (ReadingList, lista.id): lista},
                           exec_queue=cola)

    return f, lista, archivos, sesion, llamadas


def test_lector_con_lista_propone_el_siguiente_de_la_lista(tmp_path, monkeypatch):
    """CA-1, R-1, R-5, R-8: el siguiente es B #7 (otra serie) y la lista viaja en los enlaces."""
    f, lista, archivos, sesion, llamadas = _lector_con_lista(
        tmp_path, monkeypatch, siguientes=(("B", "7", True), ("A", "2", True)))
    db = sesion()
    with use_fake_session(db) as client:
        r = client.get(f"/ui/leer/{f.id}?lista={lista.id}")
    assert r.status_code == 200
    fin = _bloque_fin(r.text)
    assert "Has terminado el #1. Siguiente en la lista «Crisis»: <strong>B #7</strong>." in fin
    leer = f'<a class="btn primary" href="/ui/leer/{archivos[0].id}?lista={lista.id}">'
    assert leer + "Leer el #7</a>" in fin
    assert f'<input type="hidden" name="lista" value="{lista.id}">' in fin
    assert f'href="/ui/listas/{lista.id}">Volver a la lista</a>' in fin
    assert "Volver a la serie" not in fin
    assert "Se salta" not in fin
    assert fin.count("btn primary") == 1
    assert llamadas == []
    assert db.commit.await_count == 0


def test_lector_con_lista_muestra_la_lista_en_la_barra(tmp_path, monkeypatch):
    """U37: la barra dice de qué lista viene antes de llegar al final."""
    f, lista, _, sesion, _ = _lector_con_lista(
        tmp_path, monkeypatch, siguientes=(("B", "7", True),))
    with use_fake_session(sesion()) as client:
        r = client.get(f"/ui/leer/{f.id}?lista={lista.id}")
    barra = _barra_lector(r.text)
    assert f'href="/ui/listas/{lista.id}">Lista «Crisis»</a>' in barra


def test_lector_con_lista_muestra_la_barra_en_el_ultimo_numero(tmp_path, monkeypatch):
    """U37: en el último número de la lista, el enlace sigue en la barra."""
    f, lista, _, sesion, _ = _lector_con_lista(tmp_path, monkeypatch, siguientes=())
    with use_fake_session(sesion()) as client:
        r = client.get(f"/ui/leer/{f.id}?lista={lista.id}")
    barra = _barra_lector(r.text)
    assert f'href="/ui/listas/{lista.id}">Lista «Crisis»</a>' in barra
    assert "Es el último número de la lista «Crisis»." in _bloque_fin(r.text)


def test_lector_sin_lista_no_muestra_la_barra_de_lista(tmp_path, monkeypatch):
    """U37: sin contexto de lista válido no se anuncia ninguna lista."""
    f, lista, _, sesion, _ = _lector_con_lista(tmp_path, monkeypatch)
    with use_fake_session(sesion(con_lista=False)) as client:
        r = client.get(f"/ui/leer/{f.id}")
    barra = _barra_lector(r.text)
    assert f"/ui/listas/{lista.id}" not in barra
    assert "Lista «Crisis»" not in barra


def test_lector_con_lista_dice_cuantos_se_saltan(tmp_path, monkeypatch):
    """CA-2, R-3: B #7 sin archivo se salta y se dice."""
    f, lista, archivos, sesion, _ = _lector_con_lista(
        tmp_path, monkeypatch, siguientes=(("B", "7", False), ("A", "2", True)))
    with use_fake_session(sesion()) as client:
        r = client.get(f"/ui/leer/{f.id}?lista={lista.id}")
    fin = _bloque_fin(r.text)
    assert "Siguiente en la lista «Crisis»: <strong>A #2</strong>." in fin
    assert ('<p class="caption">Se salta 1 número de la lista porque no tiene archivo '
            'para leer.</p>') in fin


def test_lector_con_lista_dice_en_plural_cuantos_se_saltan(tmp_path, monkeypatch):
    """CA-2, R-3: con dos números sin archivo, la frase va en plural."""
    f, lista, _, sesion, _ = _lector_con_lista(
        tmp_path, monkeypatch,
        siguientes=(("B", "7", False), ("B", "8", False), ("A", "2", True)))
    with use_fake_session(sesion()) as client:
        r = client.get(f"/ui/leer/{f.id}?lista={lista.id}")
    assert ('<p class="caption">Se saltan 2 números de la lista porque no tienen archivo '
            'para leer.</p>') in _bloque_fin(r.text)


@pytest.mark.parametrize("caso", ["no_es_un_id", "inexistente", "ajena"])
def test_lector_con_lista_invalida_responde_igual_que_sin_lista(tmp_path, monkeypatch, caso):
    """CA-5, R-2, §8: sin oráculo; la respuesta es la misma que sin parámetro."""
    f, lista, _, sesion, llamadas = _lector_con_lista(tmp_path, monkeypatch,
                                                      ajena=caso == "ajena")
    valor = {"no_es_un_id": "abc", "inexistente": str(uuid4()), "ajena": str(lista.id)}[caso]
    with use_fake_session(sesion(con_lista=False)) as client:
        sin = client.get(f"/ui/leer/{f.id}")
    with use_fake_session(sesion(con_lista=caso == "ajena")) as client:
        con = client.get(f"/ui/leer/{f.id}?lista={valor}")
    assert con.status_code == 200
    assert con.text == sin.text
    assert "Volver a la serie" in _bloque_fin(con.text)
    assert llamadas == ["serie", "serie"]


@pytest.mark.parametrize(("siguientes", "frase"), [
    pytest.param((), "Es el último número de la lista «Crisis».", id="ultimo"),
    pytest.param((("B", "8", False), ("B", "9", False)),
                 "Los números que quedan en la lista «Crisis» no tienen archivo para leer.",
                 id="resto_sin_archivo"),
])
def test_fin_de_lista_no_ofrece_deseados_ni_serie(tmp_path, monkeypatch, siguientes, frase):
    """CA-3, CA-4, R-4, R-6: al final de la lista no se cae a la serie ni a Deseados."""
    f, lista, _, sesion, llamadas = _lector_con_lista(tmp_path, monkeypatch,
                                                      siguientes=siguientes)
    with use_fake_session(sesion()) as client:
        r = client.get(f"/ui/leer/{f.id}?lista={lista.id}")
    fin = _bloque_fin(r.text)
    assert frase in fin
    assert "Leer el #" not in fin
    assert "Añadir a Deseados" not in fin
    assert "Volver a la serie" not in fin
    assert f'href="/ui/listas/{lista.id}">Volver a la lista</a>' in fin
    assert "Marcar como leído" in fin
    assert "Se salta" not in fin
    assert llamadas == []


def test_marcar_leido_conserva_la_lista(tmp_path, monkeypatch):
    """CA-6, CA-7, R-5: con HTMX el fragmento conserva la lista; sin JS, 303 con `?lista`."""
    from zascarr.web import lector as wlector

    f, lista, _, sesion, _ = _lector_con_lista(tmp_path, monkeypatch)
    monkeypatch.setattr(wlector, "marcar", AsyncMock(return_value=None))
    with use_fake_session(sesion(post=True)) as client:
        r = client.post(f"/ui/leer/{f.id}/leido",
                        data={"operacion": "marcar", "lista": str(lista.id)},
                        headers={"HX-Request": "true"})
    assert r.status_code == 200
    assert "Guardado: Leído" in r.text
    assert "Siguiente en la lista «Crisis»: <strong>B #7</strong>." in r.text
    assert f'<input type="hidden" name="lista" value="{lista.id}">' in r.text
    assert f'href="/ui/listas/{lista.id}">Volver a la lista</a>' in r.text
    with use_fake_session(sesion(post=True)) as client:
        r2 = client.post(f"/ui/leer/{f.id}/leido",
                         data={"operacion": "marcar", "lista": str(lista.id)},
                         follow_redirects=False)
    assert r2.status_code == 303
    assert r2.headers["location"] == f"/ui/leer/{f.id}?lista={lista.id}"


def test_marcar_leido_con_lista_invalida_vuelve_a_la_serie(tmp_path, monkeypatch):
    """CA-8: una lista no válida en el formulario se comporta como hoy."""
    from zascarr.web import lector as wlector

    f, _, _, sesion, _ = _lector_con_lista(tmp_path, monkeypatch)
    monkeypatch.setattr(wlector, "marcar", AsyncMock(return_value=None))
    with use_fake_session(sesion(post=True, con_lista=False)) as client:
        r = client.post(f"/ui/leer/{f.id}/leido", data={"operacion": "marcar", "lista": "abc"},
                        headers={"HX-Request": "true"})
        r2 = client.post(f"/ui/leer/{f.id}/leido", data={"operacion": "marcar", "lista": "abc"},
                         follow_redirects=False)
    assert r.status_code == 200
    assert "Volver a la serie" in r.text and 'name="lista"' not in r.text
    assert r2.status_code == 303 and r2.headers["location"] == f"/ui/leer/{f.id}"


def test_nombre_de_lista_escapado_en_el_fin(tmp_path, monkeypatch):
    """CA-11, §8: el nombre de la lista pasa por el autoescape."""
    f, lista, _, sesion, _ = _lector_con_lista(tmp_path, monkeypatch,
                                               nombre="<script>x</script>")
    with use_fake_session(sesion()) as client:
        r = client.get(f"/ui/leer/{f.id}?lista={lista.id}")
    fin = _bloque_fin(r.text)
    assert "Siguiente en la lista «&lt;script&gt;x&lt;/script&gt;»" in fin
    assert "<script>x</script>" not in r.text


# ── BL-SAGA1: el «siguiente» sigue la saga ───────────────────────────────────────────────────
def _lector_con_saga(tmp_path, monkeypatch, *, titulo="Crisis", siguientes=(("B", "7", True),),
                     tomo=None, valida=True, progreso=None):
    """Lector abierto en A #1 desde una saga. `siguientes`: (serie, número, ¿legible?).

    Con `tomo` (su título), el archivo es un tomo que cubre A #1.
    """
    from zascarr.models import StoryArc
    from zascarr.services.lector import SIN_SIGUIENTE, ArchivoDeLectura, LecturaDeNumero, Siguiente
    from zascarr.web import lector as wlector

    f = _file(tmp_path)
    serie = SimpleNamespace(id=uuid4(), title="A", metadata_={},
                            tradition=SimpleNamespace(value="american"))
    abierto = SimpleNamespace(id=f.issue_id, issue_number=None if tomo else "1", title=tomo,
                              series_id=serie.id, metadata_={})
    a1 = SimpleNamespace(id=uuid4(), issue_number="1", title=None, series_id=serie.id,
                         metadata_={}) if tomo else abierto
    saga = SimpleNamespace(id=uuid4(), title=titulo)
    propio = ArchivoDeLectura(str(f.id), "x.cbz", "CBZ")
    lecturas = {a1.id: LecturaDeNumero(disponible=True, propio=not tomo, por_tomo=bool(tomo),
                                       tomo_id=str(f.id) if tomo else None, archivo=propio)}
    filas = [(SimpleNamespace(issue_id=a1.id, reading_order=1), a1, serie)]
    for pos, (nombre, n, legible) in enumerate(siguientes, 2):
        otra = SimpleNamespace(id=uuid4(), title=nombre)
        numero = SimpleNamespace(id=uuid4(), issue_number=n, title=None, series_id=otra.id)
        filas.append((SimpleNamespace(issue_id=numero.id, reading_order=pos), numero, otra))
        if legible:
            en_tomo = legible == "tomo"
            lecturas[numero.id] = LecturaDeNumero(
                disponible=True, propio=not en_tomo, por_tomo=en_tomo,
                archivo=ArchivoDeLectura(str(uuid4()), "y.cbz", "CBZ"))

    async def _serie(*_a, **_k):
        return Siguiente(SIN_SIGUIENTE, serie=serie)

    async def _ack(*_a, **_k):
        return True

    async def _lecturas(_db, ids):
        return {i: lecturas.get(i, LecturaDeNumero()) for i in ids}

    monkeypatch.setattr(wlector, "siguiente_numero", _serie)
    monkeypatch.setattr(wlector, "is_acknowledged", _ack)
    monkeypatch.setattr(lector, "lecturas_por_numero", _lecturas, raising=False)

    def sesion(*, post=False):
        cola = [] if post else [FakeExecResult([progreso])]
        if valida:
            cola.append(FakeExecResult(filas))
        return FakeSession(get_map={(File, f.id): f, (Issue, abierto.id): abierto,
                                    (Series, serie.id): serie, (StoryArc, saga.id): saga},
                           exec_queue=cola)

    return SimpleNamespace(f=f, saga=saga, en=a1, filas=filas, lecturas=lecturas, sesion=sesion,
                           url=f"/ui/leer/{f.id}?saga={saga.id}&en={a1.id}")


def test_lector_con_saga_propone_el_siguiente_y_conserva_el_contexto(tmp_path, monkeypatch):
    """CA-1: B #7, de otra serie, con la saga y su número en el enlace."""
    m = _lector_con_saga(tmp_path, monkeypatch)
    db = m.sesion()
    with use_fake_session(db) as client:
        r = client.get(m.url)
    assert r.status_code == 200
    fin = _bloque_fin(r.text)
    b7 = m.filas[1][1]
    assert ("Has terminado el #1. Siguiente en la saga «Crisis»: <strong>B #7</strong>." in fin)
    assert (f'href="/ui/leer/{m.lecturas[b7.id].archivo.id}?saga={m.saga.id}&amp;en={b7.id}">'
            "Leer el #7</a>") in fin
    assert f'name="saga" value="{m.saga.id}"' in fin and f'name="en" value="{m.en.id}"' in fin
    assert f'href="/ui/arcos/{m.saga.id}">Volver a la saga</a>' in fin
    assert "Volver a la serie" not in fin and fin.count("btn primary") == 1
    assert db.commit.await_count == 0


def test_lector_con_saga_desde_un_tomo_y_hacia_un_tomo(tmp_path, monkeypatch):
    m = _lector_con_saga(tmp_path, monkeypatch, tomo="Año uno", siguientes=(("B", "7", "tomo"),))
    with use_fake_session(m.sesion()) as client:
        fin = _bloque_fin(client.get(m.url).text)
    assert "Has terminado el tomo «Año uno». Siguiente en la saga" in fin
    assert "Está en un tomo: se abrirá el tomo entero." in fin


def test_lector_con_saga_nombra_los_saltados(tmp_path, monkeypatch):
    """CA-3 y §2.7: singular con nombre, plural con cuenta."""
    m = _lector_con_saga(tmp_path, monkeypatch, siguientes=(("B", "7", False), ("A", "2", True)))
    with use_fake_session(m.sesion()) as client:
        fin = _bloque_fin(client.get(m.url).text)
    assert "Te saltas B #7: no tiene archivo para leer." in fin
    m = _lector_con_saga(tmp_path, monkeypatch, siguientes=(
        ("B", "7", False), ("B", "8", False), ("A", "2", True)))
    with use_fake_session(m.sesion()) as client:
        fin = _bloque_fin(client.get(m.url).text)
    assert "Te saltas 2 números sin archivo para leer: B #7 y B #8." in fin


@pytest.mark.parametrize(("siguientes", "frase"), [
    pytest.param((), "Has llegado al final de la saga «Crisis».", id="final"),
    pytest.param((("B", "8", False),),
                 "No queda nada más que puedas leer en la saga «Crisis».", id="sin_archivo"),
])
def test_fin_de_saga_no_cae_en_la_serie(tmp_path, monkeypatch, siguientes, frase):
    """CA-7."""
    m = _lector_con_saga(tmp_path, monkeypatch, siguientes=siguientes)
    with use_fake_session(m.sesion()) as client:
        fin = _bloque_fin(client.get(m.url).text)
    assert frase in fin and "Volver a la saga" in fin
    for ausente in ("Leer el #", "Añadir a Deseados", "Volver a la serie", "No hay un número"):
        assert ausente not in fin


@pytest.mark.parametrize("consulta", [
    "saga=abc&en=abc", "saga={saga}", "en={en}", "saga={otro}&en={en}",
    "saga={saga}&en=" + "9" * 80,
])
def test_lector_con_saga_invalida_responde_igual(tmp_path, monkeypatch, consulta):
    """CA-8: sin 422 y sin pistas de qué falló."""
    m = _lector_con_saga(tmp_path, monkeypatch, valida=False)
    consulta = consulta.format(saga=m.saga.id, en=m.en.id, otro=uuid4())
    with use_fake_session(m.sesion()) as client:
        sin = client.get(f"/ui/leer/{m.f.id}")
    with use_fake_session(m.sesion()) as client:
        con = client.get(f"/ui/leer/{m.f.id}?{consulta}")
    assert con.status_code == 200 and con.text == sin.text


def test_la_lista_manda_sobre_la_saga(tmp_path, monkeypatch):
    """CA-9."""
    f, lista, _, sesion, _ = _lector_con_lista(tmp_path, monkeypatch)
    with use_fake_session(sesion()) as client:
        r = client.get(f"/ui/leer/{f.id}?lista={lista.id}&saga={uuid4()}&en={f.issue_id}")
    fin = _bloque_fin(r.text)
    assert "Siguiente en la lista «Crisis»" in fin and "saga" not in fin


def test_marcar_leido_conserva_la_saga(tmp_path, monkeypatch):
    """CA-10."""
    from zascarr.web import lector as wlector

    m = _lector_con_saga(tmp_path, monkeypatch)
    monkeypatch.setattr(wlector, "marcar", AsyncMock(return_value=None))
    datos = {"operacion": "marcar", "saga": str(m.saga.id), "en": str(m.en.id)}
    with use_fake_session(m.sesion(post=True)) as client:
        r = client.post(f"/ui/leer/{m.f.id}/leido", data=datos, headers={"HX-Request": "true"})
    assert "Guardado: Leído" in r.text and "Siguiente en la saga «Crisis»" in r.text
    assert f'name="saga" value="{m.saga.id}"' in r.text and f'name="en" value="{m.en.id}"' in r.text
    with use_fake_session(m.sesion(post=True)) as client:
        r = client.post(f"/ui/leer/{m.f.id}/leido", data=datos, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == m.url


def test_nombres_de_saga_escapados_en_el_fin(tmp_path, monkeypatch):
    """CA-18."""
    m = _lector_con_saga(tmp_path, monkeypatch, titulo="<script>x</script>",
                         siguientes=(("<b>B</b>", "7", False), ("<i>C</i>", "1", True)))
    with use_fake_session(m.sesion()) as client:
        r = client.get(m.url)
    fin = _bloque_fin(r.text)
    assert "«&lt;script&gt;x&lt;/script&gt;»" in fin
    assert "&lt;b&gt;B&lt;/b&gt; #7" in fin and "&lt;i&gt;C&lt;/i&gt; #1" in fin
    assert "<script>x</script>" not in r.text


@pytest.mark.parametrize(("tomo", "con_saga", "estado", "guardada", "abre"), [
    pytest.param("Año uno", True, "reading", 999, "1", id="tomo_en_la_ultima"),
    pytest.param("Año uno", True, "completed", 999, "1", id="tomo_leido"),
    pytest.param("Año uno", True, "reading", 2, "2", id="tomo_a_medias"),
    pytest.param("Año uno", False, "reading", 999, "ultima", id="tomo_sin_saga"),
    pytest.param(None, True, "reading", 999, "ultima", id="numero_suelto"),
])
def test_un_tomo_terminado_se_abre_por_el_principio_desde_la_saga(
        tmp_path, monkeypatch, tomo, con_saga, estado, guardada, abre):
    """R-1: «Leer el #2» abría el tomo ya terminado en su última página."""
    from zascarr.models import ReadingStatus

    progreso = SimpleNamespace(current_page=guardada, status=ReadingStatus(estado))
    m = _lector_con_saga(tmp_path, monkeypatch, tomo=tomo, valida=con_saga, progreso=progreso)
    with use_fake_session(m.sesion()) as client:
        html = client.get(m.url if con_saga else f"/ui/leer/{m.f.id}").text
    total = html.split('data-total="')[1].split('"')[0]
    assert int(total) > 2
    esperada = total if abre == "ultima" else abre
    assert html.split('data-pagina="')[1].split('"')[0] == esperada

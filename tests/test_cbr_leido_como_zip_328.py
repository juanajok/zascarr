"""#328: Duplicados dice qué `.cbr`/`.cb7` se leen como un `.cbz`, sin presentarlo como un problema.

Especificación: `docs/design/especificacion-328-cbr-leido-como-zip.md`."""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests import test_web_auditoria as auditoria_web
from tests.test_web_auditoria import FakeExecResult, FakeSession, informe_falso, use_fake_session
from zascarr.core import formato_contenedor as fc
from zascarr.services.library_audit import AuditReport, LibraryAudit

TITULO = "Se leen bien con otro nombre"
EXPLICACION = ("Se leen como un .cbz aunque se llamen .cbr o .cb7. Todo bien: no hace falta hacer "
               "nada.")
EDICIONES = "El mismo número, en dos ediciones"
LIMPIA = "Tu biblioteca está limpia"


def _zip(ruta: Path, nombres: list[str] | None = None) -> Path:
    """Un ZIP de tebeo (12 páginas), o con los nombres que se pidan."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ruta, "w") as zf:
        for n in nombres if nombres is not None else [f"{i:03d}.jpg" for i in range(12)]:
            zf.writestr(n, f"{ruta.name}/{n}")
    return ruta


def _cifrado(ruta: Path) -> None:
    """El mismo ZIP con el bit de «cifrado» puesto en cada entrada del índice."""
    datos = bytearray(_zip(ruta).read_bytes())
    sitio = datos.find(b"PK\x01\x02")
    while sitio != -1:
        datos[sitio + 8] |= 1
        sitio = datos.find(b"PK\x01\x02", sitio + 4)
    ruta.write_bytes(datos)


@pytest.fixture
def auditar(monkeypatch, tmp_path):
    monkeypatch.setattr("zascarr.services.library_audit.get_settings",
                        lambda: MagicMock(library_path=tmp_path))

    def _hacer() -> AuditReport:
        informe = AuditReport(started_at=MagicMock())
        LibraryAudit(db=None)._analizar(informe)
        return informe
    return _hacer


# ── Servicio ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("nombre", ["Zorvak 1.cbr", "Zorvak 1.cb7", "Zorvak 1.CBR"])
def test_p1_un_zip_de_tebeo_con_nombre_de_cbr_es_informacion(auditar, tmp_path, nombre):
    ruta = _zip(tmp_path / "Comics" / nombre)
    informe = auditar()
    assert informe.leidos_como_zip == [str(ruta)]
    assert informe.no_reconocidos == []


def _casos_que_no_salen():
    return {
        "rar": lambda c: (c / "a.cbr").write_bytes(b"Rar!\x1a\x07\x01\x00" + b"x" * 600),
        "7z": lambda c: (c / "a.cb7").write_bytes(b"7z\xbc\xaf\x27\x1c" + b"x" * 600),
        "cbz": lambda c: _zip(c / "a.cbz"),
        "anidados": lambda c: _zip(c / "a.cbr", ["1.cbz", "2.cbz"]),
        "cifrado": lambda c: _cifrado(c / "a.cbr"),
        "vacio": lambda c: _zip(c / "a.cbr", []),
        "danado": lambda c: (c / "a.cbr").write_bytes(b"PK\x03\x04" + b"x" * 600),
        "limite": lambda c: _zip(c / "a.cbr", [f"{i}.jpg" for i in range(fc.MAX_ENTRADAS + 1)]),
        "no_tebeo": lambda c: _zip(c / "a.cbr", ["leeme.txt", "1.jpg"]),
    }


@pytest.mark.parametrize("caso", list(_casos_que_no_salen()))
def test_p2_lo_que_no_es_un_zip_de_tebeo_no_sale(auditar, tmp_path, caso):
    _casos_que_no_salen()[caso](tmp_path)
    testigo = _zip(tmp_path / "Testigo 1.cbr")
    assert auditar().leidos_como_zip == [str(testigo)]


def test_p2_un_archivo_ilegible_no_sale(auditar, tmp_path, monkeypatch):
    ilegible = _zip(tmp_path / "a.cbr")
    testigo = _zip(tmp_path / "b.cbr")
    real = fc.firma_de
    monkeypatch.setattr("zascarr.services.library_audit.firma_de",
                        lambda p: fc.Firma.ILEGIBLE if p == ilegible else real(p))
    assert auditar().leidos_como_zip == [str(testigo)]


def test_p3_los_no_reconocidos_no_cambian_por_tener_uno_al_lado(auditar, tmp_path):
    (tmp_path / "suelto.rar").write_bytes(b"Rar!\x1a\x07\x01\x00")
    (tmp_path / "raro.cbz").write_bytes(b"Rar!\x1a\x07\x01\x00")
    antes = auditar().no_reconocidos
    _zip(tmp_path / "Zorvak 1.cbr")
    despues = auditar()
    assert len(antes) == 2 and despues.no_reconocidos == antes
    assert len(despues.leidos_como_zip) == 1


def test_p4_ni_la_cuarentena_ni_los_ocultos_salen(auditar, tmp_path):
    _zip(tmp_path / ".zascarr" / "cuarentena" / "a.cbr")
    _zip(tmp_path / ".oculto.cbr")
    testigo = _zip(tmp_path / "b.cbr")
    assert auditar().leidos_como_zip == [str(testigo)]


@pytest.mark.asyncio
async def test_p5_se_guardan_200_rutas_y_el_total_sin_contar_como_hallazgo():
    db = MagicMock(flush=AsyncMock())
    informe = AuditReport(started_at=MagicMock(), files_scanned=201,
                          leidos_como_zip=[f"/b/{i:03d}.cbr" for i in range(201)])
    await LibraryAudit(db=db)._persistir(informe)
    detalles = db.add.call_args.args[0].details
    assert detalles["leidos_como_zip"] == informe.leidos_como_zip[:200]
    assert detalles["total_leidos_como_zip"] == 201
    assert detalles["truncado"] is False and informe.hay_hallazgos is False


def test_p11_la_revision_no_cambia_los_archivos(auditar, tmp_path):
    ruta = _zip(tmp_path / "Zorvak 1.cbr")
    antes = (ruta.read_bytes(), ruta.stat().st_mtime_ns)
    assert auditar().leidos_como_zip
    assert (ruta.read_bytes(), ruta.stat().st_mtime_ns) == antes
    assert [p.name for p in tmp_path.iterdir()] == ["Zorvak 1.cbr"]


# ── Página ────────────────────────────────────────────────────────────────────


def _pagina(**extra) -> str:
    with use_fake_session(FakeSession([FakeExecResult(informe_falso(**extra))])) as client:
        r = client.get("/ui/auditoria")
    assert r.status_code == 200
    return r.text


def _limpio(**extra) -> dict:
    """Un informe sin ningún hallazgo, más lo que se pida."""
    return {"mismo_contenido": [], "misma_obra": [], "carpetas_repetidas": [],
            "carpetas_vacias": [], "no_reconocidos": [], **extra}


def _leidos(guardados: int, total: int | None = None) -> dict:
    return {"leidos_como_zip": [f"/media/library/Comics/{i}.cbr" for i in range(guardados)],
            "total_leidos_como_zip": guardados if total is None else total}


def _bloque(pagina: str) -> str:
    return next(b for b in re.findall(r'<section class="audit-block">.*?</section>', pagina, re.S)
                if TITULO in b)


@pytest.mark.parametrize(("guardados", "total", "desplegable"), [
    (1, 1, "Ver el archivo"),
    (3, 3, "Ver los 3 archivos"),
    (200, 202, "Ver los primeros 200 de 202"),
])
def test_p6_titulo_total_etiqueta_y_explicacion_a_la_vista(guardados, total, desplegable):
    bloque = _bloque(_pagina(**_limpio(**_leidos(guardados, total))))
    a_la_vista, plegado = bloque.split("<details", 1)
    assert not re.match(r"[^>]*\bopen\b", plegado)
    assert re.search(r'class="audit-count">\s*(\d+)\s*<', a_la_vista).group(1) == str(total)
    assert re.search(r'<span class="chip">\s*Solo informa\s*</span>', a_la_vista)
    assert EXPLICACION in " ".join(a_la_vista.split())
    assert "audit-path" not in a_la_vista and plegado.count('class="audit-path"') == guardados
    assert re.search(r"<summary>\s*(.*?)\s*</summary>", plegado, re.S).group(1) == desplegable


def test_p7_sin_acciones_ni_alerta_y_con_las_rutas_del_disco(monkeypatch):
    auditoria_web.TestRutasDelHost()._con_host(monkeypatch, "/media/disco/Tebeos")
    bloque = _bloque(_pagina(**_limpio(**_leidos(2))))
    assert not re.search(r"<(button|a|form|input)\b|role=|hx-", bloque)
    assert "/media/disco/Tebeos/Comics/0.cbr" in bloque and "/media/library" not in bloque


def test_p8_la_biblioteca_sigue_limpia_si_solo_hay_esto():
    pagina = _pagina(**_limpio(**_leidos(1)))
    assert LIMPIA in pagina and TITULO in pagina


@pytest.mark.parametrize("extra", [{}, {"leidos_como_zip": [], "total_leidos_como_zip": 0}],
                         ids=["informe antiguo", "sin casos"])
def test_p9_sin_casos_la_seccion_no_aparece(extra):
    pagina = _pagina(**_limpio(**extra))
    assert LIMPIA in pagina and TITULO not in pagina


def test_p10_va_tras_los_no_reconocidos_y_las_ediciones_siguen_las_ultimas():
    pagina = _pagina(**{
        **_limpio(**_leidos(1)), "no_reconocidos": [{"ruta": "/x.rar", "motivo": "No."}],
        "misma_obra": [{"obra": "zorvak #1", "rutas": ["/a/1.cbr", "/b/1.cbz"]}]})
    sitios = [pagina.index(t) for t in ("Archivos que ZascArr no reconoce", TITULO, EDICIONES)]
    assert sitios == sorted(sitios)

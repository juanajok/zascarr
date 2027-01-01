"""BL-IA10: herramientas de solo lectura (`docs/design/especificacion-BL-IA10.md` §7)."""
from __future__ import annotations

import ast
import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
import structlog

from tests._tools import Cuota, FakeSession, llamar
from zascarr.config import get_settings
from zascarr.models import ComicTradition, File, IssueFormat, Series
from zascarr.services import coleccion, inicio, resumen, salud_resumen
from zascarr.services.review import PaginaPendientes, ReviewService
from zascarr.services.series import SeriesService

SRC = Path(__file__).resolve().parents[1] / "src" / "zascarr"


def serie(**campos) -> Series:
    base = {"id": uuid4(), "title": "Zorvak", "tradition": ComicTradition.TEBEO,
            "start_year": 1981, "volume": 2, "publisher_id": uuid4(),
            "description": "NO DEBE SALIR"}
    return Series(**{**base, **campos})


def pendiente(nombre="Zorvak 070 (1998).cbz", candidatas=None) -> File:
    return File(id=uuid4(), file_name=nombre, file_path=f"/media/disco/Tebeos/x/{nombre}",
                imported_at=datetime(2026, 12, 1, tzinfo=UTC),
                metadata_={"match_status": "unsorted", "candidates": candidatas or []})


def lista_de_series(monkeypatch, series, total=None):
    pedido: dict = {}

    async def _list_series(self, **kw):
        pedido.update(kw)
        return series, len(series) if total is None else total

    monkeypatch.setattr(SeriesService, "list_series", _list_series)
    return pedido


def pagina_de_pendientes(monkeypatch, archivos, siguiente=False):
    async def _pagina(self, **kw):
        return PaginaPendientes(archivos, len(archivos) + int(siguiente), 1, len(archivos),
                                False, siguiente)

    monkeypatch.setattr(ReviewService, "pagina_de_pendientes", _pagina)


# ── Criterio 1: las herramientas ────────────────────────────────────

async def test_buscar_series_devuelve_solo_los_campos_declarados(monkeypatch):
    s = serie()
    pedido = lista_de_series(monkeypatch, [s], total=3)
    db = FakeSession(cola=[[(s.publisher_id, "Bruguera")]])

    r = await llamar(db, "buscar_series", {"q": "zorvak", "limit": 1})

    assert r.status == "ok" and r.truncated
    assert r.data == {"series": [{"id": str(s.id), "titulo": "Zorvak", "anio": 1981,
                                  "volumen": 2, "tradicion": "tebeo",
                                  "editorial": "Bruguera"}],
                      "total": 3, "siguiente": r.data["siguiente"]}
    assert r.data["siguiente"]
    assert pedido["search"] == "zorvak" and pedido["page"] == 1 and pedido["page_size"] == 1
    assert db.sentencias[0] == "SET TRANSACTION READ ONLY" and db.rollbacks == 1

    await llamar(FakeSession(cola=[[]]), "buscar_series",
                 {"q": "zorvak", "limit": 1, "cursor": r.data["siguiente"]})
    assert pedido["page"] == 2


async def test_detalle_serie_con_huecos_paginados(monkeypatch):
    s = serie(publisher_id=None)

    async def _estado(db, series):
        return coleccion.EstadoColeccion(coleccion.FALTAN, tuple(range(1, 151)))

    monkeypatch.setattr(coleccion, "estado_de_coleccion", _estado)

    r = await llamar(FakeSession(cola=[7], objetos={s.id: s}), "detalle_serie",
                     {"series_id": str(s.id)})
    assert r.status == "ok" and r.truncated
    assert r.data["estado"] == "faltan" and r.data["numeros_registrados"] == 7
    assert r.data["faltan"] == list(range(1, 101)) and r.data["total_faltan"] == 150
    assert set(r.data) == {"id", "titulo", "anio", "volumen", "tradicion", "editorial",
                           "numeros_registrados", "estado", "faltan", "total_faltan",
                           "siguiente"}

    r2 = await llamar(FakeSession(cola=[7], objetos={s.id: s}), "detalle_serie",
                      {"series_id": str(s.id), "cursor": r.data["siguiente"]})
    assert r2.data["faltan"] == list(range(101, 151)) and r2.data["siguiente"] is None
    assert not r2.truncated


async def test_detalle_serie_inexistente_es_not_found():
    r = await llamar(FakeSession(), "detalle_serie", {"series_id": str(uuid4())})
    assert r.status == "not_found" and r.data is None


async def test_estadisticas_devuelve_las_cifras_del_inicio(monkeypatch):
    async def _resumen(db):
        return resumen.ResumenBiblioteca(
            total_series=4, series_con_archivos=3, archivos_registrados=90,
            series_con_recuento=2, huecos_pendientes=5,
            completitud=resumen.Completitud(tienes=15, de=20, series=2), ultimas_series=())

    async def _desglose(db):
        return inicio.Desglose(total=90, clasificados=60, por_revisar_presentes=20,
                               descartados=4, por_revisar_ausentes=2)

    monkeypatch.setattr(resumen, "resumen_biblioteca", _resumen)
    monkeypatch.setattr(inicio, "desglose_registrados", _desglose)

    r = await llamar(FakeSession(), "estadisticas_biblioteca")

    assert r.data == {"series": 4, "series_con_archivos": 3, "archivos_registrados": 90,
                      "por_revisar": 22, "ignorados": 4,
                      "numeros": {"tienes": 15, "de": 20, "series": 2}}


async def test_listar_pendientes_con_senales_y_candidatas(monkeypatch):
    buenas = [{"series_id": str(uuid4()), "title": f"Zorvak {n}", "start_year": 1980 + n,
               "score": 0.5} for n in range(7)]
    archivo = pendiente(candidatas=["rota", {"series_id": "no-es-uuid", "title": "x"}, *buenas])
    pagina_de_pendientes(monkeypatch, [archivo], siguiente=True)

    r = await llamar(FakeSession(), "listar_pendientes", {"limit": 1})

    assert r.status == "ok" and r.truncated and r.data["total"] == 2
    (p,) = r.data["pendientes"]
    assert p["id"] == str(archivo.id) and p["nombre"] == "Zorvak 070 (1998).cbz"
    assert p["senales"]["serie"] == "Zorvak" and p["senales"]["anio"] == 1998
    assert p["senales"]["numero"]
    assert [c["titulo"] for c in p["candidatas"]] == [f"Zorvak {n}" for n in range(5)]
    assert set(p["candidatas"][0]) == {"series_id", "titulo", "anio"}
    assert r.data["siguiente"]


async def test_estado_sistema_no_sondea_y_dice_desconocido_sin_resumen():
    db = FakeSession()
    r = await llamar(db, "estado_sistema")
    assert r.data == {"estado": "desconocido", "comprobaciones": {}, "antiguedad_s": None}

    salud_resumen.registrar("degraded", comprobaciones={"database": "ok", "disk": "warning"})
    r = await llamar(db, "estado_sistema")
    assert r.data["estado"] == "degraded"
    assert r.data["comprobaciones"] == {"database": "ok", "disk": "warning"}
    assert r.data["antiguedad_s"] >= 0

    salud_resumen.registrar("healthy", ahora=-10_000.0, comprobaciones={"database": "ok"})
    r = await llamar(db, "estado_sistema")
    assert r.data["estado"] == "desconocido" and r.data["comprobaciones"] == {}


async def test_taxonomia_expone_los_enums_y_editoriales():
    ident = uuid4()
    r = await llamar(FakeSession(cola=[[(ident, "Bruguera")]]), "taxonomia")
    assert r.data["tradiciones"] == [t.value for t in ComicTradition]
    assert r.data["formatos"] == [f.value for f in IssueFormat]
    assert r.data["editoriales"] == [{"id": str(ident), "nombre": "Bruguera"}]
    assert r.data["siguiente"] is None


# ── Criterio 2: límites y errores ───────────────────────────────────

@pytest.mark.parametrize("limite", [0, 21, "muchos"])
async def test_limit_fuera_de_rango_es_invalid_arguments(limite):
    r = await llamar(FakeSession(), "listar_pendientes", {"limit": limite})
    assert r.status == "invalid_arguments" and r.data is None


@pytest.mark.parametrize("nombre,argumentos", [
    ("buscar_series", {"q": "a", "cursor": "p0"}),
    ("buscar_series", {"q": "a", "cursor": "2; DROP"}),
    ("listar_pendientes", {"cursor": "ayer|no"}),
    ("listar_pendientes", {"cursor": "2026-12-01T00:00:00+00:00|" + str(uuid4())}),
    ("listar_pendientes", {"cursor": "0|0001-01-01T00:00:00+14:00|" + str(uuid4())}),
    ("taxonomia", {"cursor": "p" + "9" * 200}),
])
async def test_cursor_manipulado_es_invalid_arguments(nombre, argumentos):
    r = await llamar(FakeSession(), nombre, argumentos)
    assert r.status == "invalid_arguments"


async def test_q_vacia_al_normalizar_no_lista_la_biblioteca(monkeypatch):
    pedido = lista_de_series(monkeypatch, [serie()])
    r = await llamar(FakeSession(), "buscar_series", {"q": " .-_ "})
    assert r.status == "invalid_arguments" and not pedido


async def test_argumento_no_declarado_se_rechaza():
    r = await llamar(FakeSession(), "estadisticas_biblioteca", {"sql": "select 1"})
    assert r.status == "invalid_arguments"


async def test_plazo_vencido_es_timeout(monkeypatch):
    async def _lento(db):
        await asyncio.sleep(5)

    monkeypatch.setattr(resumen, "resumen_biblioteca", _lento)
    r = await llamar(FakeSession(), "estadisticas_biblioteca", plazo=0.05)
    assert r.status == "timeout" and r.data is None


async def test_error_del_servicio_no_expone_traza_ni_texto(monkeypatch):
    async def _falla(db):
        raise RuntimeError("/media/disco/secreto y password=hunter2")

    monkeypatch.setattr(resumen, "resumen_biblioteca", _falla)
    with structlog.testing.capture_logs() as eventos:
        r = await llamar(FakeSession(), "estadisticas_biblioteca")
    assert r.status == "internal_error" and r.data is None and r.warnings == []
    assert "hunter2" not in r.model_dump_json() + json.dumps(eventos, default=str)
    assert any(e.get("error") == "RuntimeError" for e in eventos)


async def test_bd_inaccesible_es_unavailable(monkeypatch):
    async def _sin_red(db):
        raise ConnectionRefusedError()

    monkeypatch.setattr(resumen, "resumen_biblioteca", _sin_red)
    r = await llamar(FakeSession(), "estadisticas_biblioteca")
    assert r.status == "unavailable"


async def test_herramienta_desconocida_es_not_found():
    db = FakeSession()
    r = await llamar(db, "borrar_todo")
    assert r.status == "not_found" and db.abierta == 0


async def test_sin_ambito_no_abre_sesion():
    db = FakeSession()
    r = await llamar(db, "listar_pendientes", ambitos={"library:read"})
    assert r.status == "forbidden" and db.abierta == 0


async def test_cuota_agotada_no_abre_sesion():
    db = FakeSession()
    r = await llamar(db, "estado_sistema", cuota=Cuota(queda=False))
    assert r.status == "rate_limited" and db.abierta == 0


async def test_el_evento_no_lleva_argumentos(monkeypatch):
    lista_de_series(monkeypatch, [])
    with structlog.testing.capture_logs() as eventos:
        await llamar(FakeSession(cola=[[]]), "buscar_series", {"q": "secretisimo"})
    (evento,) = [e for e in eventos if e["event"] == "mcp.herramienta"]
    assert evento["herramienta"] == "buscar_series" and evento["status"] == "ok"
    assert set(evento) <= {"event", "log_level", "herramienta", "status", "ms", "request_id"}
    assert "secretisimo" not in json.dumps(eventos, default=str)


# ── Criterio 4: dependencias ────────────────────────────────────────

def _importados(fichero: Path) -> set[str]:
    nombres: set[str] = set()
    for nodo in ast.walk(ast.parse(fichero.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            nombres.update(a.name for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            nombres.add(nodo.module)
            nombres.update(f"{nodo.module}.{a.name}" for a in nodo.names)
    return nombres


def _es_de_ia(modulo: str) -> bool:
    partes = modulo.split(".")
    if modulo.startswith("zascarr.services.ia_"):
        return partes[2] != "ia_saneado"
    return modulo.startswith(("zascarr.ai", "zascarr.services.investigar_pendiente",
                              "zascarr.services.boton_variantes"))


def test_tools_no_importa_ia_y_core_no_importa_tools():
    herramientas = [*(SRC / "tools").rglob("*.py"), *(SRC / "mcp").rglob("*.py")]
    assert herramientas
    for fichero in herramientas:
        assert not [m for m in _importados(fichero) if _es_de_ia(m)], fichero.name
    for fichero in (SRC / "core").rglob("*.py"):
        malos = [m for m in _importados(fichero)
                 if _es_de_ia(m) or m.startswith(("zascarr.tools", "zascarr.mcp"))]
        assert not malos, fichero.name


# ── Criterio 5: ninguna salida lleva rutas ──────────────────────────

async def test_ninguna_salida_contiene_rutas(monkeypatch):
    monkeypatch.setattr(get_settings(), "library_path", "/media/discoprivado/Coleccionzz")
    monkeypatch.setattr("socket.gethostname", lambda: "pi-del-salon")
    sucio = ("/media/discoprivado/Coleccionzz/a/b/Zorvak pi-del-salon 192.168.1.50 "
             "http://nas.local/x 01.cbz")
    candidata = {"series_id": str(uuid4()), "start_year": 1,
                 "title": "/home/juan/tebeos/Zorvak", "score": 1}
    archivos = [pendiente(candidatas=[candidata]), pendiente("C:\\Users\\ana\\Zorvak 2.cbz")]
    archivos[0].file_name = sucio
    pagina_de_pendientes(monkeypatch, archivos)
    r1 = await llamar(FakeSession(), "listar_pendientes")

    s = serie(title="Zorvak en pi-del-salon Coleccionzz")
    lista_de_series(monkeypatch, [s])
    r2 = await llamar(FakeSession(cola=[[(s.publisher_id, "\\\\nas\\disco\\editorial")]]),
                      "buscar_series", {"q": "zorvak"})

    assert r1.status == r2.status == "ok"
    salida = r1.model_dump_json() + r2.model_dump_json()
    for prohibido in ("/media", "/home", "discoprivado", "Coleccionzz", "pi-del-salon",
                      "192.168", "nas.local", "Users", "juan", "ana\\", "nas\\"):
        assert prohibido not in salida, prohibido
    assert "campo_omitido" in r1.warnings and "campo_omitido" in r2.warnings


@pytest.mark.parametrize("texto", [
    "Scan D:\\Tebeos", "copia en /srv", "backup=/root", "en ~/x", "／home／juan／x",
    "ruta:/srv", "en:D:\\Tebeos", "copia,/root", "copia;/root", "«/srv»", "“/home”", "{/srv}",
    "</srv>", "x|/srv",
])
async def test_una_ruta_en_mitad_del_texto_se_omite(texto):
    ident = uuid4()
    r = await llamar(FakeSession(cola=[[(ident, texto)]]), "taxonomia")
    assert r.data["editoriales"] == [{"id": str(ident), "nombre": None}]
    assert r.warnings == ["campo_omitido"]


@pytest.mark.parametrize("texto", ["Batman/Superman", "Batman / Superman", "Zorvak 1/2"])
async def test_una_barra_de_titulo_no_es_una_ruta(texto):
    r = await llamar(FakeSession(cola=[[(uuid4(), texto)]]), "taxonomia")
    assert r.data["editoriales"][0]["nombre"] == texto


# ── D1 ──────────────────────────────────────────────────────────────

async def test_health_guarda_los_codigos_sin_detalle(monkeypatch):
    from zascarr.api import health

    async def _bd(db):
        return "ok", "detalle con /ruta"

    async def _cliente(activo, comprobar):
        return "disabled"

    monkeypatch.setattr(health, "_database_status", _bd)
    monkeypatch.setattr(health, "_estado_cliente", _cliente)

    respuesta = await health.health_check(db=None)

    guardado = salud_resumen.ultimo_resumen()
    assert guardado is not None
    assert guardado.comprobaciones == respuesta["checks"]
    assert "/ruta" not in str(guardado)

# ruff: noqa: E501
"""BL-OBS1: registros fiables para diagnosticar (docs/design/especificacion-BL-OBS1-registros.md)."""
from __future__ import annotations

import errno
import json
import logging
import sys
from types import SimpleNamespace

import pytest
import structlog
from fastapi import FastAPI, HTTPException, Response
from fastapi.testclient import TestClient

from zascarr.main import app
from zascarr.middleware_contexto import ContextoPeticionMiddleware
from zascarr.services import logs_persistidos
from zascarr.utils import observabilidad as obs
from zascarr.utils import registro_archivo, registro_reciente
from zascarr.utils.registro_archivo import EscritorJsonl
from zascarr.utils.saneado_logs import sanear_traza

log = structlog.get_logger()


@pytest.fixture
def fichero(tmp_path, monkeypatch):
    """La cadena REAL de la app escribiendo en un directorio temporal."""
    antes = structlog.get_config()
    monkeypatch.setattr(registro_archivo, "_writer", None)
    assert registro_archivo.instalar_archivo_logs(SimpleNamespace(log_dir=tmp_path / "logs"))
    escritor = registro_archivo._writer
    obs.reiniciar()
    registro_reciente.limpiar()

    def leer(evento: str | None = None) -> list[dict]:
        lineas = [json.loads(x) for f in sorted(escritor.directorio.glob("*.jsonl"))
                  for x in f.read_text(encoding="utf-8").splitlines()]
        return [x for x in lineas if evento is None or x["event"] == evento]
    leer.escritor = escritor
    yield leer
    structlog.configure(**antes)
    obs.reiniciar()
    registro_reciente.limpiar()


def _app_de_prueba() -> TestClient:
    prueba = FastAPI()
    prueba.add_middleware(ContextoPeticionMiddleware)

    @prueba.api_route("/cosas/{nombre}", methods=["GET", "POST"])
    async def _cosa(nombre: str, estado: int = 200):
        log.warning("prueba.dentro")
        if estado == 404:
            raise HTTPException(404)
        return Response(status_code=estado)

    @prueba.get("/revienta")
    async def _revienta():
        raise RuntimeError("fallo sin capturar")
    return TestClient(prueba, raise_server_exceptions=False)


# ── F1 y filtros ──────────────────────────────────────────────

def _ajustes(escritor):
    return SimpleNamespace(log_dir=escritor.directorio)


def _linea(i: int, **extra) -> dict:
    return {"timestamp": f"2026-11-17T10:{i // 60:02d}:{i % 60:02d}Z", "level": "info", "event": "n", "i": i, **extra}


def test_el_visor_da_lo_mas_reciente(tmp_path, monkeypatch):
    escritor = EscritorJsonl(tmp_path, max_bytes=2048, backups=30, retencion_dias=3650)
    for i in range(400):
        escritor.escribir(_linea(i))
    assert len(list(tmp_path.glob("*.jsonl"))) > 10   # también con «.10», que como texto va antes que «.2»
    vistos = [e["i"] for e in logs_persistidos.leer_eventos(_ajustes(escritor), limite=300)]
    assert vistos == list(range(399, 99, -1))

    monkeypatch.setattr(logs_persistidos, "get_settings", lambda: _ajustes(escritor))
    descarga = [json.loads(x)["i"] for x in TestClient(app).get("/ui/logs?limite=5").text.splitlines()]
    assert descarga == [395, 396, 397, 398, 399], "la descarga va en orden cronológico"


def test_filtros_de_gravedad_y_codigo(tmp_path, monkeypatch):
    escritor = EscritorJsonl(tmp_path, retencion_dias=3650)
    escritor.escribir(_linea(1, request_id="abc123"))
    escritor.escribir(_linea(2, level="warning", ciclo_id="ciclo9"))
    escritor.escribir(_linea(3, level="error", otra="abc123"))
    ajustes = _ajustes(escritor)

    def ver(**f):
        return [e["i"] for e in logs_persistidos.leer_eventos(ajustes, **f)]
    assert ver(nivel="warning") == [3, 2] and ver(nivel="error") == [3]
    assert ver(codigo="abc123") == [1] and ver(codigo="ciclo9") == [2]
    assert ver(codigo="../x y") == [] and ver(nivel="inventado") == []

    monkeypatch.setattr(logs_persistidos, "get_settings", lambda: ajustes)
    html = TestClient(app).get("/ui/logs/visor?nivel=error&codigo=abc123").text
    assert "Gravedad" in html and "Código" in html and 'value="abc123"' in html
    html_traza = TestClient(app).get("/ui/logs/visor?nivel=warning").text
    assert "Error" in html_traza and "Aviso" in html_traza and "otra=abc123" in html_traza
    assert "nivel=error" in html and "codigo=abc123" in html, "la descarga conserva los filtros"


# ── F2 ────────────────────────────────────────────────────────

def _hondo(n: int):
    if n:
        return _hondo_otra(n - 1)
    raise ValueError("CAUSA REAL")


def _hondo_otra(n: int):
    return _hondo(n)


def test_la_traza_conserva_la_causa(fichero):
    try:
        _hondo(300)
    except ValueError:
        log.exception("prueba.traza")
    traza = fichero("prueba.traza")[0]["exception"]
    assert traza.startswith("Traceback") and traza.rstrip().endswith("ValueError: CAUSA REAL")
    assert len(traza) <= 8000
    assert "CAUSA REAL" in registro_reciente.texto_reciente()


@pytest.mark.parametrize("relleno", range(5900, 6060, 7))
def test_el_recorte_no_destapa_un_secreto(relleno):
    """El corte no puede separar `token=` de su valor ni una carpeta de su raíz, caiga donde caiga."""
    texto = "x\n" * 4000 + "token=" + "SECRETO" * 40 + " /media/Mi Coleccion/Carpeta Privada/a.cbz\n" + "y\n" * (relleno // 2)
    saneado = sanear_traza(texto)
    assert "SECRETO" not in saneado and "Privada" not in saneado
    una_linea = "x" * 9000 + " token=" + "SECRETO" * 400
    assert "SECRETO" not in sanear_traza(una_linea)
    assert sanear_traza(saneado) == saneado, "sanear dos veces no recorta más"


def test_la_traza_de_la_base_no_lleva_los_valores(fichero):
    """El final de una traza de SQLAlchemy trae los parámetros: títulos y nombres de la biblioteca."""
    from sqlalchemy.exc import IntegrityError
    # Los valores van en variables: la traza cita la línea del `raise` tal como está escrita.
    orig = Exception('duplicate key value violates unique constraint "uq"\nDETAIL:  Key (title, year)=(Privada (1987), 3) already exists.')
    valores = ("Serie Privada\ncon salto", 3)
    try:
        raise IntegrityError("INSERT INTO series (title) VALUES ($1)", valores, orig)
    except IntegrityError:
        log.exception("prueba.sql")
    log.warning("prueba.sql_texto", error=str(IntegrityError("SELECT 1", {"t": "Privada"}, orig)))
    salida = json.dumps(fichero(), ensure_ascii=False) + registro_reciente.texto_reciente()
    assert "Privada" not in salida and "1987" not in salida
    assert "INSERT INTO series" in salida and "(title, year)" in salida, "se conserva lo que sirve para diagnosticar"


# ── F3, F5, F6, F8 ────────────────────────────────────────────

def test_un_500_se_registra_una_vez_con_su_codigo(fichero):
    r = _app_de_prueba().get("/revienta")
    assert r.status_code == 500
    [fallo] = fichero("http.error_no_controlado")
    assert "RuntimeError: fallo sin capturar" in fallo["exception"]
    assert fallo["path"] == "/revienta" and fallo["request_id"]
    assert [e["status"] for e in fichero("http.peticion")] == [500]

    # uvicorn vuelve a registrar la misma excepción: no se duplica
    exc = RuntimeError("repetida")
    obs.marcar_registrada(exc)
    logging.getLogger("uvicorn.error").error("Exception in ASGI application\n", exc_info=exc)
    assert fichero("lib.uvicorn.error") == []


def test_la_pagina_de_error_ensena_el_codigo():
    from starlette.requests import Request

    from zascarr.web.errores import manejar_inesperado
    scope = {"type": "http", "method": "GET", "path": "/ui/x", "query_string": b"", "server": ("localhost", 80),
             "scheme": "http", "headers": [(b"accept", b"text/html")], "app": app, "router": app.router,
             obs.CLAVE_REQUEST_ID: "abc123def456"}
    import asyncio
    r = asyncio.new_event_loop().run_until_complete(manejar_inesperado(Request(scope), RuntimeError("x")))
    assert r.status_code == 500 and r.headers["x-request-id"] == "abc123def456"
    assert "Código del error" in r.body.decode() and "abc123def456" in r.body.decode()


def test_path_es_la_plantilla(fichero):
    c = _app_de_prueba()
    c.get("/cosas/Mi%20Serie%20Privada")
    c.get("/no/existe/Privada")
    [dentro] = fichero("prueba.dentro")
    assert dentro["path"] == "/cosas/{nombre}" and dentro["method"] == "GET"
    assert fichero("http.peticion")[-1]["path"] == "(sin ruta)"
    assert "Privada" not in json.dumps(fichero())
    assert "path=/cosas/{nombre}" in registro_reciente.texto_reciente()


def test_path_de_la_app_real(fichero, monkeypatch):
    """Los routers se montan con prefijo: la plantilla tiene que salir entera, no `/health`."""
    monkeypatch.setattr(obs, "UMBRAL_LENTA_MS", 0)   # para que también se escriban las lecturas correctas
    c = TestClient(app, base_url="http://localhost", raise_server_exceptions=False)
    c.get("/api/health")
    c.get("/static/web.css")
    c.get("/ui/no-existe/Privada")
    assert [e["path"] for e in fichero("http.peticion")] == ["/api/health", "/static", "/ui/(sin ruta)"]
    assert fichero("http.peticion")[0]["lenta"] is True


def test_un_log_con_una_ruta_de_disco_en_path_se_sigue_saneando(fichero):
    log.info("prueba.disco", path="/media/library/Privada/a.cbz")
    assert "Privada" not in json.dumps(fichero("prueba.disco"))


@pytest.mark.parametrize("malo", ["a b<script>", "x" * 65, "a/b", "ñ".encode().decode("latin-1")])
def test_un_request_id_invalido_se_sustituye(malo):
    r = _app_de_prueba().get("/cosas/a", headers={"X-Request-ID": malo.encode("latin-1")})
    assert r.headers["x-request-id"] != malo and r.headers["x-request-id"].isalnum()


def test_nivel_de_cada_peticion():
    def nivel(metodo, estado, ms=5):
        return obs.nivel_de_peticion(metodo, estado, ms)
    assert nivel("GET", 200) == nivel("HEAD", 304) == logging.DEBUG
    assert nivel("POST", 200) == nivel("GET", 404) == nivel("GET", 200, 2500) == logging.INFO
    assert nivel("GET", 503) == logging.WARNING
    assert nivel("GET", 500) == logging.ERROR


def test_cada_linea_lleva_la_version(fichero):
    log.info("prueba.version")
    from zascarr.config import get_settings
    assert fichero("prueba.version")[0]["version"] == get_settings().app_version


# ── F4, F7 ────────────────────────────────────────────────────

def test_lo_de_las_bibliotecas_llega_a_la_cadena(fichero):
    logging.getLogger("asyncio").error("Task exception was never retrieved en /media/library/Privada/a.cbz",
                                       exc_info=ValueError("la causa"))
    logging.getLogger("sqlalchemy.engine").info("SELECT 1")
    logging.getLogger("uvicorn.error").info("Started server process [%d]", 7)
    [evento] = fichero("lib.asyncio")
    assert evento["level"] == "error" and "never retrieved" in evento["mensaje"]
    assert "ValueError: la causa" in evento["exception"] and "Privada" not in json.dumps(evento)
    assert fichero("lib.sqlalchemy.engine") == [], "lo ajeno, desde WARNING"
    assert fichero("lib.uvicorn.error")[0]["mensaje"] == "Started server process [7]"


def test_el_bufer_conserva_el_nivel(fichero):
    log.error("prueba.grave")
    assert " ERROR   prueba.grave" in registro_reciente.texto_reciente()


# ── F9 ────────────────────────────────────────────────────────

def test_un_ciclo_fallido_se_cuenta_y_no_sale(fichero):
    for _ in range(3):
        with obs.ciclo("importador", al_fallar="importer.cycle_failed") as c:
            log.warning("prueba.en_ciclo")
            raise OSError("disco")
        assert c.fallido
    fallos = fichero("importer.cycle_failed")
    assert [("exception" in f, f["fallos_seguidos"]) for f in fallos] == [(True, 1), (False, 2), (False, 3)]
    assert fallos[1]["error"] == "OSError" and fallos[1]["level"] == "error"
    dentro = fichero("prueba.en_ciclo")
    assert dentro[0]["tarea"] == "importador" and dentro[0]["ciclo_id"] == fallos[0]["ciclo_id"]
    assert dentro[0]["ciclo_id"] != dentro[1]["ciclo_id"]

    with obs.ciclo("importador", al_fallar="importer.cycle_failed") as c:
        pass
    assert not c.fallido and fichero("tarea.recuperada")[0]["fallos"] == 3
    log.info("prueba.fuera")
    assert "ciclo_id" not in fichero("prueba.fuera")[0]


def test_el_latido_resume(fichero):
    for ms in [4] * 90 + [400] * 10:
        obs.anotar_peticion(200, ms)
    obs.anotar_peticion(404, 1)
    obs.anotar_peticion(500, 1)
    with obs.ciclo("rescan", al_fallar="x"):
        pass
    obs.emitir_latido()
    [latido] = fichero("zascarr.latido")
    assert latido["level"] == "info"
    assert (latido["peticiones"], latido["errores_4xx"], latido["errores_5xx"]) == (102, 1, 1)
    assert latido["p50_ms"] <= 5 and 250 < latido["p95_ms"] <= 500
    assert latido["tareas"]["rescan"]["ok"] == 1 and latido["tareas"]["rescan"]["fallos_seguidos"] == 0
    assert latido["eventos_perdidos"] == 0 and latido["activo_s"] >= 0
    if sys.platform == "linux":
        assert latido["memoria_mb"] > 1

    with obs.ciclo("rescan", al_fallar="x"):
        raise ValueError
    obs.emitir_latido()
    segundo = fichero("zascarr.latido")[1]
    assert segundo["peticiones"] == 0 and segundo["p95_ms"] is None, "cuenta desde el anterior"
    assert segundo["level"] == "warning" and segundo["tareas"]["rescan"]["fallos_seguidos"] == 1


# ── F10 ───────────────────────────────────────────────────────

def test_el_disco_lleno_se_dice_una_vez(fichero, monkeypatch, capsys):
    real = registro_archivo.os.write

    def lleno(*_a):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(registro_archivo.os, "write", lleno)
    for _ in range(5):
        log.info("prueba.perdida")
    salida = capsys.readouterr().out
    assert salida.count("registro.fichero_fallo") == 1 and salida.count("prueba.perdida") == 5
    monkeypatch.setattr(registro_archivo.os, "write", real)
    log.info("prueba.vuelve")
    assert fichero("prueba.vuelve") and fichero("registro.fichero_recuperado")[0]["perdidos"] == 5
    obs.emitir_latido()
    assert fichero("zascarr.latido")[0]["eventos_perdidos"] == 5
    assert fichero("zascarr.latido")[0]["level"] == "warning"


def test_tope_total(tmp_path):
    escritor = EscritorJsonl(tmp_path, max_bytes=2048, backups=3, retencion_dias=3650, max_total=6000)
    for dia in ("2026-11-15", "2026-11-16", "2026-11-17"):
        for i in range(60):
            escritor.escribir({"timestamp": f"{dia}T10:00:{i:02d}Z", "event": "n", "i": i})
    ficheros = {p.name for p in tmp_path.glob("*.jsonl")}
    assert sum(p.stat().st_size for p in tmp_path.glob("*.jsonl")) <= 6000 + 2048
    assert "zascarr-2026-11-17.jsonl" in ficheros and not any("11-15" in n for n in ficheros)


# ── F11 ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_la_base_caida_no_repite_la_traza(fichero, monkeypatch):
    from zascarr.api import health
    monkeypatch.setattr(health, "_bd_caida", False)

    class Caida:
        async def execute(self, *_a):
            raise ConnectionRefusedError("no")

    class Viva:
        async def execute(self, *_a):
            return SimpleNamespace(scalar_one_or_none=lambda: None)
    for _ in range(4):
        assert (await health._database_status(Caida()))[0] == "unreachable"
    assert len(fichero("health.db_unreachable")) == 1
    await health._database_status(Viva())
    await health._database_status(Viva())
    assert len(fichero("health.db_recuperada")) == 1

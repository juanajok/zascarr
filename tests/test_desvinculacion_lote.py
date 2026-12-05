# ruff: noqa: E501, UP017
"""BL-VINC2: devolver un lote de vínculos erróneos a «Por revisar», sin Postgres (C1, C6, C13, C15, C16)."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from zascarr.services.desvinculacion_lote import (
    ArchivoDelLote,
    DesvinculacionDeLote,
    ResultadoLote,
    VistaPreviaLote,
)

import zascarr
from tests.test_web_auditoria import FakeSession
from tests.test_web_vinculos_dudosos import _texto
from zascarr.database import get_db
from zascarr.main import app
from zascarr.services import desvinculacion_lote, tareas, vinculos_dudosos
from zascarr.services.tokens_revision import (
    MAX_TOKEN_LOTE,
    DesvinculacionFirmada,
    LoteFirmado,
    crear_token_desvinculacion,
    crear_token_lote,
    verificar_token_desvinculacion,
    verificar_token_lote,
)
from zascarr.services.vinculos_dudosos import (
    EvidenciaMezcla,
    Informe,
    Lote,
    Marcado,
    Motivo,
    SerieMezclada,
)

SECRETO = "clave-de-prueba-para-firmar"
RUTA = "/ui/auditoria/vinculos-dudosos"
REVISAR = RUTA + "/lote/revisar"
CONFIRMAR = RUTA + "/lote/confirmar"
CUANDO = datetime(2026, 12, 2, 10, 30, tzinfo=timezone.utc)
S1, S2, S3 = str(uuid4()), str(uuid4()), str(uuid4())
CARPETA_A, CARPETA_B = "/media/library/DC/Carpeta A", "/media/library/DC/Carpeta B"


# ── C6: el token ───────────────────────────────────────────────────────────────────────────────

def _firmado(n: int = 3, **cambios) -> LoteFirmado:
    datos = dict(serie_id=S1, archivos=tuple(str(uuid4()) for _ in range(n)), digest="a" * 64, operacion=str(uuid4()))
    datos.update(cambios)
    return LoteFirmado(**datos)


def test_token_del_lote_manipulado_se_rechaza():
    f = _firmado()
    token = crear_token_lote(f, SECRETO)
    v = verificar_token_lote(token, SECRETO)
    assert (v.serie_id, v.archivos, v.digest, v.operacion) == (f.serie_id, f.archivos, f.digest, f.operacion)
    assert verificar_token_lote(token[:-2] + "xx", SECRETO) is None            # firma rota
    assert verificar_token_lote(token, "otra-clave") is None
    assert verificar_token_lote("", SECRETO) is None and verificar_token_lote("basura", SECRETO) is None
    # el propósito: un token de un archivo no vale para un lote, ni al revés
    ident = str(uuid4())
    de_archivo = crear_token_desvinculacion(DesvinculacionFirmada(ident, ident, ident, ident, "f" * 64, ident), SECRETO)
    assert verificar_token_lote(de_archivo, SECRETO) is None
    assert verificar_token_desvinculacion(token, SECRETO) is None
    # el esquema: huella no hexadecimal, archivos repetidos, vacíos, que no son UUID o demasiados
    for malo in (_firmado(digest="g" * 64), _firmado(digest="a" * 63), _firmado(archivos=()),
                 _firmado(archivos=("no-es-uuid",)), _firmado(operacion="no-es-uuid"), _firmado(serie_id="no-es-uuid"),
                 _firmado(n=desvinculacion_lote.MAX_ARCHIVOS_LOTE + 1)):
        assert verificar_token_lote(crear_token_lote(malo, SECRETO), SECRETO) is None
    repetido = str(uuid4())
    assert verificar_token_lote(crear_token_lote(_firmado(archivos=(repetido, repetido)), SECRETO), SECRETO) is None
    # el tamaño del peor caso cabe en el límite del formulario
    peor = crear_token_lote(_firmado(n=desvinculacion_lote.MAX_ARCHIVOS_LOTE), SECRETO)
    assert len(peor) <= MAX_TOKEN_LOTE


# ── Web: C1, C15, C16 ──────────────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _limpio():
    vinculos_dudosos.reiniciar_para_pruebas()
    tareas._reset_para_pruebas()

    async def _get_db():
        yield FakeSession()
    app.dependency_overrides[get_db] = _get_db
    yield
    app.dependency_overrides.pop(get_db, None)
    vinculos_dudosos.reiniciar_para_pruebas()
    tareas._reset_para_pruebas()


def _informe() -> Informe:
    a = Lote(carpeta=CARPETA_A, serie_id=S1, serie_titulo="Serie inventada A", archivos=[
        Marcado(archivo_id=str(uuid4()), issue_id=str(uuid4()), nombre="Inventada A 001.cbz", numero="1", orden=1.0,
                motivos=[Motivo("volumen", "El volumen no es el de la serie")]),
        Marcado(archivo_id=str(uuid4()), issue_id=str(uuid4()), nombre="Inventada A 002.cbz", numero="2", orden=2.0,
                motivos=[Motivo("volumen", "El volumen no es el de la serie")])])
    b = Lote(carpeta=CARPETA_B, serie_id=S2, serie_titulo="Serie inventada B", archivos=[
        Marcado(archivo_id=str(uuid4()), issue_id=str(uuid4()), nombre="Inventada B 001.cbz", numero="1", orden=1.0,
                motivos=[Motivo("anio", "La carpeta dice otro año")])])
    mezcla = SerieMezclada(serie_id=S3, titulo="Serie inventada C", archivos=[
        EvidenciaMezcla(archivo_id=str(uuid4()), issue_id=str(uuid4()), nombre="Inventada C 001.cbz", numero="1", volumen=1,
                        carpeta="/media/library/DC/Carpeta C1"),
        EvidenciaMezcla(archivo_id=str(uuid4()), issue_id=str(uuid4()), nombre="Inventada C 001.cbz", numero="1", volumen=2,
                        carpeta="/media/library/DC/Carpeta C2")])
    return Informe(lotes=[a, b], series_mezcladas=[mezcla], revisados=100)


def _con_informe(monkeypatch, informe=None, elegibles=None):
    informe = informe or _informe()

    async def _vigente(_db):
        return informe, CUANDO

    async def _elegibles(_db, _informe):
        return set(elegibles if elegibles is not None else {(S1, CARPETA_A)})
    monkeypatch.setattr(vinculos_dudosos, "informe_vigente", _vigente)
    monkeypatch.setattr(desvinculacion_lote, "lotes_con_elegibles", _elegibles)
    return informe


def cliente() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost",
                             headers={"Origin": "http://localhost", "HX-Request": "true"})


@pytest.mark.asyncio
async def test_lote_sin_elegibles_no_ofrece_la_accion(monkeypatch):
    _con_informe(monkeypatch, elegibles={(S1, CARPETA_A)})
    async with cliente() as c:
        r = await c.get(RUTA)
    formularios = re.findall(r'<form[^>]*action="[^"]*lote/revisar"[^>]*>.*?</form>', r.text, flags=re.S) or \
        re.findall(r'<form[^>]*hx-post="[^"]*lote/revisar"[^>]*>.*?</form>', r.text, flags=re.S)
    assert len(formularios) == 1                                   # solo el lote A
    assert S1 in formularios[0] and CARPETA_A in formularios[0] and S2 not in formularios[0]
    assert "Devolver a Por revisar…" in _texto(formularios[0])
    assert "primary" not in formularios[0]                          # no es la acción principal


@pytest.mark.asyncio
async def test_series_mezcladas_no_ofrecen_la_accion(monkeypatch):
    _con_informe(monkeypatch, elegibles={(S1, CARPETA_A), (S2, CARPETA_B), (S3, "/media/library/DC/Carpeta C1")})
    async with cliente() as c:
        r = await c.get(RUTA)
    antes, _, despues = r.text.partition("Series que mezclan volúmenes")
    assert despues and "lote/revisar" not in despues
    assert antes.count(f'action="{REVISAR}"') == 2                # uno por grupo con algo que devolver


def _vista(**cambios) -> VistaPreviaLote:
    datos = dict(serie_id=S1, serie_titulo="Serie inventada A", puede_devolver=True,
                 elegibles=[ArchivoDelLote(file_id=str(uuid4()), nombre="Inventada A 001.cbz", numero="1"),
                            ArchivoDelLote(file_id=str(uuid4()), nombre="Inventada A 002.cbz", numero="2")],
                 no_elegibles=[], numeros_sin_archivo=2, lecturas=0, deseados_abiertos=0, quedan_fuera_por_tope=0,
                 token="token-opaco")
    datos.update(cambios)
    return VistaPreviaLote(**datos)


@pytest.mark.asyncio
async def test_textos_del_lote_en_llano(monkeypatch):
    _con_informe(monkeypatch)
    llamadas = []

    async def _previsualizar(self, serie_id, archivo_ids):
        llamadas.append((str(serie_id), len(archivo_ids)))
        return _vista()

    async def _confirmar(self, token):
        return ResultadoLote(version=1, operacion_id=str(uuid4()), resultado="devuelto", motivo=None,
                             mensaje="", devueltos=2)
    monkeypatch.setattr(DesvinculacionDeLote, "previsualizar", _previsualizar)
    monkeypatch.setattr(DesvinculacionDeLote, "confirmar", _confirmar)
    monkeypatch.setattr("zascarr.web.desvinculacion_lote.get_settings", lambda: type("S", (), {"secret_key": SECRETO})())
    async with cliente() as c:
        previa = await c.post(REVISAR, data={"serie": S1, "carpeta": CARPETA_A})
        hecho = await c.post(CONFIRMAR, data={"token": crear_token_lote(_firmado(serie_id=S1), SECRETO)})
    assert llamadas == [(S1, 2)]
    t = _texto(previa.text)
    assert "2 archivos de «Carpeta A» dejarán de estar vinculados a «Serie inventada A» y volverán a Por revisar." in t
    assert "No se mueve ni se renombra ningún archivo." in t
    assert "2 números de la serie se quedarán sin archivo y volverán a figurar como «me faltan»." in t
    assert "Aquí no se asigna nada: desde Por revisar eliges a qué serie va cada uno." in t
    assert "2 archivos devueltos a Por revisar." in _texto(hecho.text)
    for pagina in (previa.text, hecho.text):
        visible = _texto(pagina)
        assert not re.search(r"\b(token|lote|lotes)\b", visible, flags=re.I)
        assert "hx-confirm" not in pagina and "confirm(" not in pagina        # sin diálogos nativos


# ── C13: nada la ejecuta sola ──────────────────────────────────────────────────────────────────

def test_ninguna_ruta_automatica_desvincula_lotes():
    raiz = Path(zascarr.__file__).parent
    assert (raiz / "services" / "desvinculacion_lote.py").exists() and (raiz / "web" / "desvinculacion_lote.py").exists()
    usuarios = {p.relative_to(raiz).as_posix() for p in raiz.rglob("*.py")
                if p.name != "desvinculacion_lote.py" and "desvinculacion_lote" in p.read_text(encoding="utf-8")}
    # solo la pantalla (y su montaje): ni el importador, ni el rescan, ni el arranque, ni una API ni un comando
    assert usuarios <= {"web/auditoria.py", "main.py"}, usuarios


@pytest.mark.asyncio
async def test_vista_previa_de_un_solo_archivo_habla_en_singular(monkeypatch):
    """Regresión (visto en la Pi, 2026-12-03): con un archivo decía «Ver los 1 archivo»."""
    _con_informe(monkeypatch)
    uno = _vista(elegibles=[ArchivoDelLote(file_id=str(uuid4()), nombre="Inventada A 001.cbz", numero="1")],
                 numeros_sin_archivo=1, quedan_fuera_por_tope=1)

    async def _previsualizar(self, serie_id, archivo_ids):
        return uno
    monkeypatch.setattr(DesvinculacionDeLote, "previsualizar", _previsualizar)
    monkeypatch.setattr("zascarr.web.desvinculacion_lote.get_settings", lambda: type("S", (), {"secret_key": SECRETO})())
    async with cliente() as c:
        previa = await c.post(REVISAR, data={"serie": S1, "carpeta": CARPETA_A})
    t = _texto(previa.text)
    assert "Ver el archivo" in t and "Ver los 1" not in t
    assert "Este grupo tiene 1 archivo más. Se devuelve en otra tanda" in t
    assert "Devolver 1 archivo a Por revisar" in t

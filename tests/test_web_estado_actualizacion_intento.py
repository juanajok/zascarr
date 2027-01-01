"""B7: la pantalla Estado pinta el último intento solo con la bandera encendida."""
from __future__ import annotations

import time
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from deploy.ops.escritor_estado_actualizar_ops4 import (
    ResultadoEscritura,
    calcular_transicion,
    escribir_estado,
    estado_inicial,
)
from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.main import app
from zascarr.services.estado_actualizacion import (
    EstadoActualizacion,
    IntentoActualizacion,
)
from zascarr.web import estado as web_estado


class SesionRota:
    async def execute(self, _statement):
        raise RuntimeError("sin BD")

    async def rollback(self):
        return None


def _intento(estado=EstadoActualizacion.HECHA, **cambios):
    base = {
        "estado": estado, "fase": "fin", "inicio_epoch": 1_700_000_000,
        "actualizado_epoch": 1_700_000_060, "head0": "a" * 40,
        "sha_destino": None, "sha_actual": "b" * 40,
        "resultado": estado.value if estado.value in {"hecha", "fallida", "incierta"} else None,
        "codigo": "success:exited:0" if estado is EstadoActualizacion.HECHA else None,
        "sin_noticias": False,
    }
    base.update(cambios)
    return IntentoActualizacion(**base)


def test_textos_cerrados_sin_id_ni_rutas() -> None:
    # Recién terminada: a las 24 horas cambia de texto (BL-UX32, `test_estado_ux32.py`).
    hecha = web_estado._texto_actualizacion(_intento(), 1_700_000_120)[0]
    # PR-6 (especificacion-ops4-progreso.md): sin SHA en el texto; van en «Detalle técnico».
    assert "ZascArr se ha actualizado a la versión más reciente el " in hecha
    assert "aaaaaaa" not in hecha and "bbbbbbb" not in hecha
    assert "a" * 32 not in hecha

    fallida = web_estado._texto_actualizacion(_intento(
        EstadoActualizacion.FALLIDA, codigo="exit-code:exited:75",
        resultado="fallida", sha_actual=None,
    ))[0]
    # PR-7: con el 75 no se tocó nada; se puede reintentar sin «revisa el equipo».
    assert "estaba ocupado" in fallida and "puedes volver a intentarlo" in fallida
    assert "Revisa el equipo" not in fallida
    reconciliada = web_estado._texto_actualizacion(_intento(
        EstadoActualizacion.FALLIDA, codigo="reconciliada", resultado="fallida",
    ))[0]
    assert "sin poder confirmar" in reconciliada and "No se cambió nada" not in reconciliada

    incierta = web_estado._texto_actualizacion(_intento(
        EstadoActualizacion.INCIERTA, resultado="incierta",
        codigo="otro", sin_noticias=True,
    ))[0]
    assert "No hay noticias" in incierta and "No vuelvas a intentarlo" in incierta

    en_curso = web_estado._texto_actualizacion(_intento(
        EstadoActualizacion.EN_CURSO, fase="git", resultado=None, codigo=None,
        head0=None, sha_actual=None,
    ))[0]
    assert "Última noticia" in en_curso and "actualizando el código" in en_curso
    assert "en marcha" not in en_curso

    hecha_sin_codigo = web_estado._texto_actualizacion(_intento(
        EstadoActualizacion.HECHA, codigo="otro",
    ))[0]
    assert "No se puede confirmar" in hecha_sin_codigo


@pytest.fixture
def cliente():
    async def _get_db():
        yield SesionRota()
    app.dependency_overrides[get_db] = _get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)


def _parchear(monkeypatch, *, habilitada: bool, ruta: str) -> None:
    settings = get_settings().model_copy(update={
        "ops4_actualizacion_habilitada": habilitada,
        "ops4_estado_file": ruta,
        "auth_mode": "none",
    })
    monkeypatch.setattr(web_estado, "get_settings", lambda: settings)
    monkeypatch.setattr(web_estado, "filas_cortesia", lambda *_a, **_k: [])
    monkeypatch.setattr(web_estado, "snapshot_publico", lambda *_a, **_k: {})
    monkeypatch.setattr(web_estado.aviso_version, "estado", lambda: "no_disponible")
    from types import SimpleNamespace
    monkeypatch.setattr(
        web_estado.disponibilidad, "ultima_comprobacion",
        AsyncMock(return_value=SimpleNamespace(sin_dato=True)),
    )
    monkeypatch.setattr(
        web_estado.disponibilidad, "contar_no_disponibles", AsyncMock(return_value=0),
    )
    monkeypatch.setattr(web_estado.cobertura, "calcular", AsyncMock(return_value=None))
    monkeypatch.setattr(web_estado, "contexto_copias", AsyncMock(return_value={}))


def test_con_bandera_apagada_no_aparece_bloque(cliente, tmp_path, monkeypatch) -> None:
    _parchear(monkeypatch, habilitada=False, ruta=str(tmp_path / "estado.json"))
    respuesta = cliente.get("/estado")
    assert respuesta.status_code == 200
    assert "Última actualización" not in respuesta.text


def test_con_hecha_pinta_fechas_y_no_id(cliente, tmp_path, monkeypatch) -> None:
    ruta = tmp_path / "estado.json"
    hace_un_rato = int(time.time()) - 600
    inicial = estado_inicial("c" * 32, hace_un_rato - 60)
    hecha = calcular_transicion(
        inicial, "hecha", ahora=hace_un_rato, fase="fin", codigo="success:exited:0",
        head0="a" * 40, sha_actual="b" * 40,
    )
    assert hecha is not None
    assert escribir_estado(ruta, hecha) is ResultadoEscritura.OK
    _parchear(monkeypatch, habilitada=True, ruta=str(ruta))
    respuesta = cliente.get("/estado")
    assert respuesta.status_code == 200
    assert "ZascArr se ha actualizado a la versión más reciente" in respuesta.text
    assert "aaaaaaa" in respuesta.text and "bbbbbbb" in respuesta.text  # en «Detalle técnico»
    assert "c" * 32 not in respuesta.text


def test_fichero_ausente_y_corrupto_no_tumban_la_pagina(cliente, tmp_path, monkeypatch) -> None:
    _parchear(monkeypatch, habilitada=True, ruta=str(tmp_path / "no-existe.json"))
    respuesta = cliente.get("/estado")
    assert respuesta.status_code == 200
    assert "Todavía no hay ninguna actualización" in respuesta.text

    roto = tmp_path / "roto.json"
    roto.write_text("{no es json", encoding="utf-8")
    _parchear(monkeypatch, habilitada=True, ruta=str(roto))
    respuesta = cliente.get("/estado")
    assert respuesta.status_code == 200
    assert "No se puede comprobar el estado de la última actualización" in respuesta.text

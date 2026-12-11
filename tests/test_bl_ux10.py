# ruff: noqa: E501
"""BL-UX10 — cabecera de «Por revisar», paso que toca en Inicio y la consulta única de la tarjeta.

Contrato: `docs/design/especificacion-BL-UX10.md`. Sin Postgres.
"""
from __future__ import annotations

import re
from uuid import uuid4

import pytest

from tests.test_pendientes import FakeExecResult, FakeSession, cola_de, use_fake_session
from tests.test_web_dashboard import EstadoAdopcion, pagina, vista
from zascarr.models import File, FileFormat, IssueFormat


def _archivo(nombre: str) -> File:
    return File(id=uuid4(), file_path=f"/lib/Comics/{nombre}", file_name=nombre,
                file_format=FileFormat.CBZ, metadata_={"match_status": "unsorted"})


def _pendientes(consulta: str = "", archivos=None) -> str:
    cola = cola_de([_archivo("Cosa.cbz")] if archivos is None else archivos)
    with use_fake_session(FakeSession(exec_queue=cola)) as client:
        r = client.get("/ui/pendientes" + consulta)
    assert r.status_code == 200
    return r.text


# ── R1. Una consulta por página ───────────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_la_comprobacion_de_publicaciones_es_una_consulta():
    from zascarr.services.vinculacion_en_sitio import vinculables
    serie, otra = uuid4(), uuid4()
    pedidos = {uuid4(): (serie, "1", IssueFormat.SINGLE_ISSUE),
               uuid4(): (serie, "2", IssueFormat.SINGLE_ISSUE),
               uuid4(): (otra, "1", IssueFormat.SINGLE_ISSUE)}
    uno, dos, tres = pedidos

    class _Contador:
        veces = 0

        async def execute(self, _consulta):
            self.veces += 1
            return FakeExecResult([(serie, "1", IssueFormat.SINGLE_ISSUE, False),
                                   (serie, "2", IssueFormat.SINGLE_ISSUE, True),
                                   (otra, "1", None, False)])

    db = _Contador()
    assert await vinculables(db, pedidos) == {uno, tres}
    assert db.veces == 1
    assert await vinculables(db, {}) == set() and db.veces == 1      # sin candidatos, ni una


# ── R4. Cabecera de una línea ─────────────────────────────────────────────────────────────────
def test_cabecera_de_una_linea():
    texto = _pendientes()
    antes, despues = texto.split('<details class="pend-mas"', 1)
    antes = antes.split("<h1>Por revisar</h1>", 1)[1]
    assert "Empieza por carpeta: resuelves varios con una sola decisión." in antes
    assert "Revisar por carpeta" in antes
    assert "no supo clasificar" not in texto                       # la explicación larga desaparece
    for fuera in ("Ver los pendientes sueltos", "Ver las vistas de trabajo", "Ver los ignorados",
                  "Solo con sugerencia", "Por página"):
        assert fuera not in antes and fuera in despues, fuera
    assert "Más formas de revisar" in despues
    assert not re.match(r"[^>]*\bopen\b", despues)


@pytest.mark.parametrize("consulta", ["?solo_sugerencia=1", "?tamano=25"])
def test_filtrada_abre_mas_formas(consulta):
    assert '<details class="pend-mas" open>' in _pendientes(consulta)


def test_sin_pendientes_siguen_vistas_e_ignorados():
    texto = _pendientes(archivos=[])
    assert 'href="/ui/vistas"' in texto and 'href="/ui/pendientes/ignorados"' in texto
    assert "Empieza por carpeta" not in texto


# ── R5. Inicio: el paso que toca, arriba ──────────────────────────────────────────────────────
def test_inicio_enseña_primero_el_paso_que_toca():
    texto = pagina(vista(adopcion=EstadoAdopcion.HECHA, registrados=10, sin_clasificar=4, informe=None))
    losa = texto.split('class="primeros-pasos', 1)[1].split("</section>", 1)[0]
    antes, plegado = losa.split('<details class="pasos-plegados">', 1)
    assert antes.count("Toca ahora") == 1 and 'class="btn primary"' in antes
    assert 'class="step ' not in antes and 'class="step ' in plegado
    assert 'class="btn primary"' not in plegado
    assert re.search(r"Ver los pasos · \d+ de \d+ hechos", plegado)
    # La frase de cifras se queda arriba; la de procedencia, detrás de la losa.
    assert texto.index('<p class="subtitle">') < texto.index('class="primeros-pasos')
    assert texto.index('class="primeros-pasos') < texto.index('class="procedencia')

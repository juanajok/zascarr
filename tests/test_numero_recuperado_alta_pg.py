# ruff: noqa: E501, F811
"""BL-INT7b-4, enmienda E5: un número recuperado no abre ningún atajo del alta; pasa por la revisión del asistente.

Recorridos reales (buscar → vista previa → crear → revisar) con Postgres, fuentes simuladas y nombres sintéticos."""
from __future__ import annotations

import html
import os
import re

import pytest

from tests.test_alta_desde_archivo_pg import enlaces
from tests.test_asistente_carpetas_pg import CARPETA, RUTA, tokens_de, visible
from tests.test_descubrimiento_grupo_pg import SECRETO, res, url_bd  # noqa: F401
from tests.test_ux3_pg import BOTON_VINCULAR, _cuenta, _vincular, buscar, elegir, entorno  # noqa: F401
from tests.test_ux8_pg import OBRA, SUELTO
from tests.test_vinculacion_previa_pg import archivos, cliente
from zascarr.models import MetadataSource
from zascarr.web import asistente_vinculacion

pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere PostgreSQL real")]

CON_ANIO = "Autor Inventado - Flash - Edición Original - 03 - Quendel - 2021.cbz"
SIN_NUMERO = "Flash #04 de 6.cbz"
CASOS = pytest.mark.parametrize("nombre,numero", [(CON_ANIO, "3"), (SIN_NUMERO, "4")], ids=["sustituye_un_anio", "no_habia_numero"])
REVISAR = "Revisar el vínculo de este archivo"


@pytest.fixture(autouse=True)
def ajustes_del_asistente(entorno, monkeypatch):
    monkeypatch.setattr(asistente_vinculacion, "get_settings", lambda: entorno.ajustes)


async def _vista(entorno, nombre: str) -> tuple[str, str, str]:
    """Archivo, HTML de la vista previa del alta y su token firmado."""
    id_ = str((await archivos(entorno, nombre))[nombre])
    entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "9", "Flash", 1987)]
    cand = tokens_de((await buscar(id_)).text)[0]
    r = await elegir(id_, cand, tradition="american")
    return id_, r.text, re.search(r'name="token" value="([^"]+)"', r.text).group(1)


def _sin_atajos(texto: str) -> None:
    t = visible(texto)
    assert BOTON_VINCULAR not in t and OBRA not in t and SUELTO not in t
    assert "como número 2021" not in t and "crear-y-vincular" not in texto and "/sin-numero" not in texto


async def _nada_escrito(entorno) -> None:
    assert [await _cuenta(entorno.banco, t) for t in ("series", "issues")] == [0, 0]
    assert await _cuenta(entorno.banco, "files", "issue_id IS NOT NULL") == 0


@CASOS
async def test_vista_previa_no_ofrece_ningun_atajo(entorno, nombre, numero):
    _, texto, _ = await _vista(entorno, nombre)
    _sin_atajos(texto)
    await _nada_escrito(entorno)


@CASOS
async def test_tras_crear_la_serie_se_pasa_por_la_revision(entorno, nombre, numero):
    id_, _, token = await _vista(entorno, nombre)
    async with cliente() as c:
        creada = await c.post("/ui/descubrir/crear", data={"token": token}, headers={"HX-Request": "true"})
        _sin_atajos(creada.text)
        assert REVISAR in visible(creada.text)
        destino = next(q for p, q in enlaces(creada.text) if p == f"{RUTA}/vinculacion")
        assert destino["archivo"] == [id_]
        params = {k: v[0] for k, v in destino.items()}
        vuelta = await c.get(f"{RUTA}/alta/resultado", params=params)
        _sin_atajos(vuelta.text)
        assert REVISAR in visible(vuelta.text)
        revision = await c.get(f"{RUTA}/vinculacion", params=params)
    assert 'name="token"' not in revision.text                          # nada preparado: decide la persona
    assert f'name="numero:{id_}" value="{numero}"' in html.unescape(revision.text)
    assert f'name="numero_origen:{id_}" value="recuperado"' in revision.text
    assert await _cuenta(entorno.banco, "issues") == 0
    assert await _cuenta(entorno.banco, "files", "issue_id IS NOT NULL") == 0


@CASOS
@pytest.mark.parametrize("extra", [{}, {"que": "obra", "titulo": "Flash", "formato": "graphic_novel"},
                                   {"que": "suelto", "titulo": "Flash", "formato": "graphic_novel"}], ids=["numero", "obra", "suelto"])
async def test_crear_y_vincular_directo_se_rechaza_sin_crear_nada(entorno, nombre, numero, extra):
    _, _, token = await _vista(entorno, nombre)
    r = await _vincular(token, **extra)
    assert "Hay que comprobar el número de este archivo" in visible(r.text)
    assert "No se ha creado ni vinculado nada" in visible(r.text)
    await _nada_escrito(entorno)


@CASOS
async def test_sin_numero_directo_se_rechaza(entorno, nombre, numero):
    id_, _, _ = await _vista(entorno, nombre)
    serie = await entorno.banco.serie("Flash", 1987)
    async with cliente() as c:
        r = await c.post(f"{RUTA}/sin-numero", data={"clave": CARPETA, "archivo": id_, "series_id": str(serie), "que": "obra",
                                                     "titulo": "Flash", "formato": "graphic_novel"})
    assert r.status_code == 409 and "El nombre del archivo trae número" in visible(r.text)
    assert await _cuenta(entorno.banco, "files", "issue_id IS NOT NULL") == 0

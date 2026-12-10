# ruff: noqa: F811
"""BL-RD1: apertura y firma de la propuesta con PostgreSQL y archivos reales."""

from __future__ import annotations

import html
import os
import re
from html.parser import HTMLParser
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from tests.test_asistente_confirmar_pg import enviar as enviar_confirmacion
from tests.test_asistente_confirmar_pg import formulario_de_confirmacion
from tests.test_asistente_vinculacion_pg import Pagina, sembrar_issue
from tests.test_asistente_vinculacion_pg import enviar as enviar_revision
from tests.test_vinculacion_pg import ent  # noqa: F401
from tests.test_vinculacion_previa_pg import (  # noqa: F401
    CLAVE,
    SECRETO,
    archivos,
    cliente,
    entorno,
    huella_disco,
    instantanea,
    serie_de_prueba,
    url_bd,
)
from zascarr.services.tokens_revision import verificar_token_vinculacion
from zascarr.web import asistente_vinculacion

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere PostgreSQL real"),
]
RUTA = "/ui/pendientes/carpetas/asistente/vinculacion"


@pytest.fixture(autouse=True)
def secreto(monkeypatch):
    monkeypatch.setattr(
        asistente_vinculacion, "get_settings", lambda: SimpleNamespace(secret_key=SECRETO)
    )


async def test_abrir_prepara_solo_los_claros_y_no_escribe(entorno):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz", "Sin numero.cbz")
    antes, disco = await instantanea(entorno.banco), huella_disco(entorno.lib)
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    assert respuesta.status_code == 200, respuesta.text
    assert "2 archivos listos para vincular" in respuesta.text
    assert "1 archivo por revisar" in respuesta.text
    m = re.search(r'name="token" value="([^"]+)"', respuesta.text)
    assert m
    firmado = verificar_token_vinculacion(html.unescape(m.group(1)), SECRETO)
    assert {a.id for a in firmado.archivos} == {
        str(ids["Flash 01 (1987).cbz"]),
        str(ids["Flash 02 (1987).cbz"]),
    }
    assert await instantanea(entorno.banco) == antes
    assert huella_disco(entorno.lib) == disco


async def test_carpeta_crece_a_101_entre_lecturas_no_prepara_pg(entorno, monkeypatch):
    serie = await serie_de_prueba(entorno)
    await archivos(entorno, *(f"Flash {i:03d} (1987).cbz" for i in range(1, 101)))
    original = asistente_vinculacion.VistaPreviaDeVinculacion.previsualizar
    llamadas = 0

    async def agregar_archivo(self, *args, **kwargs):
        nonlocal llamadas
        resultado = await original(self, *args, **kwargs)
        llamadas += 1
        if llamadas == 1:
            await archivos(entorno, "ZZ Flash 01 (1987).cbz")
        return resultado

    monkeypatch.setattr(
        asistente_vinculacion.VistaPreviaDeVinculacion, "previsualizar", agregar_archivo
    )
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    assert llamadas == 2
    assert 'name="token"' not in respuesta.text
    assert "Esta carpeta ocupa varias páginas" in respuesta.text


async def test_cambio_de_snapshot_editorial_no_se_firma_pg(entorno, monkeypatch):
    import json

    from sqlalchemy import select

    from zascarr.models import Series
    from zascarr.services.vinculacion_previa import VistaPreviaDeVinculacion

    serie = await serie_de_prueba(entorno)
    iid = await sembrar_issue(entorno.banco, serie, "1")
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz")
    fid = ids["Flash 01 (1987).cbz"]
    estable = str(ids["Flash 02 (1987).cbz"])

    async def guardar_eleccion(s):
        obj = (await s.execute(select(Series).where(Series.id == serie))).scalar_one()
        servicio = VistaPreviaDeVinculacion(s, secret=SECRETO, biblioteca=entorno.lib)
        candidata = (await servicio._candidatas(obj, "1"))[0]
        eleccion = json.dumps({"issue_id": str(iid), "snapshot": candidata.snapshot})
        await s.execute(
            text("UPDATE files SET metadata = jsonb_set(metadata, '{publicacion_identificada}', "
                 "CAST(:eleccion AS jsonb)) WHERE id=:fid"),
            {"eleccion": eleccion, "fid": fid},
        )

    async with entorno.banco.fabrica() as s:
        await guardar_eleccion(s)
        await s.commit()
    original = VistaPreviaDeVinculacion.previsualizar
    llamadas = 0

    async def cambiar_publicacion(self, *args, **kwargs):
        nonlocal llamadas
        resultado = await original(self, *args, **kwargs)
        llamadas += 1
        if llamadas == 1:
            async with entorno.banco.fabrica() as s:
                await s.execute(text("UPDATE issues SET volume=2 WHERE id=:iid"), {"iid": iid})
                await guardar_eleccion(s)
                await s.commit()
        return resultado

    monkeypatch.setattr(VistaPreviaDeVinculacion, "previsualizar", cambiar_publicacion)
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    assert llamadas == 2
    assert "cambió durante la preparación" in respuesta.text
    coincidencia = re.search(r'name="token" value="([^\"]+)"', respuesta.text)
    assert coincidencia
    firmado = verificar_token_vinculacion(html.unescape(coincidencia.group(1)), SECRETO)
    assert [a.id for a in firmado.archivos] == [estable]


async def test_colision_entre_lecturas_no_firma_ninguno_pg(entorno, monkeypatch):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Flash 03 (1987).cbz")
    fid = ids["Flash 01 (1987).cbz"]
    nueva_ruta = entorno.lib / "Comics/Flash (1987)/Flash 3 (1987).cbz"
    nueva_ruta.write_bytes(b"archivo sintetico de prueba")
    original = asistente_vinculacion.VistaPreviaDeVinculacion.previsualizar
    llamadas = 0

    async def provocar_colision(self, *args, **kwargs):
        nonlocal llamadas
        resultado = await original(self, *args, **kwargs)
        llamadas += 1
        if llamadas == 1:
            async with entorno.banco.fabrica() as s:
                await s.execute(
                    text("UPDATE files SET file_name=:nombre, file_path=:ruta WHERE id=:fid"),
                    {"nombre": nueva_ruta.name, "ruta": str(nueva_ruta), "fid": fid},
                )
                await s.commit()
        return resultado

    monkeypatch.setattr(
        asistente_vinculacion.VistaPreviaDeVinculacion, "previsualizar", provocar_colision
    )
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    assert llamadas == 2
    assert 'name="token"' not in respuesta.text
    assert "Flash 3 (1987).cbz" in respuesta.text
    assert "Flash 03 (1987).cbz" in respuesta.text


async def test_propuesto_que_cae_a_otra_pagina_conserva_fila_pg(entorno, monkeypatch):
    serie = await serie_de_prueba(entorno)
    await archivos(entorno, *(f"Flash {i:03d} (1987).cbz" for i in range(1, 101)))
    original = asistente_vinculacion.VistaPreviaDeVinculacion.previsualizar
    llamadas = 0

    async def agregar_al_principio(self, *args, **kwargs):
        nonlocal llamadas
        resultado = await original(self, *args, **kwargs)
        llamadas += 1
        if llamadas == 1:
            await archivos(entorno, "AAA Flash 00 (1987).cbz")
        return resultado

    monkeypatch.setattr(
        asistente_vinculacion.VistaPreviaDeVinculacion, "previsualizar", agregar_al_principio
    )
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    assert llamadas == 2
    assert 'name="token"' not in respuesta.text
    assert "Esta carpeta ocupa varias páginas" in respuesta.text
    assert "Flash 100 (1987).cbz" in respuesta.text


async def test_grupo_desaparece_entre_lecturas_no_confirma_pg(entorno, monkeypatch):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz")
    fid = ids["Flash 01 (1987).cbz"]
    original = asistente_vinculacion.VistaPreviaDeVinculacion.previsualizar
    llamadas = 0

    async def retirar_unico(self, *args, **kwargs):
        nonlocal llamadas
        resultado = await original(self, *args, **kwargs)
        llamadas += 1
        if llamadas == 1:
            async with entorno.banco.fabrica() as s:
                await s.execute(
                    text("UPDATE files SET review_dismissed=true WHERE id=:fid"), {"fid": fid}
                )
                await s.commit()
        return resultado

    monkeypatch.setattr(
        asistente_vinculacion.VistaPreviaDeVinculacion, "previsualizar", retirar_unico
    )
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    assert llamadas == 1  # la segunda evaluación falla antes de volver del servicio
    assert 'name="token"' not in respuesta.text
    assert "No se pudo" in respuesta.text or "ya no" in respuesta.text


async def test_desaparecido_conserva_fila_y_candidato_estable_pg(entorno, monkeypatch):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Flash 03 (1987).cbz")
    fid = ids["Flash 01 (1987).cbz"]
    estable = str(ids["Flash 03 (1987).cbz"])
    original = asistente_vinculacion.VistaPreviaDeVinculacion.previsualizar
    llamadas = 0

    async def retirar_del_grupo(self, *args, **kwargs):
        nonlocal llamadas
        resultado = await original(self, *args, **kwargs)
        llamadas += 1
        if llamadas == 1:
            async with entorno.banco.fabrica() as s:
                await s.execute(
                    text("UPDATE files SET review_dismissed=true WHERE id=:fid"), {"fid": fid}
                )
                await s.commit()
        return resultado

    monkeypatch.setattr(
        asistente_vinculacion.VistaPreviaDeVinculacion, "previsualizar", retirar_del_grupo
    )
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    assert llamadas == 2
    assert "Flash 01 (1987).cbz" in respuesta.text
    assert "salió de esta carpeta" in respuesta.text
    assert 'aria-label="Revisar Flash 01 (1987).cbz"' not in respuesta.text
    assert f'name="numero:{fid}"' not in respuesta.text
    coincidencia = re.search(r'name="token" value="([^\"]+)"', respuesta.text)
    assert coincidencia
    firmado = verificar_token_vinculacion(html.unescape(coincidencia.group(1)), SECRETO)
    assert [a.id for a in firmado.archivos] == [estable]

    class CamposFormulario(HTMLParser):
        def __init__(self):
            super().__init__()
            self.en_formulario = False
            self.campos = []

        def handle_starttag(self, tag, attrs):
            datos = dict(attrs)
            if tag == "form" and datos.get("id") == "vinculacion-form":
                self.en_formulario = True
            elif self.en_formulario and tag == "input" and datos.get("name"):
                self.campos.append((datos["name"], datos.get("value", "")))

        def handle_endtag(self, tag):
            if tag == "form" and self.en_formulario:
                self.en_formulario = False

    from urllib.parse import urlencode

    formulario = CamposFormulario()
    formulario.feed(respuesta.text)
    async with cliente() as c:
        editor = await c.post(
            RUTA + "/revisar", content=urlencode(formulario.campos),
            headers={"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"},
        )
    assert "Borrador descartado" not in editor.text
    assert "Flash 03 (1987).cbz" in editor.text
    assert re.search(rf'name="marcar" value="{estable}" checked', editor.text)
    assert 'name="token"' not in editor.text


async def test_cambio_selectivo_conserva_el_candidato_estable_pg(entorno, monkeypatch):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Flash 03 (1987).cbz")
    fid = ids["Flash 01 (1987).cbz"]
    estable = str(ids["Flash 03 (1987).cbz"])
    nueva_ruta = entorno.lib / "Comics/Flash (1987)/Flash 02 (1987).cbz"
    nueva_ruta.write_bytes(b"archivo sintetico de prueba")
    original = asistente_vinculacion.VistaPreviaDeVinculacion.previsualizar
    llamadas = 0

    async def intercalar_cambio(self, *args, **kwargs):
        nonlocal llamadas
        resultado = await original(self, *args, **kwargs)
        llamadas += 1
        if llamadas == 1:
            async with entorno.banco.fabrica() as s:
                await s.execute(
                    text("UPDATE files SET file_name=:nombre, file_path=:ruta WHERE id=:fid"),
                    {"nombre": nueva_ruta.name, "ruta": str(nueva_ruta), "fid": fid},
                )
                await s.commit()
        return resultado

    monkeypatch.setattr(
        asistente_vinculacion.VistaPreviaDeVinculacion, "previsualizar", intercalar_cambio
    )
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    assert llamadas == 2
    assert "Flash 02 (1987).cbz" in respuesta.text
    assert "cambió" in respuesta.text
    coincidencia = re.search(r'name="token" value="([^\"]+)"', respuesta.text)
    assert coincidencia
    firmado = verificar_token_vinculacion(html.unescape(coincidencia.group(1)), SECRETO)
    assert [a.id for a in firmado.archivos] == [estable]


async def test_cambio_de_stat_entre_lecturas_bloquea_confirmacion_pg(entorno, monkeypatch):
    serie = await serie_de_prueba(entorno)
    await archivos(entorno, "Flash 01 (1987).cbz")
    ruta = entorno.lib / "Comics/Flash (1987)/Flash 01 (1987).cbz"
    original = asistente_vinculacion.VistaPreviaDeVinculacion.previsualizar
    llamadas = 0

    async def intercalar_cambio(self, *args, **kwargs):
        nonlocal llamadas
        resultado = await original(self, *args, **kwargs)
        llamadas += 1
        if llamadas == 1:
            ruta.write_bytes(b"contenido sintetico nuevo y de distinto tamano")
        return resultado

    monkeypatch.setattr(
        asistente_vinculacion.VistaPreviaDeVinculacion, "previsualizar", intercalar_cambio
    )
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    assert llamadas == 2
    assert 'name="token"' not in respuesta.text
    assert "cambió durante la preparación" in respuesta.text


async def test_cambio_de_numero_entre_lecturas_bloquea_confirmacion_pg(entorno, monkeypatch):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz")
    fid = ids["Flash 01 (1987).cbz"]
    nueva_ruta = entorno.lib / "Comics/Flash (1987)/Flash 02 (1987).cbz"
    nueva_ruta.write_bytes(b"archivo sintetico de prueba")
    original = asistente_vinculacion.VistaPreviaDeVinculacion.previsualizar
    llamadas = 0

    async def intercalar_cambio(self, *args, **kwargs):
        nonlocal llamadas
        resultado = await original(self, *args, **kwargs)
        llamadas += 1
        if llamadas == 1:
            async with entorno.banco.fabrica() as s:
                await s.execute(
                    text("UPDATE files SET file_name=:nombre, file_path=:ruta WHERE id=:fid"),
                    {"nombre": nueva_ruta.name, "ruta": str(nueva_ruta), "fid": fid},
                )
                await s.commit()
        return resultado

    monkeypatch.setattr(
        asistente_vinculacion.VistaPreviaDeVinculacion, "previsualizar", intercalar_cambio
    )
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    assert llamadas == 2
    assert 'name="token"' not in respuesta.text
    assert "cambió durante la preparación" in respuesta.text


async def test_fallo_de_descarte_no_borra_borrador_real(entorno, monkeypatch):
    from urllib.parse import urlencode

    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz")
    fid = str(ids["Flash 01 (1987).cbz"])
    headers = {"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"}
    async with cliente() as c:
        guardado = await c.post(
            RUTA + "/guardar",
            content=urlencode({"clave": CLAVE, "series_id": str(serie), "cursor_actual": "inicio",
                               "marcar": fid, "salir": "0"}),
            headers=headers,
        )
        assert guardado.status_code == 200
        async with entorno.banco.fabrica() as s:
            antes = (await s.execute(text("SELECT count(*) FROM revision_borradores"))).scalar_one()
        assert antes == 1

        async def fallo(self, **kwargs):
            raise RuntimeError("fallo simulado")

        monkeypatch.setattr(asistente_vinculacion.BorradoresRevision, "borrar", fallo)
        respuesta = await c.post(
            RUTA + "/descartar", content=urlencode({"clave": CLAVE, "series_id": str(serie)}),
            headers=headers,
        )
    assert "No se pudo descartar" in respuesta.text
    assert "Borrador descartado." not in respuesta.text
    assert 'name="token"' not in respuesta.text
    async with entorno.banco.fabrica() as s:
        total = (await s.execute(text("SELECT count(*) FROM revision_borradores"))).scalar_one()
        assert total == antes


async def test_propuestos_manipulado_no_altera_el_contenido_del_token_real(entorno):
    import json
    from urllib.parse import urlencode
    from uuid import uuid4

    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz")
    elegido = str(ids["Flash 01 (1987).cbz"])
    otro = str(ids["Flash 02 (1987).cbz"])
    base = [
        ("clave", CLAVE),
        ("series_id", str(serie)),
        ("cursor_actual", "inicio"),
        ("vista", "resumen"),
        ("marcar", elegido),
    ]
    headers = {"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"}
    async with cliente() as c:
        for propuestos in ([], [otro, str(uuid4())]):
            respuesta = await c.post(
                RUTA + "/revisar",
                content=urlencode(base + [("propuestos", json.dumps(propuestos))]),
                headers=headers,
            )
            assert respuesta.status_code == 200
            coincidencia = re.search(r'name="token" value="([^"]+)"', respuesta.text)
            assert coincidencia
            firmado = verificar_token_vinculacion(html.unescape(coincidencia.group(1)), SECRETO)
            assert [(a.id, a.numero) for a in firmado.archivos] == [(elegido, "1")]


async def test_marcado_explicito_excluye_repetidos_y_confirma_solo_al_actualizar(entorno):
    from urllib.parse import urlencode

    serie = await serie_de_prueba(entorno)
    ids = await archivos(
        entorno, "Flash 01 (1987).cbz", "Flash 1 (1987).cbz", "Flash 02 (1987).cbz"
    )
    claro = str(ids["Flash 02 (1987).cbz"])
    repetidos = [str(ids["Flash 01 (1987).cbz"]), str(ids["Flash 1 (1987).cbz"])]
    base = [("clave", CLAVE), ("series_id", str(serie)), ("cursor_actual", "inicio")]
    headers = {"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"}
    async with cliente() as c:
        editor = await c.post(
            RUTA + "/revisar",
            content=urlencode(base + [("accion", "marcar_todos")]),
            headers=headers,
        )
        assert editor.status_code == 200
        assert re.search(rf'name="marcar" value="{claro}" checked', editor.text)
        assert all(
            not re.search(rf'name="marcar" value="{fid}" checked', editor.text) for fid in repetidos
        )
        assert 'name="token"' not in editor.text
        resumen = await c.post(
            RUTA + "/revisar",
            content=urlencode(base + [("vista", "resumen"), ("marcar", claro)]),
            headers=headers,
        )
    token = html.unescape(re.search(r'name="token" value="([^"]+)"', resumen.text).group(1))
    firmado = verificar_token_vinculacion(token, SECRETO)
    assert [a.id for a in firmado.archivos] == [claro]


async def test_desmarcar_todos_no_restaura_la_propuesta(entorno):
    from urllib.parse import urlencode

    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz")
    base = [("clave", CLAVE), ("series_id", str(serie)), ("cursor_actual", "inicio")]
    headers = {"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"}
    marcas = [("marcar", str(fid)) for fid in ids.values()]
    async with cliente() as c:
        editor = await c.post(
            RUTA + "/revisar",
            content=urlencode(base + marcas + [("accion", "desmarcar_todos")]),
            headers=headers,
        )
        assert editor.status_code == 200
        assert not re.search(r'name="marcar" value="[^"]+" checked', editor.text)
        assert 'name="token"' not in editor.text
        resumen = await c.post(
            RUTA + "/revisar", content=urlencode(base + [("vista", "resumen")]), headers=headers
        )
    assert "No hay archivos listos para vincular" in resumen.text
    assert 'name="token"' not in resumen.text


async def test_presupuesto_visible_real_con_24_archivos(entorno):
    serie = await serie_de_prueba(entorno)
    await archivos(entorno, *(f"Flash {i:02d} (1987).cbz" for i in range(1, 25)))
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )

    class ContadorVisible(HTMLParser):
        def __init__(self):
            super().__init__()
            self.en_main = False
            self.fin = False
            self.ocultos = 0
            self.pila = []
            self.palabras = []

        def handle_starttag(self, tag, attrs):
            datos = dict(attrs)
            if tag == "main":
                self.en_main = True
            if self.en_main and tag == "button" and "primary" in datos.get("class", "").split():
                self.fin = True
            oculto = (
                "hidden" in datos
                or datos.get("aria-hidden") == "true"
                or "sr" in datos.get("class", "").split()
            )
            if tag not in ("input", "img", "br", "hr", "meta", "link"):
                self.pila.append((tag, oculto))
                self.ocultos += int(oculto)

        def handle_endtag(self, tag):
            if self.pila and self.pila[-1][0] == tag:
                _, oculto = self.pila.pop()
                self.ocultos -= int(oculto)

        def handle_data(self, data):
            if self.en_main and not self.fin and not self.ocultos:
                self.palabras.extend(data.split())

    contador = ContadorVisible()
    contador.feed(respuesta.text)
    assert contador.fin
    assert len(contador.palabras) <= 50, " ".join(contador.palabras)


async def test_repetido_normalizado_con_archivo_ausente_no_se_propone(entorno):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz")
    await archivos(entorno, "Flash 1 (1987).cbz", en_disco=False)
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    assert respuesta.status_code == 200
    token = html.unescape(re.search(r'name="token" value="([^"]+)"', respuesta.text).group(1))
    firmado = verificar_token_vinculacion(token, SECRETO)
    assert [a.id for a in firmado.archivos] == [str(ids["Flash 02 (1987).cbz"])]
    assert "Comparte número" in respuesta.text


async def test_reanudar_borrador_conserva_seleccion_y_numero(entorno):
    from urllib.parse import urlencode

    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz")
    fid = str(ids["Flash 01 (1987).cbz"])
    campos = [
        ("clave", CLAVE),
        ("series_id", str(serie)),
        ("cursor_actual", "inicio"),
        ("pagina_desde", "1"),
        ("pagina_hasta", "2"),
        ("borradores", "{}"),
        ("marcar", fid),
        (f"numero:{fid}", "42"),
        (f"numero_base:{fid}", "1"),
        (f"numero_origen:{fid}", "nombre"),
        ("salir", "0"),
    ]
    async with cliente() as c:
        guardado = await c.post(
            RUTA + "/guardar",
            content=urlencode(campos),
            headers={"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"},
        )
        apertura = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
        reanudado = await c.get(
            RUTA + "/reabrir",
            params={"clave": CLAVE, "series_id": str(serie)},
            headers={"HX-Request": "true"},
        )
    assert guardado.status_code == apertura.status_code == reanudado.status_code == 200
    assert "Reanudar revisión" in apertura.text and 'name="token"' not in apertura.text
    pagina = Pagina(reanudado.text)
    assert pagina.fila("Flash 01 (1987).cbz").marcado
    assert pagina.fila("Flash 01 (1987).cbz").numero == "42"
    resumen = Pagina((await enviar_revision(pagina.formulario() + [("vista", "resumen")])).text)
    m = re.search(r'name="token" value="([^"]+)"', resumen.t)
    assert m
    firmado = verificar_token_vinculacion(html.unescape(m.group(1)), SECRETO)
    assert [(a.id, a.numero) for a in firmado.archivos] == [(fid, "42")]


async def test_abrir_no_elimina_un_borrador_caducado(entorno):
    from urllib.parse import urlencode

    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz")
    fid = str(ids["Flash 01 (1987).cbz"])
    campos = [
        ("clave", CLAVE),
        ("series_id", str(serie)),
        ("cursor_actual", "inicio"),
        ("pagina_desde", "1"),
        ("pagina_hasta", "1"),
        ("marcar", fid),
        ("salir", "0"),
    ]
    async with cliente() as c:
        guardado = await c.post(
            RUTA + "/guardar",
            content=urlencode(campos),
            headers={"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"},
        )
    assert guardado.status_code == 200
    async with entorno.banco.fabrica() as s:
        await s.execute(text("UPDATE revision_borradores SET caduca = now() - interval '1 day'"))
        await s.commit()
    from zascarr.database import get_db
    from zascarr.main import app

    anterior = app.dependency_overrides[get_db]

    async def sesion_con_commit():
        async with entorno.banco.fabrica() as s:
            yield s
            await s.commit()

    app.dependency_overrides[get_db] = sesion_con_commit
    try:
        async with cliente() as c:
            apertura = await c.get(
                RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
            )
    finally:
        app.dependency_overrides[get_db] = anterior
    assert apertura.status_code == 200
    async with entorno.banco.fabrica() as s:
        cantidad = (await s.execute(text("SELECT count(*) FROM revision_borradores"))).scalar_one()
    assert cantidad == 1


async def test_elegir_publicacion_marca_y_quitarla_desmarca(entorno):
    from urllib.parse import urlencode

    from zascarr.database import get_db
    from zascarr.main import app

    serie = await serie_de_prueba(entorno)
    await sembrar_issue(entorno.banco, serie, "1")
    ids = await archivos(entorno, "Flash 01 (1987).cbz")
    fid = str(ids["Flash 01 (1987).cbz"])
    anterior = app.dependency_overrides[get_db]

    async def sesion_con_commit():
        async with entorno.banco.fabrica() as s:
            yield s
            await s.commit()

    app.dependency_overrides[get_db] = sesion_con_commit
    cabeceras = {"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"}
    base = [("clave", CLAVE), ("series_id", str(serie)), ("cursor_actual", "inicio")]
    try:
        async with cliente() as c:
            editor = await c.post(
                RUTA + "/revisar",
                content=urlencode(base + [("vista", "editor")]),
                headers=cabeceras,
            )
            token = html.unescape(
                re.search(rf'name="token_eleccion:{fid}" value="([^"]+)"', editor.text).group(1)
            )
            candidato = html.unescape(
                re.search(rf'name="candidata:{fid}"[^>]*\svalue="([^"]+)"', editor.text).group(1)
            )
            eleccion = base + [
                ("accion_eleccion", fid),
                (f"token_eleccion:{fid}", token),
                (f"candidata:{fid}", candidato),
            ]
            elegido = await c.post(RUTA + "/elegir", content=urlencode(eleccion), headers=cabeceras)
            assert elegido.status_code == 200
            assert re.search(rf'name="marcar" value="{fid}" checked', elegido.text)
            quitar = base + [
                ("marcar", fid),
                ("accion_eleccion", "quitar:" + fid),
                (f"token_eleccion:{fid}", token),
            ]
            quitado = await c.post(RUTA + "/elegir", content=urlencode(quitar), headers=cabeceras)
            assert quitado.status_code == 200
            assert not re.search(rf'name="marcar" value="{fid}" checked', quitado.text)
            assert 'name="token"' not in quitado.text
    finally:
        app.dependency_overrides[get_db] = anterior


async def test_publicaciones_indistinguibles_permiten_corregir_numero_pg(entorno):
    from urllib.parse import urlencode
    from uuid import uuid4

    serie = await serie_de_prueba(entorno)
    async with entorno.banco.fabrica() as s:
        for _ in range(2):
            await s.execute(
                text("INSERT INTO issues (id, series_id, issue_number, volume, format) "
                     "VALUES (:iid, :serie, '1', NULL, 'single_issue')"),
                {"iid": uuid4(), "serie": serie},
            )
        await s.commit()
    ids = await archivos(entorno, "Flash 01 (1987).cbz")
    fid = str(ids["Flash 01 (1987).cbz"])
    base = [("clave", CLAVE), ("series_id", str(serie)), ("cursor_actual", "inicio")]
    headers = {"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"}
    async with cliente() as c:
        resumen = await c.get(RUTA, params={"clave": CLAVE, "series_id": str(serie)})
        assert 'aria-label="Revisar Flash 01 (1987).cbz"' in resumen.text
        editor = await c.post(
            RUTA + "/revisar", content=urlencode(base + [("vista", "editor"), ("foco", fid)]),
            headers=headers,
        )
        assert re.search(rf'id="n-{fid}"[^>]*autofocus', editor.text)
        assert 'name="token"' not in editor.text
        numero_corregido = base + [
            (f"numero:{fid}", "2"), (f"numero_base:{fid}", "1"),
            (f"numero_origen:{fid}", "nombre"),
        ]
        sin_marcar = await c.post(
            RUTA + "/revisar", content=urlencode(numero_corregido + [("vista", "resumen")]),
            headers=headers,
        )
        assert 'name="token"' not in sin_marcar.text
        assert "Sin marcar" in sin_marcar.text
        editor_corregido = await c.post(
            RUTA + "/revisar",
            content=urlencode(numero_corregido + [("vista", "editor"), ("foco", fid)]),
            headers=headers,
        )
        marca = re.search(
            rf'<input[^>]*name="marcar"[^>]*value="{fid}"[^>]*>', editor_corregido.text
        )
        assert marca and "disabled" not in marca.group(0)
        corregido = await c.post(
            RUTA + "/revisar",
            content=urlencode(numero_corregido + [("vista", "resumen"), ("marcar", fid)]),
            headers=headers,
        )
    coincidencia = re.search(r'name="token" value="([^\"]+)"', corregido.text)
    assert coincidencia
    firmado = verificar_token_vinculacion(html.unescape(coincidencia.group(1)), SECRETO)
    assert [(a.id, a.numero) for a in firmado.archivos] == [(fid, "2")]


async def test_publicacion_catalogada_exige_eleccion_explicita(entorno):
    serie = await serie_de_prueba(entorno)
    await sembrar_issue(entorno.banco, serie, "1")
    await archivos(entorno, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz")
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    assert respuesta.status_code == 200, respuesta.text
    assert "1 archivo listo para vincular" in respuesta.text
    assert "Elige la publicación" in respuesta.text
    m = re.search(r'name="token" value="([^"]+)"', respuesta.text)
    firmado = verificar_token_vinculacion(html.unescape(m.group(1)), SECRETO)
    assert len(firmado.archivos) == 1 and firmado.archivos[0].numero == "2"


async def test_confirmar_procesa_solo_lo_mostrado_y_explicita_cambios(ent):
    serie = await serie_de_prueba(ent)
    await archivos(ent, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz", "Sin numero.cbz")
    async with cliente() as c:
        revision = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    campos = formulario_de_confirmacion(revision.text)
    cambiado = ent.lib / "Comics/Flash (1987)/Flash 02 (1987).cbz"
    cambiado.write_bytes(b"contenido cambiado desde la revision")
    antes_disco = huella_disco(ent.lib)
    primera = await enviar_confirmacion(campos)
    segunda = await enviar_confirmacion(campos)
    assert primera.status_code == segunda.status_code == 200
    assert "Flash 02 (1987).cbz" in primera.text
    assert "Cambió" in primera.text
    volver = html.unescape(re.search(r'href="([^"]+)">Revisar de nuevo</a>', primera.text).group(1))
    assert "preparar=" not in volver
    async with cliente() as c:
        revision_posterior = await c.get(volver)
    assert revision_posterior.status_code == 200
    assert 'name="token"' not in revision_posterior.text
    async with ent.banco.fabrica() as s:
        filas = (
            await s.execute(
                text("SELECT file_name, issue_id IS NOT NULL FROM files ORDER BY file_name")
            )
        ).all()
        operaciones = (
            await s.execute(text("SELECT count(*) FROM vinculacion_operaciones"))
        ).scalar_one()
    assert filas == [
        ("Flash 01 (1987).cbz", True),
        ("Flash 02 (1987).cbz", False),
        ("Sin numero.cbz", False),
    ]
    assert operaciones == 1
    assert huella_disco(ent.lib) == antes_disco


async def test_navegar_conserva_el_borrador_parcial_de_otra_pagina(entorno):
    from urllib.parse import urlencode

    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, *(f"Flash {i:03d} (1987).cbz" for i in range(1, 103)))
    fid = str(ids["Flash 001 (1987).cbz"])
    cabeceras = {"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"}
    async with cliente() as c:
        primera = await c.get(RUTA, params={"clave": CLAVE, "series_id": str(serie)})
        cursor = html.unescape(
            re.search(r'name="ir_a" value="([^"]+)"[^>]*>Página siguiente', primera.text).group(1)
        )
        campos = [
            ("clave", CLAVE),
            ("series_id", str(serie)),
            ("cursor_actual", "inicio"),
            ("pagina_desde", "1"),
            ("pagina_hasta", "100"),
            ("borradores", "{}"),
            ("marcar", fid),
            (f"numero:{fid}", "142"),
            (f"numero_base:{fid}", "1"),
            (f"numero_origen:{fid}", "nombre"),
            ("ir_a", cursor),
        ]
        segunda = await c.post(RUTA + "/revisar", content=urlencode(campos), headers=cabeceras)
        assert "Archivos 1–100: 1 marcado, 1 número escrito" in segunda.text
        borradores = html.unescape(
            re.search(r'name="borradores" value="([^"]*)"', segunda.text).group(1)
        )
        volver = [
            ("clave", CLAVE),
            ("series_id", str(serie)),
            ("cursor_actual", cursor),
            ("borradores", borradores),
            ("ir_a", "inicio"),
        ]
        recuperada = await c.post(RUTA + "/revisar", content=urlencode(volver), headers=cabeceras)
    assert recuperada.status_code == 200
    token = html.unescape(re.search(r'name="token" value="([^"]+)"', recuperada.text).group(1))
    firmado = verificar_token_vinculacion(token, SECRETO)
    assert [(a.id, a.numero) for a in firmado.archivos] == [(fid, "142")]


async def test_filas_de_otra_pagina_no_entran_en_la_firma(entorno):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, *(f"Flash {i:03d} (1987).cbz" for i in range(1, 102)))
    primero, otro = str(ids["Flash 001 (1987).cbz"]), str(ids["Flash 101 (1987).cbz"])
    from urllib.parse import urlencode

    campos = [
        ("clave", CLAVE),
        ("series_id", str(serie)),
        ("cursor_actual", "inicio"),
        ("vista", "resumen"),
        ("marcar", primero),
        ("marcar", otro),
    ]
    async with cliente() as c:
        respuesta = await c.post(
            RUTA + "/revisar",
            content=urlencode(campos),
            headers={"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"},
        )
    assert respuesta.status_code == 200, respuesta.text
    m = re.search(r'name="token" value="([^"]+)"', respuesta.text)
    firmado = verificar_token_vinculacion(html.unescape(m.group(1)), SECRETO)
    assert [a.id for a in firmado.archivos] == [primero]
    assert f'value="{otro}"' not in respuesta.text


async def test_carpeta_paginada_no_prepara_ningun_archivo(entorno):
    serie = await serie_de_prueba(entorno)
    await archivos(entorno, *(f"Flash {i:03d} (1987).cbz" for i in range(1, 102)))
    async with cliente() as c:
        respuesta = await c.get(
            RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1}
        )
    assert respuesta.status_code == 200, respuesta.text
    assert "Esta carpeta ocupa varias páginas" in respuesta.text
    assert "Sin marcar: márcalo si quieres vincularlo" in respuesta.text
    assert 'name="token"' not in respuesta.text

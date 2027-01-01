"""Pruebas aisladas del recorrido BL-RD1 sin escribir ni consultar PostgreSQL."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from zascarr.database import get_db
from zascarr.web import asistente_vinculacion as web


@pytest.fixture
def contexto(monkeypatch):
    """Sustituye solo la vista previa y el borrador; las plantillas son reales."""
    fid = str(uuid4())
    serie = str(uuid4())
    llamadas = []
    opciones = {
        "multipagina": False,
        "borrador": None,
        "cambio": False,
        "cambio_numero": False,
        "conflicto_final": False,
        "sin_candidatos": False,
        "destino_elegido": False,
        "candidata_no_elegible": False,
        "cursor_invalido": False,
        "vacio": False,
        "numeros_recibidos": [],
    }

    class Servicio:
        @staticmethod
        def _numero_valido(numero):
            if len(numero) > 20:
                raise web.NumeroNoValidoError()

        def __init__(self, *args, **kwargs):
            pass

        def instantanea_de_propuesta(self, r, ids):
            return {a.id: a for a in r.archivos if a.id in ids}

        async def previsualizar(
            self,
            clave,
            series_id,
            *,
            numeros=None,
            marcados=None,
            cursor=None,
            propuesta_original=None,
            formato=None,
        ):
            marcados = marcados or set()
            if opciones["cursor_invalido"] and cursor:
                raise web.CursorNoValidoError()
            llamadas.append(set(marcados))
            opciones["numeros_recibidos"].append(dict(numeros or {}))
            valido = not opciones["sin_candidatos"] and not (opciones["cambio"] and bool(marcados))
            fila = SimpleNamespace(
                id=fid,
                nombre="Flash 01.cbz",
                numero="2" if opciones["cambio_numero"] and marcados else "1",
                numero_origen="nombre",
                numero_del_nombre="1",
                marcable=valido,
                marcado=fid in marcados,
                incluido_en_token=fid in marcados and valido,
                repetido_con=[],
                conflictos=[],
                issue_existente=False,
                eleccion={"issue_id": "1"} if opciones["destino_elegido"] else None,
                issue_id_elegida="1" if opciones["destino_elegido"] else None,
                estado="se_vincularia",
                texto="Listo",
                motivos=[],
                ruta_actual="Flash/Flash 01.cbz",
                fuera_de_la_biblioteca=False,
                candidatas=(
                    [SimpleNamespace(elegible=False, motivo="No se puede elegir esta publicación")]
                    if opciones["candidata_no_elegible"]
                    else []
                ),
                ocupante=None,
            )
            cambiado = bool(
                propuesta_original and (opciones["cambio_numero"] or opciones["conflicto_final"])
            )
            if cambiado:
                fila.marcado = False
                fila.marcable = False
                fila.incluido_en_token = False
                fila.texto = (
                    "El archivo o su destino cambió durante la preparación. Revísalo de nuevo."
                )
            return SimpleNamespace(
                clave=clave,
                serie=SimpleNamespace(series_id=serie, titulo="Flash", anio=1987),
                pagina=SimpleNamespace(
                    hay_mas=opciones["multipagina"],
                    cursor=None,
                    siguiente="siguiente",
                    en_el_grupo=0 if opciones["vacio"] else 101 if opciones["multipagina"] else 1,
                    tratados=0 if opciones["vacio"] else 1,
                    desde=1,
                    hasta=1,
                    maximo=100,
                ),
                archivos=[] if opciones["vacio"] else [fila],
                avisos_de_grupo=(
                    [SimpleNamespace(severidad="conflicto", texto="Conflicto")]
                    if opciones["conflicto_final"] and marcados
                    else []
                ),
                token=(
                    "firma"
                    if marcados and valido and not opciones["vacio"] and not cambiado
                    else None
                ),
                motivo_sin_token="Sin marcar",
                totales=SimpleNamespace(
                    marcados=len(marcados), a_vincular=len(marcados), marcados_bloqueados=0
                ),
            )

    async def sin_borrador(*args):
        return opciones["borrador"]

    monkeypatch.setattr(web, "VistaPreviaDeVinculacion", Servicio)
    monkeypatch.setattr(web, "_leer_borrador", sin_borrador)
    monkeypatch.setattr(web, "get_settings", lambda: SimpleNamespace(secret_key="clave-prueba"))
    monkeypatch.setitem(web.templates.env.globals, "auth_activo", lambda: False)
    app = FastAPI()
    app.include_router(web.router)
    app.dependency_overrides[get_db] = lambda: None
    with TestClient(app) as cliente:
        yield cliente, fid, serie, llamadas, opciones


@pytest.mark.parametrize("fallo", ["borrar", "commit"])
def test_error_al_descartar_borrador_no_anuncia_exito(contexto, monkeypatch, fallo):
    from unittest.mock import AsyncMock

    cliente, _, serie, _, _ = contexto
    db = SimpleNamespace(
        rollback=AsyncMock(),
        commit=AsyncMock(side_effect=RuntimeError("fallo simulado") if fallo == "commit" else None),
    )
    cliente.app.dependency_overrides[get_db] = lambda: db

    class FalloAlBorrar:
        def __init__(self, db):
            pass

        async def borrar(self, **kwargs):
            if fallo == "borrar":
                raise RuntimeError("fallo simulado")

    monkeypatch.setattr(web, "BorradoresRevision", FalloAlBorrar)
    respuesta = cliente.post(
        web.RUTA + "/descartar",
        data={"clave": "Flash", "series_id": serie},
        headers={"HX-Request": "true"},
    )
    assert "Borrador descartado." not in respuesta.text
    assert "No se pudo descartar" in respuesta.text
    assert 'name="token"' not in respuesta.text
    db.rollback.assert_awaited_once()


def test_guardar_conserva_grupo_de_propuesto_retirado(contexto, monkeypatch):
    from unittest.mock import AsyncMock

    cliente, fid, serie, _, _ = contexto
    db = SimpleNamespace(commit=AsyncMock())
    cliente.app.dependency_overrides[get_db] = lambda: db

    class BorradorSimulado:
        def __init__(self, db):
            pass

        async def guardar(self, **kwargs):
            return SimpleNamespace(total_marcados=0)

    monkeypatch.setattr(web, "BorradoresRevision", BorradorSimulado)
    respuesta = cliente.post(
        web.RUTA + "/guardar",
        data={
            "clave": "Flash",
            "series_id": serie,
            "cursor_actual": "inicio",
            "propuestos": f'["{fid}"]',
            "salir": "0",
        },
        headers={"HX-Request": "true"},
    )
    assert "Borrador guardado" in respuesta.text
    assert "Fuera de esta vinculación" in respuesta.text
    assert 'name="token"' not in respuesta.text


def test_publicacion_no_elegible_permite_revisar_numero(contexto):
    cliente, fid, serie, _, opciones = contexto
    opciones["candidata_no_elegible"] = True
    respuesta = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie})
    assert "No se puede elegir esta publicación" in respuesta.text
    assert 'aria-label="Revisar Flash 01.cbz"' in respuesta.text
    assert f'value="{fid}"' in respuesta.text


def test_abrir_sin_preparar_no_marca_automaticamente(contexto):
    cliente, _, serie, llamadas, _ = contexto
    respuesta = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie})
    assert respuesta.status_code == 200
    assert llamadas == [set()]
    assert 'name="token"' not in respuesta.text


def test_abrir_prepara_y_muestra_solo_la_propuesta_firmada(contexto):
    cliente, fid, serie, llamadas, _ = contexto
    respuesta = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1})
    assert respuesta.status_code == 200
    assert llamadas == [set(), {fid}]
    assert "1 archivo listo para vincular" in respuesta.text
    assert "Vincular 1 archivo" in respuesta.text
    assert 'name="token" value="firma"' in respuesta.text
    assert "Ver los archivos que se vincularán" in respuesta.text


def test_publicacion_elegida_no_se_anuncia_como_numero_nuevo(contexto):
    cliente, _, serie, _, opciones = contexto
    opciones["destino_elegido"] = True
    respuesta = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1})
    assert "Publicación elegida" in respuesta.text
    assert "Se creará 1 número" not in respuesta.text
    assert "Número nuevo" not in respuesta.text


def test_presupuesto_texto_antes_del_boton_principal(contexto):
    cliente, _, serie, _, _ = contexto
    html = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1}).text

    class TextoAntesDelBoton(HTMLParser):
        def __init__(self):
            super().__init__()
            self.en_revision = False
            self.fin = False
            self.texto = []

        def handle_starttag(self, tag, attrs):
            atributos = dict(attrs)
            if tag == "div" and atributos.get("id") == "revision":
                self.en_revision = True
            if (
                self.en_revision
                and tag == "button"
                and "primary" in atributos.get("class", "").split()
            ):
                self.fin = True

        def handle_data(self, data):
            if self.en_revision and not self.fin:
                self.texto.append(data)

    lector = TextoAntesDelBoton()
    lector.feed(html)
    assert lector.fin
    assert len(" ".join(lector.texto).split()) <= 50


@pytest.mark.parametrize("htmx", [True, False])
def test_editor_no_confirma_y_actualizar_respeta_seleccion_vacia(contexto, htmx):
    cliente, fid, serie, llamadas, _ = contexto
    headers = {"HX-Request": "true"} if htmx else {}
    datos = {
        "clave": "Flash",
        "series_id": serie,
        "cursor_actual": "inicio",
        "vista": "editor",
        "foco": fid,
    }
    editor = cliente.post(web.RUTA + "/revisar", data=datos, headers=headers)
    assert editor.status_code == 200
    assert 'hx-trigger="submit"' in editor.text
    assert 'name="token"' not in editor.text
    assert "autofocus" in editor.text
    datos["vista"] = "resumen"
    resumen = cliente.post(web.RUTA + "/revisar", data=datos, headers=headers)
    assert resumen.status_code == 200
    if not htmx:
        assert "<html" in resumen.text
    assert "No hay archivos listos para vincular" in resumen.text
    assert "Sin marcar: márcalo si quieres vincularlo" in resumen.text
    assert 'name="token"' not in resumen.text
    assert llamadas == [set(), set()]


def test_corregir_numero_sin_marcar_no_lo_incluye(contexto):
    cliente, fid, serie, llamadas, opciones = contexto
    datos = {
        "clave": "Flash",
        "series_id": serie,
        "cursor_actual": "inicio",
        "vista": "resumen",
        f"numero:{fid}": "42",
        f"numero_base:{fid}": "1",
        f"numero_origen:{fid}": "nombre",
    }
    respuesta = cliente.post(web.RUTA + "/revisar", data=datos, headers={"HX-Request": "true"})
    assert respuesta.status_code == 200
    assert opciones["numeros_recibidos"] == [{fid: "42"}]
    assert llamadas == [set()]
    assert 'name="token"' not in respuesta.text
    assert "Sin marcar: márcalo si quieres vincularlo" in respuesta.text


def test_foco_ajeno_se_ignora_y_vista_desconocida_es_resumen(contexto):
    cliente, _, serie, _, _ = contexto
    datos = {
        "clave": "Flash",
        "series_id": serie,
        "cursor_actual": "inicio",
        "vista": "editor",
        "foco": str(uuid4()),
    }
    editor = cliente.post(web.RUTA + "/revisar", data=datos, headers={"HX-Request": "true"})
    assert not re.search(r'id="(marca|n)-[^"]*"[^>]*autofocus', editor.text)
    # Rev. 4: un foco ajeno vale como «sin foco», así que va al título.
    assert re.search(r'<h2 id="vinc-contexto"[^>]*autofocus', editor.text)
    datos["vista"] = "desconocida"
    resumen = cliente.post(web.RUTA + "/revisar", data=datos, headers={"HX-Request": "true"})
    assert "No hay archivos listos para vincular" in resumen.text


def test_error_de_numero_no_deja_confirmar_y_conserva_lo_escrito(contexto):
    cliente, fid, serie, _, _ = contexto
    numero = "9" * 21
    datos = {
        "clave": "Flash",
        "series_id": serie,
        "cursor_actual": "inicio",
        "vista": "resumen",
        "marcar": fid,
        f"numero:{fid}": numero,
        f"numero_base:{fid}": "1",
        f"numero_origen:{fid}": "nombre",
    }
    respuesta = cliente.post(web.RUTA + "/revisar", data=datos, headers={"HX-Request": "true"})
    assert respuesta.status_code == 200
    assert 'name="token"' not in respuesta.text
    assert "no se han aplicado" in respuesta.text
    assert f'value="{numero}"' in respuesta.text


def test_carpeta_paginada_no_se_prepara(contexto):
    cliente, _, serie, llamadas, opciones = contexto
    opciones["multipagina"] = True
    respuesta = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1})
    assert llamadas == [set()]
    assert "Esta carpeta ocupa varias páginas" in respuesta.text
    assert "Sin marcar: márcalo si quieres vincularlo" in respuesta.text
    assert 'name="token"' not in respuesta.text


def test_pagina_vacia_no_ofrece_formulario_de_confirmacion(contexto):
    cliente, _, serie, llamadas, opciones = contexto
    opciones["vacio"] = True
    respuesta = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1})
    assert respuesta.status_code == 200
    assert llamadas == [set()]
    assert "No quedan archivos por revisar en esta página" in respuesta.text
    assert "No hay archivos listos" not in respuesta.text
    assert 'class="vinculacion-confirmar"' not in respuesta.text


def test_borrador_guardado_impide_preparacion_automatica(contexto):
    cliente, _, serie, llamadas, opciones = contexto
    opciones["borrador"] = SimpleNamespace(total_marcados=1)
    respuesta = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1})
    assert llamadas == [set()]
    assert "Reanudar revisión" in respuesta.text
    assert 'name="token"' not in respuesta.text


def test_fallo_al_leer_borrador_no_prepara_automaticamente(contexto):
    cliente, _, serie, llamadas, opciones = contexto
    opciones["borrador"] = web.BORRADOR_NO_LEIDO
    respuesta = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1})
    assert respuesta.status_code == 200
    assert llamadas == [set()]
    assert "No se pudo comprobar si hay una revisión guardada" in respuesta.text
    assert 'name="token"' not in respuesta.text


def test_abrir_sin_candidatos_evalua_una_vez(contexto):
    cliente, _, serie, llamadas, opciones = contexto
    opciones["sin_candidatos"] = True
    respuesta = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1})
    assert respuesta.status_code == 200
    assert llamadas == [set()]
    assert 'name="token"' not in respuesta.text


def test_quitar_un_propuesto_lo_pone_fuera_de_esta_vinculacion(contexto):
    cliente, fid, serie, llamadas, _ = contexto
    datos = {
        "clave": "Flash",
        "series_id": serie,
        "cursor_actual": "inicio",
        "vista": "resumen",
        "propuestos": f'["{fid}"]',
    }
    respuesta = cliente.post(web.RUTA + "/revisar", data=datos, headers={"HX-Request": "true"})
    assert "Fuera de esta vinculación" in respuesta.text
    assert "Sin marcar: márcalo" not in respuesta.text
    assert 'name="token"' not in respuesta.text
    assert llamadas == [set()]


def test_propuestos_manipulado_no_decide_que_se_firma(contexto):
    cliente, fid, serie, _, _ = contexto
    datos = {
        "clave": "Flash",
        "series_id": serie,
        "cursor_actual": "inicio",
        "vista": "resumen",
        "marcar": fid,
        "propuestos": "[]",
    }
    uno = cliente.post(web.RUTA + "/revisar", data=datos, headers={"HX-Request": "true"})
    datos["propuestos"] = f'["{fid}", "{uuid4()}"]'
    otro = cliente.post(web.RUTA + "/revisar", data=datos, headers={"HX-Request": "true"})
    assert 'name="token" value="firma"' in uno.text
    assert 'name="token" value="firma"' in otro.text
    assert "Fuera de esta vinculación" not in otro.text


def test_conflicto_de_grupo_entre_evaluaciones_no_se_firma(contexto):
    cliente, fid, serie, llamadas, opciones = contexto
    opciones["conflicto_final"] = True
    respuesta = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1})
    assert llamadas == [set(), {fid}]
    assert 'name="token"' not in respuesta.text
    assert "cambi" in respuesta.text.lower()


def test_cambio_de_numero_entre_evaluaciones_no_se_firma(contexto):
    cliente, fid, serie, llamadas, opciones = contexto
    opciones["cambio_numero"] = True
    respuesta = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1})
    assert llamadas == [set(), {fid}]
    assert 'name="token"' not in respuesta.text
    assert "cambi" in respuesta.text.lower()


def test_la_propuesta_refleja_la_segunda_evaluacion(contexto):
    cliente, fid, serie, llamadas, opciones = contexto
    opciones["cambio"] = True
    respuesta = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1})
    assert llamadas == [set(), {fid}]
    assert "No hay archivos listos para vincular" in respuesta.text
    assert 'name="token"' not in respuesta.text


@pytest.mark.parametrize("marcado", [False, True])
def test_editor_distingue_ultima_revision_y_permite_acciones_masivas(contexto, marcado):
    cliente, fid, serie, _, _ = contexto
    datos = {"clave": "Flash", "series_id": serie, "vista": "editor"}
    if marcado:
        datos["marcar"] = fid
    respuesta = cliente.post(web.RUTA + "/revisar", data=datos, headers={"HX-Request": "true"})
    assert "En la última revisión" in respuesta.text
    assert "Última revisión:</span>" in respuesta.text
    assert "los recuentos y las etiquetas, la última revisión" in respuesta.text
    for accion in ("marcar_todos", "desmarcar_todos"):
        boton = re.search(
            rf'<button type="submit" name="accion" value="{accion}"[^>]*>', respuesta.text
        )
        assert boton and "disabled" not in boton.group(0)


def test_intro_en_un_numero_actualiza_la_propuesta(contexto):
    cliente, fid, serie, _, _ = contexto
    respuesta = cliente.post(
        web.RUTA + "/revisar",
        data={"clave": "Flash", "series_id": serie, "cursor_actual": "inicio", "vista": "editor"},
        headers={"HX-Request": "true"},
    )
    formulario = re.search(r'<form id="vinculacion-form".*?</form>', respuesta.text, re.S).group(0)
    primero = re.search(r'<button type="submit"[^>]*>', formulario)
    assert primero and 'name="vista"' in primero.group(0) and 'value="resumen"' in primero.group(0)
    assert 'aria-hidden="true"' in primero.group(0)


def test_recalcular_con_preparar_vuelve_a_la_propuesta_inicial(contexto):
    cliente, fid, serie, llamadas, _ = contexto
    primera = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1})
    segunda = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1})
    assert 'name="token" value="firma"' in primera.text
    assert 'name="token" value="firma"' in segunda.text
    assert llamadas == [set(), {fid}, set(), {fid}]


def test_foco_valido_pone_autofocus_en_la_fila(contexto):
    cliente, fid, serie, _, _ = contexto
    respuesta = cliente.post(
        web.RUTA + "/revisar",
        data={"clave": "Flash", "series_id": serie, "vista": "editor", "foco": fid},
        headers={"HX-Request": "true"},
    )
    assert re.search(rf'id="marca-{fid}"[^>]*autofocus', respuesta.text)


def test_volver_con_cursor_no_prepara_ni_firma(contexto):
    cliente, _, serie, llamadas, _ = contexto
    respuesta = cliente.get(
        web.RUTA, params={"clave": "Flash", "series_id": serie, "cursor": "siguiente"}
    )
    assert 'name="token"' not in respuesta.text
    assert llamadas == [set()]


def test_cursor_invalido_avisa_y_no_deja_firmar(contexto):
    cliente, _, serie, llamadas, opciones = contexto
    opciones["cursor_invalido"] = True
    respuesta = cliente.get(
        web.RUTA, params={"clave": "Flash", "series_id": serie, "cursor": "malo", "preparar": 1}
    )
    assert "revisión guardada" in respuesta.text.lower() or "borrador" in respuesta.text.lower()
    assert 'name="token"' not in respuesta.text
    assert llamadas == [set()]


def test_los_enlaces_de_vuelta_del_resultado_no_preparan():
    """C1: ninguna plantilla del resultado (inmediato o guardado) enlaza con `preparar`."""
    from pathlib import Path

    plantillas = Path(web.__file__).parent / "templates"
    for nombre in ("_vinculacion_resultado.html", "asistente_resultado_guardado.html"):
        texto = (plantillas / nombre).read_text(encoding="utf-8")
        assert "asistente/vinculacion" in texto, nombre
        assert "preparar" not in texto, nombre


def _editor(cliente, serie, **extra):
    datos = {"clave": "Flash", "series_id": serie, "cursor_actual": "inicio", "vista": "editor"}
    datos.update(extra)
    return cliente.post(web.RUTA + "/revisar", data=datos, headers={"HX-Request": "true"}).text


def test_editor_sin_foco_enfoca_su_titulo(contexto):
    """C3 (rev. 4): «Cambiar selección» no deja el foco en el `body`."""
    cliente, fid, serie, _, _ = contexto
    titulo = r'<h2 id="vinc-contexto"[^>]*>'
    assert "autofocus" in re.search(titulo, _editor(cliente, serie)).group(0)
    assert "autofocus" not in re.search(titulo, _editor(cliente, serie, foco=fid)).group(0)
    con_aviso = _editor(cliente, serie, **{f"numero:{fid}": "9" * 21, f"numero_base:{fid}": "1"})
    assert "no se han aplicado" in con_aviso
    assert "autofocus" not in re.search(titulo, con_aviso).group(0)


def test_editor_advierte_una_vez_y_guarda_al_final(contexto):
    """C3 (rev. 4): una advertencia, rótulo de fila solo para lectores y guardar al final."""
    cliente, _, serie, _, _ = contexto
    html = _editor(cliente, serie)
    assert html.count("los recuentos y las etiquetas, la última revisión") == 1
    assert "no se reflejan" not in html
    assert "Vas a preparar" not in html
    assert "Esta pantalla no vincula nada hasta que lo confirmes." in html
    assert re.search(r'<span class="sr">Última revisión:</span>', html)
    actualizar = html.index('class="btn">Actualizar propuesta</button>')
    assert html.index("Guardar borrador") > actualizar
    assert html.index("Guardar y salir") > actualizar


def test_resumen_rotula_carpeta_y_serie_y_concuerda_en_singular(contexto):
    """C2 (rev. 4): rótulos en la cabecera, serie con año y singular con un archivo."""
    cliente, _, serie, _, _ = contexto
    html = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1}).text
    texto = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    assert "Carpeta: Flash (1 archivo) · Serie: Flash (1987)" in texto
    assert "Se vincularán con «Flash (1987)»" in texto
    assert "este archivo quedará vinculado a «Flash (1987)»" in texto
    assert "estos 1 archivo" not in texto
    assert "Esta página:" not in texto


def test_alcance_de_varias_paginas_dice_esta_pagina(contexto):
    """C2 (rev. 4): con varias páginas el alcance sigue diciendo «Esta página»."""
    cliente, _, serie, _, opciones = contexto
    opciones["multipagina"] = True
    html = cliente.get(web.RUTA, params={"clave": "Flash", "series_id": serie, "preparar": 1}).text
    assert "Esta página: archivos 1–1 de 101" in html

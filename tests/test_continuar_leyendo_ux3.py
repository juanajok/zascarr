"""BL-UX3: «Continuar leyendo» abre el lector donde lo dejaste.

Especificación: `docs/design/especificacion-BL-UX3.md`. Cada prueba lleva el nombre de su criterio.
La regla del archivo vive una sola vez en `services/lector.py`; el Inicio y el Escaparate solo la
pintan. Los módulos se importan enteros para que cada prueba falle por su cuenta si falta algo.
"""
from __future__ import annotations

import re
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest

from tests.test_web_dashboard import pagina, vista
from zascarr.services import actividad, inicio, lector
from zascarr.services.lector import ArchivoDeLectura
from zascarr.web.library import templates as plantillas_biblioteca

SERIE = str(uuid4())
NUMERO = str(uuid4())
ARCHIVO = str(uuid4())


def _archivo(nombre="a.cbz", id_=None):
    return ArchivoDeLectura(id_ or str(uuid4()), nombre, "CBZ")


def _destino(tipo, archivo_id=None):
    return lector.DestinoDeNumero(tipo, archivo_id)


def _continuar_inicio(pagina_actual=5, total=20, destino=None):
    c = inicio.ContinuarLeyendo(series_id=SERIE, series_title="Thorgal", issue_id=NUMERO,
                                issue_number="3", issue_title="El país Qâ",
                                current_page=pagina_actual, page_count=total)
    return replace(c, destino=destino) if destino is not None else c


def _tarjeta(html: str) -> str:
    inicio_ = html.index('class="continuar-leyendo')
    return html[inicio_:html.index("</section>", inicio_)]


def _escaparate(continuar) -> str:
    plantilla = plantillas_biblioteca.env.get_template("_escaparate.html")
    return plantilla.render(continuar=continuar, vistos=[], recien=[], redescubre=[],
                            autores=[], tradiciones=[], huecos=[], offset_sugerencias=0)


def _continuar_escaparate(pagina_actual=5, destino=None):
    c = actividad.ContinuarLeyendo(SERIE, "Thorgal", NUMERO, "3", None, pagina_actual, 20)
    return replace(c, destino=destino) if destino is not None else c


# ── R1: adónde lleva (regla pura y consultas) ─────────────────────────────────────────────

def test_varias_ediciones_sin_preferida_llevan_a_la_ficha_del_numero():
    d = lector.destino_de_numero([_archivo("a.cbz"), _archivo("b.cbz")], None, None)
    assert d.tipo == lector.ELEGIR and d.archivo_id is None


def test_el_preferido_y_el_archivo_del_progreso_desempatan():
    a, b = _archivo("a.cbz"), _archivo("b.cbz")
    assert lector.destino_de_numero([a, b], None, b.id) == _destino(lector.LEER, b.id)
    assert lector.destino_de_numero([a, b], b.id, None) == _destino(lector.LEER, b.id)
    # El preferido gana al del progreso, como en la ficha del número.
    assert lector.destino_de_numero([a, b], a.id, b.id) == _destino(lector.LEER, b.id)
    # Con un solo archivo no hay nada que elegir.
    assert lector.destino_de_numero([a], None, None) == _destino(lector.LEER, a.id)


def test_sin_archivo_legible_lleva_a_la_ficha_del_numero():
    assert lector.destino_de_numero([], None, None).tipo == lector.SIN_ARCHIVO


class _Resultado:
    def __init__(self, filas):
        self._filas = filas

    def all(self):
        return self._filas

    def scalars(self):
        return self


class _Sesion:
    """Cuenta las consultas; devuelve primero los archivos y luego los progresos."""

    def __init__(self, filas_archivos, progresos):
        self.respuestas = [_Resultado(filas_archivos), _Resultado(progresos)]
        self.consultas = 0

    async def execute(self, _sentencia):
        self.consultas += 1
        return self.respuestas.pop(0)


@pytest.mark.asyncio
async def test_el_destino_de_varios_numeros_no_consulta_por_numero(monkeypatch):
    monkeypatch.setattr(lector, "_es_legible", lambda f: f.legible)
    numeros = [SimpleNamespace(id=uuid4(), metadata_={}) for _ in range(3)]
    f1, f2, f3, roto = (SimpleNamespace(id=uuid4(), file_name=n, file_format=None, legible=leg)
                        for n, leg in (("a.cbz", True), ("b.cbz", True), ("c.cbz", True),
                                       ("d.cbr", False)))
    filas = [(numeros[0], f1), (numeros[1], f2), (numeros[1], f3), (numeros[2], roto)]
    progreso = SimpleNamespace(issue_id=numeros[1].id, file_id=f3.id)
    sesion = _Sesion(filas, [progreso])
    destinos = await lector.destinos_de_numeros(sesion, [n.id for n in numeros])
    assert sesion.consultas <= 3
    assert destinos[str(numeros[0].id)] == _destino(lector.LEER, str(f1.id))
    assert destinos[str(numeros[1].id)] == _destino(lector.LEER, str(f3.id))
    assert destinos[str(numeros[2].id)].tipo == lector.SIN_ARCHIVO
    vacia = _Sesion([], [])
    assert await lector.destinos_de_numeros(vacia, []) == {}
    assert vacia.consultas == 0


def test_inicio_continuar_abre_el_lector_en_su_archivo():
    html = _tarjeta(pagina(vista(registrados=1, continuar=_continuar_inicio(
        destino=_destino(lector.LEER, ARCHIVO)))))
    assert f'href="/ui/leer/{ARCHIVO}"' in html
    assert "Seguir con este número" not in html


def test_escaparate_continuar_abre_el_lector():
    html = _escaparate([_continuar_escaparate(destino=_destino(lector.LEER, ARCHIVO))])
    assert f'href="/ui/leer/{ARCHIVO}"' in html
    assert f'href="/ui/series/{SERIE}"' not in html


# ── R2: qué se ve en el Inicio ────────────────────────────────────────────────────────────

def test_inicio_dice_la_pagina_si_hay_progreso():
    html = _tarjeta(pagina(vista(registrados=1, continuar=_continuar_inicio(
        pagina_actual=5, destino=_destino(lector.LEER, ARCHIVO)))))
    assert "Continuar (pág. 5)" in html


def test_inicio_sin_pagina_dice_leer():
    for pagina_actual in (0, 1):
        html = _tarjeta(pagina(vista(registrados=1, continuar=_continuar_inicio(
            pagina_actual=pagina_actual, destino=_destino(lector.LEER, ARCHIVO)))))
        assert re.search(rf'href="/ui/leer/{ARCHIVO}"[^>]*>\s*Leer\s*<', html), pagina_actual
        assert "Continuar (pág." not in html


def test_la_pagina_no_pasa_del_total_conocido():
    html = _tarjeta(pagina(vista(registrados=1, continuar=_continuar_inicio(
        pagina_actual=30, total=20, destino=_destino(lector.LEER, ARCHIVO)))))
    assert "Continuar (pág. 20)" in html
    sin_total = _tarjeta(pagina(vista(registrados=1, continuar=_continuar_inicio(
        pagina_actual=30, total=None, destino=_destino(lector.LEER, ARCHIVO)))))
    assert "Continuar (pág. 30)" in sin_total


def test_el_numero_enlaza_a_su_ficha():
    ficha = f"/ui/series/{SERIE}/numero/{NUMERO}"
    html = _tarjeta(pagina(vista(registrados=1, continuar=_continuar_inicio(
        destino=_destino(lector.LEER, ARCHIVO)))))
    assert re.search(rf'<p class="continuar-numero"><a href="{ficha}">#3 · El país Qâ</a>', html)
    elegir = _tarjeta(pagina(vista(registrados=1, continuar=_continuar_inicio(
        destino=_destino(lector.ELEGIR)))))
    assert re.search(rf'href="{ficha}"[^>]*>\s*Elegir cómo leer\s*<', elegir)
    sin_archivo = _tarjeta(pagina(vista(registrados=1, continuar=_continuar_inicio(
        destino=_destino(lector.SIN_ARCHIVO)))))
    assert re.search(rf'href="{ficha}"[^>]*>\s*Ver el número\s*<', sin_archivo)
    assert "/ui/leer/" not in elegir + sin_archivo


def test_inicio_sigue_con_un_solo_principal():
    html = pagina(vista(registrados=1, continuar=_continuar_inicio(
        destino=_destino(lector.LEER, ARCHIVO))))
    assert len(re.findall(r'class="[^"]*\bbtn\b[^"]*\bprimary\b', html)) <= 1
    assert "primary" not in _tarjeta(html)


# ── R3: qué se ve en el Escaparate ────────────────────────────────────────────────────────

def test_escaparate_nombre_accesible_dice_adonde_lleva():
    con_pagina = _escaparate([_continuar_escaparate(5, _destino(lector.LEER, ARCHIVO))])
    assert '<span class="sr">Continuar leyendo: </span>' in con_pagina
    sin_pagina = _escaparate([_continuar_escaparate(1, _destino(lector.LEER, ARCHIVO))])
    assert '<span class="sr">Leer: </span>' in sin_pagina
    elegir = _escaparate([_continuar_escaparate(5, _destino(lector.ELEGIR))])
    assert '<span class="sr">Elegir cómo leer: </span>' in elegir
    assert f'href="/ui/series/{SERIE}/numero/{NUMERO}"' in elegir


# ── R4: si algo falla ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_si_falla_el_destino_el_inicio_se_pinta_con_el_de_hoy(monkeypatch):
    async def _falla(_db, _ids):
        raise RuntimeError("sin base de datos")
    monkeypatch.setattr(lector, "destinos_de_numeros", _falla)
    c = _continuar_inicio()
    [anotado] = await lector.anotar_destinos(object(), [c])
    assert anotado.destino is None
    html = _tarjeta(pagina(vista(registrados=1, continuar=anotado)))
    assert f'href="/ui/series/{SERIE}/numero/{NUMERO}"' in html
    assert "/ui/leer/" not in html


@pytest.mark.asyncio
async def test_si_falla_el_destino_el_escaparate_se_pinta_con_el_de_hoy(monkeypatch):
    async def _falla(_db, _ids):
        raise RuntimeError("sin base de datos")
    monkeypatch.setattr(lector, "destinos_de_numeros", _falla)
    [anotado] = await lector.anotar_destinos(object(), [_continuar_escaparate()])
    assert anotado.destino is None
    html = _escaparate([anotado])
    assert f'href="/ui/series/{SERIE}"' in html
    assert "/ui/leer/" not in html


# ── D2: sin abrir archivos del disco ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_continuar_no_abre_archivos_del_disco(monkeypatch):
    async def _prohibido(*_a, **_k):
        raise AssertionError("se ha abierto un archivo para pintar «Continuar leyendo»")
    monkeypatch.setattr(lector, "total_paginas", _prohibido)
    monkeypatch.setattr(lector, "_es_legible", lambda f: True)
    numero = SimpleNamespace(id=uuid4(), metadata_={})
    f = SimpleNamespace(id=uuid4(), file_name="a.cbz", file_format=None)
    c = replace(_continuar_inicio(pagina_actual=30, total=None), issue_id=str(numero.id))
    [anotado] = await lector.anotar_destinos(_Sesion([(numero, f)], []), [c])
    assert anotado.destino == _destino(lector.LEER, str(f.id))
    assert "Continuar (pág. 30)" in pagina(vista(registrados=1, continuar=anotado))

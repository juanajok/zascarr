"""BL-BIB5: forma guardable de una búsqueda de la Biblioteca y reglas del servicio."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from zascarr.models import LibrarySavedView
from zascarr.services import busquedas_guardadas as servicio
from zascarr.web.library import (
    _leer_filtros,
    consulta_guardable,
    forma_guardable,
    reconstruir_guardable,
)

EDITORIAL = "0b0e7a3c-7f0e-4c53-8a52-8f0e9a7b1c2d"


class Filas:
    def __init__(self, filas):
        self._filas = filas

    def scalars(self):
        return self

    def all(self):
        return list(self._filas)


def sesion(filas=(), obtenida=None):
    db = MagicMock()
    db.execute = AsyncMock(return_value=Filas(filas))
    db.get = AsyncMock(return_value=obtenida)
    db.flush = AsyncMock()
    db.delete = AsyncMock()
    return db


def fila(nombre="Manga sin leer", query="tradition=manga&leido=no"):
    return LibrarySavedView(id=uuid4(), name=nombre, query=query)


def test_forma_guardable_quita_pagina_y_presentacion():
    """CA-1, D-6: se guardan filtros y orden, no página, vista, densidad ni modo."""
    filtros = _leer_filtros("3", "", "manga", EDITORIAL, "", "", "lista", "", "no", "reciente",
                            "", densidad="compacta")
    guardable = forma_guardable(filtros)
    assert guardable == f"tradition=manga&publisher_id={EDITORIAL}&leido=no&orden=reciente"
    assert consulta_guardable(guardable) == guardable
    assert forma_guardable(_leer_filtros("2", "", "", "", "", "", "lista", "", "", "", "")) == ""


def test_forma_guardable_conserva_el_genero():
    filtros = _leer_filtros("1", "", "", "", "", "", genero="Ciencia ficción")
    guardable = forma_guardable(filtros)
    assert guardable == "genero=Ciencia+ficci%C3%B3n"
    assert consulta_guardable(guardable) == guardable
    assert reconstruir_guardable(guardable) == guardable


@pytest.mark.parametrize("consulta", [
    "", "page=1", "q=&tradition=manga", "tradition=manga&page=1", "tradition=manga&page=2",
    "tradition=manga&vista=lista", "tradition=manga&densidad=compacta", "modo=escaparate",
    "tradition=manga&x=1", "tradition=manga&tradition=manga", "tradition=inexistente",
    "tradition=manga&orden=titulo", "q=a%0D%0Ab", "q=" + "a" * 5000,
])
def test_consulta_guardable_rechaza_lo_no_canonico_largo_o_vacio(consulta):
    """CA-5, CA-2, R-3: no repara; lo que no sea exactamente la forma guardable es `None`."""
    assert consulta_guardable(consulta) is None


def test_reconstruir_guardable_descarta_lo_que_ya_no_vale():
    """§2.6 b: se queda solo con lo conocido y válido, y nunca lanza."""
    assert reconstruir_guardable("tradition=manga&orden=inexistente") == "tradition=manga"
    assert reconstruir_guardable("x=1") == ""
    assert reconstruir_guardable("tradition=manga&vista=lista&page=9&x=%0D") == "tradition=manga"
    assert reconstruir_guardable("%%%&=&&q=%00") == ""


@pytest.mark.asyncio
@pytest.mark.parametrize("nombre,error", [
    ("", "Escribe un nombre para la búsqueda."),
    ("   ", "Escribe un nombre para la búsqueda."),
    ("a" * 81, "El nombre no puede pasar de 80 caracteres."),
    ("ab\x00c", "El nombre tiene caracteres no válidos."),
])
async def test_crear_valida_nombre_vacio_largo_y_con_controles(nombre, error):
    """CA-6, R-4."""
    db = sesion()
    r = await servicio.crear(db, nombre=nombre, consulta="tradition=manga")
    assert (r.ok, r.error) == (False, error)
    db.add.assert_not_called()


@pytest.mark.asyncio
async def test_crear_guarda_el_nombre_recortado_y_la_consulta():
    """CA-3, R-2."""
    db = sesion()
    r = await servicio.crear(db, nombre="  Manga sin leer ", consulta="tradition=manga")
    assert r.ok
    assert (r.busqueda.name, r.busqueda.query) == ("Manga sin leer", "tradition=manga")
    db.add.assert_called_once_with(r.busqueda)


@pytest.mark.asyncio
async def test_crear_rechaza_nombre_repetido_sin_distinguir_mayusculas():
    """CA-6, R-4."""
    db = sesion([fila()])
    r = await servicio.crear(db, nombre="MANGA SIN LEER", consulta="tradition=tebeo")
    assert r.error == "Ya tienes una búsqueda guardada con ese nombre."
    db.add.assert_not_called()


@pytest.mark.asyncio
async def test_crear_rechaza_consulta_ya_guardada_y_dice_su_nombre():
    """CA-7, R-5."""
    db = sesion([fila("Planeta", "tradition=manga")])
    r = await servicio.crear(db, nombre="Otro", consulta="tradition=manga")
    assert r.error == "Esta búsqueda ya está guardada como «Planeta»."
    db.add.assert_not_called()


@pytest.mark.asyncio
async def test_crear_respeta_el_tope_de_50():
    """CA-8, R-6; D-2."""
    db = sesion([fila(f"n{i}", f"q={i}") for i in range(50)])
    r = await servicio.crear(db, nombre="Otra", consulta="tradition=manga")
    assert r.error == "Ya tienes 50 búsquedas guardadas. Borra alguna para guardar otra."
    assert r.tope
    db.add.assert_not_called()


@pytest.mark.asyncio
async def test_renombrar_excluye_la_propia_fila():
    """CA-11, R-9: cambiar solo la caja se permite; el nombre de otra, no."""
    propia, otra = fila("manga"), fila("Planeta", "tradition=tebeo")
    r = await servicio.renombrar(sesion([propia, otra], propia), propia.id, nombre="Manga")
    assert r.ok and propia.name == "Manga"
    r = await servicio.renombrar(sesion([propia, otra], propia), propia.id, nombre="PLANETA")
    assert r.error == "Ya tienes una búsqueda guardada con ese nombre."
    assert propia.name == "Manga"


@pytest.mark.asyncio
async def test_renombrar_y_borrar_una_inexistente():
    """CA-14."""
    db = sesion()
    r = await servicio.renombrar(db, uuid4(), nombre="Manga")
    assert (r.ok, r.error, r.inexistente) == (False, "Esa búsqueda ya no existe.", True)
    assert await servicio.borrar(db, uuid4()) is None
    db.delete.assert_not_awaited()

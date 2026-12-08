# ruff: noqa: E501
"""BL-ALTA1 (R4): los tokens del asistente con alcance «un archivo». Contrato: `docs/design/especificacion-BL-ALTA1.md`.

Un token firmado con un archivo no vale para otro archivo ni para la carpeta, y al revés. Sin base de datos."""
from __future__ import annotations

from zascarr.services import tokens_revision as tokens
from zascarr.services.tokens_revision import (
    CLAVE_SIN_GRUPO,
    CandidataFirmada,
    crear_token_candidata,
    grupo_de_un_token,
    verificar_token_candidata,
)

SECRETO = "clave-de-prueba-para-firmar"
CARPETA = "Comics/Flash (1987)"
ARCHIVO_A = "00000000-0000-4000-8000-00000000000a"
ARCHIVO_B = "00000000-0000-4000-8000-00000000000b"


def _candidata() -> CandidataFirmada:
    return CandidataFirmada(fuente="comic_vine", id_externo="4050", titulo="Flash", anio=1987,
                            tradicion=None, descripcion=None, cover_url=None)


def test_los_tokens_con_archivo_no_valen_para_otro_archivo_ni_para_la_carpeta():
    token = crear_token_candidata(tokens.contexto_de_alcance(CARPETA, ARCHIVO_A), _candidata(), SECRETO)
    assert verificar_token_candidata(token, tokens.contexto_de_alcance(CARPETA, ARCHIVO_A), SECRETO) is not None
    assert verificar_token_candidata(token, tokens.contexto_de_alcance(CARPETA, ARCHIVO_B), SECRETO) is None
    assert verificar_token_candidata(token, CARPETA, SECRETO) is None
    assert verificar_token_candidata(token, tokens.contexto_de_alcance("Comics/Otra", ARCHIVO_A), SECRETO) is None


def test_un_token_de_carpeta_no_vale_con_archivo():
    token = crear_token_candidata(CARPETA, _candidata(), SECRETO)
    assert verificar_token_candidata(token, CARPETA, SECRETO) is not None
    assert verificar_token_candidata(token, tokens.contexto_de_alcance(CARPETA, ARCHIVO_A), SECRETO) is None


def test_el_alcance_de_un_archivo_no_coincide_con_ninguna_carpeta_ni_con_sin_grupo():
    # Una carpeta es una ruta guardada en la base: no puede llevar NUL. El alcance de un archivo sí, y por eso
    # ninguna carpeta (ni «sin grupo») puede firmar por casualidad el mismo contexto.
    alcance = tokens.contexto_de_alcance(CARPETA, ARCHIVO_A)
    assert alcance != CARPETA and alcance != CLAVE_SIN_GRUPO and "\x00" in alcance
    assert tokens.contexto_de_alcance(CARPETA, None) == CARPETA


def test_se_lee_la_carpeta_y_el_archivo_de_un_token_firmado():
    con_archivo = crear_token_candidata(tokens.contexto_de_alcance(CARPETA, ARCHIVO_A), _candidata(), SECRETO)
    assert grupo_de_un_token(con_archivo, SECRETO) == CARPETA
    assert tokens.archivo_de_un_token(con_archivo, SECRETO) == ARCHIVO_A
    sin_archivo = crear_token_candidata(CARPETA, _candidata(), SECRETO)
    assert grupo_de_un_token(sin_archivo, SECRETO) == CARPETA
    assert tokens.archivo_de_un_token(sin_archivo, SECRETO) is None

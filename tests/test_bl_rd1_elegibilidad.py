"""BL-RD1: las propuestas automáticas son más conservadoras que la selección explícita."""

from __future__ import annotations

from types import SimpleNamespace

from zascarr.services import vinculacion_previa


def archivo(id: str, **cambios: object) -> SimpleNamespace:
    """Construye una fila de la respuesta sin leer archivos ni base de datos."""
    valores = {
        "id": id,
        "numero": id,
        "numero_origen": "nombre",
        "marcado": False,
        "marcable": True,
        "issue_existente": False,
        "eleccion": None,
        "issue_id_elegida": None,
        "repetido_con": [],
        "conflictos": [],
    }
    valores.update(cambios)
    return SimpleNamespace(**valores)


def senal(severidad: str) -> SimpleNamespace:
    return SimpleNamespace(severidad=severidad)


def test_instantanea_interna_no_se_serializa_en_respuesta() -> None:
    respuesta = vinculacion_previa.RespuestaVinculacion.model_construct(clave="prueba")
    respuesta._origenes_internos = {"id": "dato-interno"}
    respuesta._ausentes_preparacion = {"id"}
    assert "_origenes_internos" not in respuesta.model_dump()
    assert "_ausentes_preparacion" not in respuesta.model_dump()
    assert "dato-interno" not in respuesta.model_dump_json()
    esquema = vinculacion_previa.RespuestaVinculacion.model_json_schema()
    assert "_origenes_internos" not in esquema["properties"]
    assert "_ausentes_preparacion" not in esquema["properties"]


def test_propuesta_inicial_solo_incluye_los_claros() -> None:
    filas = [
        archivo("claro"),
        archivo("aviso", conflictos=[senal("aviso")]),
        archivo("elegido", issue_existente=True, eleccion={"issue_id": "1"}, issue_id_elegida="1"),
        archivo("manual", numero_origen="persona"),
        archivo("bloqueado", marcable=False),
        archivo("duplicado", repetido_con=["bloqueado"]),
        archivo("conflicto", conflictos=[senal("conflicto")]),
        archivo("sin_eleccion", issue_existente=True),
    ]
    respuesta = SimpleNamespace(archivos=filas, avisos_de_grupo=[])
    assert set(vinculacion_previa.propuesta_inicial(respuesta)) == {"claro", "aviso", "elegido"}


def test_conflicto_de_grupo_no_prepara_ninguno() -> None:
    respuesta = SimpleNamespace(archivos=[archivo("claro")], avisos_de_grupo=[senal("conflicto")])
    assert not vinculacion_previa.propuesta_inicial(respuesta)


def test_marcar_todos_conserva_decisiones_y_repetidos_bloqueados() -> None:
    filas = [
        archivo("manual", numero_origen="persona", conflictos=[senal("conflicto")]),
        archivo("claro", repetido_con=["bloqueado"]),
        archivo("bloqueado", marcable=False),
        archivo("conflicto", conflictos=[senal("conflicto")]),
    ]
    respuesta = SimpleNamespace(archivos=filas, avisos_de_grupo=[])
    elegidos, repetidos = vinculacion_previa.elegibles_para_marcar_todos(respuesta)
    assert set(elegidos) == {"manual", "claro"}
    assert repetidos == 0

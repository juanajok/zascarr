"""A7: el instalador pregunta el usuario de servicio y no solo usa ZASCARR_USER."""
from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def _respuestas() -> str:
    # BL-INST1: las preguntas viven en la fase de comprobación (scripts/_respuestas.sh).
    return (RAIZ / "scripts" / "_respuestas.sh").read_text(encoding="utf-8")


def test_bootstrap_pregunta_el_usuario_con_media_por_defecto_y_lo_valida():
    texto = (RAIZ / "bootstrap.sh").read_text(encoding="utf-8")
    fase = _respuestas()
    assert "¿Usuario de servicio del sistema?" in fase
    assert "defecto_user" in fase and "media" in fase
    assert "_nombre_valido \"${ZASCARR_USER}\"" in fase
    assert "asegurar_usuario_servicio" in texto
    # La pregunta (en la fase) va antes de resolver PUID/PGID: si no, saldrían de otro usuario.
    assert texto.index("fase_de_comprobacion ||") < texto.index('RESOLVED_UID="$(id -u')


def test_bootstrap_no_crea_el_usuario_antes_de_preguntar():
    texto = (RAIZ / "bootstrap.sh").read_text(encoding="utf-8")
    fase = texto.index("fase_de_comprobacion ||")
    # La única llamada que debe quedar antes de la fase es la definición de la función.
    assert "asegurar_usuario_servicio\n" not in texto[:fase]
    assert texto.count("asegurar_usuario_servicio") >= 2


def test_la_eleccion_se_persiste_en_env_para_reejecuciones():
    texto = (RAIZ / "bootstrap.sh").read_text(encoding="utf-8")
    assert 'set_env_var "ZASCARR_USER"' in texto
    assert 'set_env_var "ZASCARR_GROUP"' in texto


def test_cambiar_de_usuario_no_arrastra_el_grupo_anterior():
    fase = _respuestas()
    assert "g_user" in fase and "g_group" in fase
    assert 'ZASCARR_USER}" == "${g_user}" && -n "${g_group}' in fase

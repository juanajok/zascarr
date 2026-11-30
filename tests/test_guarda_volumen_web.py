"""BL-MATCH1 C16: el campo «Volumen» en la edición de la serie (servicio sustituido)."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

from tests.test_web_edicion_manual import _cerrar, _cliente, _Res, _serie, _Sesion
from zascarr.services.edicion_manual import ResultadoEdicion


def _formulario(volumen=None):
    serie = _serie()
    serie.volume = volumen
    return serie


def test_el_formulario_precarga_el_volumen_con_su_ayuda():
    serie = _formulario(volumen=3)
    c = _cliente(_Sesion([_Res([serie])]))
    try:
        r = c.get(f"/ui/series/{serie.id}/editar")
    finally:
        _cerrar()
    assert r.status_code == 200
    assert 'name="volume"' in r.text and 'value="3"' in r.text
    assert "Volumen" in r.text
    assert ("El de esta serie, si tiene varios con el mismo título. "
            "Déjalo vacío si no lo sabes.") in r.text


def test_el_volumen_se_envia_al_servicio_y_el_error_sale_junto_al_campo():
    serie = _formulario()
    sesion = _Sesion([_Res([serie]), _Res([serie])])
    error = ResultadoEdicion(False, {"volume": "El volumen es un número entre 1 y 999."})
    c = _cliente(sesion)
    try:
        with patch("zascarr.web.series.guardar_serie_manual",
                   AsyncMock(return_value=error)) as guardar:
            r = c.post(f"/ui/series/{serie.id}/editar", data={"title": "Thorgal", "volume": "0"})
    finally:
        _cerrar()
    assert guardar.await_args.kwargs["volume"] == "0"
    assert 'id="error-volume"' in r.text and 'value="0"' in r.text
    assert "El volumen es un número entre 1 y 999." in r.text

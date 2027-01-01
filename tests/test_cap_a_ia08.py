# ruff: noqa: E501
"""BL-IA08a, CAP-A: el ejecutor respeta el tope antes de cada salto, el ritmo de GCD y los permisos.

Sin red: los saltos HTTP se simulan en `_enviar`.
"""
from __future__ import annotations

import importlib.util
import json
import stat
import sys
from pathlib import Path

import httpx
import pytest

RUTA = Path(__file__).resolve().parent.parent / "scripts" / "medicion" / "cap_a_ia08.py"
spec = importlib.util.spec_from_file_location("cap_a_ia08", RUTA)
cap = importlib.util.module_from_spec(spec)
sys.modules["cap_a_ia08"] = cap
spec.loader.exec_module(cap)


def test_el_tope_se_comprueba_antes_de_enviar_y_cuenta_cada_salto():
    lim = cap.Limitador(tope=3, gcd_hora=25)
    for _ in range(3):
        lim.antes_de_enviar("comic_vine")
    with pytest.raises(cap.TopeAlcanzado) as e:
        lim.antes_de_enviar("anilist")
    assert e.value.motivo == "tope_total" and lim.total == 3        # el cuarto no se contó ni se envió


def test_el_tope_no_lo_traga_un_except_exception():
    with pytest.raises(cap.TopeAlcanzado):
        try:
            raise cap.TopeAlcanzado("x")
        except Exception:                                            # noqa: BLE001
            pytest.fail("un except Exception no debe capturarlo")


def test_gcd_no_supera_su_tope_horario_y_se_libera_con_el_tiempo():
    t = [0.0]
    lim = cap.Limitador(tope=420, gcd_hora=25, reloj=lambda: t[0])
    for _ in range(25):
        lim.antes_de_enviar("gcd")
    with pytest.raises(cap.TopeAlcanzado) as e:
        lim.antes_de_enviar("gcd")
    assert e.value.motivo == "tope_gcd_hora" and lim.total == 25
    assert lim.espera_gcd_s(saltos=1) > 3500
    t[0] = 3601.0
    lim.antes_de_enviar("gcd")                                       # pasó la hora: vuelve a caber
    assert lim.por_fuente["gcd"] == 26


def test_otras_fuentes_no_consumen_el_ritmo_de_gcd():
    lim = cap.Limitador(tope=420, gcd_hora=2)
    for _ in range(10):
        lim.antes_de_enviar("tebeosfera")
    lim.antes_de_enviar("gcd")
    assert lim.por_fuente == {"tebeosfera": 10, "gcd": 1}


@pytest.mark.asyncio
async def test_captura_guarda_con_permisos_privados_sin_url_y_marca_la_parada(tmp_path, monkeypatch):
    from zascarr.services.discovery import Busqueda, DiscoveryResult
    from zascarr.utils import peticiones

    async def falso(cliente, metodo, url, *, fuente="", **kw):
        return httpx.Response(200, content=b'{"ok": 1}', request=httpx.Request("GET", "https://x.example/?api_key=SECRETA"))

    monkeypatch.setattr(peticiones, "_enviar", falso)

    async def buscar(fuente, texto, limit=10):
        for _ in range(2):                                           # cada búsqueda hace 2 saltos
            await peticiones._enviar(None, "GET", "https://x.example", fuente=fuente.value)
        r = DiscoveryResult(source=fuente, external_id="1", title="Spirou", start_year=1990, description="SINOPSIS",
                            cover_url=None, site_url="https://x.example/SECRETA", numeros_declarados=4)
        return Busqueda([r], [], {fuente.value: "consultada_con_resultados"}, {})

    salida = tmp_path / "cap"
    codigo = await cap.capturar(["a", "b"], salida, tope=5, gcd_hora=25, buscar_en=buscar,
                                fuentes=("comic_vine", "anilist"))
    assert codigo == cap.CODIGO_TOPE
    ruta = salida / "cap-a.json"
    assert stat.S_IMODE(ruta.stat().st_mode) == 0o600 and stat.S_IMODE(salida.stat().st_mode) == 0o700
    texto = ruta.read_text(encoding="utf-8")
    assert "SECRETA" not in texto and "SINOPSIS" not in texto
    datos = json.loads(texto)
    assert datos["parada"] == "tope_total" and datos["saltos"]["total"] == 5
    assert datos["consultas"][0]["resultados"][0]["numeros_declarados"] == 4
    assert datos["consultas"][-1]["estado"] == "cortada_por_tope"


@pytest.mark.asyncio
async def test_la_captura_no_deja_cambiado_el_umask_del_proceso(tmp_path):
    """Regresión de #1533: `os.umask(0o077)` sin restaurar hacía 0700 todo lo creado después, hijos incluidos."""
    import os

    from zascarr.services.discovery import Busqueda

    async def buscar(fuente, texto, limit=10):
        return Busqueda([], [], {fuente.value: "consultada_sin_coincidencia"}, {})

    antes = os.umask(0o022)
    try:
        await cap.capturar(["a"], tmp_path / "cap", tope=5, gcd_hora=25, buscar_en=buscar, fuentes=("anilist",))
        assert os.umask(0o022) == 0o022
        assert stat.S_IMODE((tmp_path / "cap" / "cap-a.json").stat().st_mode) == 0o600
    finally:
        os.umask(antes)


@pytest.mark.asyncio
async def test_la_captura_restaura_el_envio_http_al_terminar(tmp_path):
    """Regresión de #1533: el envoltorio de saltos quedaba instalado y cortaba con `tope_total` las pruebas siguientes."""
    from zascarr.services.discovery import Busqueda
    from zascarr.utils import peticiones

    original = peticiones._enviar

    async def buscar(fuente, texto, limit=10):
        return Busqueda([], [], {fuente.value: "consultada_sin_coincidencia"}, {})

    await cap.capturar(["a"], tmp_path / "cap", tope=5, gcd_hora=25, buscar_en=buscar, fuentes=("anilist",))
    assert peticiones._enviar is original

    async def corta(fuente, texto, limit=10):                  # y también si la captura se corta por el tope
        await peticiones._enviar(None, "GET", "https://x.example", fuente=fuente.value)

    codigo = await cap.capturar(["a"], tmp_path / "cap2", tope=0, gcd_hora=25, buscar_en=corta, fuentes=("anilist",))
    assert codigo == cap.CODIGO_TOPE and peticiones._enviar is original

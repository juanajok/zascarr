# ruff: noqa: E501
"""BL-IA08b, E4-2: el piloto de lectura respeta el tope, solo transmite identificadores públicos y guarda en privado.

Sin red: los saltos HTTP se simulan en `_enviar`. Especificación: `docs/design/solicitud-E4-2-piloto-BL-IA08b.md`.
"""
from __future__ import annotations

import importlib.util
import json
import stat
import sys
from pathlib import Path

import httpx
import pytest

RUTA = Path(__file__).resolve().parent.parent / "scripts" / "medicion" / "e4_2_ia08b.py"
spec = importlib.util.spec_from_file_location("e4_2_ia08b", RUTA)
e4 = importlib.util.module_from_spec(spec)
sys.modules["e4_2_ia08b"] = e4
spec.loader.exec_module(e4)


def test_los_objetivos_solo_admiten_identificadores_publicos():
    ok = e4.validar_objetivos({"comic_vine": [83025, 95781], "tebeosfera": ["patrulla-x_1969_vertice"]})
    assert ok == {"comic_vine": [83025, 95781], "tebeosfera": ["patrulla-x_1969_vertice"]}
    for malo in ({"comic_vine": ["83025"]}, {"comic_vine": [True]}, {"comic_vine": [-1]},
                 {"tebeosfera": ["../etc/passwd"]}, {"tebeosfera": ["Patrulla X #12.cbz"]},
                 {"tebeosfera": ["/mnt/Datos/Tebeos/x"]}, {"tebeosfera": [""]}, {"gcd": [1]}, {"comic_vine": []}):
        with pytest.raises(ValueError):
            e4.validar_objetivos(malo)


def test_el_plan_cuenta_dos_peticiones_por_volumen_y_una_por_coleccion():
    objetivos = {"comic_vine": [1, 2, 3], "tebeosfera": ["a", "b"]}
    assert e4.peticiones_previstas(objetivos) == 8


def test_un_plan_que_no_cabe_en_el_tope_se_rechaza_antes_de_enviar():
    objetivos = {"comic_vine": list(range(1, 17)), "tebeosfera": ["a"]}      # 33 > 30
    with pytest.raises(ValueError, match="tope"):
        e4.comprobar_plan(objetivos, tope=30)


@pytest.mark.asyncio
async def test_el_tope_corta_antes_de_enviar_y_guarda_lo_recibido(tmp_path, monkeypatch):
    from zascarr.utils import peticiones
    enviados = []

    async def falso(cliente, metodo, url, *, fuente="", **kw):
        enviados.append(url)
        return httpx.Response(200, content=b'{"results": {}}', request=httpx.Request("GET", "https://x.example/?api_key=SECRETA"))

    monkeypatch.setattr(peticiones, "_enviar", falso)

    async def volumen(vid):
        await peticiones._enviar(None, "GET", "https://x.example/v", fuente="comic_vine")
        await peticiones._enviar(None, "GET", "https://x.example/i", fuente="comic_vine")
        await peticiones._enviar(None, "GET", "https://x.example/reintento", fuente="comic_vine")   # un reintento no previsto
        return {"id": vid}

    async def coleccion(slug):
        await peticiones._enviar(None, "GET", "https://x.example/c", fuente="tebeosfera")
        return {"slug": slug}

    salida = tmp_path / "e42"
    codigo = await e4.ejecutar({"comic_vine": [1, 2], "tebeosfera": ["a"]}, salida, tope=5,
                               volumen=volumen, coleccion=coleccion)
    assert codigo == e4.CODIGO_TOPE and len(enviados) == 5
    datos = json.loads((salida / "e4-2.json").read_text(encoding="utf-8"))
    assert datos["parada"] == "tope_total" and datos["saltos"]["total"] == 5


@pytest.mark.asyncio
async def test_se_guarda_en_privado_sin_url_ni_clave(tmp_path, monkeypatch):
    from zascarr.utils import peticiones

    async def falso(cliente, metodo, url, *, fuente="", **kw):
        return httpx.Response(200, content=b'{"number_of_total_results": 3}', request=httpx.Request("GET", "https://x.example/?api_key=SECRETA"))

    monkeypatch.setattr(peticiones, "_enviar", falso)

    async def volumen(vid):
        await peticiones._enviar(None, "GET", "https://x.example/v?api_key=SECRETA", fuente="comic_vine")
        return {"id": vid}

    async def coleccion(slug):
        await peticiones._enviar(None, "GET", "https://x.example/c", fuente="tebeosfera")
        return {"slug": slug}

    salida = tmp_path / "e42"
    assert await e4.ejecutar({"comic_vine": [1], "tebeosfera": ["a"]}, salida, tope=30,
                             volumen=volumen, coleccion=coleccion) == 0
    ruta = salida / "e4-2.json"
    assert stat.S_IMODE(ruta.stat().st_mode) == 0o600 and stat.S_IMODE(salida.stat().st_mode) == 0o700
    assert "SECRETA" not in ruta.read_text(encoding="utf-8") and "x.example" not in ruta.read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_un_fallo_de_una_peticion_no_detiene_las_demas(tmp_path):
    async def volumen(vid):
        if vid == 1:
            raise httpx.ConnectError("fallo")
        return {"id": vid}

    async def coleccion(slug):
        return {"slug": slug}

    salida = tmp_path / "e42"
    assert await e4.ejecutar({"comic_vine": [1, 2], "tebeosfera": ["a"]}, salida, tope=30, volumen=volumen, coleccion=coleccion) == 0
    estados = [(o["fuente"], o["estado"]) for o in json.loads((salida / "e4-2.json").read_text(encoding="utf-8"))["objetivos"]]
    assert estados == [("comic_vine", "error"), ("comic_vine", "ok"), ("tebeosfera", "ok")]


@pytest.mark.asyncio
async def test_el_piloto_restaura_el_envio_http(tmp_path):
    from zascarr.utils import peticiones
    antes = peticiones._enviar

    async def volumen(vid):
        return {}

    async def coleccion(slug):
        return {}

    await e4.ejecutar({"comic_vine": [1], "tebeosfera": ["a"]}, tmp_path / "e42", tope=30, volumen=volumen, coleccion=coleccion)
    assert peticiones._enviar is antes


def test_el_ejecutor_no_llama_al_modelo_ni_usa_el_mensaje_del_agente():
    texto = RUTA.read_text(encoding="utf-8")
    for prohibido in ("construir_mensaje", "llamar_con_reserva", "llamar(", "proveedor"):
        assert prohibido not in texto

# ruff: noqa: E501
"""BL-IA03, pieza A: la tarjeta «Investigar con IA» de Ajustes (especificación §3 y §3.1; ADR 0031 C2, C7, A1).

Sin red: el resolutor es un doble. La contraseña actual se comprueba con un doble de
`comprobar_contrasena_actual`, como en `tests/test_contrasena_actual.py`.
"""
from __future__ import annotations

import inspect
import re
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from zascarr.config import Settings, get_settings
from zascarr.database import get_db
from zascarr.main import app
from zascarr.services import ia_ajustes
from zascarr.services.reautenticacion import Reauth, ResultadoReauth
from zascarr.services.runtime_settings import SECRET_FIELDS, RuntimeSettingsService, apply_overrides

CLAVE = "sk-clave-de-prueba-123"
CLAVE_NUEVA = "sk-clave-nueva-456"
HOY = date(2026, 12, 8)


def _s(**kw):
    base = dict(
        auth_mode="none", auth_password_hash="", auth_username="", secret_key="clave-de-firma-de-prueba",
        ia_enabled=False, ia_base_url="", ia_base_url_clase="", ia_api_key="", ia_modelo="",
        ia_modo_coste="por_uso", ia_tarifa_entrada_eur_mtok="", ia_tarifa_salida_eur_mtok="",
        ia_tarifas_fecha="", ia_presupuesto_mensual_eur="5", ia_peticiones_mes=0,
    )
    return SimpleNamespace(**(base | kw))


def _configurada(**kw):
    return _s(**({
        "ia_enabled": True, "ia_base_url": "https://api.a.example/v1", "ia_base_url_clase": "publica",
        "ia_api_key": CLAVE, "ia_modelo": "modelo-1", "ia_tarifa_entrada_eur_mtok": "0.27",
        "ia_tarifa_salida_eur_mtok": "1.1", "ia_tarifas_fecha": "2026-12-01",
    } | kw))


def _form(**kw):
    base = dict(enabled="", base_url="", api_key="", modelo="", modo_coste="por_uso",
                tarifa_entrada="", tarifa_salida="", presupuesto="5", peticiones_mes="",
                aviso_mostrado="", contrasena_actual="")
    return ia_ajustes.FormularioIA(**(base | kw))


def _marca(s, url):
    """La marca que pinta la tarjeta junto al aviso de `url`."""
    return ia_ajustes.marca_aviso(s, ia_ajustes.direccion_de(url))


def _form_desde(s, **kw):
    """El formulario tal como lo repinta la tarjeta para unos ajustes guardados (la clave, vacía;
    la marca, la del aviso que nombra el origen guardado)."""
    return _form(**({"aviso_mostrado": _marca(s, s.ia_base_url),
        "enabled": "true" if s.ia_enabled else "", "base_url": s.ia_base_url, "modelo": s.ia_modelo,
        "modo_coste": s.ia_modo_coste, "tarifa_entrada": s.ia_tarifa_entrada_eur_mtok,
        "tarifa_salida": s.ia_tarifa_salida_eur_mtok, "presupuesto": s.ia_presupuesto_mensual_eur,
        "peticiones_mes": str(s.ia_peticiones_mes or ""),
    } | kw))


def _resolutor(*ips):
    async def resolver(host, puerto):
        return list(ips) or ["93.184.216.34"]
    return resolver


@pytest.fixture
def espia(monkeypatch):
    """Guardados, borrados de secreto y comprobaciones de la contraseña actual."""
    estado = SimpleNamespace(guardados=[], borrados=[], orden=[], reauth=ResultadoReauth(Reauth.OK), comprobaciones=0)

    class _Svc:
        def __init__(self, _db):
            pass

        async def save(self, cambios):
            estado.guardados.append(cambios)
            estado.orden.append("save")

        async def borrar_secreto(self, campo):
            estado.borrados.append(campo)
            estado.orden.append("borrar")

    async def _comprobar(_password, _settings):
        estado.comprobaciones += 1
        return estado.reauth

    monkeypatch.setattr(ia_ajustes, "RuntimeSettingsService", _Svc)
    monkeypatch.setattr(ia_ajustes, "comprobar_contrasena_actual", _comprobar)
    return estado


async def _guardar(s, form, ips=()):
    return await ia_ajustes.guardar_ia(MagicMock(), form, settings=s, resolutor=_resolutor(*ips), hoy=HOY)


# ── I22: apagada por defecto, también tras migrar; el `.env` no la gobierna ──────────────────

def test_ia_apagada_por_defecto_en_instalacion_nueva_y_tras_migrar(monkeypatch):
    s = Settings()
    assert s.ia_enabled is False
    assert (s.ia_base_url, s.ia_base_url_clase, s.ia_api_key, s.ia_modelo) == ("", "", "", "")
    assert s.ia_modo_coste == "por_uso"
    assert s.ia_presupuesto_mensual_eur == "5"
    assert not ia_ajustes.ia_configurada(s)
    # Una instalación que se actualiza trae su fila de ajustes sin ningún `ia_*`: al aplicarla
    # en el arranque (`load_overrides_at_startup` → `apply_overrides`) la IA sigue apagada.
    actual = get_settings()
    previo = (actual.comicvine_enabled, actual.ia_enabled)
    actual.ia_enabled = False
    try:
        apply_overrides({"comicvine_enabled": True, "rescan_interval_minutes": 1440})
        assert actual.ia_enabled is False and not ia_ajustes.ia_configurada(actual)
    finally:
        actual.comicvine_enabled, actual.ia_enabled = previo


def test_el_env_no_gobierna_la_ia(monkeypatch):
    monkeypatch.setenv("IA_ENABLED", "true")
    monkeypatch.setenv("IA_API_KEY", "sk-del-env")
    monkeypatch.setenv("IA_BASE_URL", "https://api.env.example/v1")
    monkeypatch.setenv("IA_BASE_URL_CLASE", "publica")
    monkeypatch.setenv("IA_MODELO", "modelo-env")
    monkeypatch.setenv("IA_PRESUPUESTO_MENSUAL_EUR", "900")
    s = Settings()
    assert s.ia_enabled is False
    assert (s.ia_api_key, s.ia_base_url, s.ia_base_url_clase, s.ia_modelo) == ("", "", "", "")
    assert s.ia_presupuesto_mensual_eur == "5"


@pytest.mark.asyncio
async def test_la_clave_es_un_secreto_y_solo_ella_se_puede_borrar():
    assert "ia_api_key" in SECRET_FIELDS
    svc = RuntimeSettingsService(MagicMock())
    with pytest.raises(ValueError):
        await svc.borrar_secreto("auth_password_hash")


@pytest.mark.parametrize("cambio, esperado", [
    ({}, True),
    ({"ia_enabled": False}, False),
    ({"ia_api_key": ""}, False),
    ({"ia_modelo": ""}, False),
    ({"ia_base_url_clase": ""}, False),
    ({"ia_tarifa_salida_eur_mtok": ""}, False),
    ({"ia_modo_coste": "cuota_fija", "ia_tarifa_entrada_eur_mtok": "", "ia_tarifa_salida_eur_mtok": ""}, False),
    ({"ia_modo_coste": "cuota_fija", "ia_tarifa_entrada_eur_mtok": "", "ia_peticiones_mes": 300}, True),
])
def test_ia_configurada_solo_con_todo_lo_necesario(cambio, esperado):
    assert ia_ajustes.ia_configurada(_configurada(**cambio)) is esperado


# ── I31 (R2) y reglas de forma ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("campo, valor", [
    ("tarifa_entrada", "0"), ("tarifa_entrada", "0,00"), ("tarifa_salida", "0.0"),
    ("tarifa_entrada", "-1"), ("tarifa_salida", "1000.01"), ("tarifa_entrada", "abc"),
    ("tarifa_entrada", "NaN"), ("tarifa_salida", "Infinity"),
    ("presupuesto", "0"), ("presupuesto", "1001"), ("presupuesto", ""),
    ("peticiones_mes", "0"), ("peticiones_mes", "100001"), ("peticiones_mes", "2.5"),
    ("modelo", "modelo con espacio"), ("modelo", "m" * 101), ("modelo", "m;rm"),
    ("modo_coste", "gratis"),
])
async def test_tarifa_cero_se_rechaza_en_por_uso(espia, campo, valor):
    r = await _guardar(_s(), _form(**{campo: valor}))
    assert r.error and r.campo == campo
    assert valor not in r.error or valor in ("0", "")
    assert espia.guardados == [] and espia.borrados == []


@pytest.mark.asyncio
async def test_tarifas_con_coma_se_guardan_como_decimal_con_su_fecha(espia):
    r = await _guardar(_s(), _form(tarifa_entrada="0,27", tarifa_salida="1.10", presupuesto="7,5"))
    assert r.error is None
    [g] = espia.guardados
    assert g["ia_tarifa_entrada_eur_mtok"] == "0.27"
    assert g["ia_tarifa_salida_eur_mtok"] == "1.10"
    assert g["ia_presupuesto_mensual_eur"] == "7.5"
    assert g["ia_tarifas_fecha"] == "2026-12-08"


@pytest.mark.asyncio
async def test_tarifas_sin_cambiar_conservan_su_fecha(espia):
    s = _configurada()
    r = await _guardar(s, _form_desde(s, presupuesto="6"))
    assert r.error is None
    assert espia.guardados[0]["ia_tarifas_fecha"] == "2026-12-01"


@pytest.mark.asyncio
@pytest.mark.parametrize("falta, campo", [
    ({"tarifa_entrada": ""}, "tarifa_entrada"),
    ({"tarifa_salida": ""}, "tarifa_salida"),
    ({"modelo": ""}, "modelo"),
    ({"base_url": ""}, "base_url"),
    ({"api_key": ""}, "api_key"),
])
async def test_activar_en_por_uso_exige_todo(espia, falta, campo):
    datos = dict(enabled="true", base_url="https://api.a.example/v1", api_key=CLAVE, modelo="m-1",
                 tarifa_entrada="0.27", tarifa_salida="1.1") | falta
    r = await _guardar(_s(), _form(**datos))
    assert r.error and r.campo == campo
    assert espia.guardados == []


@pytest.mark.asyncio
async def test_activar_en_cuota_fija_exige_peticiones_y_no_tarifas(espia):
    datos = dict(enabled="true", base_url="https://api.a.example/v1", api_key=CLAVE, modelo="m-1",
                 modo_coste="cuota_fija")
    r = await _guardar(_s(), _form(**datos))
    assert r.error and r.campo == "peticiones_mes"
    r = await _guardar(_s(), _form(**datos, peticiones_mes="300",
                                   aviso_mostrado=_marca(_s(), "https://api.a.example/v1")))
    assert r.error is None
    [g] = espia.guardados
    assert g["ia_enabled"] is True and g["ia_peticiones_mes"] == 300 and g["ia_modo_coste"] == "cuota_fija"


@pytest.mark.asyncio
async def test_apagada_se_puede_guardar_incompleta(espia):
    r = await _guardar(_s(), _form(modelo="m-1"))
    assert r.error is None
    assert espia.guardados[0]["ia_enabled"] is False


# ── Dirección: sintaxis y clase al guardar (C2) ──────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("url, ips", [
    ("http://api.a.example/v1", ("93.184.216.34",)),       # http público
    ("https://api.a.example/v1", ("127.0.0.1",)),          # loopback
    ("https://api.a.example/v1", ("169.254.169.254",)),    # enlace local
    ("https://api.a.example/v1", ("93.184.216.34", "10.0.0.1")),  # mezcla
    ("https://u:p@api.a.example/v1", ("93.184.216.34",)),
    ("https://api.a.example/v1?k=1", ("93.184.216.34",)),
])
async def test_direccion_no_permitida_no_se_guarda(espia, url, ips):
    r = await _guardar(_s(), _form(base_url=url), ips=ips)
    assert r.error and r.campo == "base_url"
    assert "u:p" not in r.error and "k=1" not in r.error
    assert espia.guardados == []


@pytest.mark.asyncio
@pytest.mark.parametrize("url, ips, clase", [
    ("https://api.a.example/v1", ("93.184.216.34",), "publica"),
    ("http://ollama.lan:11434", ("192.168.1.20",), "privada"),
])
async def test_al_guardar_se_fija_la_clase_no_la_ip(espia, url, ips, clase):
    r = await _guardar(_s(), _form(base_url=url), ips=ips)
    assert r.error is None
    [g] = espia.guardados
    assert g["ia_base_url_clase"] == clase
    assert ips[0] not in repr(g)


# ── I20: cambiar el origen borra la clave ────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("nueva", [
    "https://api.b.example/v1",          # otro host
    "https://api.a.example:8443/v1",     # otro puerto
    "http://api.a.example/v1",           # otro esquema (resuelve a la LAN)
])
async def test_cambiar_origen_borra_la_clave(espia, nueva):
    s = _configurada(ia_enabled=False)
    r = await _guardar(s, _form_desde(s, base_url=nueva), ips=("192.168.1.9",) if nueva.startswith("http:") else ())
    assert r.error is None
    assert espia.borrados == ["ia_api_key"] and r.clave_borrada
    assert "vuelve a escribir la clave" in (r.aviso or "")
    assert espia.guardados[0].get("ia_api_key", "") == ""  # vacío = save() no lo toca


@pytest.mark.asyncio
@pytest.mark.parametrize("permiso", ["ia_redescubrir_permiso", "ia_itinerario_permiso"])
async def test_cambiar_origen_borra_el_permiso_de_cada_funcion(espia, permiso):
    marca = _marca(_configurada(), "https://api.a.example/v1")
    s = _configurada(ia_enabled=False, **{permiso: marca})
    r = await _guardar(s, _form_desde(s, base_url="https://api.b.example/v1", api_key=CLAVE_NUEVA))
    assert r.error is None
    assert espia.borrados == [permiso]
    assert espia.guardados[0]["ia_api_key"] == CLAVE_NUEVA


@pytest.mark.asyncio
@pytest.mark.parametrize("permiso", ["ia_redescubrir_permiso", "ia_itinerario_permiso"])
async def test_mismo_origen_conserva_el_permiso_de_cada_funcion(espia, permiso):
    marca = _marca(_configurada(), "https://api.a.example/v1")
    s = _configurada(ia_enabled=False, **{permiso: marca})
    r = await _guardar(s, _form_desde(s, base_url="https://api.a.example/v2", api_key=CLAVE_NUEVA))
    assert r.error is None and espia.borrados == []


@pytest.mark.asyncio
@pytest.mark.parametrize("misma", [
    "https://API.A.example/v1", "https://api.a.example./v1", "https://api.a.example:443/v1",
    "https://api.a.example/v2",          # otra ruta, mismo origen
])
async def test_mismo_origen_conserva_la_clave(espia, misma):
    s = _configurada(ia_enabled=False)
    r = await _guardar(s, _form_desde(s, base_url=misma))
    assert r.error is None and espia.borrados == [] and not r.clave_borrada


@pytest.mark.asyncio
async def test_origen_nuevo_con_clave_nueva_la_guarda_sin_borrar(espia):
    s = _configurada(ia_enabled=False)
    r = await _guardar(s, _form_desde(s, base_url="https://api.b.example/v1", api_key=CLAVE_NUEVA))
    assert r.error is None and espia.borrados == []
    assert espia.guardados[0]["ia_api_key"] == CLAVE_NUEVA


@pytest.mark.asyncio
async def test_activar_con_origen_nuevo_sin_clave_nueva_se_rechaza(espia):
    s = _configurada(ia_enabled=False)
    r = await _guardar(s, _form_desde(s, enabled="true", base_url="https://api.b.example/v1"))
    assert r.error and r.campo == "api_key"
    assert espia.guardados == [] and espia.borrados == []


# ── I23: sin el aviso no se activa ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("marca", ["", "1", "a" * 64])
async def test_ajustes_no_activa_sin_el_aviso_y_no_devuelve_la_clave(espia, marca):
    s = _configurada(ia_enabled=False)
    r = await _guardar(s, _form_desde(s, enabled="true", aviso_mostrado=marca, api_key=CLAVE_NUEVA))
    assert r.error is None
    assert espia.guardados[0]["ia_enabled"] is False
    assert r.destino_por_confirmar == "api.a.example"
    assert r.marca == _marca(s, "https://api.a.example/v1")
    assert CLAVE_NUEVA not in (r.aviso or "")


# ── Marca del aviso ligada al origen (decisión del PO, 2026-12-08) ────────────────────────────

@pytest.mark.asyncio
async def test_otro_origen_queda_desactivada_y_muestra_el_aviso_del_nuevo_destino(espia):
    s = _configurada()                                            # activa en api.a.example
    form = _form_desde(s, base_url="https://api.b.example/v1", api_key=CLAVE_NUEVA)
    r = await _guardar(s, form)                                   # la marca es la de api.a.example
    assert r.error is None
    assert espia.guardados[0]["ia_enabled"] is False
    assert espia.guardados[0]["ia_base_url"] == "https://api.b.example/v1"
    assert r.destino_por_confirmar == "api.b.example"
    assert "api.b.example" in r.aviso and "Guardar" in r.aviso
    # Segundo envío, con la marca del aviso nuevo: se activa.
    s2 = _configurada(ia_enabled=False, ia_base_url="https://api.b.example/v1", ia_api_key=CLAVE_NUEVA)
    r2 = await _guardar(s2, _form_desde(s2, enabled="true", aviso_mostrado=r.marca))
    assert r2.error is None and r2.destino_por_confirmar is None
    assert espia.guardados[1]["ia_enabled"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize("otro", [
    "https://api.b.example/v1", "https://api.a.example:8443/v1", "http://api.a.example/v1",
])
async def test_activar_con_la_marca_de_otro_origen_no_activa(espia, otro):
    s = _configurada(ia_enabled=False)
    ips = ("192.168.1.9",) if otro.startswith("http:") else ()
    r = await _guardar(s, _form_desde(s, enabled="true", base_url=otro, api_key=CLAVE_NUEVA), ips=ips)
    assert r.error is None and espia.guardados[0]["ia_enabled"] is False
    assert r.marca == _marca(s, otro) != _marca(s, s.ia_base_url)


@pytest.mark.asyncio
@pytest.mark.parametrize("misma", [
    "https://API.A.example/v1", "https://api.a.example./v1", "https://api.a.example:443/v1",
    "https://api.a.example/v2",
])
async def test_mismo_origen_escrito_de_otra_forma_no_pide_confirmar(espia, misma):
    s = _configurada(ia_enabled=False)
    r = await _guardar(s, _form_desde(s, enabled="true", base_url=misma))
    assert r.error is None and r.destino_por_confirmar is None
    assert espia.guardados[0]["ia_enabled"] is True


def test_la_marca_se_firma_con_la_secret_key_y_sin_ella_no_vale():
    d = ia_ajustes.direccion_de("https://api.a.example/v1")
    marca = ia_ajustes.marca_aviso(_s(), d)
    assert ia_ajustes.marca_valida(_s(), marca, d)
    assert not ia_ajustes.marca_valida(_s(secret_key="otra"), marca, d)
    assert not ia_ajustes.marca_valida(_s(), marca, ia_ajustes.direccion_de("https://api.b.example/v1"))
    assert ia_ajustes.marca_aviso(_s(secret_key=""), d) == ""
    assert not ia_ajustes.marca_valida(_s(secret_key=""), "", d)


# ── I35 (R3): contraseña actual con `auth_mode` ──────────────────────────────────────────────

CON_CONTRASENA = dict(auth_mode="password", auth_password_hash="hash")


@pytest.mark.asyncio
@pytest.mark.parametrize("cambio", [
    {"enabled": "true"},                                   # activar
    {"base_url": "https://api.a.example/v2"},              # cambiar la dirección
    {"api_key": CLAVE_NUEVA},                              # guardar la clave
])
async def test_activar_cambiar_direccion_o_guardar_clave_exigen_la_contrasena_actual_con_auth_mode(espia, cambio):
    s = _configurada(ia_enabled=False, **CON_CONTRASENA)
    r = await _guardar(s, _form_desde(s, **cambio))
    assert r.error and r.campo == "contrasena_actual"
    assert espia.guardados == [] and espia.comprobaciones == 0
    espia.reauth = ResultadoReauth(Reauth.INCORRECTA)
    r = await _guardar(s, _form_desde(s, contrasena_actual="mala", **cambio))
    assert r.error and r.campo == "contrasena_actual" and "mala" not in r.error
    assert espia.guardados == []
    espia.reauth = ResultadoReauth(Reauth.BLOQUEADA, 2_000_000_000.0)
    r = await _guardar(s, _form_desde(s, contrasena_actual="buena", **cambio))
    assert r.error and espia.guardados == []
    espia.reauth = ResultadoReauth(Reauth.OK)
    r = await _guardar(s, _form_desde(s, contrasena_actual="buena", **cambio))
    assert r.error is None and len(espia.guardados) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("cambio", [
    {"enabled": ""},                                       # apagar
    {"modelo": "otro-modelo"},
    {"presupuesto": "8"},
    {"tarifa_entrada": "0.3"},
    {},                                                    # guardar sin cambios
])
async def test_apagar_o_cambiar_lo_demas_no_pide_la_contrasena(espia, cambio):
    s = _configurada(**CON_CONTRASENA)
    r = await _guardar(s, _form_desde(s, **cambio))
    assert r.error is None and espia.comprobaciones == 0


@pytest.mark.asyncio
async def test_sin_contrasena_configurada_no_se_pide(espia):
    s = _configurada(ia_enabled=False)
    r = await _guardar(s, _form_desde(s, enabled="true", api_key=CLAVE_NUEVA))
    assert r.error is None and espia.comprobaciones == 0


@pytest.mark.asyncio
async def test_la_forma_se_valida_antes_de_gastar_un_intento_de_contrasena(espia):
    s = _configurada(ia_enabled=False, **CON_CONTRASENA)
    r = await _guardar(s, _form_desde(s, enabled="true", tarifa_entrada="0", contrasena_actual="x"))
    assert r.campo == "tarifa_entrada" and espia.comprobaciones == 0


# ── Router y tarjeta ─────────────────────────────────────────────────────────────────────────

class _FakeSession:
    def __init__(self):
        self._row = MagicMock(values={})

    async def execute(self, _statement):
        result = MagicMock()
        result.scalar_one_or_none = MagicMock(return_value=self._row)
        return result

    def add(self, obj):
        pass

    async def flush(self):
        return None


@pytest.fixture
def cliente(monkeypatch):
    from zascarr.services.runtime_settings import _ALL_FIELDS
    s = get_settings()
    originales = {campo: getattr(s, campo) for campo in _ALL_FIELDS if hasattr(s, campo)}
    originales |= {c: getattr(s, c) for c in ("auth_mode", "auth_password_hash")}
    monkeypatch.setattr(ia_ajustes, "_resolutor_por_defecto", _resolutor())
    s.secret_key = "clave-de-firma-de-prueba"
    sesion = _FakeSession()

    async def _get_db():
        yield sesion
    app.dependency_overrides[get_db] = _get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
        for campo, valor in originales.items():
            setattr(s, campo, valor)


def _tarjeta(html: str) -> str:
    m = re.search(r'<fieldset[^>]*id="ajustes-ia".*?</fieldset>', html, re.S)
    assert m, "falta la tarjeta de IA"
    return m.group(0)


def test_tarjeta_muestra_el_aviso_con_su_marca_y_no_devuelve_la_clave(cliente):
    s = get_settings()
    s.ia_base_url, s.ia_base_url_clase, s.ia_api_key = "https://api.a.example/v1", "publica", CLAVE
    html = cliente.get("/ui/ajustes").text
    tarjeta = _tarjeta(html)
    assert "Investigar con IA" in tarjeta
    assert "Se enviarán a api.a.example los datos indicados de tus tebeos" in tarjeta
    assert "no se puede garantizar que el contenido no la incluya" in tarjeta
    assert "quién lo escaneó o de dónde salió" in tarjeta
    assert 'name="aviso_mostrado"' in tarjeta
    assert "no es una garantía del importe facturado" in tarjeta
    assert "fija también un límite en tu proveedor" in tarjeta
    assert CLAVE not in html
    assert re.search(r'<input[^>]*name="api_key"[^>]*>', tarjeta)
    assert not re.search(r'<input[^>]*name="api_key"[^>]*value=', tarjeta)


def test_tarjeta_sin_proveedor_preconfigurado_ni_vocabulario_tecnico(cliente):
    tarjeta = _tarjeta(cliente.get("/ui/ajustes").text)
    visible = re.sub(r"<[^>]+>", " ", tarjeta).lower()
    for prohibido in ("deepseek", "openai", "token", "agente", "llm"):
        assert prohibido not in visible, prohibido
    assert not re.search(r'name="base_url"[^>]*value="[^"]+"', tarjeta)


def test_tarjeta_avisa_de_http_y_de_falta_de_contrasena(cliente):
    s = get_settings()
    s.auth_mode, s.auth_password_hash = "none", ""
    s.ia_base_url, s.ia_base_url_clase = "http://ollama.lan:11434", "privada"
    tarjeta = _tarjeta(cliente.get("/ui/ajustes").text)
    assert "Con http:// los datos viajan sin cifrar por tu red." in tarjeta
    assert "primero ponle una contraseña a ZascArr" in tarjeta


def test_router_guarda_y_la_respuesta_no_lleva_la_clave(cliente):
    datos = {"base_url": "https://api.a.example/v1", "api_key": CLAVE_NUEVA, "modelo": "m-1",
             "modo_coste": "por_uso", "tarifa_entrada": "0.27", "tarifa_salida": "1.1",
             "presupuesto": "5", "enabled": "true"}
    # Primer envío, sin aviso de ese destino: se guarda apagada y se pinta el aviso nuevo.
    r = cliente.post("/ui/ajustes/guardar/ia", data=datos | {"aviso_mostrado": ""})
    assert r.status_code == 200 and CLAVE_NUEVA not in r.text
    assert get_settings().ia_enabled is False
    assert "Se enviarán a api.a.example los datos indicados" in r.text
    assert "todavía sin activar" in r.text and "ya activo" not in r.text
    m = re.search(r'<div id="ia-aviso"[^>]*hx-swap-oob="true"', r.text)
    assert m, "el aviso del nuevo destino va fuera de banda"
    marca = re.search(r'name="aviso_mostrado" value="([0-9a-f]{64})"', r.text).group(1)
    # Segundo envío, con esa marca: se activa.
    r = cliente.post("/ui/ajustes/guardar/ia", data=datos | {"aviso_mostrado": marca, "api_key": ""})
    assert r.status_code == 200 and CLAVE_NUEVA not in r.text
    s = get_settings()
    assert s.ia_enabled is True and s.ia_api_key == CLAVE_NUEVA and s.ia_base_url_clase == "publica"
    assert r.headers.get("cache-control") == "no-store"


def test_tarjeta_pinta_la_marca_del_origen_guardado(cliente):
    s = get_settings()
    s.ia_base_url, s.ia_base_url_clase = "https://api.a.example/v1", "publica"
    tarjeta = _tarjeta(cliente.get("/ui/ajustes").text)
    esperada = ia_ajustes.marca_aviso(s, ia_ajustes.direccion_de(s.ia_base_url))
    assert f'name="aviso_mostrado" value="{esperada}"' in tarjeta


def test_router_error_no_devuelve_lo_escrito(cliente):
    r = cliente.post("/ui/ajustes/guardar/ia", data={
        "base_url": "https://api.a.example/v1", "api_key": CLAVE_NUEVA, "modelo": "m-1",
        "tarifa_entrada": "0", "tarifa_salida": "1.1", "presupuesto": "5", "enabled": "true",
        "aviso_mostrado": "1"})
    assert r.status_code == 200
    assert CLAVE_NUEVA not in r.text
    assert get_settings().ia_api_key != CLAVE_NUEVA


def test_router_parametros_todos_str_form_vacio_sin_restricciones():
    """Como Seguridad (AC-08): un 422 de FastAPI devolvería lo escrito (la clave)."""
    from zascarr.web.ajustes import guardar_ia
    for nombre, p in inspect.signature(guardar_ia).parameters.items():
        if nombre in {"request", "db"}:
            continue
        assert p.annotation in (str, "str"), nombre
        assert getattr(p.default, "default", None) == "", nombre
        assert not getattr(p.default, "metadata", None), nombre


# ── Condiciones de SecOps sobre 9bb05cc3 ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_k2_la_clave_se_borra_antes_de_guardar_el_origen_nuevo(espia):
    s = _configurada(ia_enabled=False)
    r = await _guardar(s, _form_desde(s, base_url="https://api.b.example/v1"))
    assert r.error is None and espia.orden == ["borrar", "save"]


@pytest.mark.asyncio
@pytest.mark.parametrize("cambio", [
    {"base_url": "https://interno.example/v1"},
    {"enabled": "true"},                                  # activar, misma dirección
    {"api_key": CLAVE_NUEVA, "base_url": "https://interno.example/v1"},
])
async def test_k4_sin_la_contrasena_no_se_resuelve_ningun_nombre(espia, cambio):
    s = _configurada(ia_enabled=False, **CON_CONTRASENA)
    resoluciones = []

    async def resolver(host, puerto):
        resoluciones.append(host)
        return ["10.0.0.1", "93.184.216.34"]
    r = await ia_ajustes.guardar_ia(MagicMock(), _form_desde(s, **cambio), settings=s,
                                    resolutor=resolver, hoy=HOY)
    assert r.campo == "contrasena_actual"
    assert resoluciones == [] and espia.guardados == []


@pytest.mark.asyncio
async def test_k4_misma_direccion_con_clase_cambiada_pide_la_contrasena(espia):
    s = _configurada(**CON_CONTRASENA)
    r = await _guardar(s, _form_desde(s), ips=("192.168.1.9",))
    assert r.campo == "contrasena_actual" and espia.guardados == []


@pytest.mark.asyncio
@pytest.mark.parametrize("clave", ["sk con espacio", "sk-ñandú", "sk-" + "x" * 498, "sk\x00a"])
async def test_k5_forma_de_la_clave(espia, clave):
    r = await _guardar(_s(), _form(api_key=clave))
    assert r.campo == "api_key" and clave not in r.error
    assert espia.guardados == []

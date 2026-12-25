# ruff: noqa: E501
"""BL-IA03, pieza B: cliente del proveedor de IA (especificación §5 y §5.1; ADR 0031 C2, C6, C8).

Ninguna prueba sale a la red: el resolutor es un doble y el transporte, `httpx.MockTransport`.
"""
from __future__ import annotations

import asyncio
import json
import ssl
from types import SimpleNamespace

import httpx
import pytest
import structlog

from zascarr.services import ia_proveedor as ip

CLAVE = "sk-clave-secreta-de-prueba"


def _ajustes(url="https://api.proveedor.example/v1", clase="publica", clave=CLAVE, modelo="m-1",
             activada=True):
    """Ajustes completos: `llamar` exige `ia_configurada` (K2)."""
    return SimpleNamespace(
        ia_enabled=activada, ia_base_url=url, ia_base_url_clase=clase, ia_api_key=clave,
        ia_modelo=modelo, ia_modo_coste="por_uso", ia_tarifa_entrada_eur_mtok="0.27",
        ia_tarifa_salida_eur_mtok="1.1", ia_peticiones_mes=0)


CUERPO = b'{"model":"m-1","messages":[]}'


def _resolutor(*ips):
    async def resolver(host, puerto):
        return list(ips)
    return resolver


def _respuesta_ok(texto="{}", usage=None):
    cuerpo = {"choices": [{"message": {"content": texto}}]}
    if usage is not None:
        cuerpo["usage"] = usage
    return httpx.Response(200, json=cuerpo)


class _Registro:
    """Transporte simulado que anota cada petición."""

    def __init__(self, responder):
        self.peticiones: list[httpx.Request] = []
        self._responder = responder

    def crear(self):
        def manejar(peticion):
            self.peticiones.append(peticion)
            return self._responder(peticion)
        return httpx.AsyncClient(transport=httpx.MockTransport(manejar), follow_redirects=False,
                                 trust_env=False)


async def _llamar(registro, ajustes=None, ips=("93.184.216.34",)):
    return await ip.llamar(CUERPO, settings=ajustes or _ajustes(),
                           resolutor=_resolutor(*ips), crear_cliente=registro.crear)


# ── I19: C2 (sintaxis, clase, rebinding), SNI, certificado y redirecciones ─────────────────────

@pytest.mark.parametrize("url, codigo", [
    ("ftp://h.example/v1", "esquema"),
    ("https://usuario:clave@h.example/v1", "credenciales_en_la_url"),
    ("https://h.example/v1?x=1", "query_o_fragmento"),
    ("https://h.example/v1?", "query_o_fragmento"),
    ("https://h.example/v1#a", "query_o_fragmento"),
    ("https://h.example/v1#", "query_o_fragmento"),
    ("https://h.example/v 1", "caracteres_de_control"),
    ("https://hé.example/v1", "host"),
    ("https://h.example:0/v1", "puerto"),
    ("https://" + "a" * 500 + ".example", "longitud"),
    ("", "longitud"),
])
def test_cliente_c2_sintaxis_rechazada_con_codigo_sin_la_url(url, codigo):
    with pytest.raises(ip.DireccionNoPermitidaError) as e:
        ip.analizar_direccion(url)
    assert str(e.value) == codigo


def test_cliente_c2_sintaxis_aceptada_conserva_ruta_y_puerto_efectivo():
    d = ip.analizar_direccion("HTTPS://API.Proveedor.example./v1/")
    assert (d.esquema, d.host, d.puerto, d.ruta) == ("https", "api.proveedor.example", 443, "/v1")
    d = ip.analizar_direccion("http://192.168.1.50:11434")
    assert (d.esquema, d.host, d.puerto, d.ruta) == ("http", "192.168.1.50", 11434, "")


@pytest.mark.parametrize("dir_ip, clase", [
    ("93.184.216.34", "publica"), ("2606:4700::1111", "publica"),
    ("10.0.0.5", "privada"), ("172.20.0.1", "privada"), ("192.168.1.50", "privada"),
    ("fd00::5", "privada"),
    ("127.0.0.1", None), ("::1", None), ("169.254.1.1", None), ("fe80::1", None),
    ("224.0.0.1", None), ("ff02::1", None), ("0.0.0.0", None), ("::", None),
    ("100.64.0.1", None), ("192.0.2.1", None), ("::ffff:127.0.0.1", None),
])
def test_cliente_c2_clase_de_cada_direccion(dir_ip, clase):
    assert ip.clase_de(dir_ip) == clase


@pytest.mark.asyncio
@pytest.mark.parametrize("url, ips, esperado", [
    ("https://h.example/v1", ("93.184.216.34",), "publica"),
    ("https://h.example/v1", ("192.168.1.5",), "privada"),
    ("http://h.lan:11434", ("192.168.1.5",), "privada"),
    ("http://h.example/v1", ("93.184.216.34",), "http_publico"),
    ("https://h.example/v1", ("127.0.0.1",), "direccion_no_permitida"),
    ("https://h.example/v1", ("169.254.169.254",), "direccion_no_permitida"),
    ("https://h.example/v1", ("93.184.216.34", "192.168.1.5"), "clase_mixta"),
    ("https://h.example/v1", (), "no_resuelve"),
])
async def test_cliente_c2_clasificar_loopback_http_publico_y_mezcla(url, ips, esperado):
    direccion = ip.analizar_direccion(url)
    if esperado in ("publica", "privada"):
        assert await ip.clasificar(direccion, _resolutor(*ips)) == esperado
    else:
        with pytest.raises(ip.DireccionNoPermitidaError) as e:
            await ip.clasificar(direccion, _resolutor(*ips))
        assert str(e.value) == esperado


@pytest.mark.asyncio
async def test_cliente_c2_https_conecta_a_la_ip_validada_con_sni_host_y_clave_en_cabecera():
    registro = _Registro(lambda r: _respuesta_ok("hola", {"prompt_tokens": 10, "completion_tokens": 3}))
    r = await _llamar(registro)
    assert (r.texto, r.tokens_entrada, r.tokens_salida) == ("hola", 10, 3)
    [p] = registro.peticiones
    assert p.method == "POST"
    assert str(p.url) == "https://93.184.216.34/v1/chat/completions"
    assert p.headers["host"] == "api.proveedor.example"
    assert p.extensions.get("sni_hostname") == "api.proveedor.example"
    assert p.headers["authorization"] == f"Bearer {CLAVE}"
    assert CLAVE not in str(p.url)
    assert p.content == CUERPO  # K1: tal cual, sin volver a serializar


@pytest.mark.asyncio
async def test_cliente_c2_ipv6_y_puerto_explicito_en_la_autoridad():
    registro = _Registro(lambda r: _respuesta_ok())
    await _llamar(registro, _ajustes(url="http://ollama.lan:11434", clase="privada"), ips=("fd00::5",))
    [p] = registro.peticiones
    assert str(p.url) == "http://[fd00::5]:11434/chat/completions"
    assert p.headers["host"] == "ollama.lan:11434"
    assert "sni_hostname" not in p.extensions


@pytest.mark.asyncio
async def test_cliente_c2_ip_v6_escrita_va_entre_corchetes_en_host_y_sin_sni():
    registro = _Registro(lambda r: _respuesta_ok())
    await _llamar(registro, _ajustes(url="https://[fd00::5]:8443/v1", clase="privada"),
                  ips=("fd00::5",))
    [p] = registro.peticiones
    assert str(p.url) == "https://[fd00::5]:8443/v1/chat/completions"
    assert p.headers["host"] == "[fd00::5]:8443"
    assert "sni_hostname" not in p.extensions


@pytest.mark.asyncio
async def test_cliente_c2_el_cliente_por_defecto_verifica_el_certificado_y_no_usa_el_entorno():
    async with ip._cliente_por_defecto() as cliente:
        assert cliente._trust_env is False
        assert cliente.follow_redirects is False
        contexto = cliente._transport._pool._ssl_context
        assert contexto.verify_mode == ssl.CERT_REQUIRED
        assert contexto.check_hostname is True


@pytest.mark.asyncio
@pytest.mark.parametrize("clase_guardada, ips", [
    ("publica", ("192.168.1.5",)),       # rebinding hacia la LAN
    ("privada", ("93.184.216.34",)),     # una dirección de la LAN que ahora resuelve fuera
])
async def test_cliente_c2_rebinding_cambio_de_clase_no_envia(clase_guardada, ips):
    registro = _Registro(lambda r: _respuesta_ok())
    with pytest.raises(ip.ErrorProveedor) as e:
        await _llamar(registro, _ajustes(clase=clase_guardada), ips=ips)
    assert e.value.codigo == "clase_cambiada"
    assert registro.peticiones == []


@pytest.mark.asyncio
async def test_cliente_c2_loopback_en_cada_peticion_no_envia():
    registro = _Registro(lambda r: _respuesta_ok())
    with pytest.raises(ip.ErrorProveedor) as e:
        await _llamar(registro, ips=("127.0.0.1",))
    assert e.value.codigo == "direccion_no_permitida"
    assert registro.peticiones == []


@pytest.mark.asyncio
async def test_cliente_c2_redireccion_no_se_sigue():
    registro = _Registro(lambda r: httpx.Response(302, headers={"location": "http://127.0.0.1/"}))
    with pytest.raises(ip.ErrorProveedor) as e:
        await _llamar(registro)
    assert (e.value.codigo, e.value.estado) == ("redireccion", 302)
    assert len(registro.peticiones) == 1


@pytest.mark.asyncio
async def test_cliente_sin_clave_no_envia():
    registro = _Registro(lambda r: _respuesta_ok())
    with pytest.raises(ip.ErrorProveedor) as e:
        await _llamar(registro, _ajustes(clave=""))
    assert e.value.codigo == "no_configurada"
    assert registro.peticiones == []


@pytest.mark.asyncio
@pytest.mark.parametrize("respuesta, codigo", [
    (httpx.Response(200, content=b"no es json"), "respuesta_no_valida"),
    (httpx.Response(200, json={"choices": []}), "respuesta_no_valida"),
    (httpx.Response(200, json={"choices": [{"message": {"content": 5}}]}), "respuesta_no_valida"),
    (httpx.Response(200, content=b"x" * (64 * 1024 + 1)), "demasiado_grande"),
    (httpx.Response(200, headers={"content-length": str(10**6)}, content=b"{}"), "demasiado_grande"),
])
async def test_cliente_respuesta_no_valida_o_demasiado_grande(respuesta, codigo):
    registro = _Registro(lambda r: respuesta)
    with pytest.raises(ip.ErrorProveedor) as e:
        await _llamar(registro)
    assert e.value.codigo == codigo


@pytest.mark.asyncio
@pytest.mark.parametrize("usage", [None, {}, {"prompt_tokens": -1, "completion_tokens": "3"},
                                   {"prompt_tokens": True, "completion_tokens": 2.5}])
async def test_cliente_usage_ausente_o_no_valido_da_none(usage):
    registro = _Registro(lambda r: _respuesta_ok("ok", usage))
    r = await _llamar(registro)
    assert (r.tokens_entrada, r.tokens_salida) == (None, None)


@pytest.mark.asyncio
async def test_cliente_plazo_de_45_s(monkeypatch):
    assert ip.TIEMPO_TOTAL_S == 45.0
    monkeypatch.setattr(ip, "TIEMPO_TOTAL_S", 0.05)

    async def lento(peticion):
        await asyncio.sleep(1)
        return _respuesta_ok()

    def crear():
        return httpx.AsyncClient(transport=httpx.MockTransport(lento), trust_env=False)
    with pytest.raises(ip.ErrorProveedor) as e:
        await ip.llamar(CUERPO, settings=_ajustes(), resolutor=_resolutor("93.184.216.34"),
                        crear_cliente=crear)
    assert e.value.codigo == "plazo"


def test_cliente_topes_declarados():
    assert ip.MAX_BYTES_RESPUESTA == 64 * 1024
    assert ip.TIEMPO_TOTAL_S == 45.0


@pytest.mark.asyncio
async def test_cliente_semaforo_de_una_peticion_simultanea():
    activas = 0
    maximo = 0

    async def manejar(peticion):
        nonlocal activas, maximo
        activas += 1
        maximo = max(maximo, activas)
        await asyncio.sleep(0.02)
        activas -= 1
        return _respuesta_ok()

    def crear():
        return httpx.AsyncClient(transport=httpx.MockTransport(manejar), trust_env=False)
    await asyncio.gather(*(ip.llamar(CUERPO, settings=_ajustes(), resolutor=_resolutor("93.184.216.34"),
                                     crear_cliente=crear) for _ in range(4)))
    assert maximo == 1


# ── I32 (parte del cliente, R5): sin reintentos; cada petición es una llamada ──────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("responder", [
    lambda r: httpx.Response(500),
    lambda r: httpx.Response(429, headers={"retry-after": "1"}),
    lambda r: httpx.Response(503),
])
async def test_sin_reintentos_cada_peticion_es_una_llamada_con_su_reserva(responder):
    registro = _Registro(responder)
    with pytest.raises(ip.ErrorProveedor) as e:
        await _llamar(registro)
    assert e.value.codigo == "http"
    assert len(registro.peticiones) == 1


@pytest.mark.asyncio
async def test_sin_reintentos_ante_error_de_red():
    llamadas = 0

    def falla(peticion):
        nonlocal llamadas
        llamadas += 1
        raise httpx.ConnectError("conexión rechazada en 10.0.0.9", request=peticion)

    def crear():
        return httpx.AsyncClient(transport=httpx.MockTransport(falla), trust_env=False)
    with pytest.raises(ip.ErrorProveedor) as e:
        await ip.llamar(CUERPO, settings=_ajustes(), resolutor=_resolutor("93.184.216.34"),
                        crear_cliente=crear)
    assert e.value.codigo == "red"
    assert llamadas == 1


# ── I21: logs sin texto enviado, clave, cuerpo de error ni excepción ───────────────────────────

SECRETO_CUERPO = "TITULO-ENVIADO-XYZ"
SECRETO_ERROR = "CUERPO-DE-ERROR-ABC"
SECRETO_EXC = "TEXTO-DE-EXCEPCION-QWE"


@pytest.mark.asyncio
@pytest.mark.parametrize("responder", [
    lambda r: _respuesta_ok(f"respuesta {SECRETO_ERROR}", {"prompt_tokens": 7, "completion_tokens": 2}),
    lambda r: httpx.Response(401, text=SECRETO_ERROR),
    lambda r: httpx.Response(200, text=SECRETO_ERROR),
])
async def test_logs_sin_texto_enviado_clave_cuerpo_de_error_ni_excepcion(responder):
    registro = _Registro(responder)
    with structlog.testing.capture_logs() as logs:
        try:
            await ip.llamar(json.dumps({"messages": [{"role": "user", "content": SECRETO_CUERPO}]}).encode(),
                            settings=_ajustes(), resolutor=_resolutor("93.184.216.34"),
                            crear_cliente=registro.crear)
        except ip.ErrorProveedor as e:
            assert SECRETO_ERROR not in str(e) and SECRETO_ERROR not in repr(e)
            assert e.__cause__ is None and (e.__context__ is None or e.__suppress_context__)
    volcado = repr(logs)
    for secreto in (SECRETO_CUERPO, SECRETO_ERROR, CLAVE, "/v1", "93.184.216.34"):
        assert secreto not in volcado
    [evento] = [x for x in logs if x["event"] == "ia.llamada"]
    assert set(evento) - {"event", "log_level"} == {
        "funcion", "host", "duracion_ms", "tokens_entrada", "tokens_salida", "resultado",
        "motivo_fin", "tokens_razonamiento", "caracteres_contenido"}
    assert evento["host"] == "api.proveedor.example"


@pytest.mark.asyncio
async def test_logs_de_una_excepcion_de_red_solo_el_tipo():
    def falla(peticion):
        raise httpx.ConnectError(SECRETO_EXC, request=peticion)

    def crear():
        return httpx.AsyncClient(transport=httpx.MockTransport(falla), trust_env=False)
    with structlog.testing.capture_logs() as logs, pytest.raises(ip.ErrorProveedor) as e:
        await ip.llamar(CUERPO, settings=_ajustes(), resolutor=_resolutor("93.184.216.34"),
                        crear_cliente=crear)
    assert SECRETO_EXC not in repr(logs)
    assert SECRETO_EXC not in str(e.value)
    assert e.value.__cause__ is None


# ── Condiciones de SecOps sobre 9bb05cc3 ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_k1_cuerpo_de_32_kib_se_envia_tal_cual_y_uno_mayor_no_sale():
    from zascarr.services.ia_mensaje import TOPE_BYTES
    justo = b'{"x":"' + b"a" * (TOPE_BYTES - 8) + b'"}'
    assert len(justo) == TOPE_BYTES
    registro = _Registro(lambda r: _respuesta_ok())
    await ip.llamar(justo, settings=_ajustes(), resolutor=_resolutor("93.184.216.34"),
                    crear_cliente=registro.crear)
    assert registro.peticiones[0].content == justo
    resoluciones = 0

    async def contar(host, puerto):
        nonlocal resoluciones
        resoluciones += 1
        return ["93.184.216.34"]
    for malo in (justo + b" ", {"model": "m-1"}, "texto"):
        with pytest.raises(ip.ErrorProveedor) as e:
            await ip.llamar(malo, settings=_ajustes(), resolutor=contar, crear_cliente=registro.crear)
        assert e.value.codigo == "cuerpo_no_valido"
    assert resoluciones == 0 and len(registro.peticiones) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("cambio", [{"activada": False}, {"modelo": ""}, {"clase": ""}])
async def test_k2_sin_ia_configurada_no_hay_trafico(cambio):
    registro = _Registro(lambda r: _respuesta_ok())
    with pytest.raises(ip.ErrorProveedor) as e:
        await _llamar(registro, _ajustes(**cambio))
    assert e.value.codigo == "no_configurada"
    assert registro.peticiones == []


@pytest.mark.asyncio
async def test_k3_excepcion_ajena_a_httpx_sale_como_red_sin_su_texto():
    def crear():
        raise RuntimeError(SECRETO_EXC)
    with structlog.testing.capture_logs() as logs, pytest.raises(ip.ErrorProveedor) as e:
        await ip.llamar(CUERPO, settings=_ajustes(), resolutor=_resolutor("93.184.216.34"),
                        crear_cliente=crear)
    assert e.value.codigo == "red" and e.value.__cause__ is None
    assert SECRETO_EXC not in str(e.value) and SECRETO_EXC not in repr(logs)
    [evento] = [x for x in logs if x["event"] == "ia.llamada"]
    assert evento["resultado"] == "red"


@pytest.mark.asyncio
async def test_k6_ajustes_cambiados_durante_la_resolucion_no_cambian_la_clave_enviada():
    """K6: la dirección, la clase y la clave se leen de una vez antes de resolver."""
    ajustes = _ajustes(url="https://viejo.example/v1")

    async def resolver_y_cambiar(host, puerto):
        ajustes.ia_base_url = "https://nuevo.example/v1"
        ajustes.ia_api_key = "CLAVE-NUEVA"
        ajustes.ia_base_url_clase = "privada"
        return ["93.184.216.34"]
    registro = _Registro(lambda r: _respuesta_ok())
    await ip.llamar(CUERPO, settings=ajustes, resolutor=resolver_y_cambiar,
                    crear_cliente=registro.crear)
    [p] = registro.peticiones
    assert p.headers["authorization"] == f"Bearer {CLAVE}"
    assert p.headers["host"] == "viejo.example"


# ── §6.7.3: los ajustes vigentes se comprueban justo antes de cada envío (condición de F3) ──────

@pytest.mark.parametrize("vigentes, codigo", [
    (_ajustes(activada=False), "no_configurada"),
    (_ajustes(modelo=""), "no_configurada"),
    (_ajustes(modelo="m-2"), "ajustes_cambiados"),
    (_ajustes(url="https://api.otro.example/v1"), "ajustes_cambiados"),
    (_ajustes(clase="privada"), "ajustes_cambiados"),
    (_ajustes(clave="sk-otra-clave"), "ajustes_cambiados"),
])
@pytest.mark.asyncio
async def test_llamar_comprueba_los_ajustes_vigentes_antes_de_enviar(vigentes, codigo):
    registro = _Registro(lambda p: _respuesta_ok())
    with pytest.raises(ip.ErrorProveedor) as e:
        await ip.llamar(CUERPO, settings=_ajustes(), vigentes=vigentes,
                        resolutor=_resolutor("93.184.216.34"), crear_cliente=registro.crear)
    assert e.value.codigo == codigo
    assert registro.peticiones == []


@pytest.mark.asyncio
async def test_llamar_con_ajustes_vigentes_iguales_envia():
    registro = _Registro(lambda p: _respuesta_ok())
    await ip.llamar(CUERPO, settings=_ajustes(), vigentes=_ajustes(),
                    resolutor=_resolutor("93.184.216.34"), crear_cliente=registro.crear)
    assert len(registro.peticiones) == 1


# ── BL-IA06 C2: diagnóstico de la respuesta (solo para el registro local) ──────────────────────

def _cuerpo_con(**eleccion):
    return json.dumps({"choices": [eleccion],
                       "usage": {"prompt_tokens": 9, "completion_tokens": 8,
                                 "completion_tokens_details": {"reasoning_tokens": 5}}}).encode()


def test_p2_lee_el_motivo_de_fin_de_la_lista_cerrada_y_los_tokens_de_razonamiento():
    r = ip._leer_respuesta(_cuerpo_con(message={"content": "{}"}, finish_reason="length"))
    assert (r.texto, r.motivo_fin, r.tokens_razonamiento, r.caracteres_contenido) == ("{}", "length", 5, 2)
    for raro in ("me_lo_invento", 7, None):
        assert ip._leer_respuesta(_cuerpo_con(message={"content": "{}"}, finish_reason=raro)).motivo_fin is None
    sin_detalle = json.dumps({"choices": [{"message": {"content": "{}"}}], "usage": {"completion_tokens": 3}}).encode()
    assert ip._leer_respuesta(sin_detalle).tokens_razonamiento is None
    malo = json.dumps({"choices": [{"message": {"content": "{}"}}],
                       "usage": {"completion_tokens_details": {"reasoning_tokens": -1}}}).encode()
    assert ip._leer_respuesta(malo).tokens_razonamiento is None


def test_p2_un_contenido_nulo_solo_vale_si_el_motivo_de_fin_es_length():
    r = ip._leer_respuesta(_cuerpo_con(message={"content": None}, finish_reason="length"))
    assert (r.texto, r.motivo_fin, r.caracteres_contenido) == ("", "length", 0)
    for fin in ("stop", None):
        with pytest.raises(ip.ErrorProveedor) as e:
            ip._leer_respuesta(_cuerpo_con(message={"content": None}, finish_reason=fin))
        assert e.value.codigo == "respuesta_no_valida"


@pytest.mark.asyncio
async def test_p3_el_registro_lleva_el_diagnostico_y_nunca_el_contenido():
    texto = "CONTENIDO-SECRETO-ZZZ"
    cuerpo = {"choices": [{"message": {"content": texto}, "finish_reason": "stop"}],
              "usage": {"prompt_tokens": 7, "completion_tokens": 2,
                        "completion_tokens_details": {"reasoning_tokens": 1}}}
    registro = _Registro(lambda r: httpx.Response(200, json=cuerpo))
    with structlog.testing.capture_logs() as logs:
        await ip.llamar(CUERPO, settings=_ajustes(), resolutor=_resolutor("93.184.216.34"),
                        crear_cliente=registro.crear)
    [evento] = [x for x in logs if x["event"] == "ia.llamada"]
    assert (evento["motivo_fin"], evento["tokens_razonamiento"], evento["caracteres_contenido"]) == ("stop", 1, len(texto))
    assert texto not in repr(logs)

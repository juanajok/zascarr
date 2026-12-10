# ruff: noqa: E501
"""BL-IA03 §9.1: el cliente del proveedor contra un servidor TLS real en `127.0.0.1`.

El código de producción no cambia. La prueba sustituye el resolutor (una dirección privada), el
destino TCP (se desvía al servidor local: el cliente rechaza el loopback) y **añade** a las
autoridades de confianza la de la prueba. Nada sale de la máquina.
"""
from __future__ import annotations

import asyncio
import json
import shutil
import ssl
import subprocess
from contextlib import asynccontextmanager
from decimal import Decimal

import httpcore
import pytest

from tests.test_g0b_subordenes import CATALOGO, FUENTES, S_A, S_B, _cargar, _filas, _rellenar
from tests.test_investigar_pendiente import _ajustes, _contexto
from zascarr.services import ia_proveedor as ip

OPENSSL = shutil.which("openssl")
pytestmark = pytest.mark.skipif(not OPENSSL, reason="requiere openssl para crear los certificados")

NOMBRE = "proveedor.prueba.test"
IP_VALIDADA = "192.168.77.10"
CLAVE = "sk-clave-secreta-de-prueba"
CUERPO = b'{"model":"m-1","messages":[]}'


def _openssl(*args, cwd):
    subprocess.run([OPENSSL, *args], cwd=cwd, check=True, capture_output=True)  # noqa: S603


def _autoridad(carpeta, nombre):
    _openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "30", "-subj", f"/CN={nombre}",
             "-addext", "basicConstraints=critical,CA:TRUE",
             "-addext", "keyUsage=critical,keyCertSign,cRLSign",
             "-keyout", f"{nombre}.key", "-out", f"{nombre}.pem", cwd=carpeta)


def _certificado(carpeta, nombre_fichero, dns, autoridad, *, caducado=False):
    (carpeta / f"{nombre_fichero}.ext").write_text(
        f"subjectAltName=DNS:{dns}\nbasicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n"
        "authorityKeyIdentifier=keyid\nsubjectKeyIdentifier=hash\n", encoding="utf-8")
    _openssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", f"/CN={dns}",
             "-keyout", f"{nombre_fichero}.key", "-out", f"{nombre_fichero}.csr", cwd=carpeta)
    if not caducado:
        _openssl("x509", "-req", "-in", f"{nombre_fichero}.csr", "-CA", f"{autoridad}.pem",
                 "-CAkey", f"{autoridad}.key", "-CAcreateserial", "-extfile",
                 f"{nombre_fichero}.ext", "-days", "30", "-out", f"{nombre_fichero}.pem", cwd=carpeta)
        return
    # `openssl ca` fija las fechas en cualquier versión (`x509 -not_after` es de la 3.4).
    (carpeta / "indice.txt").write_text("", encoding="utf-8")
    (carpeta / "ca.cnf").write_text(
        "[ca]\ndefault_ca=p\n[p]\ndatabase=indice.txt\nnew_certs_dir=.\nserial=serie\n"
        "default_md=sha256\npolicy=pol\n[pol]\ncommonName=supplied\n", encoding="utf-8")
    (carpeta / "serie").write_text("1000\n", encoding="utf-8")
    _openssl("ca", "-batch", "-notext", "-config", "ca.cnf", "-cert", f"{autoridad}.pem",
             "-keyfile", f"{autoridad}.key", "-extfile", f"{nombre_fichero}.ext",
             "-startdate", "20200101000000Z", "-enddate", "20200102000000Z",
             "-in", f"{nombre_fichero}.csr", "-out", f"{nombre_fichero}.pem", cwd=carpeta)


@pytest.fixture(scope="module")
def certs(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("tls")
    _autoridad(carpeta, "ca-prueba")
    _autoridad(carpeta, "ca-ajena")
    _certificado(carpeta, "bueno", NOMBRE, "ca-prueba")
    _certificado(carpeta, "otro-nombre", "otro.prueba.test", "ca-prueba")
    _certificado(carpeta, "ajeno", NOMBRE, "ca-ajena")
    _certificado(carpeta, "caducado", NOMBRE, "ca-prueba", caducado=True)
    return carpeta


class _Servidor:
    """HTTPS mínimo: anota la SNI y cada petición, y responde con `contestar(peticion)`."""

    def __init__(self, contestar):
        self.contestar = contestar
        self.peticiones: list[tuple[str, dict[str, str], bytes]] = []
        self.sni: list[str | None] = []
        self.puerto = 0

    async def atender(self, lector, escritor):
        try:
            linea = (await lector.readline()).decode("latin-1").strip()
            if not linea:
                return
            cabeceras: dict[str, str] = {}
            while (h := (await lector.readline()).decode("latin-1").strip()):
                clave, _, valor = h.partition(":")
                cabeceras[clave.lower()] = valor.strip()
            cuerpo = await lector.readexactly(int(cabeceras.get("content-length", "0")))
            peticion = (linea, cabeceras, cuerpo)
            self.peticiones.append(peticion)
            estado, extra, respuesta = self.contestar(peticion)
            lineas = [f"HTTP/1.1 {estado}", f"Content-Length: {len(respuesta)}", "Connection: close", *extra]
            escritor.write("\r\n".join(lineas).encode() + b"\r\n\r\n" + respuesta)
            await escritor.drain()
        finally:
            escritor.close()


@asynccontextmanager
async def _servidor(certs, certificado, contestar):
    servidor = _Servidor(contestar)
    contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexto.load_cert_chain(certs / f"{certificado}.pem", certs / f"{certificado}.key")
    contexto.sni_callback = lambda _s, nombre, _c: servidor.sni.append(nombre)
    escucha = await asyncio.start_server(servidor.atender, "127.0.0.1", 0, ssl=contexto)
    servidor.puerto = escucha.sockets[0].getsockname()[1]
    try:
        yield servidor
    finally:
        escucha.close()
        await escucha.wait_closed()


class _Desvio(httpcore.AnyIOBackend):
    """Anota a qué dirección quería conectar el cliente y conecta al servidor local."""

    def __init__(self):
        self.destinos: list[tuple[str, int]] = []

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        self.destinos.append((host, port))
        return await super().connect_tcp("127.0.0.1", port, timeout=timeout)


def _cliente_de_produccion(certs, desvio):
    """El cliente que usa la app, con la autoridad de la prueba añadida y el TCP desviado."""
    def crear():
        cliente = ip._cliente_por_defecto()
        piscina = cliente._transport._pool
        piscina._ssl_context.load_verify_locations(certs / "ca-prueba.pem")
        # Atributo privado de httpcore: si cambiara de nombre, el desvío no haría nada y el
        # cliente intentaría conectar de verdad con la dirección de la LAN. Mejor fallar aquí.
        assert isinstance(getattr(piscina, "_network_backend", None), httpcore.AsyncNetworkBackend)
        piscina._network_backend = desvio
        return cliente
    return crear


async def _resolver(_host, _puerto):
    return [IP_VALIDADA]


def _ajustes_locales(puerto):
    return _ajustes(ia_base_url=f"https://{NOMBRE}:{puerto}/v1", ia_base_url_clase="privada",
                    ia_api_key=CLAVE)


def _ok(contenido):
    cuerpo = {"choices": [{"message": {"content": contenido}}],
              "usage": {"prompt_tokens": 100, "completion_tokens": 50}}
    return "200 OK", ["Content-Type: application/json"], json.dumps(cuerpo).encode()


async def _llamar(certs, servidor, desvio):
    return await ip.llamar(CUERPO, settings=_ajustes_locales(servidor.puerto), resolutor=_resolver,
                           crear_cliente=_cliente_de_produccion(certs, desvio))


# --- T1: saludo real, certificado verificado contra el nombre -------------------------------------


@pytest.mark.asyncio
async def test_tls_real_certificado_del_nombre_envia_con_sni_y_host(certs):
    desvio = _Desvio()
    async with _servidor(certs, "bueno", lambda p: _ok("hola")) as servidor:
        respuesta = await _llamar(certs, servidor, desvio)
    assert (respuesta.texto, respuesta.tokens_entrada, respuesta.tokens_salida) == ("hola", 100, 50)
    assert servidor.sni == [NOMBRE]
    assert desvio.destinos == [(IP_VALIDADA, servidor.puerto)]   # conectaba a la IP validada
    [(linea, cabeceras, cuerpo)] = servidor.peticiones
    assert linea == "POST /v1/chat/completions HTTP/1.1"
    assert cabeceras["host"] == f"{NOMBRE}:{servidor.puerto}"
    assert cabeceras["authorization"] == f"Bearer {CLAVE}"
    assert cuerpo == CUERPO


# --- T2, T3, T4: sin certificado válido no se envía nada ------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("certificado", ["otro-nombre", "ajeno", "caducado"])
async def test_tls_real_certificado_no_valido_no_envia_la_peticion_ni_la_clave(certs, certificado):
    desvio = _Desvio()
    async with _servidor(certs, certificado, lambda p: _ok("no debería")) as servidor:
        with pytest.raises(ip.ErrorProveedor) as e:
            await _llamar(certs, servidor, desvio)
    assert e.value.codigo == "red"
    assert desvio.destinos and servidor.peticiones == []


# --- T5: redirección ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_tls_real_redireccion_no_se_sigue(certs):
    desvio = _Desvio()

    def redirigir(_p):
        return "307 Temporary Redirect", ["Location: https://otro.prueba.test/v1"], b""

    async with _servidor(certs, "bueno", redirigir) as servidor:
        with pytest.raises(ip.ErrorProveedor) as e:
            await _llamar(certs, servidor, desvio)
    assert e.value.codigo == "redireccion"
    assert len(servidor.peticiones) == 1 and len(desvio.destinos) == 1


# --- T6: ensayo de G0-b con el cliente real -------------------------------------------------------


@pytest.mark.asyncio
async def test_tls_real_ensayo_de_g0b_con_el_agente(certs, tmp_path):
    _cargar("medir_ambiguedad_cola")
    g = _cargar("g0b")
    exp = g.congelar(_filas(n_elegir=2, n_encontrar=0, n_numero=0), CATALOGO, semilla=1300, fuentes=FUENTES)
    ruta = tmp_path / "a.csv"
    g.exportar(exp, "elegir_edicion", ruta)
    _rellenar(ruta, {f"x{i:03d}": {"edicion": f"catalogo:{S_B}",
                                   "fuentes_consultadas": "gcd=respondio;comic_vine=respondio"}
                     for i in range(2)})
    exp = g.sellar_tarea(exp, "elegir_edicion", ruta)
    ref = f"r{sorted([f'catalogo:{S_A}', f'catalogo:{S_B}']).index(f'catalogo:{S_B}') + 1}"
    propuesta = json.dumps({"tipo": "propuesta", "edicion": ref, "numero": None, "explicacion": "la de 2011"})
    desvio = _Desvio()

    async def nada():
        return None

    async with _servidor(certs, "bueno", lambda p: _ok(propuesta)) as servidor:
        async def llamar(cuerpo, **kw):
            return await ip.llamar(cuerpo, resolutor=_resolver,
                                   crear_cliente=_cliente_de_produccion(certs, desvio), **kw)

        ajustes = _ajustes_locales(servidor.puerto)
        nuevo = await g.evaluar_agente(
            exp, "elegir_edicion", tope_eur=Decimal("1"), recargar_ajustes=nada,
            crear_contexto=lambda: _contexto(ajustes=ajustes, fuentes=("gcd", "comic_vine"), llamar=llamar))
    t = nuevo["tareas"]["elegir_edicion"]
    assert [p["edicion"] for p in t["propuestas"]["agente"].values()] == [f"catalogo:{S_B}"] * 2
    assert len(servidor.peticiones) == 2
    for _linea, cabeceras, cuerpo in servidor.peticiones:
        assert cabeceras["authorization"] == f"Bearer {CLAVE}"
        assert b"/media/" not in cuerpo and CLAVE.encode() not in cuerpo

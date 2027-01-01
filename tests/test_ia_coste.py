# ruff: noqa: E501
"""BL-IA03, pieza E: coste y reserva antes de cada llamada (especificación §7 y §7.1; R5, R6).

Sin red ni BD: el proveedor es un doble de `llamar` y el libro, un doble que apunta lo que se le pide.
La atomicidad de la reserva y la columna `detenida` se prueban con Postgres real en
`tests/test_ia_coste_pg.py`.
"""
from __future__ import annotations

import asyncio
import re
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
import structlog

from zascarr.services import ia_coste, ia_mensaje, ia_proveedor
from zascarr.services.ia_proveedor import ErrorProveedor, RespuestaModelo

MES = date(2026, 12, 1)


def _reloj():
    return datetime(2026, 12, 8, 10, 30)


def _s(**kw):
    base = dict(
        ia_enabled=True, ia_modo_coste="por_uso", ia_tarifa_entrada_eur_mtok="0.27",
        ia_tarifa_salida_eur_mtok="1.1", ia_presupuesto_mensual_eur="5", ia_peticiones_mes=0,
    )
    return SimpleNamespace(**(base | kw))


class _Libro:
    """Doble del libro: reserva si cabe en el tope; apunta reservas y ajustes."""

    def __init__(self, reservado="0", peticiones=0, detenida=False):
        self.reservado = Decimal(reservado)
        self.peticiones = peticiones
        self.detenida = detenida
        self.eventos: list[tuple] = []

    async def reservar(self, estimacion, *, mes, tope_eur, tope_peticiones):
        self.eventos.append(("reservar", estimacion.eur, mes, tope_eur, tope_peticiones))
        if self.detenida or self.reservado + estimacion.eur > tope_eur:
            return None
        if tope_peticiones is not None and self.peticiones + 1 > tope_peticiones:
            return None
        self.reservado += estimacion.eur
        self.peticiones += 1
        return ia_coste.Reserva(mes=mes, eur=estimacion.eur, peticiones=1, estimacion=estimacion)

    async def ajustar(self, reserva, real_eur):
        self.eventos.append(("ajustar", reserva.eur, real_eur))
        self.reservado += real_eur - reserva.eur
        if real_eur > reserva.eur:
            self.detenida = True

    async def liberar(self, reserva):
        self.eventos.append(("liberar", reserva.eur))
        self.reservado = max(self.reservado - reserva.eur, Decimal("0"))
        self.peticiones = max(self.peticiones - reserva.peticiones, 0)

    async def estado(self, mes):
        return ia_coste.EstadoMes(self.reservado, self.peticiones, self.detenida, existe=True)


def _llamar(respuesta=None, error=None, orden=None, libro=None):
    """Doble de `ia_proveedor.llamar`: anota que se llamó y lo que ya había reservado el libro."""
    llamadas = []

    async def llamar(cuerpo, *, settings, **_kw):
        llamadas.append(cuerpo)
        if orden is not None and libro is not None:
            orden.append(("llamar", libro.reservado))
        if error is not None:
            raise error
        return respuesta
    llamar.llamadas = llamadas
    return llamar


CUERPO = b"x" * 1000


# --- Estimación (§7.1) --------------------------------------------------------------------------


def test_estimacion_redondea_hacia_arriba_al_cent_de_cent_y_usa_bytes_y_max_tokens():
    e = ia_coste.estimar(CUERPO, settings=_s())
    # 1000 × 0,27 / 10⁶ + 8000 × 1,1 / 10⁶ = 0,00027 + 0,0088 = 0,00907 → 0,0091 (hacia arriba).
    assert ia_coste.MAX_TOKENS_SALIDA == ia_mensaje.MAX_TOKENS_SALIDA == 8000
    assert e.eur == Decimal("0.0091")
    assert e.peticiones == 1
    assert e.tarifa_entrada == Decimal("0.27") and e.tarifa_salida == Decimal("1.1")
    # Exacto a 4 decimales: no sube.
    exacto = ia_coste.estimar(b"x" * 10_000, settings=_s(ia_tarifa_entrada_eur_mtok="1", ia_tarifa_salida_eur_mtok="0.5"))
    assert exacto.eur == Decimal("0.0140")
    # El tope del mensaje: 32 KiB a la tarifa máxima.
    tope = ia_coste.estimar(b"x" * ia_mensaje.TOPE_BYTES, settings=_s(ia_tarifa_entrada_eur_mtok="1000", ia_tarifa_salida_eur_mtok="1000"))
    assert tope.eur == Decimal("40.7680")
    # Se cuentan bytes UTF-8, no caracteres.
    assert ia_coste.estimar("ñ".encode() * 500, settings=_s()).eur == ia_coste.estimar(CUERPO, settings=_s()).eur


def test_estimacion_en_cuota_fija_es_una_peticion_sin_euros():
    e = ia_coste.estimar(CUERPO, settings=_s(ia_modo_coste="cuota_fija", ia_peticiones_mes=300,
                                             ia_tarifa_entrada_eur_mtok="", ia_tarifa_salida_eur_mtok=""))
    assert e.eur == Decimal("0") and e.peticiones == 1 and e.modo == "cuota_fija"


@pytest.mark.parametrize("cambio", [
    {"ia_tarifa_entrada_eur_mtok": ""},
    {"ia_tarifa_salida_eur_mtok": "0"},
    {"ia_tarifa_entrada_eur_mtok": "-1"},
    {"ia_tarifa_salida_eur_mtok": "nan"},
    {"ia_modo_coste": "gratis"},
    {"ia_modo_coste": "cuota_fija", "ia_peticiones_mes": 0},
])
def test_estimacion_sin_tarifas_o_modo_validos_no_se_calcula(cambio):
    with pytest.raises(ia_coste.CosteNoCalculableError):
        ia_coste.estimar(CUERPO, settings=_s(**cambio))


def test_estimacion_rechaza_un_cuerpo_que_no_son_bytes():
    with pytest.raises(ia_coste.CosteNoCalculableError):
        ia_coste.estimar("texto", settings=_s())


def test_coste_real_redondea_hacia_arriba_con_las_tarifas_de_la_estimacion():
    e = ia_coste.estimar(CUERPO, settings=_s())
    # 300 × 0,27 / 10⁶ + 100 × 1,1 / 10⁶ = 0,000081 + 0,00011 = 0,000191 → 0,0002.
    assert ia_coste.coste_real(e, 300, 100) == Decimal("0.0002")
    assert ia_coste.coste_real(e, 0, 0) == Decimal("0")


# --- Mes natural (§7) ---------------------------------------------------------------------------


def test_mes_natural_en_hora_local_y_el_mes_siguiente_empieza_de_cero():
    assert ia_coste.mes_actual(lambda: datetime(2026, 12, 31, 23, 59)) == date(2026, 12, 1)
    assert ia_coste.mes_actual(lambda: datetime(2027, 1, 1, 0, 0)) == date(2027, 1, 1)
    assert ia_coste.mes_siguiente(date(2026, 12, 1)) == date(2027, 1, 1)
    assert ia_coste.mes_siguiente(date(2027, 1, 1)) == date(2027, 2, 1)


# --- Reserva antes de cada llamada (I8) ---------------------------------------------------------


@pytest.mark.asyncio
async def test_coste_se_reserva_antes_de_cada_llamada_y_no_llama_sin_presupuesto():
    """I8 (8): reserva antes, una llamada por reserva y ninguna sin presupuesto."""
    libro, orden = _Libro(), []
    llamar = _llamar(RespuestaModelo("{}", 300, 100), orden=orden, libro=libro)
    r = await ia_coste.llamar_con_reserva(CUERPO, settings=_s(), libro=libro, reloj=_reloj, llamar=llamar)
    assert r.texto == "{}"
    # Cuando se llamó, la reserva ya constaba.
    assert orden == [("llamar", Decimal("0.0091"))]
    assert libro.eventos[0] == ("reservar", Decimal("0.0091"), MES, Decimal("5"), None)
    assert libro.eventos[1] == ("ajustar", Decimal("0.0091"), Decimal("0.0002"))
    assert libro.reservado == Decimal("0.0002")

    # Sin presupuesto: no se llama.
    pobre = _Libro(reservado="4.9995")
    llamar = _llamar(RespuestaModelo("{}", 1, 1))
    with pytest.raises(ia_coste.PresupuestoAgotadoError) as e:
        await ia_coste.llamar_con_reserva(CUERPO, settings=_s(), libro=pobre, reloj=_reloj, llamar=llamar)
    assert e.value.motivo == "presupuesto_mensual"
    assert llamar.llamadas == []
    assert pobre.reservado == Decimal("4.9995")


@pytest.mark.asyncio
async def test_tarifas_de_entrada_y_salida_distintas_se_aplican_cada_una_a_lo_suyo():
    libro = _Libro()
    s = _s(ia_tarifa_entrada_eur_mtok="2", ia_tarifa_salida_eur_mtok="10")
    await ia_coste.llamar_con_reserva(CUERPO, settings=s, libro=libro, reloj=_reloj,
                                      llamar=_llamar(RespuestaModelo("{}", 1000, 50)))
    # Reserva: 1000 × 2 + 8000 × 10 = 82 000 / 10⁶ = 0,082; real: 1000 × 2 + 50 × 10 = 2500 → 0,0025.
    assert libro.eventos[0][1] == Decimal("0.0820")
    assert libro.eventos[1] == ("ajustar", Decimal("0.0820"), Decimal("0.0025"))


@pytest.mark.asyncio
@pytest.mark.parametrize("respuesta", [
    RespuestaModelo("{}", None, None),
    RespuestaModelo("{}", 300, None),
    RespuestaModelo("{}", None, 100),
])
async def test_usage_ausente_o_a_medias_se_queda_la_reserva_entera(respuesta):
    libro = _Libro()
    await ia_coste.llamar_con_reserva(CUERPO, settings=_s(), libro=libro, reloj=_reloj, llamar=_llamar(respuesta))
    assert [e[0] for e in libro.eventos] == ["reservar"]
    assert libro.reservado == Decimal("0.0091")


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [ErrorProveedor("http", 500), ErrorProveedor("plazo"), ErrorProveedor("red")])
async def test_llamada_fallida_o_plazo_se_queda_la_reserva_y_el_error_sigue(error):
    libro = _Libro()
    with pytest.raises(ErrorProveedor) as e:
        await ia_coste.llamar_con_reserva(CUERPO, settings=_s(), libro=libro, reloj=_reloj, llamar=_llamar(error=error))
    assert e.value is error
    assert [ev[0] for ev in libro.eventos] == ["reservar"]
    assert libro.reservado == Decimal("0.0091")


@pytest.mark.asyncio
@pytest.mark.parametrize("codigo", ["no_configurada", "ajustes_cambiados"])
async def test_error_local_sin_envio_devuelve_la_reserva(codigo):
    libro, error = _Libro(), ErrorProveedor(codigo)
    with pytest.raises(ErrorProveedor) as e:
        await ia_coste.llamar_con_reserva(CUERPO, settings=_s(), libro=libro, reloj=_reloj,
                                          llamar=_llamar(error=error))
    assert e.value is error
    assert [ev[0] for ev in libro.eventos] == ["reservar", "liberar"]
    assert libro.reservado == Decimal("0") and libro.peticiones == 0


@pytest.mark.asyncio
async def test_pasa_funcion_y_permitido_a_la_llamada():
    visto = {}

    async def llamar(cuerpo, *, settings, **kw):
        visto.update(kw)
        return RespuestaModelo("{}", None, None)

    await ia_coste.llamar_con_reserva(CUERPO, settings=_s(), libro=_Libro(), reloj=_reloj,
                                      llamar=llamar, funcion="redescubrir",
                                      permitido=lambda: True)
    assert set(visto) == {"funcion", "permitido"}
    assert visto["funcion"] == "redescubrir" and visto["permitido"]() is True


@pytest.mark.asyncio
async def test_cancelada_a_mitad_se_queda_la_reserva():
    libro, empezada = _Libro(), asyncio.Event()

    async def llamar(cuerpo, *, settings, **_kw):
        empezada.set()
        await asyncio.sleep(3600)

    tarea = asyncio.create_task(ia_coste.llamar_con_reserva(CUERPO, settings=_s(), libro=libro, reloj=_reloj, llamar=llamar))
    await empezada.wait()
    tarea.cancel()
    with pytest.raises(asyncio.CancelledError):
        await tarea
    assert [ev[0] for ev in libro.eventos] == ["reservar"]
    assert libro.reservado == Decimal("0.0091")


@pytest.mark.asyncio
async def test_sin_reintentos_cada_peticion_es_una_llamada_con_su_reserva():
    """I32 (R5), la parte de la reserva: dos llamadas, dos reservas; un fallo no se reintenta."""
    libro = _Libro()
    fallo = _llamar(error=ErrorProveedor("red"))
    with pytest.raises(ErrorProveedor):
        await ia_coste.llamar_con_reserva(CUERPO, settings=_s(), libro=libro, reloj=_reloj, llamar=fallo)
    assert len(fallo.llamadas) == 1
    bien = _llamar(RespuestaModelo("{}", None, None))
    await ia_coste.llamar_con_reserva(CUERPO, settings=_s(), libro=libro, reloj=_reloj, llamar=bien)
    assert [ev[0] for ev in libro.eventos] == ["reservar", "reservar"]
    assert libro.peticiones == 2


@pytest.mark.asyncio
async def test_cuota_fija_reserva_una_peticion_y_para_en_el_tope():
    s = _s(ia_modo_coste="cuota_fija", ia_peticiones_mes=2, ia_tarifa_entrada_eur_mtok="", ia_tarifa_salida_eur_mtok="")
    libro = _Libro()
    llamar = _llamar(RespuestaModelo("{}", 300, 100))
    for _ in range(2):
        await ia_coste.llamar_con_reserva(CUERPO, settings=s, libro=libro, reloj=_reloj, llamar=llamar)
    with pytest.raises(ia_coste.PresupuestoAgotadoError) as e:
        await ia_coste.llamar_con_reserva(CUERPO, settings=s, libro=libro, reloj=_reloj, llamar=llamar)
    assert e.value.motivo == "presupuesto_mensual"
    assert len(llamar.llamadas) == 2
    assert all(ev[0] == "reservar" for ev in libro.eventos)  # en cuota fija no se ajusta
    assert libro.eventos[0][1:] == (Decimal("0"), MES, Decimal("5"), 2)


@pytest.mark.asyncio
async def test_ajuste_usa_las_tarifas_de_la_reserva_aunque_cambien_en_ajustes():
    s = _s()
    libro = _Libro()

    async def llamar(cuerpo, *, settings, **_kw):
        # Durante la llamada, Ajustes cambia las tarifas.
        s.ia_tarifa_entrada_eur_mtok, s.ia_tarifa_salida_eur_mtok = "100", "100"
        return RespuestaModelo("{}", 300, 100)

    await ia_coste.llamar_con_reserva(CUERPO, settings=s, libro=libro, reloj=_reloj, llamar=llamar)
    assert libro.eventos[1] == ("ajustar", Decimal("0.0091"), Decimal("0.0002"))


@pytest.mark.asyncio
async def test_instantanea_del_presupuesto_antes_de_cualquier_espera():
    s = _s()

    class _LibroQueCambia(_Libro):
        async def reservar(self, estimacion, **kw):
            s.ia_presupuesto_mensual_eur = "1000"
            return await super().reservar(estimacion, **kw)

    libro = _LibroQueCambia()
    await ia_coste.llamar_con_reserva(CUERPO, settings=s, libro=libro, reloj=_reloj,
                                      llamar=_llamar(RespuestaModelo("{}", None, None)))
    assert libro.eventos[0][3] == Decimal("5")


# --- Real mayor que la reserva (I33, R6) -------------------------------------------------------


@pytest.mark.asyncio
async def test_usage_mayor_que_la_reserva_se_apunta_y_detiene_la_funcion():
    """I33, la parte del servicio: se apunta el real y la siguiente no se llama (motivo `detenida`).

    Que la parada sobreviva a subir el presupuesto lo prueba el libro de Postgres
    (`test_ia_coste_pg.py`); la salida 75 de G0-b va con la pieza G.
    """
    libro = _Libro()
    # El proveedor cuenta más de lo que cabía en la estimación: 5000 de entrada con un cuerpo de 1000 bytes.
    llamar = _llamar(RespuestaModelo("{}", 5000, 9000))
    with structlog.testing.capture_logs() as logs:
        await ia_coste.llamar_con_reserva(CUERPO, settings=_s(), libro=libro, reloj=_reloj, llamar=llamar)
    real = Decimal("0.0113")  # 5000 × 0,27 + 9000 × 1,1 = 11 250 / 10⁶ → 0,0113
    assert libro.eventos[1] == ("ajustar", Decimal("0.0091"), real)
    assert libro.reservado == real and libro.detenida
    assert any(log.get("resultado") == "excedida" for log in logs)

    with pytest.raises(ia_coste.PresupuestoAgotadoError) as e:
        await ia_coste.llamar_con_reserva(CUERPO, settings=_s(ia_presupuesto_mensual_eur="1000"),
                                          libro=libro, reloj=_reloj, llamar=llamar)
    assert e.value.motivo == "detenida"
    assert len(llamar.llamadas) == 1


@pytest.mark.asyncio
async def test_el_ajuste_se_completa_aunque_se_cancele_durante_el():
    libro, entra, sigue = _Libro(), asyncio.Event(), asyncio.Event()
    terminado = []

    class _LibroLento(_Libro):
        async def ajustar(self, reserva, real_eur):
            entra.set()
            await sigue.wait()
            await super().ajustar(reserva, real_eur)
            terminado.append(True)

    libro = _LibroLento()
    tarea = asyncio.create_task(ia_coste.llamar_con_reserva(
        CUERPO, settings=_s(), libro=libro, reloj=_reloj, llamar=_llamar(RespuestaModelo("{}", 5000, 9000))))
    await entra.wait()
    tarea.cancel()
    with pytest.raises(asyncio.CancelledError):
        await tarea
    sigue.set()
    for _ in range(10):
        await asyncio.sleep(0)
    assert terminado == [True]
    assert libro.detenida


# --- Logs (§7.1) --------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_logs_de_reserva_solo_cifras():
    secreto = b'{"model":"m","messages":[{"role":"user","content":"Spirou SECRETO"}]}'
    with structlog.testing.capture_logs() as logs:
        await ia_coste.llamar_con_reserva(secreto, settings=_s(ia_api_key="sk-NO-SALE"), libro=_Libro(), reloj=_reloj,
                                          llamar=_llamar(RespuestaModelo("respuesta SECRETA", 30, 10)))
        with pytest.raises(ia_coste.PresupuestoAgotadoError):
            await ia_coste.llamar_con_reserva(secreto, settings=_s(), libro=_Libro(detenida=True), reloj=_reloj,
                                              llamar=_llamar(RespuestaModelo("{}", 1, 1)))
    reservas = [log for log in logs if log.get("event") == "ia.reserva"]
    assert [log["resultado"] for log in reservas] == ["reservada", "ajustada", "detenida"]
    for log in reservas:
        assert set(log) <= {"event", "log_level", "mes", "eur", "peticiones", "resultado"}
    texto = repr(logs)
    for prohibido in ("SECRETO", "SECRETA", "sk-NO-SALE", "Spirou"):
        assert prohibido not in texto


def test_presupuesto_agotado_no_lleva_importes():
    e = ia_coste.PresupuestoAgotadoError("presupuesto_mensual")
    assert str(e) == "presupuesto_mensual"
    assert not re.search(r"\d", str(e))


def test_llamar_con_reserva_usa_el_cliente_del_proveedor_por_defecto():
    import inspect
    firma = inspect.signature(ia_coste.llamar_con_reserva)
    assert firma.parameters["llamar"].default is None
    assert ia_coste._llamar_por_defecto() is ia_proveedor.llamar


# --- Ajustes (E2) -------------------------------------------------------------------------------


@pytest.mark.parametrize("modo, estado, consumo, aviso", [
    ("por_uso", ia_coste.EstadoMes(Decimal("0.4201"), 7, False, True), "Este mes: 0,43 € de 5,00 €.", None),
    ("cuota_fija", ia_coste.EstadoMes(Decimal("0"), 12, False, True), "Este mes: 12 de 300 peticiones.", None),
    ("por_uso", ia_coste.EstadoMes(Decimal("5"), 40, False, True), "Este mes: 5,00 € de 5,00 €.",
     "Se ha acabado el presupuesto de este mes: no se investigará nada hasta el 1 de enero."),
    ("cuota_fija", ia_coste.EstadoMes(Decimal("0"), 300, False, True), "Este mes: 300 de 300 peticiones.",
     "Se ha acabado el presupuesto de este mes: no se investigará nada hasta el 1 de enero."),
    ("por_uso", ia_coste.EstadoMes(Decimal("0.0036"), 1, True, True), "Este mes: 0,01 € de 5,00 €.",
     "Tu proveedor cobró más de lo que ZascArr había calculado. Se ha parado hasta el 1 de enero; revisa los precios."),
    ("por_uso", ia_coste.EstadoMes(Decimal("0"), 0, False, False), None, None),
])
def test_resumen_del_mes_para_ajustes(modo, estado, consumo, aviso):
    s = _s(ia_modo_coste=modo, ia_peticiones_mes=300)
    r = ia_coste.resumen_ajustes(s, estado, MES)
    assert r.consumo == consumo
    assert r.aviso == aviso


def test_resumen_dice_el_mes_siguiente_en_espanol():
    r = ia_coste.resumen_ajustes(_s(), ia_coste.EstadoMes(Decimal("0"), 1, True, True), date(2027, 4, 1))
    assert "hasta el 1 de mayo" in r.aviso


@pytest.fixture
def cliente_gasto(monkeypatch):
    from fastapi.testclient import TestClient

    from tests.test_ia_ajustes import _FakeSession
    from zascarr.config import get_settings
    from zascarr.database import get_db
    from zascarr.main import app

    s = get_settings()
    originales = {c: getattr(s, c) for c in ("ia_modo_coste", "ia_presupuesto_mensual_eur", "ia_peticiones_mes")}
    estado = {"valor": ia_coste.EstadoMes(Decimal("0"), 0, False, False)}

    async def leer_estado(db, mes):
        if isinstance(estado["valor"], Exception):
            raise estado["valor"]
        return estado["valor"]
    monkeypatch.setattr(ia_coste, "leer_estado", leer_estado)

    async def _get_db():
        yield _FakeSession()
    app.dependency_overrides[get_db] = _get_db
    try:
        yield TestClient(app), s, estado
    finally:
        app.dependency_overrides.pop(get_db, None)
        for c, v in originales.items():
            setattr(s, c, v)


def _tarjeta(html):
    m = re.search(r'<fieldset[^>]*id="ajustes-ia".*?</fieldset>', html, re.S)
    assert m
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(0)))


def test_ajustes_dice_el_gasto_del_mes_y_cuando_se_ha_parado(cliente_gasto):
    cliente, s, estado = cliente_gasto
    s.ia_modo_coste, s.ia_presupuesto_mensual_eur = "por_uso", "5"

    estado["valor"] = ia_coste.EstadoMes(Decimal("0.42"), 3, False, True)
    tarjeta = _tarjeta(cliente.get("/ui/ajustes").text)
    assert "Este mes: 0,42 € de 5,00 €." in tarjeta
    assert "Se ha acabado" not in tarjeta and "cobró más" not in tarjeta

    estado["valor"] = ia_coste.EstadoMes(Decimal("5"), 30, False, True)
    tarjeta = _tarjeta(cliente.get("/ui/ajustes").text)
    assert "Se ha acabado el presupuesto de este mes" in tarjeta
    assert "cobró más" not in tarjeta

    estado["valor"] = ia_coste.EstadoMes(Decimal("0.01"), 1, True, True)
    tarjeta = _tarjeta(cliente.get("/ui/ajustes").text)
    assert "Tu proveedor cobró más de lo que ZascArr había calculado" in tarjeta
    assert "Se ha acabado" not in tarjeta

    s.ia_modo_coste, s.ia_peticiones_mes = "cuota_fija", 300
    estado["valor"] = ia_coste.EstadoMes(Decimal("0"), 12, False, True)
    tarjeta = _tarjeta(cliente.get("/ui/ajustes").text)
    assert "Este mes: 12 de 300 peticiones." in tarjeta
    assert "€ de" not in tarjeta


def test_ajustes_sin_gasto_o_con_la_bd_caida_no_pinta_la_linea(cliente_gasto):
    cliente, _s_, estado = cliente_gasto
    estado["valor"] = ia_coste.EstadoMes(Decimal("0"), 0, False, False)
    r = cliente.get("/ui/ajustes")
    assert r.status_code == 200 and "Este mes:" not in _tarjeta(r.text)
    estado["valor"] = RuntimeError("la BD no responde")
    r = cliente.get("/ui/ajustes")
    assert r.status_code == 200 and "Este mes:" not in _tarjeta(r.text)


@pytest.mark.asyncio
async def test_llamar_con_reserva_pasa_los_ajustes_vigentes_al_cliente():
    recibidos = []

    async def llamar(cuerpo, *, settings, **kw):
        recibidos.append(kw)
        return RespuestaModelo("{}", None, None)

    vivos = _s()
    await ia_coste.llamar_con_reserva(CUERPO, settings=_s(), libro=_Libro(), reloj=_reloj,
                                      llamar=llamar, vigentes=vivos)
    assert recibidos == [{"vigentes": vivos}]
    await ia_coste.llamar_con_reserva(CUERPO, settings=_s(), libro=_Libro(), reloj=_reloj, llamar=llamar)
    assert recibidos[-1] == {}

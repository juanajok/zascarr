# ruff: noqa: E501
"""BL-IA03, pieza A: la regla de la tarjeta «Investigar con IA» de Ajustes.

Contrato: `docs/design/especificacion-BL-IA03.md` §3 y §3.1; marco: ADR 0031 (puntos 3, 4 y 11).
El router (`web/ajustes.py::guardar_ia`) solo llama a `guardar_ia`. Ningún mensaje lleva lo que se
escribió: ni la clave, ni la contraseña, ni la dirección.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.services import ia_proveedor
from zascarr.services.reautenticacion import Reauth, comprobar_contrasena_actual
from zascarr.services.runtime_settings import RuntimeSettingsService
from zascarr.services.seguridad import (
    MENSAJE_ACTUAL_INCORRECTA,
    MENSAJE_COLA_LLENA,
    MENSAJE_FALTA_ACTUAL,
    hay_contrasena,
    mensaje_bloqueada,
)
from zascarr.utils.url_portada import resolver_dns

MODOS_COSTE = ("por_uso", "cuota_fija")
TOPE_EUR = Decimal("1000")
MAX_PETICIONES_MES = 100_000
_DECIMAL = re.compile(r"^\d{1,4}(?:\.\d{1,6})?$")
_ENTERO = re.compile(r"^\d{1,6}$")
_MODELO = re.compile(r"^[A-Za-z0-9._:/-]{1,100}$")
#: K5: ASCII visible, sin espacios, ≤ 500.
_CLAVE = re.compile(r"^[\x21-\x7e]{1,500}$")
_VERDADERO = {"true", "on", "1"}

#: Resolución del nombre al guardar (las pruebas la sustituyen).
_resolutor_por_defecto = resolver_dns

AVISO_CLAVE_BORRADA = "Has cambiado la dirección: vuelve a escribir la clave."
AVISO_CONFIRMAR_DESTINO = "Revisa a quién se enviarán los datos: {host}. Si estás de acuerdo, pulsa «Guardar» otra vez."
MENSAJES = {
    "tarifa_entrada": "El precio de lo que se envía tiene que ser un número mayor que 0 y de 1000 como mucho (por ejemplo, 0,27).",
    "tarifa_salida": "El precio de lo que responde tiene que ser un número mayor que 0 y de 1000 como mucho (por ejemplo, 1,10).",
    "presupuesto": "El presupuesto tiene que ser un número de euros mayor que 0 y de 1000 como mucho.",
    "peticiones_mes": "El tope de peticiones tiene que ser un número entero entre 1 y 100 000.",
    "modelo": "El nombre del modelo solo admite letras, números y . _ : / - (hasta 100 caracteres).",
    "modo_coste": "Elige cómo pagas: por uso o con una cuota fija.",
    "api_key": "La clave solo admite letras, números y signos, sin espacios ni acentos (hasta 500 caracteres).",
    "base_url": "La dirección tiene que empezar por https:// (o http:// si es un equipo de tu red) y no llevar usuario, contraseña, «?» ni «#».",
    "http_publico": "Con http:// solo se admite un equipo de tu red. Para un proveedor de Internet, usa https://.",
    "direccion_no_permitida": "Esa dirección es la de esta misma máquina o una dirección especial. Usa la del proveedor o la de otro equipo de tu red.",
    "clase_mixta": "Ese nombre apunta a la vez a tu red y a Internet. Usa otro.",
    "no_resuelve": "No se encuentra esa dirección. Revisa que esté bien escrita.",
    "falta_base_url": "Para activarla, escribe la dirección del proveedor.",
    "falta_modelo": "Para activarla, escribe el modelo.",
    "falta_clave": "Para activarla, escribe la clave del proveedor.",
    "falta_tarifas": "Para activarla con pago por uso, escribe los dos precios.",
    "falta_peticiones": "Para activarla con una cuota fija, escribe cuántas peticiones al mes.",
}


@dataclass(frozen=True)
class FormularioIA:
    enabled: str = ""
    base_url: str = ""
    api_key: str = ""
    modelo: str = ""
    modo_coste: str = "por_uso"
    tarifa_entrada: str = ""
    tarifa_salida: str = ""
    presupuesto: str = ""
    peticiones_mes: str = ""
    aviso_mostrado: str = ""
    contrasena_actual: str = ""


@dataclass(frozen=True)
class ResultadoIA:
    error: str | None = None
    campo: str | None = None
    aviso: str | None = None
    clave_borrada: bool = False
    #: Host del destino nuevo cuyo aviso hay que confirmar, y la marca de ese aviso.
    destino_por_confirmar: str | None = None
    marca: str | None = None


class _RechazoError(Exception):
    def __init__(self, campo: str, clave_mensaje: str | None = None, mensaje: str | None = None):
        super().__init__(campo)
        self.campo = campo
        self.mensaje = mensaje or MENSAJES[clave_mensaje or campo]


def _decimal(valor: str, campo: str, *, obligatorio: bool) -> str:
    texto = (valor or "").strip().replace(",", ".")
    if not texto:
        if obligatorio:
            raise _RechazoError(campo)
        return ""
    if not _DECIMAL.match(texto) or not Decimal("0") < Decimal(texto) <= TOPE_EUR:
        raise _RechazoError(campo)
    return texto


def _peticiones(valor: str) -> int:
    texto = (valor or "").strip()
    if not texto:
        return 0
    if not _ENTERO.match(texto) or not 1 <= int(texto) <= MAX_PETICIONES_MES:
        raise _RechazoError("peticiones_mes")
    return int(texto)


def direccion_de(url: str) -> ia_proveedor.Direccion | None:
    try:
        return ia_proveedor.analizar_direccion(url) if url else None
    except ia_proveedor.DireccionNoPermitidaError:
        return None


def marca_aviso(settings: Any, direccion: ia_proveedor.Direccion | None) -> str:
    """La marca del aviso que nombra `direccion`: HMAC del origen normalizado con `secret_key`.

    Sin `secret_key` o sin dirección no hay marca (falla cerrado: no se puede activar)."""
    clave = getattr(settings, "secret_key", "") or ""
    if not clave or direccion is None:
        return ""
    esquema, host, puerto = direccion.origen
    return hmac.new(clave.encode(), f"ia-aviso|{esquema}|{host}|{puerto}".encode(),
                    hashlib.sha256).hexdigest()


def marca_valida(settings: Any, marca: str, direccion: ia_proveedor.Direccion | None) -> bool:
    """¿La persona vio el aviso de ESTE origen (esquema, host y puerto efectivo)?"""
    esperada = marca_aviso(settings, direccion)
    return bool(esperada) and hmac.compare_digest(esperada, (marca or "").strip())


def ia_configurada(settings: Any) -> bool:
    """¿Se ofrece la función? Activada y con todo lo necesario (§3); si no, `investigar` no llama."""
    if not getattr(settings, "ia_enabled", False):
        return False
    if getattr(settings, "ia_base_url_clase", "") not in ia_proveedor.CLASES:
        return False
    if direccion_de(getattr(settings, "ia_base_url", "") or "") is None:
        return False
    if not getattr(settings, "ia_api_key", "") or not getattr(settings, "ia_modelo", ""):
        return False
    modo = getattr(settings, "ia_modo_coste", "")
    if modo == "por_uso":
        tarifas = (getattr(settings, "ia_tarifa_entrada_eur_mtok", ""),
                   getattr(settings, "ia_tarifa_salida_eur_mtok", ""))
        try:
            return all(_decimal(t, "tarifa_entrada", obligatorio=True) for t in tarifas)
        except _RechazoError:
            return False
    if modo == "cuota_fija":
        return int(getattr(settings, "ia_peticiones_mes", 0) or 0) >= 1
    return False


async def _comprobar_contrasena(contrasena: str, settings: Any) -> None:
    if not contrasena:
        raise _RechazoError("contrasena_actual", mensaje=MENSAJE_FALTA_ACTUAL)
    reauth = await comprobar_contrasena_actual(contrasena, settings)
    if reauth.resultado is Reauth.OK:
        return
    if reauth.resultado is Reauth.BLOQUEADA:
        raise _RechazoError("contrasena_actual", mensaje=mensaje_bloqueada(reauth.hasta_epoch or 0.0))
    if reauth.resultado is Reauth.OCUPADA:
        raise _RechazoError("contrasena_actual", mensaje=MENSAJE_COLA_LLENA)
    raise _RechazoError("contrasena_actual", mensaje=MENSAJE_ACTUAL_INCORRECTA)


async def guardar_ia(db: AsyncSession, form: FormularioIA, *, settings: Any = None,
                     resolutor: ia_proveedor.Resolutor | None = None,
                     hoy: date | None = None) -> ResultadoIA:
    """Valida y guarda la tarjeta. Un rechazo no guarda nada (§3.1)."""
    settings = settings if settings is not None else get_settings()
    resolutor = resolutor or _resolutor_por_defecto
    try:
        return await _guardar(db, form, settings, resolutor, hoy or date.today())
    except _RechazoError as r:
        return ResultadoIA(error=r.mensaje, campo=r.campo)


async def _guardar(db: AsyncSession, form: FormularioIA, s: Any, resolutor, hoy: date) -> ResultadoIA:
    # (1) Forma, sin red ni secretos.
    activar = (form.enabled or "").strip().lower() in _VERDADERO
    modo = (form.modo_coste or "").strip()
    if modo not in MODOS_COSTE:
        raise _RechazoError("modo_coste")
    entrada = _decimal(form.tarifa_entrada, "tarifa_entrada", obligatorio=False)
    salida = _decimal(form.tarifa_salida, "tarifa_salida", obligatorio=False)
    presupuesto = _decimal(form.presupuesto, "presupuesto", obligatorio=True)
    peticiones = _peticiones(form.peticiones_mes)
    modelo = (form.modelo or "").strip()
    if modelo and not _MODELO.match(modelo):
        raise _RechazoError("modelo")
    clave_nueva = (form.api_key or "").strip()
    if clave_nueva and not _CLAVE.match(clave_nueva):
        raise _RechazoError("api_key")
    url = (form.base_url or "").strip().rstrip("/")
    nueva = None
    if url:
        try:
            nueva = ia_proveedor.analizar_direccion(url)
        except ia_proveedor.DireccionNoPermitidaError:
            raise _RechazoError("base_url") from None

    url_previa = (getattr(s, "ia_base_url", "") or "").strip().rstrip("/")
    previa = direccion_de(url_previa)
    clase_previa = getattr(s, "ia_base_url_clase", "") or ""
    origen_cambia = (previa.origen if previa else None) != (nueva.origen if nueva else None)
    clave_guardada = bool(getattr(s, "ia_api_key", ""))
    hay_clave = bool(clave_nueva) or (clave_guardada and not origen_cambia)

    if activar:
        if not url:
            raise _RechazoError("base_url", "falta_base_url")
        if not modelo:
            raise _RechazoError("modelo", "falta_modelo")
        if not hay_clave:
            raise _RechazoError("api_key", "falta_clave")
        if modo == "por_uso" and not entrada:
            raise _RechazoError("tarifa_entrada", "falta_tarifas")
        if modo == "por_uso" and not salida:
            raise _RechazoError("tarifa_salida", "falta_tarifas")
        if modo == "cuota_fija" and not peticiones:
            raise _RechazoError("peticiones_mes", "falta_peticiones")

    # (2) Contraseña actual (R3) ANTES de resolver ningún nombre (K4): activar, cambiar la URL o
    # escribir una clave. Sin ella no se puede usar el formulario para sondear la red.
    misma_url = (previa == nueva) if (previa and nueva) else (url == url_previa)
    activa_ahora = activar and not getattr(s, "ia_enabled", False)
    pedir = hay_contrasena(s)
    comprobada = False
    if pedir and (activa_ahora or not misma_url or clave_nueva):
        await _comprobar_contrasena(form.contrasena_actual, s)
        comprobada = True

    # (3) Dirección: la clase, resolviendo el nombre. Con la misma dirección y sin red, se
    # conserva la clase guardada; un cambio de clase cuenta como cambio de dirección (R3).
    clase = ""
    if nueva is not None:
        try:
            clase = await ia_proveedor.clasificar(nueva, resolutor)
        except ia_proveedor.DireccionNoPermitidaError as e:
            if not (misma_url and clase_previa and str(e) == "no_resuelve"):
                codigo = str(e)
                raise _RechazoError("base_url", codigo if codigo in MENSAJES else "base_url") from None
            clase = clase_previa
    if pedir and not comprobada and bool(url) and clase != clase_previa:
        await _comprobar_contrasena(form.contrasena_actual, s)

    # (4) Si cambia el origen y no llega clave nueva, la vieja se borra ANTES de guardar la
    # dirección nueva (K2): nunca conviven en memoria el origen nuevo y la clave vieja.
    borrar = origen_cambia and clave_guardada and not clave_nueva
    if borrar:
        await RuntimeSettingsService(db).borrar_secreto("ia_api_key")
    # Un permiso de función atado al origen caduca al cambiar de proveedor: aunque la marca
    # HMAC deje de valer mientras apunta a otro, al volver al primero no debe reactivarse solo.
    for permiso in ("ia_redescubrir_permiso", "ia_itinerario_permiso"):
        if origen_cambia and getattr(s, permiso, ""):
            await RuntimeSettingsService(db).borrar_secreto(permiso)

    tarifas_previas = (getattr(s, "ia_tarifa_entrada_eur_mtok", "") or "",
                       getattr(s, "ia_tarifa_salida_eur_mtok", "") or "")
    fecha = getattr(s, "ia_tarifas_fecha", "") or ""
    if (entrada, salida) != tarifas_previas:
        fecha = hoy.isoformat() if (entrada or salida) else ""
    # (5) El aviso que vio la persona debe nombrar el origen enviado. Si no, se guarda todo con la
    # IA apagada y se devuelve el aviso del destino nuevo para confirmarlo en un segundo envío.
    por_confirmar = activar and not marca_valida(s, form.aviso_mostrado, nueva)

    # (6) Un único guardado.
    await RuntimeSettingsService(db).save({
        "ia_enabled": activar and not por_confirmar,
        "ia_base_url": url,
        "ia_base_url_clase": clase,
        "ia_api_key": clave_nueva,
        "ia_modelo": modelo,
        "ia_modo_coste": modo,
        "ia_tarifa_entrada_eur_mtok": entrada,
        "ia_tarifa_salida_eur_mtok": salida,
        "ia_tarifas_fecha": fecha,
        "ia_presupuesto_mensual_eur": presupuesto,
        "ia_peticiones_mes": peticiones,
    })
    avisos = [AVISO_CLAVE_BORRADA] if borrar else []
    if por_confirmar:
        avisos.append(AVISO_CONFIRMAR_DESTINO.format(host=nueva.host))
    return ResultadoIA(
        aviso=" ".join(avisos) or None, clave_borrada=borrar,
        destino_por_confirmar=nueva.host if por_confirmar else None,
        marca=marca_aviso(s, nueva) if por_confirmar else None,
    )

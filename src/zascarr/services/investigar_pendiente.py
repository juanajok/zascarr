"""BL-IA03, pieza F: «Investigar pendiente» (especificación §6 y §6.7).

Recorrido: cerrojo de instalación → búsqueda inicial del código (K pares, con la carpeta inmediata
como una variante más) → ¿hace falta el modelo? (D3) → hasta 2 llamadas, cada una con su reserva
de coste (`ia_coste.llamar_con_reserva`, la única ruta hacia el proveedor) → validación de la salida
y de las citas → evidencia construida por el código.

Nada de la ruta, las notas ni los candidatos en bruto llega al modelo: el servicio solo recibe
`EntradaInvestigacion` (§2). La carpeta solo sirve para buscar en las fuentes (§6.7.2). Los logs
llevan cifras y códigos, nunca textos.
"""
from __future__ import annotations

import asyncio
import json
import re
import secrets
import time
import unicodedata
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import Any, Literal, Protocol
from uuid import UUID

import structlog
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.matcher import normalize_title
from zascarr.core.volumen import pistas_de_carpeta, volumen_explicito
from zascarr.services import boton_variantes as bv
from zascarr.services import ia_coste, ia_mensaje, ia_saneado
from zascarr.services.ia_ajustes import ia_configurada
from zascarr.services.ia_mensaje import (
    TAREAS,
    Analisis,
    ConsultaHecha,
    EntradaInvestigacion,
    Ficha,
    SerieCatalogo,
    TareaNoValidaError,
)
from zascarr.services.ia_proveedor import ErrorProveedor
from zascarr.utils.naming import parse_comic_filename

logger = structlog.get_logger()

#: Fuentes que puede consultar el agente, en el orden fijo del botón.
FUENTES_IA = ("comic_vine", "anilist", "tebeosfera", "gcd")
K_INICIAL = 4          # D1: pares de la búsqueda inicial del código
MAX_PARES = 6
MAX_LLAMADAS = 2
PLAZO_S: float = 120.0
CADUCIDAD_MAPA_S = 15 * 60   # D4
MAX_CONSULTA = 100
#: Clave fija del cerrojo de instalación (`pg_try_advisory_lock`); «ZASIA03F» en ASCII.
CLAVE_CERROJO = 0x5A41_5349_4130_3346

_CAMPOS_IA = (
    "ia_enabled", "ia_base_url", "ia_base_url_clase", "ia_api_key", "ia_modelo", "ia_modo_coste",
    "ia_tarifa_entrada_eur_mtok", "ia_tarifa_salida_eur_mtok", "ia_presupuesto_mensual_eur",
    "ia_peticiones_mes",
)
_IDENTIDAD = ("ia_base_url", "ia_base_url_clase", "ia_api_key", "ia_modelo")
_FORMATO_ID = {
    "comic_vine": re.compile(r"^\d{1,12}$"),
    "anilist": re.compile(r"^\d{1,12}$"),
    "gcd": re.compile(r"^\d{1,12}$"),
    "tebeosfera": re.compile(r"^(?!.*\.\.)[A-Za-z0-9_.~-]{1,255}$"),
}
_CONTROL_O_BIDI = re.compile(r"[\u0000-\u001f\u007f-\u009f\u061c\u200b-\u200f\u202a-\u202e"
                             r"\u2028\u2029\u2060-\u2069\ufeff]")
_PROHIBIDO_EN_CONSULTA = ("../", "..\\", "://", "www.")
MOTIVOS_MODELO = frozenset({
    "fichas_de_varias_fuentes", "varias_ediciones", "varias_compatibles", "ninguna_compatible",
    "sin_resultados", "fuentes_sin_respuesta", "numero_por_confirmar", "modelo_se_abstiene",
})

Estado = Literal["propuesta", "abstencion", "parcial", "no_disponible"]


class PendienteNoDisponibleError(LookupError):
    """El archivo no existe o ya no es un pendiente (asignado o ignorado). Sin ruta ni nombre."""


class ReferenciaNoValidaError(LookupError):
    """La referencia no está en el mapa de esa investigación o ya ha caducado."""


@dataclass(frozen=True)
class ConsultaInvestigacion:
    variante: str
    fuente: str
    texto: str
    estado: str
    resultados: int
    origen: Literal["codigo", "modelo"]


@dataclass(frozen=True)
class Resultado:
    edicion: str | None
    numero: str | None
    estado: Estado
    motivo: str | None
    evidencia: Mapping[str, Any]
    consultas: tuple[ConsultaInvestigacion, ...]
    sin_comprobar: tuple[str, ...]
    llamadas: int
    coste_reservado: Decimal
    texto_modelo: str | None
    investigacion_id: str
    # BL-IA07: una entrada por respuesta del modelo, solo números y valores de lista cerrada.
    diagnostico: tuple[Mapping[str, Any], ...] = ()


#: `buscar(fuente, texto)` → (estado de la fuente, fichas).
Buscar = Callable[[str, str], Awaitable[tuple[str, Sequence[Ficha]]]]


class Cerrojo(Protocol):
    async def tomar(self) -> bool: ...

    async def soltar(self) -> None: ...


@dataclass
class ContextoIA:
    """Lo que la investigación necesita del entorno (§2). En pruebas, dobles de cada pieza."""
    vigentes: Callable[[], Any]           # los ajustes de ahora (`get_settings` en producción)
    fuentes: tuple[str, ...]              # fuentes activas, de las cuatro, en orden fijo
    buscar: Buscar
    libro: ia_coste.LibroGasto
    cerrojo: Cerrojo
    valores: frozenset[str]               # valores de la instalación (saneado y validación)
    reloj: Callable[[], Any] | None = None
    llamar: Callable[..., Awaitable[Any]] | None = None   # doble del cliente; None = el real
    # BL-IA07: solo la herramienta de medición las cambia; producción usa la versión vigente.
    version_prompt: str = ia_mensaje.VERSION_PROMPT
    version_recorte: str | None = None


# --- Instantánea y comprobaciones de ajustes (§6.7.3) ---------------------------------------------


def instantanea(settings: Any) -> SimpleNamespace:
    """Copia inmutable en la práctica de los ajustes de IA: la usa toda la investigación (F3)."""
    return SimpleNamespace(**{k: getattr(settings, k, None) for k in _CAMPOS_IA})


def _motivo_de_ajustes(foto: Any, vigentes: Any) -> str | None:
    """`None` si se puede llamar ahora; si no, `ia_apagada` o `sin_configurar`."""
    if not getattr(vigentes, "ia_enabled", False) or not getattr(foto, "ia_enabled", False):
        return "ia_apagada"
    if not ia_configurada(foto) or not ia_configurada(vigentes):
        return "sin_configurar"
    if any((getattr(vigentes, k, "") or "") != (getattr(foto, k, "") or "") for k in _IDENTIDAD):
        return "sin_configurar"
    return None


# --- Mapa de referencias (§6.4, D4) y cancelación (§6.6) ------------------------------------------


def _ahora() -> float:
    return time.monotonic()


_MAPAS: dict[str, tuple[float, dict[str, str]]] = {}
_EN_CURSO: dict[str, asyncio.Task[Any]] = {}


def nuevo_investigacion_id() -> str:
    return secrets.token_urlsafe(16)


def _purgar() -> None:
    limite = _ahora() - CADUCIDAD_MAPA_S
    for clave in [k for k, (creado, _) in _MAPAS.items() if creado < limite]:
        _MAPAS.pop(clave, None)


def resolver_referencia(investigacion_id: str, ref: str) -> str:
    """El identificador de una referencia enviada en esa investigación, si no ha caducado."""
    _purgar()
    entrada = _MAPAS.get(investigacion_id)
    if entrada is None or ref not in entrada[1]:
        raise ReferenciaNoValidaError("referencia")
    return entrada[1][ref]


def cancelar(investigacion_id: str) -> bool:
    """Cancela una investigación en curso; `False` si no hay ninguna con ese identificador."""
    tarea = _EN_CURSO.get(investigacion_id)
    if tarea is None or tarea.done():
        return False
    tarea.cancel()
    return True


# --- Salida del modelo (§6.2) ---------------------------------------------------------------------


class _Consultas(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tipo: Literal["consultas"]
    consultas: list[str] = Field(max_length=20)


class _Propuesta(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tipo: Literal["propuesta"]
    edicion: str = Field(pattern=r"^r\d{1,3}$")
    numero: str | None = Field(max_length=16)
    explicacion: str = Field(max_length=300)


class _Abstencion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tipo: Literal["abstencion"]
    motivo: str
    explicacion: str = Field(max_length=300)


def _leer_salida(texto: str) -> _Consultas | _Propuesta | _Abstencion | None:
    try:
        datos = json.loads(texto)
        if not isinstance(datos, dict):
            return None
        modelo = {"consultas": _Consultas, "propuesta": _Propuesta,
                  "abstencion": _Abstencion}.get(datos.get("tipo"))
        if modelo is None:
            return None
        salida = modelo.model_validate(datos)
    except (ValueError, ValidationError):
        return None
    if isinstance(salida, _Abstencion) and salida.motivo not in MOTIVOS_MODELO:
        return None
    return salida


# --- Validación de una consulta del modelo (§6.1.1) -----------------------------------------------


def validar_consulta(texto: Any, hechas: Sequence[str], valores: frozenset[str]) -> str | None:
    """El texto que se puede ejecutar, o `None` si se descarta (sin consumir presupuesto)."""
    if not isinstance(texto, str):
        return None
    if _CONTROL_O_BIDI.search(texto):
        return None
    limpio = re.sub(r"\s+", " ", unicodedata.normalize("NFC", texto)).strip()
    if not limpio or len(limpio) > MAX_CONSULTA:
        return None
    # También en NFKC: «ｈｔｔｐｓ：／／», «ｗｗｗ．» o «..／» no pasan (M2 de SecOps).
    formas = (limpio.lower(), ia_saneado.plegar(limpio))
    if any(p in forma for forma in formas for p in _PROHIBIDO_EN_CONSULTA):
        return None
    if ia_saneado.contiene_ip(limpio) or ia_saneado.parece_ruta(limpio):
        return None
    if ia_saneado.contiene_valor_de_la_instalacion(limpio, valores):
        return None
    norma = normalize_title(limpio)
    if any(normalize_title(h) == norma for h in hechas):
        return None
    return limpio


def carpeta_utilizable(carpeta: str | None, valores: frozenset[str]) -> str | None:
    """F2: la carpeta inmediata, salvo si contiene un valor de la instalación o parece una ruta."""
    c = (carpeta or "").strip()
    if not c or ia_saneado.parece_ruta(c):
        return None
    if ia_saneado.contiene_valor_de_la_instalacion(c, valores):
        return None
    return c


def volumen_del_archivo(nombre: str, volumen: int | None) -> int | None:
    """BL-IA05 C2: el volumen de la serie que declara el nombre, comparable con el de una candidata.

    Un año no es un volumen, y en «Serie Tomo 3» el 3 es el número del archivo."""
    if volumen is None or 1900 <= volumen < 2100:
        return None
    return None if parse_comic_filename(nombre).volumen_es_el_numero else volumen


def de_otro_volumen(del_archivo: int | None, volumen: int | None, titulo: str | None) -> bool:
    """Solo si los dos declaran volumen y no coinciden: sin dato no se descarta nada."""
    de_la_candidata = volumen_explicito(volumen, titulo)
    return None not in (del_archivo, de_la_candidata) and del_archivo != de_la_candidata


# --- El recorrido ---------------------------------------------------------------------------------


class _Parada(Exception):  # noqa: N818 — señal interna del recorrido, no un error
    def __init__(self, estado: Estado, motivo: str) -> None:
        super().__init__(motivo)
        self.estado, self.motivo = estado, motivo


@dataclass
class _Recorrido:
    entrada: EntradaInvestigacion
    contexto: ContextoIA
    foto: SimpleNamespace
    investigacion_id: str
    consultas: list[ConsultaInvestigacion] = field(default_factory=list)
    fichas: dict[str, Ficha] = field(default_factory=dict)       # "<fuente>:<id>" → ficha
    sin_comprobar: list[str] = field(default_factory=list)
    referencias: dict[str, str] = field(default_factory=dict)    # solo las enviadas
    llamadas: int = 0
    coste: Decimal = Decimal("0")
    pares: int = 0
    ids_descartados: set[str] = field(default_factory=set)       # de series descartadas
    series_descartadas: int = 0
    motivo_fin: str | None = None
    diagnostico: list[Mapping[str, Any]] = field(default_factory=list)

    # -- Descarte local (BL-IA05 C2) --

    def _pistas_carpeta(self) -> tuple[int | None, int | None]:
        """BL-IA05 C3: (volumen, año) de la carpeta, cada uno solo si el nombre no lo trae."""
        a = self.entrada.analisis
        carpeta = carpeta_utilizable(self.entrada.carpeta, self.contexto.valores)
        volumen, anio = pistas_de_carpeta(carpeta, self.entrada.nombre, a.titulo)
        return (volumen if a.volumen is None else None, anio if a.anio is None else None)

    def _volumen(self) -> int | None:
        del_nombre = self.entrada.analisis.volumen
        if del_nombre is None:
            return self._pistas_carpeta()[0]
        return volumen_del_archivo(self.entrada.nombre, del_nombre)

    def descartar_series(self) -> None:
        """Antes de buscar: una serie de otro volumen no se envía ni se propone."""
        del_archivo, quedan = self._volumen(), []
        for s in self.entrada.catalogo:
            if de_otro_volumen(del_archivo, s.volumen, s.titulo):
                self.series_descartadas += 1
                self.ids_descartados.update(f"{f}:{i}" for f, i in s.ids_externos.items())
            else:
                quedan.append(s)
        self.entrada = replace(self.entrada, catalogo=tuple(quedan))

    def _descartada(self, identificador: str) -> bool:
        ficha = self.fichas.get(identificador)
        return identificador in self.ids_descartados or (
            ficha is not None and de_otro_volumen(self._volumen(), ficha.volumen, ficha.titulo))

    def fichas_vivas(self) -> list[Ficha]:
        return [f for clave, f in self.fichas.items() if not self._descartada(clave)]

    # -- Fuentes --

    async def _buscar(self, fuente: str, texto: str, variante: str, origen: str) -> list[Ficha]:
        self.pares += 1
        try:
            estado, encontradas = await self.contexto.buscar(fuente, texto)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 — una fuente rota cuenta como consultada sin éxito
            estado, encontradas = "fallo_transitorio", []
        validas = [f for f in encontradas if f.fuente == fuente
                   and _FORMATO_ID.get(fuente, re.compile(r"^$")).match(str(f.external_id))]
        for f in validas:
            self.fichas.setdefault(f"{f.fuente}:{f.external_id}", f)
        self.consultas.append(ConsultaInvestigacion(variante, fuente, texto, estado, len(validas),
                                                    origen))  # type: ignore[arg-type]
        return validas

    async def busqueda_inicial(self) -> list[bv.Consulta]:
        carpeta = carpeta_utilizable(self.entrada.carpeta, self.contexto.valores)
        titulo = self.entrada.analisis.titulo or ""
        variante_de: dict[str, str] = {t: v for v, t in bv.variantes(titulo, carpeta)}

        async def adaptador(fuente: str, texto: str):
            fichas = await self._buscar(fuente, texto, variante_de.get(texto, "literal"), "codigo")
            tuplas = [(f"{f.fuente}:{f.external_id}", f.titulo or "", f.anio_inicio)
                      for f in fichas]
            return self.consultas[-1].estado, tuplas

        if not self.contexto.fuentes:
            return []
        _, consultas = await bv.encontrar_edicion(
            self.entrada.analisis.titulo or "", self.entrada.analisis.anio, carpeta,
            list(self.contexto.fuentes), adaptador, presupuesto=K_INICIAL)
        return consultas

    # -- ¿Hace falta el modelo? (D3) --

    def al_catalogo(self) -> dict[str, str]:
        return {f"{fuente}:{ident}": s.edicion for s in self.entrada.catalogo
                for fuente, ident in s.ids_externos.items()}

    def sin_modelo(self, consultas: Sequence[bv.Consulta]) -> str | None:
        if self.entrada.tarea == "identificar_numero" or not consultas:
            return None
        traduccion = self.al_catalogo()
        respaldadas = {traduccion.get(e, e) for c in consultas for e in c.coincidencias
                       if not self._descartada(e)}
        opciones = set(respaldadas)
        if self.entrada.tarea == "elegir_edicion":
            pistas = {"anio": self.entrada.analisis.anio, "volumen": self.entrada.analisis.volumen}
            locales = [{"edicion": s.edicion, "anio": s.anio, "volumen": s.volumen,
                        "editorial": s.editorial} for s in self.entrada.catalogo]
            opciones |= set(bv.ediciones_compatibles(locales, pistas))
        if len(opciones) != 1 or opciones != respaldadas:
            return None
        respondieron = {c.fuente for c in self.consultas if c.estado in bv.ESTADOS_CON_RESPUESTA}
        fallaron = {c.fuente for c in self.consultas if c.estado not in bv.ESTADOS_CON_RESPUESTA}
        if fallaron or respondieron != set(self.contexto.fuentes):
            return None
        return next(iter(opciones))

    # -- Llamadas --

    def _consultas_hechas(self) -> list[ConsultaHecha]:
        return [ConsultaHecha(c.variante, c.texto, c.fuente, c.estado, c.resultados)
                for c in self.consultas]

    async def consultar_modelo(self) -> Any:
        motivo = _motivo_de_ajustes(self.foto, self.contexto.vigentes())
        if motivo is not None:
            raise _Parada(self._estado_de_parada(), motivo)
        try:
            mensaje = ia_mensaje.construir_mensaje(
                self.entrada, self.fichas_vivas(), self._consultas_hechas(),
                MAX_PARES - self.pares, modelo=self.foto.ia_modelo, valores=self.contexto.valores,
                pistas_carpeta=self._pistas_carpeta(), version=self.contexto.version_prompt,
                version_recorte=self.contexto.version_recorte)
        except ia_mensaje.MensajeDemasiadoGrandeError:
            raise _Parada("parcial", "mensaje_demasiado_grande") from None
        try:
            estimacion = ia_coste.estimar(mensaje.cuerpo, settings=self.foto)
            respuesta = await ia_coste.llamar_con_reserva(
                mensaje.cuerpo, settings=self.foto, libro=self.contexto.libro,
                reloj=self.contexto.reloj, llamar=self.contexto.llamar,
                vigentes=self.contexto.vigentes())
        except ia_coste.CosteNoCalculableError:
            raise _Parada(self._estado_de_parada(), "sin_configurar") from None
        except ia_coste.PresupuestoAgotadoError:
            raise _Parada(self._estado_de_parada(), "presupuesto_mensual") from None
        except ia_coste.GastoNoApuntadoError:
            self._contar(estimacion)
            raise _Parada("parcial", "gasto_no_apuntado") from None
        except ErrorProveedor as e:
            self._contar(estimacion)
            if e.codigo in ("no_configurada", "ajustes_cambiados"):
                apagada = not getattr(self.contexto.vigentes(), "ia_enabled", False)
                raise _Parada("parcial", "ia_apagada" if apagada else "sin_configurar") from None
            raise _Parada("parcial", "proveedor_no_responde") from None
        except asyncio.CancelledError:
            self._contar(ia_coste.estimar(mensaje.cuerpo, settings=self.foto))
            raise
        self._contar(estimacion)
        for ref in mensaje.enviadas:
            self.referencias[ref] = mensaje.referencias[ref]
        self.motivo_fin = getattr(respuesta, "motivo_fin", None)
        self.diagnostico.append({
            "motivo_fin": self.motivo_fin,
            "tokens_razonamiento": getattr(respuesta, "tokens_razonamiento", None),
            "tokens_salida": getattr(respuesta, "tokens_salida", None),
            "duracion_ms": getattr(respuesta, "duracion_ms", None),
            "huella_datos": mensaje.huella_datos, "n_fichas": mensaje.n_fichas,
            "n_numeros": mensaje.n_numeros, "recortado": mensaje.recortado})
        return mensaje, _leer_salida(respuesta.texto)

    def _estado_de_parada(self) -> Estado:
        return "parcial" if self.llamadas else "no_disponible"

    def _contar(self, estimacion: ia_coste.Estimacion) -> None:
        self.llamadas += 1
        self.coste += estimacion.eur

    async def consultas_del_modelo(self, pedidas: Sequence[str]) -> None:
        hechas = [c.texto for c in self.consultas]
        for pedida in pedidas:
            texto = validar_consulta(pedida, hechas, self.contexto.valores)
            if texto is None:
                continue                      # O2: no consume
            if self.pares >= MAX_PARES or not self.contexto.fuentes:
                self.sin_comprobar.append(texto)
                continue
            hechas.append(texto)
            for fuente in self.contexto.fuentes:
                if self.pares >= MAX_PARES:
                    break
                await self._buscar(fuente, texto, "modelo", "modelo")

    # -- Propuesta --

    def propuesta(self, mensaje: ia_mensaje.Mensaje, salida: _Propuesta) -> Resultado:
        if salida.edicion not in mensaje.enviadas:
            raise _Parada("abstencion", "cita_no_enviada")
        identificador = mensaje.referencias[salida.edicion]
        edicion = self.al_catalogo().get(identificador, identificador)
        if not edicion.startswith("catalogo:"):
            fuente, _, ident = edicion.partition(":")
            formato = _FORMATO_ID.get(fuente)
            if formato is None or not formato.match(ident) or edicion not in self.fichas:
                raise _Parada("abstencion", "cita_no_enviada")
        numero = self._numero(edicion, salida.numero)
        motivo = None
        if self.entrada.tarea == "identificar_numero" and numero is None:
            motivo = "numero_por_confirmar"
        return self.resultado("propuesta", motivo, edicion=edicion, numero=numero,
                              texto=salida.explicacion)

    def _numero(self, edicion: str, numero: str | None) -> str | None:
        if not numero:
            return None
        serie = next((s for s in self.entrada.catalogo if s.edicion == edicion), None)
        if serie is None:
            return None                       # una ficha no acredita números
        norma = bv._norma_numero
        del_nombre = {norma(n) for n in bv.extraer_numeros(self.entrada.nombre)}
        for n in serie.numeros:
            if norma(n) == norma(numero) and norma(n) in del_nombre:
                return n
        return None

    def evidencia(self, edicion: str | None, numero: str | None) -> dict[str, Any]:
        a = self.entrada.analisis
        pistas = {"titulo": a.titulo, "numero": a.numero, "anio": a.anio, "volumen": a.volumen}
        if edicion is None:
            return {"pistas": pistas}
        serie = next((s for s in self.entrada.catalogo if s.edicion == edicion), None)
        if serie is not None:
            datos = {"titulo": serie.titulo, "editorial": serie.editorial, "anio": serie.anio,
                     "volumen": serie.volumen}
        else:
            f = self.fichas.get(edicion)
            datos = {"titulo": f.titulo if f else None, "editorial": f.editorial if f else None,
                     "anio": f.anio_inicio if f else None, "volumen": f.volumen if f else None}
        return {**datos, "numero": numero, "pistas": pistas}

    def resultado(self, estado: Estado, motivo: str | None, *, edicion: str | None = None,
                  numero: str | None = None, texto: str | None = None) -> Resultado:
        return Resultado(
            edicion=edicion, numero=numero, estado=estado, motivo=motivo,
            evidencia=self.evidencia(edicion, numero), consultas=tuple(self.consultas),
            sin_comprobar=tuple(self.sin_comprobar), llamadas=self.llamadas,
            coste_reservado=self.coste, texto_modelo=texto,
            investigacion_id=self.investigacion_id, diagnostico=tuple(self.diagnostico))

    async def ejecutar(self) -> Resultado:
        try:
            self.descartar_series()
            iniciales = await self.busqueda_inicial()
            unica = self.sin_modelo(iniciales)
            if unica is not None:
                return self.resultado("propuesta", None, edicion=unica)
            mensaje, salida = await self.consultar_modelo()
            if isinstance(salida, _Consultas):
                await self.consultas_del_modelo(salida.consultas)
                mensaje, salida = await self.consultar_modelo()
                if isinstance(salida, _Consultas):
                    return self.resultado("abstencion", "presupuesto_agotado")
            if salida is None:
                return self.resultado("abstencion", "salida_cortada" if self.motivo_fin == "length"
                                      else "salida_no_valida")
            if isinstance(salida, _Abstencion):
                return self.resultado("abstencion", "modelo_se_abstiene", texto=salida.explicacion)
            return self.propuesta(mensaje, salida)
        except _Parada as p:
            return self.resultado(p.estado, p.motivo)


async def investigar(entrada: EntradaInvestigacion, *, contexto: ContextoIA,
                     investigacion_id: str | None = None) -> Resultado:
    """Investiga un pendiente (§6). Nunca más de 2 llamadas, 6 pares ni `PLAZO_S` segundos."""
    if entrada.tarea not in TAREAS:
        raise TareaNoValidaError("Tarea no válida.")
    ident = investigacion_id or nuevo_investigacion_id()
    foto = instantanea(contexto.vigentes())
    recorrido = _Recorrido(entrada, contexto, foto, ident)
    motivo = _motivo_de_ajustes(foto, foto)
    if motivo is not None:
        return _registrar(recorrido.resultado("no_disponible", motivo), recorrido)
    if not await contexto.cerrojo.tomar():
        return _registrar(recorrido.resultado("no_disponible", "otra_investigacion_en_curso"),
                          recorrido)
    try:
        tarea = asyncio.ensure_future(recorrido.ejecutar())
        _EN_CURSO[ident] = tarea
        try:
            async with asyncio.timeout(PLAZO_S):
                resultado = await asyncio.shield(tarea)
        except TimeoutError:
            tarea.cancel()
            await asyncio.gather(tarea, return_exceptions=True)
            resultado = recorrido.resultado("parcial", "tiempo_agotado")
        except asyncio.CancelledError:
            if tarea.cancelled() and not _cancelada_desde_fuera():
                resultado = recorrido.resultado("parcial", "cancelada")
            else:
                tarea.cancel()
                await asyncio.gather(tarea, return_exceptions=True)
                raise
    finally:
        _EN_CURSO.pop(ident, None)
        await asyncio.shield(contexto.cerrojo.soltar())
    return _registrar(resultado, recorrido)


def _cancelada_desde_fuera() -> bool:
    actual = asyncio.current_task()
    return bool(actual is not None and actual.cancelling())


def _registrar(resultado: Resultado, recorrido: _Recorrido) -> Resultado:
    if recorrido.referencias:
        _purgar()
        _MAPAS[resultado.investigacion_id] = (_ahora(), dict(recorrido.referencias))
    logger.info("ia.investigacion", estado=resultado.estado, motivo=resultado.motivo,
                llamadas=resultado.llamadas, pares=recorrido.pares,
                coste_reservado=str(resultado.coste_reservado),
                descartadas=recorrido.series_descartadas
                + len(recorrido.fichas) - len(recorrido.fichas_vivas()))
    return resultado


# --- Producción: entrada, cerrojo y contexto ------------------------------------------------------


async def entrada_desde_pendiente(db: AsyncSession, file_id: UUID,
                                  tarea: str) -> EntradaInvestigacion:
    """La entrada del agente desde un pendiente de «Por revisar» (§6.7.1). Solo lectura."""
    from zascarr.models import File, Issue, Publisher, Series
    from zascarr.services import importer
    from zascarr.services.review import ReviewService

    if tarea not in TAREAS:
        raise TareaNoValidaError("Tarea no válida.")
    fila = (await db.execute(
        select(File.file_path, File.file_name, File.metadata_)
        .where(File.id == file_id, *ReviewService._condiciones_pendientes()))).first()
    if fila is None:
        raise PendienteNoDisponibleError("pendiente")
    ruta, nombre, meta = fila
    meta = dict(meta or {})
    analizado, _ = importer.parsear_nombre(Path(ruta), None)
    carpeta = PurePosixPath(ruta).parent.name or None

    ids_candidatos = []
    for cand in meta.get("candidates") or []:
        try:
            ids_candidatos.append(UUID(str(cand.get("series_id"))))
        except (AttributeError, TypeError, ValueError):
            continue
    norma = normalize_title(analizado.series or "")
    por_titulo = []
    if norma:
        todas = (await db.execute(select(Series.id, Series.title))).all()
        por_titulo = [sid for sid, titulo in todas if normalize_title(titulo or "") == norma]
    elegidas = set(ids_candidatos) | set(por_titulo)
    catalogo: list[SerieCatalogo] = []
    if elegidas:
        series = (await db.execute(
            select(Series.id, Series.title, Series.start_year, Series.volume, Publisher.name,
                   Series.comic_vine_id, Series.anilist_id, Series.tebeosfera_slug, Series.gcd_id)
            .outerjoin(Publisher, Series.publisher_id == Publisher.id)
            .where(Series.id.in_(elegidas)))).all()
        numeros: dict[Any, list[str]] = {}
        consulta = select(Issue.series_id, Issue.issue_number).where(Issue.series_id.in_(elegidas))
        for sid, numero in (await db.execute(consulta)).all():
            if numero:
                numeros.setdefault(sid, []).append(numero)
        for sid, titulo, anio, vol, editorial, cv, al, tb, gcd in series:
            ids = {"comic_vine": cv, "anilist": al, "tebeosfera": tb, "gcd": gcd}
            catalogo.append(SerieCatalogo(
                edicion=f"catalogo:{sid}", titulo=str(titulo or ""), anio=anio, volumen=vol,
                editorial=editorial, numeros=tuple(sorted(numeros.get(sid, []))),
                ids_externos={f: str(v) for f, v in sorted(ids.items()) if v not in (None, "")}))
    catalogo.sort(key=lambda s: s.edicion)
    return EntradaInvestigacion(
        tarea=tarea, nombre=str(nombre or ""), carpeta=carpeta,  # type: ignore[arg-type]
        analisis=Analisis(titulo=analizado.series or None, numero=analizado.issue_number or None,
                          anio=analizado.year, volumen=analizado.volume),
        catalogo=tuple(catalogo))


class CerrojoPostgres:
    """`pg_try_advisory_lock` en una conexión dedicada, fuera del pool compartido (§6.1, R1)."""

    def __init__(self, url_asyncpg: str) -> None:
        self._url = url_asyncpg
        self._motor: Any = None
        self._conexion: Any = None

    async def tomar(self) -> bool:
        from sqlalchemy.ext.asyncio import create_async_engine
        from sqlalchemy.pool import NullPool

        self._motor = create_async_engine(self._url, poolclass=NullPool)
        try:
            self._conexion = await self._motor.connect()
            libre = (await self._conexion.execute(
                text("SELECT pg_try_advisory_lock(:k)"), {"k": CLAVE_CERROJO})).scalar_one()
            await self._conexion.commit()
        except BaseException:
            await self._cerrar(invalidar=True)
            raise
        if not libre:
            await self._cerrar(invalidar=False)
        return bool(libre)

    async def soltar(self) -> None:
        if self._conexion is None:
            return
        invalidar = False
        try:
            await self._conexion.execute(text("SELECT pg_advisory_unlock(:k)"),
                                         {"k": CLAVE_CERROJO})
            await self._conexion.commit()
        except Exception:  # noqa: BLE001 — al cerrar la sesión, Postgres suelta el cerrojo
            logger.warning("ia.cerrojo_no_liberado")
            invalidar = True
        await self._cerrar(invalidar=invalidar)

    async def _cerrar(self, *, invalidar: bool) -> None:
        conexion, motor = self._conexion, self._motor
        self._conexion = self._motor = None
        try:
            if conexion is not None:
                if invalidar:
                    await conexion.invalidate()
                await conexion.close()
        finally:
            if motor is not None:
                await motor.dispose()


def contexto_produccion(fabrica: Any, url_asyncpg: str) -> ContextoIA:
    """El contexto real: ajustes vigentes, fuentes activas, libro `ia_gasto` y cerrojo Postgres."""
    from zascarr.config import get_settings
    from zascarr.models import MetadataSource
    from zascarr.services.discovery import DiscoveryService

    ajustes = get_settings()
    interruptor = {"comic_vine": "comicvine_enabled", "anilist": "anilist_enabled",
                   "tebeosfera": "tebeosfera_enabled", "gcd": "gcd_enabled"}
    fuentes = tuple(f for f in FUENTES_IA if getattr(ajustes, interruptor[f], False))
    servicio = DiscoveryService(None)

    async def buscar(fuente: str, texto: str) -> tuple[str, list[Ficha]]:
        busqueda = await servicio.buscar_en(MetadataSource(fuente), texto, limit=10)
        return (busqueda.fuentes.get(fuente, "fallo_transitorio"),
                [Ficha.desde_resultado(r) for r in busqueda.resultados if r.source.value == fuente])

    return ContextoIA(vigentes=get_settings, fuentes=fuentes, buscar=buscar,
                      libro=ia_coste.LibroGastoPostgres(fabrica),
                      cerrojo=CerrojoPostgres(url_asyncpg),
                      valores=ia_saneado.valores_de_la_instalacion(ajustes))

#!/usr/bin/env python3
# ruff: noqa: E501
"""BL-IA08a, CAP-A: captura de las respuestas de las fuentes para un conjunto cerrado de consultas.

Solicitud autorizada: `docs/design/solicitud-CAP-A-BL-IA08.md` (0 € de IA; sin BD ni biblioteca).
Cada salto HTTP pasa por `_enviar`, donde se comprueba el TOPE antes de enviar (reintentos y
redirecciones incluidos) y el ritmo horario de GCD. No guarda URLs ni cabeceras (la clave de
Comic Vine viaja en la consulta). Todo se escribe con permisos 0600/0700 desde la creación.

    python cap_a_ia08.py --textos textos.json --salida DIR [--tope 420] [--gcd-hora 25]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections import deque
from dataclasses import asdict, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Any

CODIGO_TOPE = 75
CODIGO_SIN_ACCION = 64
FUENTES = ("comic_vine", "anilist", "tebeosfera", "gcd")
CAMPOS_RESULTADO = ("external_id", "title", "start_year", "kind", "editorial", "pais", "idioma",
                    "anio_fin", "numeros_declarados", "editorial_catalogo", "idioma_no_informado")


class TopeAlcanzado(BaseException):
    """BaseException a propósito: ningún `except Exception` de los clientes puede tragarse el tope."""

    def __init__(self, motivo: str) -> None:
        super().__init__(motivo)
        self.motivo = motivo


class Limitador:
    """Cuenta saltos HTTP y los comprueba ANTES de enviar. GCD, además, ≤ `gcd_hora` por hora."""

    def __init__(self, tope: int, gcd_hora: int, reloj=time.monotonic) -> None:
        self.tope, self.gcd_hora, self._reloj = tope, gcd_hora, reloj
        self.total = 0
        self.por_fuente: dict[str, int] = {}
        self._gcd: deque[float] = deque()

    def antes_de_enviar(self, fuente: str) -> None:
        if self.total >= self.tope:
            raise TopeAlcanzado("tope_total")
        if fuente == "gcd":
            ahora = self._reloj()
            while self._gcd and ahora - self._gcd[0] >= 3600:
                self._gcd.popleft()
            if len(self._gcd) >= self.gcd_hora:
                raise TopeAlcanzado("tope_gcd_hora")
            self._gcd.append(ahora)
        self.total += 1
        self.por_fuente[fuente] = self.por_fuente.get(fuente, 0) + 1

    def espera_gcd_s(self, saltos: int = 3) -> float:
        """Segundos hasta que quepan `saltos` más de GCD en la ventana horaria."""
        ahora = self._reloj()
        vivos = [t for t in self._gcd if ahora - t < 3600]
        sobran = len(vivos) + saltos - self.gcd_hora
        return 0.0 if sobran <= 0 else max(0.0, 3600 - (ahora - vivos[sobran - 1]) + 1)


class Registro:
    """Las respuestas de la consulta en curso (solo cuerpo y código; nunca URL ni cabeceras)."""

    def __init__(self) -> None:
        self.actual: list[dict[str, Any]] | None = None


def instalar(limitador: Limitador, registro: Registro):
    """Envuelve el envío HTTP y devuelve la función que lo restaura (el envoltorio no puede quedar instalado)."""
    from zascarr.utils import peticiones

    original = peticiones._enviar

    async def _enviar(cliente, metodo, url, *, fuente: str = "", **kw):
        limitador.antes_de_enviar(fuente)
        respuesta = await original(cliente, metodo, url, fuente=fuente, **kw)
        if registro.actual is not None:
            registro.actual.append({"codigo": respuesta.status_code,
                                    "cuerpo": respuesta.content.decode("utf-8", "replace")})
        return respuesta

    peticiones._enviar = _enviar

    def restaurar() -> None:
        peticiones._enviar = original

    return restaurar


def _serie(r: Any) -> dict[str, Any]:
    """Los campos de un `DiscoveryResult` que importan a la ficha (sin sinopsis ni portada)."""
    salida = {c: getattr(r, c, None) for c in CAMPOS_RESULTADO}
    salida["fuente"] = r.source.value
    return salida


def escribir_privado(ruta: Path, datos: Any) -> None:
    descriptor = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(descriptor, 0o600)        # también si el fichero ya existía con otros permisos; sin tocar el umask global
    with os.fdopen(descriptor, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1, default=lambda o: o.value if isinstance(o, Enum)
                  else asdict(o) if is_dataclass(o) else str(o))


async def recargar_ajustes() -> dict[str, bool]:
    """Los ajustes guardados en Ajustes, leídos en SOLO LECTURA y aplicados en memoria (como G0-b)."""
    import medir_ambiguedad_cola as ia01
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from zascarr.config import get_settings
    from zascarr.models import RuntimeSetting
    from zascarr.services import runtime_settings

    motor = create_async_engine(ia01._url_de_la_base(), poolclass=NullPool, connect_args={"timeout": 10})
    try:
        async with motor.connect() as base:
            conexion = await base.execution_options(postgresql_readonly=True)
            async with conexion.begin():
                valores = (await conexion.execute(
                    select(RuntimeSetting.values)
                    .where(RuntimeSetting.id == runtime_settings._SETTINGS_ROW_ID))).scalar()
    finally:
        await motor.dispose()
    if valores:
        runtime_settings.apply_overrides(dict(valores))
    s = get_settings()
    return {f: bool(getattr(s, k, False)) for f, k in (
        ("comic_vine", "comicvine_enabled"), ("anilist", "anilist_enabled"),
        ("tebeosfera", "tebeosfera_enabled"), ("gcd", "gcd_enabled"))}


async def capturar(textos: list[str], salida: Path, tope: int, gcd_hora: int, buscar_en=None,
                   fuentes: tuple[str, ...] = FUENTES, dormir=asyncio.sleep, recargar=None) -> int:
    from zascarr.models import MetadataSource
    from zascarr.services.discovery import DiscoveryService

    if recargar is not None:
        print("FUENTES_ACTIVAS", await recargar())
    salida.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(salida, 0o700)
    limitador, registro = Limitador(tope, gcd_hora), Registro()
    restaurar = instalar(limitador, registro)
    servicio = DiscoveryService(None)
    buscar = buscar_en or servicio.buscar_en
    resultado: dict[str, Any] = {"version": 1, "tope": tope, "gcd_hora": gcd_hora, "textos": len(textos),
                                 "consultas": [], "parada": None}
    ruta = salida / "cap-a.json"
    codigo = 0
    try:
        for fuente in fuentes:
            for i, texto in enumerate(textos):
                if fuente == "gcd":
                    espera = limitador.espera_gcd_s()
                    if espera:
                        await dormir(espera)
                antes = limitador.por_fuente.get(fuente, 0)
                registro.actual = []
                busqueda = await buscar(MetadataSource(fuente), texto, limit=10)
                resultado["consultas"].append({
                    "fuente": fuente, "texto_n": i, "estado": busqueda.fuentes.get(fuente),
                    "saltos": limitador.por_fuente.get(fuente, 0) - antes,
                    "resultados": [_serie(r) for r in busqueda.resultados],
                    "respuestas": registro.actual})
                registro.actual = None
                escribir_privado(ruta, resultado)
    except TopeAlcanzado as tope_alcanzado:
        resultado["parada"] = tope_alcanzado.motivo
        codigo = CODIGO_TOPE
        if registro.actual is not None:       # lo recibido de la consulta cortada también se guarda
            resultado["consultas"].append({"fuente": fuente, "texto_n": i, "estado": "cortada_por_tope",
                                           "saltos": limitador.por_fuente.get(fuente, 0) - antes,
                                           "resultados": [], "respuestas": registro.actual})
    finally:
        restaurar()
        resultado["saltos"] = {"total": limitador.total, **limitador.por_fuente}
        escribir_privado(ruta, resultado)
    print(f"CAPTURA total={limitador.total} por_fuente={limitador.por_fuente} parada={resultado['parada']}")
    return codigo


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--textos", required=True, type=Path)
    p.add_argument("--salida", required=True, type=Path)
    p.add_argument("--tope", type=int, default=420)
    p.add_argument("--gcd-hora", type=int, default=25)
    a = p.parse_args(argv)
    textos = json.loads(a.textos.read_text(encoding="utf-8"))
    if not (isinstance(textos, list) and textos and all(isinstance(t, str) and t.strip() for t in textos)):
        print("textos.json debe ser una lista de textos no vacíos", file=sys.stderr)
        return CODIGO_SIN_ACCION
    return asyncio.run(capturar(textos, a.salida, a.tope, a.gcd_hora, recargar=recargar_ajustes))


if __name__ == "__main__":
    raise SystemExit(main())

"""Consulta de los logs JSONL persistidos y rotados por la propia app.

No hay base de datos ni índice: los ficheros `zascarr-AAAA-MM-DD.jsonl` los
escribe `utils/registro_archivo.py`. Se leen bajo demanda y se filtran por
fecha, hora y evento; el resultado está ya saneado por #369.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from zascarr.config import get_settings
from zascarr.utils.registro_archivo import ordenar_recientes

_NOMBRE = re.compile(r"^zascarr-(\d{4}-\d{2}-\d{2})(?:\.(\d+))?\.jsonl$")
_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HORA = re.compile(r"^\d{2}(?::\d{2})?$")
_CODIGO = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_MAX = 1000
#: Gravedad mínima del filtro → niveles que incluye.
GRAVEDADES = {"warning": ("warning", "error", "critical"), "error": ("error", "critical")}


def directorio(settings=None) -> Path:
    return Path(getattr(settings or get_settings(), "log_dir", "/config/logs"))


def _archivos(directorio_logs: Path, fecha: str | None = None) -> list[Path]:
    if not directorio_logs.is_dir():
        return []
    salida = []
    for entrada in directorio_logs.iterdir():
        if not entrada.is_file():
            continue
        m = _NOMBRE.match(entrada.name)
        if m is None:
            continue
        if fecha is not None and m.group(1) != fecha:
            continue
        salida.append(entrada)
    return ordenar_recientes(salida)


def dias_disponibles(settings=None) -> list[dict]:
    """Días con fichero y tamaño total; para el selector del visor."""
    por_dia: dict[str, int] = {}
    for archivo in _archivos(directorio(settings)):
        m = _NOMBRE.match(archivo.name)
        if m is None:
            continue
        try:
            por_dia[m.group(1)] = por_dia.get(m.group(1), 0) + archivo.stat().st_size
        except OSError:
            continue
    return [{"fecha": k, "bytes": v} for k, v in sorted(por_dia.items(), reverse=True)]


def _evento(linea: str) -> dict | None:
    try:
        dato = json.loads(linea)
    except (ValueError, TypeError):
        return None
    return dato if isinstance(dato, dict) else None


def _hora(evento: dict) -> str:
    texto = str(evento.get("timestamp") or "")
    try:
        return datetime.fromisoformat(texto.replace("Z", "+00:00")).strftime("%H:%M")
    except (ValueError, TypeError):
        return ""


def leer_eventos(settings=None, *, fecha: str = "", hora: str = "",
                 evento: str = "", nivel: str = "", codigo: str = "",
                 limite: int = 300) -> list[dict]:
    """Los eventos más recientes que cumplen los filtros, del más nuevo al más antiguo.

    `nivel` es la gravedad mínima; `codigo`, un `request_id` o `ciclo_id` exacto. Un filtro
    con formato inválido no devuelve nada. Nunca más de `_MAX`.
    """
    if (fecha and not _FECHA.match(fecha)) or (hora and not _HORA.match(hora)):
        return []
    if (nivel and nivel not in GRAVEDADES) or (codigo and not _CODIGO.match(codigo)):
        return []
    limite = max(1, min(int(limite), _MAX))
    encontrados: list[dict] = []
    for archivo in _archivos(directorio(settings), fecha or None):
        try:
            lineas = archivo.read_text(encoding="utf-8", errors="replace").split("\n")
        except OSError:
            continue
        # Cada fichero está acotado por LOG_MAX_BYTES; se recorre desde el final.
        for linea in reversed(lineas):
            if (codigo and codigo not in linea) or (dato := _evento(linea)) is None:
                continue
            if hora:
                h = _hora(dato)
                if not (h == hora or (len(hora) == 2 and h.startswith(hora + ":"))):
                    continue
            if evento and str(dato.get("event", "")) != evento:
                continue
            if nivel and dato.get("level") not in GRAVEDADES[nivel]:
                continue
            if codigo and codigo not in (dato.get("request_id"), dato.get("ciclo_id")):
                continue
            encontrados.append(dato)
            if len(encontrados) >= limite:
                return encontrados
    return encontrados


def eventos_disponibles(settings=None, *, fecha: str = "") -> list[str]:
    nombres = {str(e.get("event")) for e in leer_eventos(settings, fecha=fecha, limite=_MAX)
               if e.get("event")}
    return sorted(nombres)


def texto_jsonl(eventos: list[dict]) -> str:
    return "\n".join(json.dumps(e, ensure_ascii=False, sort_keys=True) for e in eventos) + (
        "\n" if eventos else "")

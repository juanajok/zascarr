"""Sumidero JSONL persistente y rotado para los logs de ZascArr.

stdout/Docker sigue siendo la salida principal; este fichero existe para que el
coleccionista pueda consultar **logs anteriores** desde la UI sin montar el
socket de Docker. Recibe eventos ya saneados (#369), escribe una línea JSON por
evento y rota:

- un fichero por día UTC (`zascarr-AAAA-MM-DD.jsonl`);
- al superar `LOG_MAX_BYTES`, se desplaza a `.1`, `.2`… y se conserva
  `LOG_BACKUPS` por día;
- se borran los días anteriores a `LOG_RETENTION_DAYS`;
- entre todos no pasan de `LOG_MAX_TOTAL_BYTES`: se borran primero los más antiguos.

Las escrituras son O_APPEND + una sola escritura por línea; el fichero se crea
0600 y el directorio 0700. Un fallo de disco nunca tumba la petición: el
evento queda solo en stdout, se cuenta como perdido y se avisa una vez por racha.
"""
from __future__ import annotations

import contextlib
import errno
import json
import os
import re
import threading
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import structlog

_NOMBRE = re.compile(r"^zascarr-(\d{4}-\d{2}-\d{2})(?:\.(\d+))?\.jsonl$")
#: Reentrante: el recolector de basura puede liberar una tarea fallida en mitad de un registro,
#: y asyncio lo anota en el mismo hilo. Con un `Lock`, ese hilo se esperaría a sí mismo.
_lock = threading.RLock()
_writer: EscritorJsonl | None = None
_MODO_ESCRITURA = os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW


class EscritorJsonl:
    def __init__(self, directorio: Path, *, max_bytes: int = 5 * 1024 * 1024,
                 backups: int = 3, retencion_dias: int = 30,
                 max_total: int = 200 * 1024 * 1024):
        self.directorio = Path(directorio)
        self.max_bytes = max(1024, int(max_bytes))
        self.backups = max(0, int(backups))
        self.retencion_dias = max(1, int(retencion_dias))
        self.max_total = max(self.max_bytes, int(max_total))
        self.perdidos = 0          # desde el arranque
        self.racha_perdida = 0     # seguidos, hasta que se vuelve a poder escribir
        self.ultimo_error = ""
        self._dia: str | None = None
        self.directorio.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.directorio, 0o700)

    @staticmethod
    def _dia_de(evento: dict) -> str:
        texto = str(evento.get("timestamp") or "")
        try:
            return (
                datetime.fromisoformat(texto.replace("Z", "+00:00"))
                .astimezone(UTC).date().isoformat()
            )
        except (TypeError, ValueError, OSError):
            return datetime.now(UTC).date().isoformat()

    def _ruta(self, dia: str) -> Path:
        return self.directorio / f"zascarr-{dia}.jsonl"

    def _rotar(self, ruta: Path) -> None:
        try:
            for n in range(self.backups, 0, -1):
                origen = ruta.with_name(f"{ruta.stem}.{n}{ruta.suffix}")
                if origen.exists():
                    if n == self.backups:
                        origen.unlink(missing_ok=True)
                    else:
                        origen.replace(ruta.with_name(f"{ruta.stem}.{n + 1}{ruta.suffix}"))
            if ruta.exists():
                ruta.replace(ruta.with_name(f"{ruta.stem}.1{ruta.suffix}"))
        except OSError:
            return

    def _limpiar(self) -> None:
        limite = datetime.now(UTC) - timedelta(days=self.retencion_dias)
        try:
            for entrada in self.directorio.glob("zascarr-*.jsonl"):
                m = _NOMBRE.match(entrada.name)
                if not m:
                    continue
                try:
                    fecha = datetime.fromisoformat(m.group(1)).date()
                except ValueError:
                    continue
                if fecha < limite.date():
                    entrada.unlink(missing_ok=True)
            self._recortar_total()
        except OSError:
            return

    def _recortar_total(self) -> None:
        """Borra de más antiguo a más nuevo, guardando sitio para el que se está escribiendo."""
        actual = self._ruta(self._dia).name if self._dia else None
        archivos = [a for a in ordenar_recientes(self.directorio.glob("zascarr-*.jsonl"))
                    if a.name != actual and not a.is_symlink()]
        total = sum(a.stat().st_size for a in archivos)
        for archivo in reversed(archivos):
            if total <= self.max_total - self.max_bytes:
                return
            total -= archivo.stat().st_size
            archivo.unlink(missing_ok=True)

    def escribir(self, evento: dict) -> None:
        try:
            linea = (json.dumps(evento, ensure_ascii=False, sort_keys=True,
                                default=str) + "\n").encode("utf-8")
        except (TypeError, ValueError):
            return
        dia = self._dia_de(evento)
        ruta = self._ruta(dia)
        with _lock:
            if self._dia is None or dia != self._dia:
                self._dia = dia
                self._limpiar()
            try:
                tam = ruta.stat().st_size if ruta.exists() else 0
            except OSError:
                tam = 0
            if tam and tam + len(linea) > self.max_bytes:
                self._rotar(ruta)
                with contextlib.suppress(OSError):  # si no se puede borrar, se sigue escribiendo
                    self._recortar_total()
            try:
                fd = os.open(str(ruta), _MODO_ESCRITURA, 0o600)
                try:
                    previo = os.fstat(fd).st_size
                    if os.write(fd, linea) != len(linea):
                        os.ftruncate(fd, previo)  # si no, estropea la línea siguiente
                        raise OSError("escritura incompleta")
                finally:
                    os.close(fd)
            except OSError as exc:
                # El sumidero no puede tumbar el logging de la app, pero tampoco callarse.
                self.perdidos += 1
                self.racha_perdida += 1
                self.ultimo_error = errno.errorcode.get(exc.errno or 0, type(exc).__name__)
                return
            self.racha_perdida = 0


def ordenar_recientes(archivos: Iterable[Path]) -> list[Path]:
    """Ficheros de registro del más nuevo al más antiguo; ignora los ajenos.

    El índice se compara como número: `.10` es más antiguo que `.2`.
    """
    con_clave = [((m.group(1), -int(m.group(2) or 0)), a)
                 for a in archivos if (m := _NOMBRE.match(a.name))]
    return [a for _, a in sorted(con_clave, key=lambda par: par[0], reverse=True)]


def eventos_perdidos() -> int:
    """Eventos que no llegaron al fichero desde el arranque."""
    return _writer.perdidos if _writer is not None else 0


def escribir_evento(_logger=None, _metodo=None, evento=None):
    """Procesador structlog: escribe el evento ya saneado al fichero."""
    if (isinstance(evento, dict) and _writer is not None
            # Hablar del fallo escribiendo en el fichero que falla solo sumaría otra pérdida.
            and evento.get("event") != "registro.fichero_fallo"):
        with contextlib.suppress(Exception):  # nunca romper una petición por el sumidero
            racha = _writer.racha_perdida
            _writer.escribir(evento)
            if _writer.racha_perdida and not racha:
                structlog.get_logger().warning("registro.fichero_fallo", error=_writer.ultimo_error)
            elif racha and not _writer.racha_perdida:
                structlog.get_logger().info("registro.fichero_recuperado", perdidos=racha)
    return evento


def instalar_archivo_logs(settings=None) -> bool:
    """Instala el sumidero si el directorio se puede escribir. Idempotente."""
    global _writer
    from zascarr.config import get_settings

    ajustes = settings or get_settings()
    try:
        _writer = EscritorJsonl(
            Path(getattr(ajustes, "log_dir", "/config/logs")),
            max_bytes=getattr(ajustes, "log_max_bytes", 5 * 1024 * 1024),
            backups=getattr(ajustes, "log_backups", 3),
            retencion_dias=getattr(ajustes, "log_retention_days", 30),
            max_total=getattr(ajustes, "log_max_total_bytes", 200 * 1024 * 1024),
        )
    except OSError:
        _writer = None
        structlog.get_logger().warning("logs.fichero_no_escribible")
        return False
    config = structlog.get_config()
    procesadores = list(config.get("processors") or [])
    if not any(getattr(p, "__name__", "") == "escribir_evento" for p in procesadores):
        # Justo después del saneador y antes del capturador/renderer.
        idx = next((i + 1 for i, p in enumerate(procesadores)
                    if getattr(p, "__name__", "") == "sanear_evento"), None)
        if idx is None:
            idx = max(0, len(procesadores) - 1)
        procesadores.insert(idx, escribir_evento)
        structlog.configure(**{**config, "processors": procesadores})
    return True

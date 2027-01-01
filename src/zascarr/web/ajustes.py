"""
Router de ajustes de integraciones (D11) — /ui/ajustes.

Comic Vine, Prowlarr, Transmission y aMule editables desde la UI en vez
de solo por `.env` — ver services/runtime_settings.py para el porqué del
diseño (override en caliente sobre el Settings ya cacheado, sin tocar
config.py como segunda fuente de verdad). "Probar conexión" hace una
petición real con los valores DEL FORMULARIO (aunque no se hayan
guardado todavía), nunca solo con lo ya persistido — para eso está el
botón de probar antes de guardar.
"""
from __future__ import annotations

from pathlib import PurePosixPath
from urllib.parse import urlsplit
from uuid import UUID

import httpx
import structlog
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.models import ComicTradition
from zascarr.services import ia_coste, mcp_ajustes, mcp_credenciales
from zascarr.services import raices as servicio_raices
from zascarr.services.amule import AMuleClient
from zascarr.services.auth import (
    COOKIE_NAME,
    SESSION_MAX_AGE,
    atributos_cookie_sesion,
    crear_cookie_sesion,
)
from zascarr.services.blog_feed import estado_feed
from zascarr.services.compartidos import carpeta_para_transmission, dentro_de
from zascarr.services.cortesia_estado import texto_politica_ajustes
from zascarr.services.forum_scraper import (
    ForumFloodControl,
    ForumScraper,
    OrigenNoPermitidoError,
    url_de_foro_visible,
)
from zascarr.services.ia_ajustes import FormularioIA, direccion_de, marca_aviso
from zascarr.services.ia_ajustes import guardar_ia as guardar_ia_servicio
from zascarr.services.notifier import TIPOS_CONOCIDOS, Notifier, url_valida
from zascarr.services.prowlarr import ProwlarrClient
from zascarr.services.rescan_biblioteca import INTERVALOS_AJUSTES
from zascarr.services.runtime_settings import SECRET_FIELDS, RuntimeSettingsService
from zascarr.services.seguridad import (
    MENSAJE_NO_COINCIDEN,
    MODOS,
    fijar_seguridad,
    hay_contrasena,
)
from zascarr.services.transmission import TransmissionClient
from zascarr.utils.cortesia import (
    CortesiaEnEspera,
    FuenteApagada,
    politica_de,
)
from zascarr.utils.nombres_biblioteca import PRESETS
from zascarr.utils.peticiones import (
    ErrorDePeticion,
    ReintentosAgotados,
    RespuestaNoTransitoria,
    pedir_con_cortesia,
)
from zascarr.utils.robots import FUENTES_CON_ROBOTS, AccesoProhibidoPorRobots
from zascarr.web.actualizar_biblioteca import mensaje_guardado, opciones_cadencia
from zascarr.web.routes import crear_templates

logger = structlog.get_logger()
templates = crear_templates()

# Bug real, reportado: Prowlarr/Transmission/aMule fallaban con "no se pudo
# conectar" aunque la URL y las credenciales fueran correctas, mientras
# Comic Vine (un host externo real) funcionaba sin problema. Tres causas
# investigadas y descartadas/confirmadas en orden, con datos reales del
# usuario en cada paso, no solo plausibilidad:
#
# 1. Descartada: el servicio escucha solo en 127.0.0.1. `ss -tlnp`
#    confirmó los tres en 0.0.0.0/*.
# 2. Confirmada (parcial): ufw con reglas "solo LAN" para esos puertos —
#    corregida por el usuario con `ufw allow`, pero el fallo persistió.
# 3. Confirmada (causa real): `host.docker.internal` (docker-compose.yml)
#    resolvía a la puerta de enlace del puente POR DEFECTO (docker0,
#    172.17.0.1) en vez de a la de la red PERSONALIZADA que de verdad usa
#    el contenedor (docker-compose siempre crea una propia — en este caso
#    172.18.0.1). Confirmado comparando `docker exec ... getent hosts
#    host.docker.internal` contra `docker inspect ... Networks.*.Gateway`:
#    no coincidían. Corregido en docker-entrypoint.sh (autocorrige
#    /etc/hosts en el arranque, sin cambios de código aquí) — este mensaje
#    ahora cubre también ese caso por si alguien sigue en una versión
#    anterior. Se avisa solo cuando la excepción es de conexión
#    (rechazada/timeout/DNS): un error HTTP real (401, 500...) significa
#    que SÍ se llegó al servicio, y esta pista solo confundiría ahí.
# A10: la subred de Docker NO se adivina aquí. Desde dentro del contenedor no
# se puede leer el cortafuegos del host ni con qué subred se creó su red, y una
# regla que parece precisa pero apunta a otra red es peor que no dar ninguna
# (caso real del 2026-09-25: la regla era correcta y aun así no arregló nada,
# porque era de OTRA red de Docker). El comando exacto lo da el diagnóstico,
# que sí corre en el host y lee la subred real.
_PISTA_CONEXION_RECHAZADA = (
    " Tres causas habituales si el servicio corre en esta misma máquina "
    "(fuera de Docker): (1) host.docker.internal resolviendo a la red "
    "Docker equivocada — actualiza a la última versión de ZascArr, que lo "
    "autocorrige; (2) un cortafuegos (ufw/iptables) con reglas limitadas "
    "a tu LAN que no incluyen ninguna red de Docker — la subred exacta no "
    "se puede saber desde aquí: ejecútalo TÚ en la Pi (fuera del "
    "contenedor) con: sudo bash scripts/diagnostico-red.sh ; lee la subred "
    "del propio Docker y te propone el comando, sin aplicarlo; "
    "(3) el servicio escucha solo en 127.0.0.1, no en 0.0.0.0 — "
    "compruébalo con: ss -tlnp | grep <puerto>."
)


def _mensaje_conexion_fallida(exc: httpx.HTTPError) -> str:
    if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
        return (
            "No se pudo conectar (conexión rechazada, timeout o nombre sin resolver)."
            + _PISTA_CONEXION_RECHAZADA
        )
    return "No se pudo conectar (red o timeout)."

router = APIRouter(prefix="/ui/ajustes", tags=["ui"])


def _sin_cache(respuesta: HTMLResponse) -> HTMLResponse:
    """AC-07/ajustes: ninguna respuesta con datos de acceso se sirve de caché."""
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


def _ids_prowlarr(settings) -> list[int]:
    crudo = getattr(settings, "prowlarr_indexer_ids", "") or ""
    return [int(t) for t in crudo.replace(";", ",").split(",") if t.strip().isdigit()]


def _contexto() -> dict:
    s = get_settings()
    return {
        "comicvine_api_key_configurada": bool(s.comicvine_api_key),
        "comicvine_enabled": s.comicvine_enabled,
        "anilist_enabled": s.anilist_enabled,
        "tebeosfera_enabled": s.tebeosfera_enabled,
        "gcd_enabled": s.gcd_enabled,
        "metron_enabled": bool(getattr(s, "metron_enabled", False)),
        "open_library_enabled": bool(getattr(s, "open_library_enabled", False)),
        "fandom_dc_enabled": bool(getattr(s, "fandom_dc_enabled", False)),
        "fandom_marvel_enabled": bool(getattr(s, "fandom_marvel_enabled", False)),
        "reading_orders_enabled": bool(getattr(s, "reading_orders_enabled", False)),
        "continuity_guide_enabled": bool(getattr(s, "continuity_guide_enabled", False)),
        # SCR5: solo el feed RSS público; no se pide el HTML de los artículos.
        "comic_book_herald_enabled": bool(getattr(s, "comic_book_herald_enabled", False)),
        "metron_token_configurado": bool(getattr(s, "metron_token", "")),
        "fuentes_heredadas": s.fuentes_heredadas,
        "prowlarr_url": s.prowlarr_url,
        "prowlarr_api_key_configurada": bool(s.prowlarr_api_key),
        "prowlarr_enabled": s.prowlarr_enabled,
        "prowlarr_indexer_ids": getattr(s, "prowlarr_indexer_ids", ""),
        "prowlarr_indexers_elegidos": _ids_prowlarr(s),
        "transmission_url": s.transmission_url,
        # BL-CICLO2: la ruta como la ve Transmission; lo guardado no cambia por mirarlo.
        "transmission_download_dir": carpeta_para_transmission(
            getattr(s, "transmission_download_dir", "") or "", s),
        "transmission_username": s.transmission_username,
        "transmission_password_configurada": bool(s.transmission_password),
        "transmission_enabled": s.transmission_enabled,
        "amule_url": s.amule_url,
        "amule_password_configurada": bool(s.amule_password),
        "amule_enabled": s.amule_enabled,
        # SCR4/D-1: tarjeta del foro. La contraseña NUNCA viaja a la plantilla (solo si consta).
        # `getattr` tolera los dobles antiguos de Ajustes que aún no declaran estos campos.
        # m-1 (SecOps): nunca se pinta `user:pass@` ni una query de sesión (`?s=`).
        "forum_url": url_de_foro_visible(getattr(s, "forum_url", "") or ""),
        "forum_username": getattr(s, "forum_username", ""),
        "forum_password_configurada": bool(getattr(s, "forum_password", "")),
        "forum_enabled": bool(getattr(s, "forum_enabled", False)),
        # m-4: el esquema se compara sin distinguir mayúsculas (`HTTP://` también avisa).
        "forum_http_sin_tls": url_de_foro_visible(
            getattr(s, "forum_url", "") or "").lower().startswith("http://"),
        "carpetas_compartidas": list(getattr(s, "carpetas_compartidas", []) or []),
        "carpetas_disponibles": [
            {"ruta": str(ruta), "nombre": nombre}
            for campo, nombre in (
                ("library_path", "Biblioteca"),
                ("downloads_path", "Descargas"),
                ("amule_incoming_dir", "Incoming de aMule"),
            )
            if (ruta := getattr(s, campo, None))
        ],
        "auth_mode": s.auth_mode,
        "auth_username": s.auth_username,
        "auth_password_configurada": bool(s.auth_password_hash),
        "hay_contrasena": hay_contrasena(s),
        "base_url": s.base_url,
        "webhook_enabled": s.webhook_enabled,
        "webhook_type": s.webhook_type,
        "webhook_url": s.webhook_url,
        "webhook_token_configurado": bool(s.webhook_token),
        "webhook_chat_id": s.webhook_chat_id,
        "webhook_incluir_nombres": s.webhook_incluir_nombres,
        "opciones_actualizar": opciones_cadencia(
            max(0, int(getattr(s, "rescan_interval_minutes", 1440)))),
        "quality_profile": getattr(s, "quality_profile", "equilibrado"),
        "upgrade_scan_interval_minutes": getattr(s, "upgrade_scan_interval_minutes", 360),
        "upgrade_scan_batch": getattr(s, "upgrade_scan_batch", 3),
        "cortesia": texto_politica_ajustes(s),
        "blog_feed_enabled": bool(getattr(s, "blog_feed_enabled", False)),
        "blog_feed_url": getattr(s, "blog_feed_url", ""),
        "blog_feed_name": getattr(s, "blog_feed_name", "Blog o RSS"),
        "naming_enabled": bool(getattr(s, "naming_enabled", False)),
        "naming_preset": getattr(s, "naming_preset", "clasico"),
        "naming_padding": getattr(s, "naming_padding", 0),
        "nombres_presets": PRESETS,
        "import_create_missing_issue": bool(getattr(s, "import_create_missing_issue", False)),
        "import_convert_cbr": bool(getattr(s, "import_convert_cbr", False)),
        **_contexto_ia(s),
    }


def _contexto_ia(s) -> dict:
    """BL-IA03: lo que pinta «Investigar con IA». La clave nunca viaja a la plantilla."""
    url = getattr(s, "ia_base_url", "") or ""
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        host = ""
    return {
        "ia_enabled": bool(getattr(s, "ia_enabled", False)),
        "ia_base_url": url,
        "ia_proveedor_host": host,
        # Marca del aviso, ligada al origen que nombra (vacía si no hay dirección válida).
        "ia_marca_aviso": marca_aviso(s, direccion_de(url)),
        "ia_http": url.lower().startswith("http://"),
        "ia_clave_configurada": bool(getattr(s, "ia_api_key", "")),
        "ia_modelo": getattr(s, "ia_modelo", ""),
        "ia_modo_coste": getattr(s, "ia_modo_coste", "por_uso"),
        "ia_tarifa_entrada": getattr(s, "ia_tarifa_entrada_eur_mtok", ""),
        "ia_tarifa_salida": getattr(s, "ia_tarifa_salida_eur_mtok", ""),
        "ia_tarifas_fecha": getattr(s, "ia_tarifas_fecha", ""),
        "ia_presupuesto": getattr(s, "ia_presupuesto_mensual_eur", "5"),
        "ia_peticiones_mes": getattr(s, "ia_peticiones_mes", 0),
        "hay_contrasena": hay_contrasena(s),
    }




TRADICIONES_ETIQUETAS = {
    "american": "Grapa americana",
    "british": "Británico",
    "hispanoamericano": "Hispanoamericano",
    "manga": "Manga",
    "manhwa": "Manhwa",
    "manhua": "Manhua",
    "tebeo": "Tebeo español",
    "franco_belgian": "Franco-belga (BD)",
    "fumetti": "Fumetti",
    "other": "Otra",
}


async def _contexto_raices(db: AsyncSession) -> dict:
    """Contexto de la tarjeta de discos; si la BD no está disponible, la página sigue."""
    try:
        raices = await servicio_raices.listar_con_tradiciones(db)
        mapa = {str(t.tradition.value): str(t.root_id)
                for r in raices for t in getattr(r, "traditions", []) or []}
        from sqlalchemy import func, select

        from zascarr.models import File
        recuentos = dict((await db.execute(
            select(File.root_id, func.count(File.id)).group_by(File.root_id))).all())
        datos = []
        for r in raices:
            datos.append({
                "id": str(r.id), "name": r.name, "path": r.path,
                "host_path": r.host_path or "", "enabled": bool(r.enabled),
                "is_default": bool(r.is_default),
                "estado": servicio_raices.estado_de_raiz(r),
                "archivos": int(recuentos.get(r.id, 0)),
                "tradiciones": sorted(
                    TRADICIONES_ETIQUETAS.get(t.tradition.value, t.tradition.value)
                    for t in getattr(r, "traditions", []) or []),
            })
        return {
            "raices_admin": datos, "mapa_tradiciones": mapa,
            "montajes_disponibles": [
                {"path": m.path, "host_path": m.host_path}
                for m in servicio_raices.montajes_libres(raices)],
            "tradiciones_admin": [
                {"valor": t.value, "etiqueta": TRADICIONES_ETIQUETAS.get(t.value, t.value)}
                for t in ComicTradition],
        }
    except Exception:  # noqa: BLE001 — la tarjeta no puede tumbar Ajustes si la BD no responde
        logger.warning("ajustes.raices_no_disponibles", exc_info=False)
        return {"raices_admin": [], "mapa_tradiciones": {}, "montajes_disponibles": [],
                "tradiciones_admin": []}


async def _contexto_gasto_ia(db: AsyncSession) -> dict:
    """BL-IA03, pieza E (E2): gasto del mes de «Investigar con IA», solo lectura.

    Un fallo al leer el libro no rompe Ajustes: la línea no se pinta.
    """
    try:
        mes = ia_coste.mes_actual()
        resumen = ia_coste.resumen_ajustes(get_settings(), await ia_coste.leer_estado(db, mes), mes)
    except Exception:  # noqa: BLE001 — la tarjeta no puede tumbar Ajustes si la BD no responde
        logger.warning("ajustes.gasto_ia_no_disponible", exc_info=False)
        resumen = ia_coste.ResumenGasto(None, None)
    return {"ia_gasto_consumo": resumen.consumo, "ia_gasto_aviso": resumen.aviso,
            "ia_gasto_aviso_tipo": resumen.aviso_tipo}


def _direccion_mcp(request: Request, settings) -> tuple[str, bool]:
    """(dirección para copiar, ¿solo vale en este equipo?), según cómo se ha abierto Ajustes."""
    origen = f"{request.url.scheme}://{request.url.netloc}"
    try:
        base = urlsplit(getattr(settings, "base_url", "") or "")
        if base.hostname and base.hostname == request.url.hostname:
            origen = f"{base.scheme}://{base.netloc}"      # tras un proxy, aquí solo se ve http
    except ValueError:
        pass
    host = request.url.hostname or ""
    return f"{origen}/mcp", host in ("localhost", "::1") or host.startswith("127.")


async def _contexto_mcp(request: Request, db: AsyncSession) -> dict:
    """BL-IA11 §6: «Consultar desde otra aplicación». Nunca lleva una clave ya creada."""
    s = get_settings()
    try:
        claves = await mcp_credenciales.listar(db)
    except Exception:  # noqa: BLE001 — la tarjeta no puede tumbar Ajustes si la BD no responde
        logger.warning("ajustes.claves_mcp_no_disponibles", exc_info=False)
        claves = None
    direccion, solo_este_equipo = _direccion_mcp(request, s)
    return {"mcp_enabled": bool(getattr(s, "mcp_enabled", False)),
            "mcp_proxy": bool(getattr(s, "mcp_proxy_en_mi_red", False)), "mcp_claves": claves,
            "mcp_direccion": direccion, "mcp_solo_este_equipo": solo_este_equipo,
            "hay_contrasena": hay_contrasena(s)}


@router.get("", response_class=HTMLResponse)
async def index(request: Request, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    contexto = _contexto()
    contexto.update(await _contexto_raices(db))
    contexto.update(await _contexto_gasto_ia(db))
    contexto.update(await _contexto_mcp(request, db))
    return _sin_cache(templates.TemplateResponse(request, "ajustes.html", contexto))


@router.post("/guardar/raices", response_class=HTMLResponse)
async def guardar_raices(request: Request, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    form = await request.form()
    asignaciones = {
        clave.removeprefix("trad_"): (str(valor) if valor else None)
        for clave, valor in form.items() if clave.startswith("trad_")
    }
    try:
        await servicio_raices.guardar_mapa(db, asignaciones)
        await db.commit()
    except Exception as exc:  # noqa: BLE001 — mensaje de dominio, sin detalle técnico
        await db.rollback()
        return templates.TemplateResponse(
            request, "_ajustes_guardado.html",
            {"error": str(exc) if isinstance(exc, servicio_raices.RaizInvalidaError)
             else "No se pudo guardar el reparto de discos.", "nombre": "Discos"})
    return templates.TemplateResponse(
        request, "_ajustes_guardado.html",
        {"nombre": "Discos",
         "aviso": ("Los archivos que ya tienes no se mueven; solo cambia "
                   "dónde se importan los nuevos.")})


@router.post("/raices/crear", response_class=HTMLResponse)
async def crear_raiz(
    request: Request, path: str = Form(...), name: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    try:
        await servicio_raices.crear_raiz(db, path=path, name=name)
        await db.commit()
    except Exception as exc:  # noqa: BLE001
        await db.rollback()
        return templates.TemplateResponse(
            request, "_ajustes_guardado.html",
            {"error": str(exc) if isinstance(exc, servicio_raices.RaizInvalidaError)
             else "No se pudo añadir el disco.", "nombre": "Discos"})
    return templates.TemplateResponse(request, "_ajustes_guardado.html", {"nombre": "Discos"})


@router.post("/raices/{root_id}/habilitar", response_class=HTMLResponse)
async def habilitar_raiz(
    request: Request, root_id: UUID, enabled: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    try:
        await servicio_raices.cambiar_habilitada(db, root_id, enabled)
        await db.commit()
    except Exception as exc:  # noqa: BLE001
        await db.rollback()
        return templates.TemplateResponse(
            request, "_ajustes_guardado.html",
            {"error": str(exc) if isinstance(exc, servicio_raices.RaizInvalidaError)
             else "No se pudo cambiar el disco.", "nombre": "Discos"})
    return templates.TemplateResponse(request, "_ajustes_guardado.html", {"nombre": "Discos"})


@router.post("/raices/{root_id}/predeterminada", response_class=HTMLResponse)
async def predeterminada_raiz(
    request: Request, root_id: UUID, db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    try:
        await servicio_raices.cambiar_por_defecto(db, root_id)
        await db.commit()
    except Exception as exc:  # noqa: BLE001
        await db.rollback()
        return templates.TemplateResponse(
            request, "_ajustes_guardado.html",
            {"error": str(exc) if isinstance(exc, servicio_raices.RaizInvalidaError)
             else "No se pudo elegir el disco por defecto.", "nombre": "Discos"})
    return templates.TemplateResponse(request, "_ajustes_guardado.html", {"nombre": "Discos"})


@router.post("/raices/{root_id}/borrar", response_class=HTMLResponse)
async def borrar_raiz(
    request: Request, root_id: UUID, db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    try:
        await servicio_raices.borrar_raiz(db, root_id)
        await db.commit()
    except Exception as exc:  # noqa: BLE001
        await db.rollback()
        return templates.TemplateResponse(
            request, "_ajustes_guardado.html",
            {"error": str(exc) if isinstance(exc, servicio_raices.RaizInvalidaError)
             else "No se pudo borrar el disco.", "nombre": "Discos"})
    return templates.TemplateResponse(request, "_ajustes_guardado.html", {"nombre": "Discos"})


@router.post("/guardar/comic-vine", response_class=HTMLResponse)
async def guardar_comic_vine(
    request: Request, comicvine_api_key: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    await RuntimeSettingsService(db).save({"comicvine_api_key": comicvine_api_key})
    return templates.TemplateResponse(request, "_ajustes_guardado.html", {"nombre": "Comic Vine"})


@router.post("/guardar/metron", response_class=HTMLResponse)
async def guardar_metron(
    request: Request, metron_token: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    await RuntimeSettingsService(db).save({"metron_token": metron_token})
    return templates.TemplateResponse(
        request, "_ajustes_guardado.html", {"nombre": "Metron"})


@router.post("/guardar/avisos", response_class=HTMLResponse)
async def guardar_avisos(
    request: Request,
    webhook_enabled: bool = Form(default=False),
    webhook_type: str = Form(default="generic"),
    webhook_url: str = Form(default=""),
    webhook_token: str = Form(default=""),
    webhook_chat_id: str = Form(default=""),
    webhook_incluir_nombres: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    # UXA-14b (#1257): cada error se pega a su campo (Tipo o Dirección) y, con dos, al resumen
    # A1. El bloque de campos se repinta fuera de banda con los valores enviados; el token nunca
    # vuelve a la respuesta (el campo va vacío y solo cambia su placeholder).
    errores: dict[str, str] = {}
    if webhook_type not in TIPOS_CONOCIDOS:
        errores["webhook_type"] = (
            f"Tipo de aviso no reconocido: «{webhook_type}». Elige uno de la lista."
        )
    url_limpia = webhook_url.rstrip("/")
    if webhook_type != "telegram" and url_limpia and not url_valida(url_limpia):
        errores["webhook_url"] = (
            "La URL del aviso tiene que empezar por http:// o https:// y llevar un host."
        )
    if errores:
        contexto = _contexto_avisos_campos(
            webhook_type=webhook_type, webhook_url=webhook_url,
            webhook_chat_id=webhook_chat_id,
            webhook_incluir_nombres=webhook_incluir_nombres,
            webhook_enabled=webhook_enabled, errores=errores,
        )
        contexto.update({"nombre": "Avisos", "error": next(iter(errores.values()))})
        return templates.TemplateResponse(request, "_ajustes_guardado.html", contexto)
    await RuntimeSettingsService(db).save({
        "webhook_enabled": webhook_enabled,
        "webhook_type": webhook_type,
        "webhook_url": url_limpia,
        "webhook_token": webhook_token,
        "webhook_chat_id": webhook_chat_id,
        "webhook_incluir_nombres": webhook_incluir_nombres,
    })
    contexto = _contexto_avisos_campos(
        webhook_type=webhook_type, webhook_url=url_limpia,
        webhook_chat_id=webhook_chat_id,
        webhook_incluir_nombres=webhook_incluir_nombres,
        webhook_enabled=webhook_enabled, errores={},
    )
    contexto["nombre"] = "Avisos"
    return templates.TemplateResponse(request, "_ajustes_guardado.html", contexto)


def _contexto_avisos_campos(
    *, webhook_type: str, webhook_url: str, webhook_chat_id: str,
    webhook_incluir_nombres: bool, webhook_enabled: bool, errores: dict[str, str],
) -> dict:
    """Contexto del bloque OOB de Avisos: valores enviados (nunca el token) y errores por campo."""
    s = get_settings()
    return {
        "webhook_type": webhook_type,
        "webhook_url": webhook_url,
        "webhook_token_configurado": bool(s.webhook_token),
        "webhook_chat_id": webhook_chat_id,
        "webhook_incluir_nombres": bool(webhook_incluir_nombres),
        "webhook_enabled": bool(webhook_enabled),
        "errores": errores,
        "campos_oob": True,
        "tarjeta": "avisos",
    }


@router.post("/probar/avisos", response_class=HTMLResponse)
async def probar_avisos(
    request: Request,
    webhook_type: str = Form(default="generic"),
    webhook_url: str = Form(default=""),
    webhook_token: str = Form(default=""),
    webhook_chat_id: str = Form(default=""),
) -> HTMLResponse:
    """Prueba el aviso con lo que hay EN EL FORMULARIO, guardado o no.

    Misma convención que el resto de «Probar conexión» (D11): si el secreto llega
    vacío se usa el guardado como reserva, porque la UI nunca lo rellena. Si no,
    quien cambia la URL y pulsa «Enviar aviso de prueba» sin guardar probaría la
    configuración vieja y vería un resultado engañoso.
    """
    settings = get_settings()
    if webhook_type not in TIPOS_CONOCIDOS:
        return templates.TemplateResponse(request, "_ajustes_prueba.html", {
            "ok": False, "mensaje": f"Tipo de aviso no reconocido: «{webhook_type}».",
        })
    url = webhook_url.rstrip("/") or settings.webhook_url
    if webhook_type != "telegram" and url and not url_valida(url):
        return templates.TemplateResponse(request, "_ajustes_prueba.html", {
            "ok": False,
            "mensaje": ("La URL del aviso tiene que empezar por http:// o "
                        "https:// y llevar un host."),
        })
    de_prueba = settings.model_copy(update={
        "webhook_type": webhook_type,
        "webhook_url": url,
        "webhook_token": webhook_token or settings.webhook_token,
        "webhook_chat_id": webhook_chat_id or settings.webhook_chat_id,
    })
    resultado = await Notifier(settings=de_prueba).aviso_de_prueba()
    return templates.TemplateResponse(request, "_ajustes_prueba.html", {
        "ok": resultado.ok,
        "mensaje": "Aviso enviado." if resultado.ok else f"No se pudo enviar: {resultado.motivo}.",
    })


@router.post("/guardar/actualizar-biblioteca", response_class=HTMLResponse)
async def guardar_actualizar_biblioteca(
    request: Request,
    rescan_interval_minutes: str = Form(default="1440"),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """#1160: cadencia de «Actualizar la biblioteca»: apagada, diaria o semanal.

    Un valor fijado en la instalación (p. ej. 720 desde el `.env`) se acepta solo si es el vigente:
    así guardar sin tocarlo no lo pisa en silencio, y no se admite cualquier otro número."""
    vigente = max(0, int(getattr(get_settings(), "rescan_interval_minutes", 1440)))
    try:
        minutos = int(rescan_interval_minutes)
    except (TypeError, ValueError):
        minutos = 1440
    if minutos not in INTERVALOS_AJUSTES and minutos != vigente:
        minutos = 1440
    await RuntimeSettingsService(db).save({"rescan_interval_minutes": minutos})
    return templates.TemplateResponse(request, "_ajustes_actualizar_guardado.html", {
        "mensaje": mensaje_guardado(minutos),
    })


@router.post("/guardar/calidad", response_class=HTMLResponse)
async def guardar_calidad(
    request: Request,
    quality_profile: str = Form(default="equilibrado"),
    upgrade_scan_interval_minutes: str = Form(default="360"),
    upgrade_scan_batch: str = Form(default="3"),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """BL-D2/D3: perfil legible de calidad y cadencia del escaneo de mejoras."""
    if quality_profile not in ("mejor", "equilibrado", "cualquiera"):
        quality_profile = "equilibrado"
    try:
        intervalo = int(upgrade_scan_interval_minutes)
    except (TypeError, ValueError):
        intervalo = 360
    if intervalo not in (0, 180, 360, 720, 1440):
        intervalo = 360
    try:
        lote = int(upgrade_scan_batch)
    except (TypeError, ValueError):
        lote = 3
    if lote not in (1, 3, 5, 10):
        lote = 3
    await RuntimeSettingsService(db).save({
        "quality_profile": quality_profile,
        "upgrade_scan_interval_minutes": intervalo,
        "upgrade_scan_batch": lote,
    })
    return templates.TemplateResponse(request, "_ajustes_guardado.html", {"nombre": "Calidad"})


@router.post("/guardar/blog", response_class=HTMLResponse)
async def guardar_blog(
    request: Request,
    blog_feed_enabled: bool = Form(default=False),
    blog_feed_url: str = Form(default=""),
    blog_feed_name: str = Form(default="Blog o RSS"),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """BLOG1: feed RSS/Atom genérico; el usuario aporta la URL.

    UXA-14b (#1257): el error de la dirección se pinta junto al campo y el bloque se repinta
    fuera de banda con lo que se escribió; el servidor no sustituye el formulario ni pierde el foco.
    """
    url = (blog_feed_url or "").strip()
    nombre = (blog_feed_name or "").strip()[:120] or "Blog o RSS"
    errores: dict[str, str] = {}
    if url and not estado_feed(url):
        errores["blog_feed_url"] = (
            "La dirección no es válida para el conector: usa un dominio público "
            "http:// o https://, sin IP, credenciales ni puerto."
        )
    elif blog_feed_enabled and not url:
        errores["blog_feed_url"] = "Escribe la dirección del blog o RSS antes de activarlo."
    if errores:
        contexto = _contexto_blog_campos(
            blog_feed_enabled=blog_feed_enabled, blog_feed_name=blog_feed_name,
            blog_feed_url=blog_feed_url, errores=errores,
        )
        contexto.update({"nombre": "Blog o RSS", "error": next(iter(errores.values()))})
        return templates.TemplateResponse(request, "_ajustes_guardado.html", contexto)
    await RuntimeSettingsService(db).save({
        "blog_feed_enabled": bool(blog_feed_enabled),
        "blog_feed_url": url,
        "blog_feed_name": nombre,
    })
    contexto = _contexto_blog_campos(
        blog_feed_enabled=blog_feed_enabled, blog_feed_name=nombre,
        blog_feed_url=url, errores={},
    )
    contexto["nombre"] = "Blog o RSS"
    return templates.TemplateResponse(request, "_ajustes_guardado.html", contexto)


def _contexto_blog_campos(
    *, blog_feed_enabled: bool, blog_feed_name: str, blog_feed_url: str,
    errores: dict[str, str],
) -> dict:
    return {
        "blog_feed_enabled": bool(blog_feed_enabled),
        "blog_feed_name": blog_feed_name,
        "blog_feed_url": blog_feed_url,
        "errores": errores,
        "campos_oob": True,
        "tarjeta": "blog",
    }


@router.post("/guardar/nombres", response_class=HTMLResponse)
async def guardar_nombres(
    request: Request,
    naming_enabled: bool = Form(default=False),
    naming_preset: str = Form(default="clasico"),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """BL-B9: activa/desactiva nombres nuevos y elige su preset.

    UXA-14b (#1257): un preset inexistente se marca en el propio selector y el bloque se
    repinta fuera de banda con lo enviado; el resumen A1 solo aparece si hubiera más de un error.
    """
    errores: dict[str, str] = {}
    if naming_preset not in PRESETS:
        errores["naming_preset"] = "Ese estilo de nombre no existe. Elige uno de la lista."
    if errores:
        contexto = _contexto_nombres_campos(
            naming_enabled=naming_enabled, naming_preset=naming_preset, errores=errores)
        contexto.update({"nombre": "Nombres de archivo", "error": next(iter(errores.values()))})
        return templates.TemplateResponse(request, "_ajustes_guardado.html", contexto)
    await RuntimeSettingsService(db).save({
        "naming_enabled": bool(naming_enabled),
        "naming_preset": naming_preset,
    })
    contexto = _contexto_nombres_campos(
        naming_enabled=naming_enabled, naming_preset=naming_preset, errores={})
    contexto["nombre"] = "Nombres de archivo"
    return templates.TemplateResponse(request, "_ajustes_guardado.html", contexto)


def _contexto_nombres_campos(
    *, naming_enabled: bool, naming_preset: str, errores: dict[str, str],
) -> dict:
    return {
        "naming_enabled": bool(naming_enabled),
        "naming_preset": naming_preset,
        "errores": errores,
        "campos_oob": True,
        "tarjeta": "nombres",
    }


@router.post("/guardar/importacion", response_class=HTMLResponse)
async def guardar_importacion(
    request: Request,
    import_create_missing_issue: bool = Form(default=False),
    import_convert_cbr: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """B23: crear el primer número y convertir CBR al importar."""
    await RuntimeSettingsService(db).save({
        "import_create_missing_issue": bool(import_create_missing_issue),
        "import_convert_cbr": bool(import_convert_cbr),
    })
    return templates.TemplateResponse(request, "_ajustes_guardado.html", {
        "nombre": "Importación",
    })


def _fuentes_de_robots_cambiadas(previas: dict, nuevas: dict) -> tuple[str, ...]:
    """Fuentes cuyo booleano de activación cambia (para olvidar solo sus orígenes, M-4)."""
    return tuple(fuente for fuente in FUENTES_CON_ROBOTS
                 if bool(previas.get(fuente, False)) != bool(nuevas.get(fuente, False)))


@router.post("/guardar/fuentes", response_class=HTMLResponse)
async def guardar_fuentes(
    request: Request,
    comicvine_enabled: bool = Form(default=False),
    anilist_enabled: bool = Form(default=False),
    tebeosfera_enabled: bool = Form(default=False),
    gcd_enabled: bool = Form(default=False),
    metron_enabled: bool = Form(default=False),
    open_library_enabled: bool = Form(default=False),
    fandom_dc_enabled: bool = Form(default=False),
    fandom_marvel_enabled: bool = Form(default=False),
    reading_orders_enabled: bool = Form(default=False),
    continuity_guide_enabled: bool = Form(default=False),
    comic_book_herald_enabled: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    # M-4: solo se olvida el estado de robots de las fuentes que cambian de estado; si el
    # guardado falla no se olvida nada (el estado en memoria sigue a la configuración real).
    ajustes_previos = get_settings()
    previas = {fuente: bool(getattr(ajustes_previos, f"{fuente}_enabled", False))
               for fuente in FUENTES_CON_ROBOTS}
    nuevas = {
        "fandom_dc": fandom_dc_enabled,
        "fandom_marvel": fandom_marvel_enabled,
        "reading_orders": reading_orders_enabled,
        "continuity_guide": continuity_guide_enabled,
        "comic_book_herald": comic_book_herald_enabled,
    }
    await RuntimeSettingsService(db).save({
        "comicvine_enabled": comicvine_enabled,
        "anilist_enabled": anilist_enabled,
        "tebeosfera_enabled": tebeosfera_enabled,
        "gcd_enabled": gcd_enabled,
        "metron_enabled": metron_enabled,
        "open_library_enabled": open_library_enabled,
        "fandom_dc_enabled": fandom_dc_enabled,
        "fandom_marvel_enabled": fandom_marvel_enabled,
        "reading_orders_enabled": reading_orders_enabled,
        "continuity_guide_enabled": continuity_guide_enabled,
        "comic_book_herald_enabled": comic_book_herald_enabled,
        # Guardar es tomar la decisión (aunque sea confirmar el estado actual): deja de ser
        # «heredado».
        "fuentes_heredadas": False,
    })
    if any(previas.values()) or any(nuevas.values()):
        from zascarr.utils.robots import olvidar_origenes_de_fuente

        for fuente in _fuentes_de_robots_cambiadas(previas, nuevas):
            olvidar_origenes_de_fuente(fuente)
    return templates.TemplateResponse(
        request, "_ajustes_guardado.html", {"nombre": "Fuentes de datos"}
    )


@router.post("/guardar/prowlarr", response_class=HTMLResponse)
async def guardar_prowlarr(
    request: Request, prowlarr_url: str = Form(...),
    prowlarr_api_key: str = Form(default=""),
    prowlarr_enabled: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    await RuntimeSettingsService(db).save({
        "prowlarr_url": prowlarr_url.rstrip("/"),
        "prowlarr_api_key": prowlarr_api_key,
        "prowlarr_enabled": prowlarr_enabled,
    })
    return templates.TemplateResponse(request, "_ajustes_guardado.html", {"nombre": "Prowlarr"})


@router.get("/prowlarr/indexers", response_class=HTMLResponse)
async def elegir_indexers_prowlarr(request: Request) -> HTMLResponse:
    """Carga los indexers de Prowlarr solo cuando la persona lo pide."""
    settings = get_settings()
    if not (settings.prowlarr_url.strip() and settings.prowlarr_api_key.strip()):
        return templates.TemplateResponse(
            request, "_ajustes_prowlarr_indexers.html",
            {"error": "Configura primero la URL y la clave de Prowlarr."})
    try:
        indexers = await ProwlarrClient().list_indexers()
    except Exception:  # noqa: BLE001 — la UI explica el fallo, no inventa lista
        logger.warning("ajustes.prowlarr_indexers_failed")
        return templates.TemplateResponse(
            request, "_ajustes_prowlarr_indexers.html",
            {"error": "No se pudo leer la lista de indexers de Prowlarr."})
    return templates.TemplateResponse(
        request, "_ajustes_prowlarr_indexers.html", {
            "indexers": indexers, "seleccionados": _ids_prowlarr(settings), "error": None,
        })


@router.post("/guardar/prowlarr-indexers", response_class=HTMLResponse)
async def guardar_prowlarr_indexers(
    request: Request, db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Guarda los IDs elegidos; vacío significa «todos»."""
    form = await request.form()
    ids = [int(v) for v in form.getlist("indexer_ids") if str(v).strip().isdigit()]
    valor = ",".join(str(i) for i in dict.fromkeys(ids) if i > 0)
    await RuntimeSettingsService(db).save({"prowlarr_indexer_ids": valor})
    return templates.TemplateResponse(
        request, "_ajustes_guardado.html",
        {"nombre": "Indexers de Prowlarr para ZascArr"})


@router.post("/guardar/transmission", response_class=HTMLResponse)
async def guardar_transmission(
    request: Request, transmission_url: str = Form(...),
    transmission_username: str = Form(default=""),
    transmission_password: str = Form(default=""),
    transmission_download_dir: str = Form(default=""),
    transmission_enabled: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    carpeta = (transmission_download_dir or "").strip()
    errores: dict[str, str] = {}
    if carpeta and not _carpeta_de_descargas_valida(carpeta):
        errores["transmission_download_dir"] = (
            "La carpeta de descargas debe ser una ruta absoluta del host "
            "(empieza por / y sin «..») — por ejemplo "
            "/media/Descargas/torrents/completos."
        )
    if errores:
        contexto = _contexto_transmission_campos(
            transmission_url=transmission_url, transmission_username=transmission_username,
            transmission_download_dir=transmission_download_dir,
            transmission_enabled=transmission_enabled, errores=errores,
        )
        contexto.update({"nombre": "Transmission", "error": next(iter(errores.values()))})
        return templates.TemplateResponse(request, "_ajustes_guardado.html", contexto)
    await RuntimeSettingsService(db).save({
        "transmission_url": transmission_url.rstrip("/"),
        "transmission_username": transmission_username,
        "transmission_password": transmission_password,
        "transmission_download_dir": carpeta,
        "transmission_enabled": transmission_enabled,
    })
    contexto = _contexto_transmission_campos(
        transmission_url=transmission_url.rstrip("/"), transmission_username=transmission_username,
        transmission_download_dir=carpeta_para_transmission(carpeta, get_settings()),
        transmission_enabled=transmission_enabled, errores={},
    )
    contexto["nombre"] = "Transmission"
    return templates.TemplateResponse(request, "_ajustes_guardado.html", contexto)


def _contexto_transmission_campos(
    *, transmission_url: str, transmission_username: str, transmission_download_dir: str,
    transmission_enabled: bool, errores: dict[str, str],
) -> dict:
    s = get_settings()
    return {
        "transmission_url": transmission_url,
        "transmission_download_dir": transmission_download_dir,
        "transmission_username": transmission_username,
        "transmission_password_configurada": bool(s.transmission_password),
        "transmission_enabled": bool(transmission_enabled),
        "errores": errores,
        "campos_oob": True,
        "tarjeta": "transmission",
    }


@router.post("/guardar/amule", response_class=HTMLResponse)
async def guardar_amule(
    request: Request, amule_url: str = Form(...),
    amule_password: str = Form(default=""),
    amule_enabled: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    await RuntimeSettingsService(db).save({
        "amule_url": amule_url.rstrip("/"),
        "amule_password": amule_password,
        "amule_enabled": amule_enabled,
    })
    return templates.TemplateResponse(request, "_ajustes_guardado.html", {"nombre": "aMule"})


def _direccion_de_foro_valida(url: str) -> bool:
    """Dirección base del foro: http(s), sin credenciales, query ni fragmento (m-1).

    Las credenciales en la URL acabarían en logs/UI y la query puede ser `?s=<sesión>`; si el
    `.env` trae una, Ajustes la rechaza en vez de guardarla/pintarla.
    """
    try:
        partes = urlsplit(url)
        _ = partes.port                       # valida el puerto (lanza ValueError si no lo es)
    except ValueError:
        return False
    if partes.scheme.lower() not in ("http", "https") or not partes.hostname:
        return False
    if partes.username is not None or partes.password is not None or "@" in partes.netloc:
        return False
    return not partes.query and not partes.fragment


@router.post("/guardar/foro", response_class=HTMLResponse)
async def guardar_foro(
    request: Request,
    forum_url: str = Form(default=""),
    forum_username: str = Form(default=""),
    forum_password: str = Form(default=""),
    forum_enabled: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """SCR4/D-1: URL, usuario, contraseña (en blanco = no cambiar) y activar.

    La contraseña no se devuelve nunca a la plantilla; `RuntimeSettingsService.save` ignora
    un secreto vacío. `http://` se acepta (D-2) y la tarjeta avisa de que no hay TLS.

    UXA-14b (#1257): la dirección inválida se marca junto al campo y el bloque se repinta
    fuera de banda con lo enviado, sin credenciales ni query en la URL visible.
    """
    direccion = forum_url.strip().rstrip("/")
    errores: dict[str, str] = {}
    if direccion and not _direccion_de_foro_valida(direccion):
        errores["forum_url"] = (
            "La dirección del foro debe ser http o https, sin usuario, contraseña "
            "ni parámetros (como ?s=). Guarda solo la dirección base."
        )
    visible = url_de_foro_visible(direccion)
    if errores:
        contexto = _contexto_foro_campos(
            forum_url=visible, forum_username=forum_username,
            forum_enabled=forum_enabled, errores=errores,
        )
        contexto.update({"nombre": "Foro", "error": next(iter(errores.values()))})
        return templates.TemplateResponse(request, "_ajustes_guardado.html", contexto)
    await RuntimeSettingsService(db).save({
        "forum_url": visible if direccion else "",
        "forum_username": forum_username.strip(),
        "forum_password": forum_password,
        "forum_enabled": forum_enabled,
    })
    contexto = _contexto_foro_campos(
        forum_url=visible, forum_username=forum_username.strip(),
        forum_enabled=forum_enabled, errores={},
    )
    contexto["nombre"] = "Foro"
    return templates.TemplateResponse(request, "_ajustes_guardado.html", contexto)


def _contexto_foro_campos(
    *, forum_url: str, forum_username: str, forum_enabled: bool,
    errores: dict[str, str],
) -> dict:
    s = get_settings()
    return {
        "forum_url": forum_url,
        "forum_username": forum_username,
        "forum_password_configurada": bool(getattr(s, "forum_password", "")),
        "forum_enabled": bool(forum_enabled),
        "forum_http_sin_tls": (forum_url or "").lower().startswith("http://"),
        "errores": errores,
        "campos_oob": True,
        "tarjeta": "foro",
    }


@router.post("/guardar/compartidos", response_class=HTMLResponse)
async def guardar_compartidos(
    request: Request,
    carpetas_compartidas: list[str] = Form(default=[]),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """#488: carpetas que comparten los programas de descargas.

    Solo se aceptan las raíces conocidas del contenedor: una ruta relativa, con `..` o
    inventada desde el formulario se descarta (y si no queda ninguna, el guardián fallará
    cerrado). Se guarda en la misma fila JSONB de ajustes; sin migración."""
    s = get_settings()
    permitidas = {str(s.library_path), str(s.downloads_path), str(s.amule_incoming_dir)}
    elegidas = []
    for ruta in carpetas_compartidas:
        if ruta in permitidas and ruta not in elegidas:
            elegidas.append(ruta)
    await RuntimeSettingsService(db).save({"carpetas_compartidas": elegidas})
    return _sin_cache(templates.TemplateResponse(
        request, "_ajustes_guardado.html", {"nombre": "Archivos compartidos"}))


def _contexto_seguridad(*, incluir_valores: bool = True) -> dict:
    """Lo que pinta la tarjeta de Seguridad, siempre desde el estado ACTUAL.

    En la respuesta de ÉXITO que sustituye la tarjeta no se repintan `auth_username` ni
    `base_url`: AC-07 exige que ningún valor del request (aunque se haya guardado) se
    refleje en esa respuesta. La página completa, tras recargar, sí los muestra.
    """
    s = get_settings()
    return {
        "auth_mode": s.auth_mode,
        "auth_username": s.auth_username if incluir_valores else "",
        "auth_password_configurada": bool(s.auth_password_hash),
        "hay_contrasena": hay_contrasena(s),
        "base_url": s.base_url if incluir_valores else "",
    }


@router.post("/guardar/seguridad", response_class=HTMLResponse)
async def guardar_seguridad(
    request: Request,
    # BL-OPS3 (#456): todos `str = Form(default="")` y SIN restricciones de campo (`min_length`,
    # `max_length`, `Literal`…): con una restricción incumplida, el 422 de FastAPI devolvería lo
    # escrito (una contraseña). La validación es manual y cada respuesta lleva un texto fijo.
    auth_mode: str = Form(default=""),
    auth_username: str = Form(default=""), auth_password: str = Form(default=""),
    auth_password_actual: str = Form(default=""), auth_password_repetida: str = Form(default=""),
    base_url: str = Form(default=""), conservar_identidad: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    if auth_mode not in MODOS:
        raise HTTPException(
            status_code=400, detail="Modo de autenticación no reconocido",
            headers={"Cache-Control": "no-store"},
        )

    # La tarjeta de éxito no repinta usuario/dirección (AC-07), así que un segundo
    # guardado sin recargar los enviaría vacíos. `conservar_identidad` (solo lo pone
    # esa tarjeta) significa «no tocar»: se recuperan los valores guardados. Sin el
    # marcador, un `base_url` vacío sigue significando «vuelve al .env».
    if conservar_identidad:
        actuales = get_settings()
        auth_username = auth_username or actuales.auth_username
        base_url = base_url or actuales.base_url

    # La regla (longitud, no dejar la app sin forma de entrar, versión de sesión y la contraseña
    # ACTUAL para cambiar cómo se entra) vive en services/seguridad.py. El router nunca usa la
    # variante sin contraseña actual: es solo del instalador.
    resultado = await fijar_seguridad(
        db, modo=auth_mode, usuario=auth_username, password=auth_password, base_url=base_url,
        contrasena_actual=auth_password_actual, password_repetida=auth_password_repetida,
    )
    if resultado.error:
        motivo = resultado.motivo_rechazo
        if motivo:
            logger.info("ajustes.seguridad_rechazada", motivo=motivo)
        return _sin_cache(templates.TemplateResponse(request, "_ajustes_guardado.html", {
            "nombre": "Seguridad", "error": resultado.error,
            # la actual se vacía ante falta, incorrecta, cola llena y bloqueo (inválida si falta
            # o es incorrecta); las nuevas, ante bloqueo y si no coinciden
            "vaciar_actual": motivo is not None,
            "actual_invalida": motivo in ("falta_actual", "actual_incorrecta"),
            "vaciar_nuevas": motivo == "bloqueada" or resultado.error == MENSAJE_NO_COINCIDEN,
            "auth_password_configurada": bool(get_settings().auth_password_hash),
        }))

    if resultado.cambios:
        logger.info("ajustes.seguridad_cambiada", cambios=list(resultado.cambios))
    if not resultado.cambia_credenciales:
        # Solo la dirección (o nada): como antes, al hueco del resultado, vaciando lo escrito.
        return _sin_cache(templates.TemplateResponse(request, "_ajustes_guardado.html", {
            "nombre": "Seguridad", "aviso": resultado.aviso,
            "vaciar_actual": True, "vaciar_nuevas": True,
            "auth_password_configurada": bool(get_settings().auth_password_hash),
        }))

    # Cambio de credenciales: se sustituye TODA la tarjeta, pintada desde el estado nuevo (ya trae o
    # quita el campo de la contraseña actual, sin ningún `value`). El `Set-Cookie` viaja en la misma
    # respuesta: quien cambia la contraseña conserva SU sesión (las demás se cierran).
    respuesta = _sin_cache(templates.TemplateResponse(request, "_ajustes_seguridad.html", {
        **_contexto_seguridad(incluir_valores=False), "mensaje_exito": True,
        "cambia_credenciales": True, "aviso": resultado.aviso,
    }))
    respuesta.headers["HX-Retarget"] = "#tarjeta-seguridad"
    respuesta.headers["HX-Reswap"] = "outerHTML"
    settings = get_settings()
    cookie = crear_cookie_sesion(settings.secret_key, settings.auth_session_version)
    respuesta.set_cookie(
        COOKIE_NAME, cookie,
        max_age=SESSION_MAX_AGE, **atributos_cookie_sesion(settings),
    )
    return respuesta


@router.post("/guardar/ia", response_class=HTMLResponse)
async def guardar_ia(
    request: Request,
    # BL-IA03: todos `str = Form(default="")` y sin restricciones, como Seguridad: un 422 de
    # FastAPI devolvería lo escrito (la clave). La regla vive en services/ia_ajustes.py.
    enabled: str = Form(default=""), base_url: str = Form(default=""),
    api_key: str = Form(default=""), modelo: str = Form(default=""),
    modo_coste: str = Form(default=""), tarifa_entrada: str = Form(default=""),
    tarifa_salida: str = Form(default=""), presupuesto: str = Form(default=""),
    peticiones_mes: str = Form(default=""), aviso_mostrado: str = Form(default=""),
    contrasena_actual: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    resultado = await guardar_ia_servicio(db, FormularioIA(
        enabled=enabled, base_url=base_url, api_key=api_key, modelo=modelo,
        modo_coste=modo_coste, tarifa_entrada=tarifa_entrada, tarifa_salida=tarifa_salida,
        presupuesto=presupuesto, peticiones_mes=peticiones_mes, aviso_mostrado=aviso_mostrado,
        contrasena_actual=contrasena_actual,
    ))
    if resultado.error:
        logger.info("ajustes.ia_rechazada", campo=resultado.campo)
    else:
        logger.info("ajustes.ia_guardada", clave_borrada=resultado.clave_borrada)
    s = get_settings()
    return _sin_cache(templates.TemplateResponse(request, "_ajustes_ia_resultado.html", {
        "error": resultado.error, "aviso": resultado.aviso,
        "destino_por_confirmar": resultado.destino_por_confirmar, "marca": resultado.marca or "",
        "ia_clave_configurada": bool(getattr(s, "ia_api_key", "")),
        "hay_contrasena": hay_contrasena(s),
    }))


# ── Consultar desde otra aplicación (BL-IA11 §6) ────────────────────
# Campos `str` sin restricciones, como arriba: un 422 devolvería lo escrito (la contraseña).

async def _tarjeta_mcp(request: Request, db: AsyncSession, **extra) -> HTMLResponse:
    return _sin_cache(templates.TemplateResponse(
        request, "_ajustes_mcp.html", await _contexto_mcp(request, db) | extra))


@router.post("/mcp/guardar", response_class=HTMLResponse)
async def guardar_mcp(
    request: Request, enabled: str = Form(default=""), proxy: str = Form(default=""),
    contrasena_actual: str = Form(default=""), db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    error = await mcp_ajustes.guardar(db, enabled=enabled == "true", proxy=proxy == "true",
                                      contrasena=contrasena_actual)
    logger.info("ajustes.mcp_rechazado" if error else "ajustes.mcp_guardado",
                activo=get_settings().mcp_enabled)
    return await _tarjeta_mcp(request, db, mcp_error=error, mcp_guardado=not error)


@router.post("/mcp/claves", response_class=HTMLResponse)
async def crear_clave_mcp(
    request: Request, label: str = Form(default=""), incluir_pendientes: str = Form(default=""),
    contrasena_actual: str = Form(default=""), db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    clave, error = await mcp_ajustes.crear_clave(
        db, label=label, incluir_pendientes=incluir_pendientes == "true",
        contrasena=contrasena_actual)
    # El nombre no se registra; la clave, menos.
    logger.info("ajustes.mcp_clave_rechazada" if error else "ajustes.mcp_clave_creada")
    return await _tarjeta_mcp(request, db, mcp_error_clave=error, mcp_clave_nueva=clave,
                              mcp_label=label if error else "")


@router.post("/mcp/claves/{ident}/revocar", response_class=HTMLResponse)
async def revocar_clave_mcp(request: Request, ident: UUID,
                            db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    await mcp_credenciales.revocar(db, ident)
    logger.info("ajustes.mcp_clave_revocada")
    return await _tarjeta_mcp(request, db, mcp_revocada=True)


# ── Probar conexión: valores DEL FORMULARIO, con fallback al secreto ya
# ── guardado si el campo llega vacío (mismo criterio que save()). ──────

def _secreto_o_guardado(valor_form: str, campo: str) -> str:
    if valor_form:
        return valor_form
    if campo not in SECRET_FIELDS:
        return valor_form
    return getattr(get_settings(), campo, "") or ""


async def _test_foro(url: str, usuario: str, password: str) -> tuple[bool, str]:
    """Prueba manual del foro: SOLO inicia sesión (sin búsqueda) y no persiste nada.

    Es la excepción explícita a «fuente apagada»: el operador acaba de pulsar el botón, igual
    que en Comic Vine/Metron. No genera tráfico de búsqueda ni gasta el intervalo de búsqueda.
    """
    direccion = (url or "").strip().rstrip("/")
    if not _direccion_de_foro_valida(direccion):
        return False, ("La dirección del foro no es válida: debe ser http(s), sin usuario, "
                       "contraseña ni parámetros.")
    usuario = (usuario or "").strip()
    if not usuario or not password:
        return False, "Falta el usuario o la contraseña."
    try:
        scraper = ForumScraper(direccion, permitir_apagada=True)
        confirmado = await scraper.login(usuario, password)
        if confirmado:
            return True, "Conexión correcta: el foro aceptó el usuario."
        return False, ("No se pudo iniciar sesión: revisa usuario y contraseña y que la "
                       "cuenta pueda entrar en el foro.")
    except ForumFloodControl as exc:
        segundos = max(1, round(exc.segundos))
        return False, ("No se ha probado: el foro pidió esperar ~"
                       f"{segundos} s. Inténtalo de nuevo después.")
    except CortesiaEnEspera as exc:
        segundos = max(1, round(exc.espera_estimada_s))
        return False, ("No se ha probado: hay que esperar ~"
                       f"{segundos} s por cortesía. Inténtalo de nuevo en un momento.")
    except AccesoProhibidoPorRobots:
        return False, "El robots.txt del foro no permite comprobar la sesión."
    except OrigenNoPermitidoError:
        return False, ("La dirección del foro no es válida: debe ser http(s), sin usuario, "
                       "contraseña ni parámetros.")
    except (ErrorDePeticion, OSError, httpx.HTTPError) as exc:
        logger.warning("ajustes.test_failed", integracion="foro",
                       error=type(exc).__name__)
        return False, ("No se pudo conectar con el foro: revisa la dirección y que la Pi "
                       "llegue a él.")
    except Exception as exc:
        logger.warning("ajustes.test_failed", integracion="foro",
                       error=type(exc).__name__)
        return False, "No se pudo comprobar la conexión con el foro. Inténtalo de nuevo."


@router.post("/probar/foro", response_class=HTMLResponse)
async def probar_foro(
    request: Request,
    forum_url: str = Form(default=""),
    forum_username: str = Form(default=""),
    forum_password: str = Form(default=""),
) -> HTMLResponse:
    password = _secreto_o_guardado(forum_password, "forum_password")
    ok, mensaje = await _test_foro(forum_url, forum_username, password)
    aviso = (not ok) and mensaje.startswith("No se ha probado")
    return templates.TemplateResponse(
        request, "_ajustes_prueba.html",
        {"ok": ok, "mensaje": mensaje, "aviso": aviso},
    )


@router.post("/probar/comic-vine", response_class=HTMLResponse)
async def probar_comic_vine(
    request: Request, comicvine_api_key: str = Form(default="")
) -> HTMLResponse:
    api_key = _secreto_o_guardado(comicvine_api_key, "comicvine_api_key")
    ok, mensaje = await _test_comic_vine(api_key)
    # §6.5: «no se ha probado por cortesía» es un aviso neutro (warn), no un error en rojo.
    aviso = (not ok) and mensaje.startswith("No se ha probado")
    return templates.TemplateResponse(
        request, "_ajustes_prueba.html", {"ok": ok, "mensaje": mensaje, "aviso": aviso}
    )


@router.post("/probar/metron", response_class=HTMLResponse)
async def probar_metron(
    request: Request, metron_token: str = Form(default="")
) -> HTMLResponse:
    token = _secreto_o_guardado(metron_token, "metron_token")
    ok, mensaje = await _test_metron(token)
    aviso = (not ok) and mensaje.startswith("No se ha probado")
    return templates.TemplateResponse(
        request, "_ajustes_prueba.html", {"ok": ok, "mensaje": mensaje, "aviso": aviso}
    )


@router.post("/probar/prowlarr", response_class=HTMLResponse)
async def probar_prowlarr(
    request: Request, prowlarr_url: str = Form(...), prowlarr_api_key: str = Form(default=""),
) -> HTMLResponse:
    api_key = _secreto_o_guardado(prowlarr_api_key, "prowlarr_api_key")
    ok, mensaje = await _test_prowlarr(prowlarr_url.rstrip("/"), api_key)
    return templates.TemplateResponse(
        request, "_ajustes_prueba.html", {"ok": ok, "mensaje": mensaje}
    )


@router.post("/probar/transmission", response_class=HTMLResponse)
async def probar_transmission(
    request: Request, transmission_url: str = Form(...),
    transmission_username: str = Form(default=""), transmission_password: str = Form(default=""),
    transmission_download_dir: str = Form(default=""),
) -> HTMLResponse:
    password = _secreto_o_guardado(transmission_password, "transmission_password")
    carpeta = (transmission_download_dir or "").strip() or getattr(
        get_settings(), "transmission_download_dir", "")
    if carpeta and not _carpeta_de_descargas_valida(carpeta):
        return templates.TemplateResponse(request, "_ajustes_prueba.html", {
            "ok": False,
            "mensaje": "La carpeta de descargas debe ser una ruta absoluta del host "
                       "(no la raíz «/», sin «..» ni caracteres de control).",
        })
    ok, mensaje, aviso = await _test_transmission(
        transmission_url.rstrip("/"), transmission_username, password, carpeta
    )
    return templates.TemplateResponse(
        request, "_ajustes_prueba.html", {"ok": ok, "mensaje": mensaje, "aviso": aviso}
    )


@router.post("/probar/amule", response_class=HTMLResponse)
async def probar_amule(
    request: Request, amule_url: str = Form(...), amule_password: str = Form(default="")
) -> HTMLResponse:
    password = _secreto_o_guardado(amule_password, "amule_password")
    ok, mensaje = await _test_amule(amule_url.rstrip("/"), password)
    return templates.TemplateResponse(
        request, "_ajustes_prueba.html", {"ok": ok, "mensaje": mensaje}
    )


async def _test_comic_vine(api_key: str) -> tuple[bool, str]:
    """Prueba manual de conexión: pasa por la cortesía compartida (#134).

    Es la excepción explícita a «fuente apagada» (acción del operador) y **no reintenta**: un
    presupuesto de 10 s para una acción interactiva, con la política de Comic Vine a un intento.

    Manda el MISMO `User-Agent` que el cliente real (`services/comic_vine.USER_AGENT`): GameSpot
    bloquea con 403 el genérico de `httpx` (`python-httpx/…`), y sin esto el botón daba «HTTP 403»
    con una clave perfectamente válida (bug real, 2026-11-09). El 401 sí es clave rechazada.
    """
    if not api_key:
        return False, "Falta la clave de API."
    from dataclasses import replace

    from zascarr.services.comic_vine import USER_AGENT
    politica = replace(politica_de("comicvine"), max_intentos=1)
    try:
        async with httpx.AsyncClient(
                timeout=10.0, follow_redirects=False,
                headers={"User-Agent": USER_AGENT}) as client:
            r = await pedir_con_cortesia(
                client, "GET", "https://comicvine.gamespot.com/api/search/",
                politica=politica, espera_max_s=10.0, permitir_apagada=True,
                datos={"api_key": api_key, "query": "test", "resources": "volume",
                       "format": "json", "limit": 1},
            )
        data = r.json()
        if data.get("error") == "OK":
            return True, "Conexión correcta."
        return False, f"Comic Vine rechazó la clave: {data.get('error')}"
    except CortesiaEnEspera as exc:
        segundos = max(1, round(exc.espera_estimada_s))
        return False, ("No se ha probado: hay que esperar ~" f"{segundos} s por cortesía. "
                       "Inténtalo de nuevo en un momento.")
    except RespuestaNoTransitoria as exc:
        if exc.codigo == 401:
            return False, ("Comic Vine rechazó la clave (HTTP 401). Cópiala entera desde tu "
                           "cuenta de Comic Vine (comicvine.gamespot.com/api) y vuelve a probar.")
        if exc.codigo == 403:
            return False, ("Comic Vine bloqueó la conexión (HTTP 403): es su protección contra "
                           "programas, o tu red (VPN/proxy). Si la clave es correcta, prueba sin "
                           "VPN o más tarde.")
        return False, f"Comic Vine respondió HTTP {exc.codigo}."
    except (ReintentosAgotados, FuenteApagada, httpx.HTTPError, ErrorDePeticion) as exc:
        logger.warning("ajustes.test_failed", integracion="comic_vine",
                       error=type(exc).__name__)
        return False, "No se pudo conectar (red o timeout)."


async def _test_metron(
    token: str, transporte: httpx.AsyncBaseTransport | None = None) -> tuple[bool, str]:
    """Prueba manual de Metron: una búsqueda de una página, sin guardar ni escribir.

    Misma excepción explícita que Comic Vine: acción del operador, `permitir_apagada=True` y
    un solo intento. Usa el mismo User-Agent del cliente real.
    """
    if not token:
        return False, "Falta el token de Metron."
    from dataclasses import replace

    from zascarr.services.metron import SITIO, USER_AGENT

    politica = replace(politica_de("metron"), max_intentos=1)
    try:
        async with httpx.AsyncClient(
                timeout=10.0, follow_redirects=False, transport=transporte,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                         "Authorization": f"Bearer {token.strip()}"}) as client:
            r = await pedir_con_cortesia(
                client, "GET", f"{SITIO}/api/series/?q=batman",
                politica=politica, espera_max_s=10.0, permitir_apagada=True,
            )
        data = r.json()
        if isinstance(data, dict) and isinstance(data.get("results"), list):
            return True, "Conexión correcta: Metron respondió."
        return False, "Metron respondió, pero no se pudo leer la respuesta."
    except CortesiaEnEspera as exc:
        segundos = max(1, round(exc.espera_estimada_s))
        return False, ("No se ha probado: hay que esperar ~" f"{segundos} s por cortesía. "
                       "Inténtalo de nuevo en un momento.")
    except RespuestaNoTransitoria as exc:
        if exc.codigo in (401, 403):
            return False, ("Metron rechazó el token (HTTP 401/403). Créalo de nuevo en tu "
                           "cuenta de Metron, en «Tokens», y vuelve a probar.")
        if exc.codigo == 429:
            return False, "Metron ha pedido esperar antes de volver a consultarlo."
        return False, f"Metron respondió HTTP {exc.codigo}."
    except (ReintentosAgotados, FuenteApagada, httpx.HTTPError, ErrorDePeticion, ValueError) as exc:
        logger.warning("ajustes.test_failed", integracion="metron",
                       error=type(exc).__name__)
        return False, "No se pudo conectar (red o timeout)."


async def _test_prowlarr(url: str, api_key: str) -> tuple[bool, str]:
    if not url:
        return False, "Falta la URL de Prowlarr."
    if not api_key:
        return False, "Falta la clave de API."
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(f"{url}/api/v1/indexer", headers={"X-Api-Key": api_key})
        if r.status_code == 200:
            return True, "Conexión correcta."
        if r.status_code in (401, 403):
            return False, "Prowlarr respondió: clave de API rechazada."
        return False, f"Prowlarr respondió HTTP {r.status_code}."
    except httpx.HTTPError as exc:
        logger.warning("ajustes.test_failed", integracion="prowlarr",
                       error_tipo=type(exc).__name__)
        return False, _mensaje_conexion_fallida(exc)


def _carpeta_de_descargas_valida(ruta: str) -> bool:
    """Ruta absoluta del host, sin «..» ni caracteres de control."""
    if not ruta.startswith("/") or ".." in PurePosixPath(ruta).parts:
        return False
    if PurePosixPath(ruta) == PurePosixPath("/"):
        return False          # la raíz del host no es una carpeta de descargas válida
    return not any(ord(c) < 32 for c in ruta)


def _aviso_de_carpeta_transmission(esperada: str, real: str | None) -> str | None:
    """Aviso si ZascArr enviará a una carpeta distinta de la que usa Transmission.

    No se puede comprobar desde el contenedor si la carpeta del host existe; el
    aviso da las dos rutas para que el operador las compare antes de descargar.
    """
    if not esperada or not real:
        return None
    if PurePosixPath(esperada) == PurePosixPath(real):
        return None
    return ("Conexión correcta, pero la carpeta de descargas configurada en ZascArr "
            f"(«{esperada}») no es la que usa Transmission («{real}»). ZascArr enviará "
            "los torrents a la primera: si no existe en la Pi, el envío fallará.")


async def _aviso_de_carpeta(
    cliente: TransmissionClient, configurada: str, real: str | None
) -> str | None:
    """BL-CICLO2: qué pasará con lo que se descargue en esa carpeta, preguntando a Transmission."""
    if not configurada:
        return None
    s = get_settings()
    traducida = carpeta_para_transmission(configurada, s)
    carpeta, sirve = await cliente.elegir_carpeta(configurada)
    if sirve is None:
        return _aviso_de_carpeta_transmission(traducida, real)
    if not sirve:
        ejemplo = f", por ejemplo la suya: «{real}»" if real else ""
        return (f"Conexión correcta, pero Transmission no encuentra la carpeta «{traducida}». "
                f"Pon una que exista en la Pi{ejemplo}.")
    host = getattr(s, "host_downloads_dir", "")
    visibles = (host, getattr(s, "downloads_path", None),
                getattr(s, "host_amule_incoming_dir", ""), getattr(s, "amule_incoming_dir", ""))
    if host and all(dentro_de(carpeta, raiz) is None for raiz in visibles):
        return (f"Conexión correcta, pero ZascArr no ve la carpeta «{carpeta}»: lo que se "
                f"descargue ahí no llegará a la biblioteca. Usa una que esté dentro de «{host}».")
    return None


async def _test_transmission(
    url: str, username: str, password: str, download_dir: str = ""
) -> tuple[bool, str, bool]:
    if not url:
        return False, "Falta la URL de Transmission.", False
    auth = (username, password) if username else None
    rpc_url = f"{url}/transmission/rpc"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(rpc_url, json={"method": "session-get"}, auth=auth)
            if r.status_code == 409:
                # Handshake CSRF habitual de Transmission: reintenta una vez
                # con el token de sesión que acaba de dar.
                session_id = r.headers.get("X-Transmission-Session-Id", "")
                r = await client.post(
                    rpc_url, json={"method": "session-get"}, auth=auth,
                    headers={"X-Transmission-Session-Id": session_id},
                )
        if r.status_code == 401:
            return False, "Transmission respondió: usuario o contraseña rechazados.", False
        if r.status_code != 200:
            return False, f"Transmission respondió HTTP {r.status_code}.", False
        try:
            datos = r.json()
        except ValueError:
            return False, "Transmission devolvió una respuesta que no es JSON.", False
        if not isinstance(datos, dict):
            return False, "Transmission devolvió una respuesta inesperada.", False
        if datos.get("result") == "success":
            argumentos = datos.get("arguments")
            if not isinstance(argumentos, dict):
                return False, "Transmission devolvió una respuesta inesperada.", False
            real = argumentos.get("download-dir")
            if real is not None and not isinstance(real, str):
                return False, "Transmission devolvió una respuesta inesperada.", False
            aviso = await _aviso_de_carpeta(TransmissionClient(url, auth), download_dir, real)
            if aviso:
                return True, aviso, True
            return True, "Conexión correcta.", False
        return False, "Transmission no confirmó la sesión.", False
    except httpx.HTTPError as exc:
        logger.warning("ajustes.test_failed", integracion="transmission",
                       error_tipo=type(exc).__name__)
        return False, _mensaje_conexion_fallida(exc), False


async def _test_amule(url: str, password: str) -> tuple[bool, str]:
    if not url:
        return False, "Falta la URL de aMule (amuleweb)."
    if not password:
        return False, "Falta la contraseña de amuleweb."
    try:
        cliente = AMuleClient()
        cliente._base = url
        cliente._password = password
        if await cliente.login():
            return True, "Conexión correcta."
        return False, "aMule no devolvió sesión — revisa la contraseña."
    except httpx.HTTPError as exc:
        logger.warning("ajustes.test_failed", integracion="amule",
                       error_tipo=type(exc).__name__)
        return False, _mensaje_conexion_fallida(exc)

"""
RuntimeSettingsService — D11: ajustes de integraciones (Comic Vine,
Prowlarr, Transmission, aMule) editables desde /ui/ajustes, sin editar
`.env` a mano ni reiniciar el contenedor.

Diseño (mínimo impacto a propósito): `config.py`/`.env` siguen siendo la
ÚNICA declaración de campos, tipos y valores por defecto (CLAUDE.md §2)
— esto NO es una segunda fuente de verdad paralela. Lo que añade es un
override en caliente: una fila única en Postgres (`RuntimeSetting`,
JSONB) que se aplica MUTANDO el objeto `Settings` ya cacheado por
`@lru_cache get_settings()`. Como `get_settings()` siempre devuelve la
MISMA instancia y la app corre con `--workers 1` (un solo proceso,
docker-compose.yml), mutar sus atributos es visible al instante para
todo el código que ya existe (`ComicVineClient`, `ProwlarrClient`,
`TransmissionClient`, `AMuleClient`, `Orchestrator`, `DiscoveryService`)
sin tocar una sola línea de esos ficheros.

Solo se pueden sobrescribir los campos de `OVERRIDABLE_FIELDS` — nunca
cualquier atributo de Settings a través de la UI (mismo principio que
M1: nada de escritura sin lista blanca explícita).
"""
from __future__ import annotations

import secrets
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.models import RuntimeSetting

# Campos que la UI de ajustes puede tocar, agrupados por integración
# (mismo agrupado que se usa para el formulario). Todo lo demás de
# Settings (db_pool_size, log_level, scan_interval_minutes...) queda
# fuera a propósito: esta pantalla es "conectar servicios", no un editor
# genérico de configuración.
OVERRIDABLE_FIELDS: dict[str, tuple[str, ...]] = {
    "comic_vine": ("comicvine_api_key",),
    "metron": ("metron_token",),
    # B8: fuentes de metadatos on/off, independientes de la API key. GCD hoy
    # solo se usa en Descubrir (el enricher no lo consulta todavía, ver E7).
    "fuentes": (
        "comicvine_enabled", "anilist_enabled", "tebeosfera_enabled", "gcd_enabled",
        "metron_enabled", "open_library_enabled",
        "fandom_dc_enabled", "fandom_marvel_enabled",
        "reading_orders_enabled", "continuity_guide_enabled",
        "comic_book_herald_enabled",
    ),
    "prowlarr": (
        "prowlarr_url", "prowlarr_api_key", "prowlarr_enabled", "prowlarr_indexer_ids",
    ),
    "transmission": (
        "transmission_url", "transmission_username",
        "transmission_password", "transmission_download_dir", "transmission_enabled",
    ),
    "amule": ("amule_url", "amule_password", "amule_enabled"),
    # SCR4/D-1: tarjeta completa del foro en Ajustes (la contraseña vacía = no cambiar).
    "foro": ("forum_url", "forum_username", "forum_password", "forum_enabled"),
    # BL-D2/D3: perfil legible y cadencia del escaneo de mejoras.
    "calidad": ("quality_profile", "upgrade_scan_interval_minutes", "upgrade_scan_batch"),
    # #1160: cadencia de «Actualizar la biblioteca» (0 = apagada), editable en Ajustes en caliente.
    "actualizar_biblioteca": ("rescan_interval_minutes",),
    # BL-B9 (#158): nombres de archivo de destinos nuevos.
    "nombres": ("naming_enabled", "naming_preset", "naming_padding"),
    # B23: decisiones de importación de una serie nueva.
    "importacion": ("import_create_missing_issue", "import_convert_cbr"),
    # #488/BL-CNV6: carpetas declaradas compartidas (lista de rutas absolutas del contenedor).
    "compartidos": ("carpetas_compartidas",),
    # A6: auth_password_hash nunca llega aquí en claro — web/ajustes.py lo
    # calcula (services/auth.py::hash_password) ANTES de llamar a save().
    "seguridad": ("auth_mode", "auth_username", "auth_password_hash", "base_url"),
    # BLOG1: feed RSS/Atom genérico aportado por el usuario.
    "blog": ("blog_feed_url", "blog_feed_name", "blog_feed_enabled", "blog_feed_rate_limit"),
    # E4: aviso de importación por webhook, apagado por defecto.
    "avisos": (
        "webhook_enabled", "webhook_type", "webhook_url",
        "webhook_token", "webhook_chat_id", "webhook_incluir_nombres",
    ),
    # BL-IA03 (pieza A): «Investigar con IA». La regla vive en services/ia_ajustes.py.
    "ia": (
        "ia_enabled", "ia_base_url", "ia_base_url_clase", "ia_api_key", "ia_modelo",
        "ia_modo_coste", "ia_tarifa_entrada_eur_mtok", "ia_tarifa_salida_eur_mtok",
        "ia_tarifas_fecha", "ia_presupuesto_mensual_eur", "ia_peticiones_mes",
        # BL-REDESC1: permiso propio; la regla vive en services/redescubrir.py.
        "ia_redescubrir_permiso", "ia_itinerario_permiso",
    ),
    # BL-IA11: «Consultar desde otra aplicación». La regla vive en services/mcp_ajustes.py.
    "mcp": ("mcp_enabled", "mcp_proxy_en_mi_red"),
}
# Nunca se devuelven en claro tras guardarse (D11): la UI los muestra
# como "configurado"/"no configurado", nunca con el valor real.
SECRET_FIELDS = {
    "comicvine_api_key", "metron_token", "prowlarr_api_key", "transmission_password",
    "amule_password", "forum_password", "auth_password_hash", "webhook_token", "ia_api_key",
}
#: Secretos que el código puede BORRAR (`save()` trata un secreto vacío como «no cambiar»). Solo la
#: clave del proveedor de IA, que se borra al cambiar el origen (BL-IA03 §3.1, C2).
# El permiso de «Redescubrir» no es secreto: está aquí porque desactivarlo es vaciarlo.
_SECRETOS_BORRABLES = {"ia_api_key", "ia_redescubrir_permiso", "ia_itinerario_permiso"}
# Campos donde un valor vacío guardado en la BD significa "vuelve al valor del
# `.env`" en vez de "pisa con vacío". `base_url` es el caso que importa — es la
# vía de recuperación si el middleware de seguridad da 403 y Ajustes es
# inalcanzable, así que un `base_url=""` en la BD no puede pisar el `BASE_URL`
# del `.env`; y borrarlo desde Ajustes debe aplicar de verdad (volver a `.env`),
# no dejar el valor anterior en memoria.
_VACIOS_QUE_VUELVEN_AL_ENV = {"base_url"}
# Valor del `.env` (antes de cualquier override) de esos campos, tomado al
# arrancar. Se rellena en `capturar_valores_base()`.
_VALORES_BASE: dict[str, Any] = {}


def capturar_valores_base() -> None:
    """Guarda el valor del `.env` de los campos de `_VACIOS_QUE_VUELVEN_AL_ENV`
    ANTES de aplicar overrides — se llama desde el `lifespan` justo antes de
    `load_overrides_at_startup()`. Si no se capturó (tests, o una llamada suelta
    a `apply_overrides`), se captura de forma perezosa en la primera
    aplicación."""
    settings = get_settings()
    for campo in _VACIOS_QUE_VUELVEN_AL_ENV:
        _VALORES_BASE.setdefault(campo, getattr(settings, campo, ""))
# secret_key (A6) firma la cookie de sesión — nunca aparece en el
# formulario de /ui/ajustes (no está en ningún grupo de OVERRIDABLE_
# FIELDS de arriba), pero SÍ debe pasar por apply_overrides() como los
# demás, así que se añade a la lista blanca por separado.
_CAMPOS_INTERNOS = {"secret_key", "auth_session_version", "fuentes_heredadas"}
_ALL_FIELDS = (
    {campo for campos in OVERRIDABLE_FIELDS.values() for campo in campos} | _CAMPOS_INTERNOS
)

_SETTINGS_ROW_ID = 1


class RuntimeSettingsService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _row(self) -> RuntimeSetting:
        row = (await self.db.execute(
            select(RuntimeSetting).where(RuntimeSetting.id == _SETTINGS_ROW_ID)
        )).scalar_one_or_none()
        if row is None:
            # No debería pasar (la migración 0011 siembra la fila), pero
            # una instalación que restauró un backup de antes de esa
            # migración no debe romperse por esto.
            row = RuntimeSetting(id=_SETTINGS_ROW_ID, values={})
            self.db.add(row)
            await self.db.flush()
        return row

    async def get_overrides(self) -> dict[str, Any]:
        row = await self._row()
        return dict(row.values or {})

    async def save(self, updates: dict[str, Any]) -> None:
        """Guarda solo claves conocidas y las aplica AL INSTANTE. Un
        campo de contraseña/clave enviado vacío significa "no cambiar"
        — nunca pisa un secreto ya guardado con una cadena vacía (así es
        como la UI puede mostrar los campos de secreto siempre en
        blanco sin arriesgarse a borrarlos al guardar el resto)."""
        row = await self._row()
        values = dict(row.values or {})
        for key, value in updates.items():
            if key not in _ALL_FIELDS:
                raise ValueError(f"Ajuste desconocido: {key}")
            if key in SECRET_FIELDS and value == "":
                continue
            values[key] = value
        row.values = values
        await self.db.flush()
        apply_overrides(values)
        from zascarr.utils.saneado_logs import refrescar_raices
        refrescar_raices()

    async def borrar_secreto(self, campo: str) -> None:
        """Vacía un secreto de `_SECRETOS_BORRABLES` y lo aplica al instante."""
        if campo not in _SECRETOS_BORRABLES:
            raise ValueError(f"Secreto no borrable: {campo}")
        row = await self._row()
        values = dict(row.values or {})
        values[campo] = ""
        row.values = values
        await self.db.flush()
        apply_overrides({campo: ""})

    # ── Marcadores internos (B11 y similares) ───────────────────────────
    # Misma fila JSONB, pero NUNCA pasan por `save()` ni su lista blanca:
    # son estado interno de una sola vez ("¿ya se adoptó la biblioteca?"),
    # no un ajuste editable desde /ui/ajustes. Se guardan bajo una clave
    # con prefijo "_" para distinguirlos a simple vista de los campos de
    # integración si alguien inspecciona la fila a mano.
    async def get_flag(self, key: str) -> bool:
        row = await self._row()
        return bool((row.values or {}).get(key, False))

    async def get_valor_sin_crear(self, key: str) -> tuple[bool, Any]:
        """¿Existe la clave y qué valor tiene? Lectura pura, sin crear ni escribir.

        A diferencia de `get_flag`, no convierte a `bool`: un marcador `"false"`,
        `1` o `{}` se devuelve tal cual para que quien lo interpreta pueda
        distinguir «ausente» de «presente pero no válido».
        """
        row = (await self.db.execute(
            select(RuntimeSetting).where(RuntimeSetting.id == _SETTINGS_ROW_ID)
        )).scalar_one_or_none()
        if row is None:
            return False, None
        valores = row.values or {}
        return key in valores, valores.get(key)

    async def get_flag_sin_crear(self, key: str) -> bool:
        """Lee un marcador con SELECT puro: NUNCA crea la fila ni hace flush.

        Para pantallas de solo lectura (p. ej. la lista con `serie` de #304): una
        oferta auxiliar no puede convertir un GET en una escritura.
        """
        row = (await self.db.execute(
            select(RuntimeSetting).where(RuntimeSetting.id == _SETTINGS_ROW_ID)
        )).scalar_one_or_none()
        if row is None:
            return False
        return bool((row.values or {}).get(key, False))        # mismo criterio que `get_flag`

    async def set_flag(self, key: str, value: bool) -> None:
        row = await self._row()
        values = dict(row.values or {})
        values[key] = value
        row.values = values
        await self.db.flush()

    async def ensure_secret_key(self) -> str:
        """A6: llamado una vez desde el lifespan de main.py. Genera
        secret_key (firma la cookie de sesión) solo si todavía no existe
        — nunca la regenera en un arranque posterior, o toda sesión
        activa se invalidaría de golpe en cada reinicio/deploy."""
        row = await self._row()
        values = dict(row.values or {})
        clave = values.get("secret_key")
        if clave:
            apply_overrides({"secret_key": clave})
            return clave
        clave = secrets.token_hex(32)
        values["secret_key"] = clave
        row.values = values
        await self.db.flush()
        apply_overrides({"secret_key": clave})
        return clave


def apply_overrides(values: dict[str, Any]) -> None:
    """Muta el Settings ya cacheado — ver docstring del módulo.

    Un valor vacío en la BD para un campo de `_VACIOS_QUE_VUELVEN_AL_ENV`
    **restaura el valor del `.env`** en vez de pisarlo con vacío: así borrar
    `base_url` desde Ajustes se aplica de verdad (vuelve al `.env`), y no puede
    dejar bloqueado a quien depende del `BASE_URL` del `.env` para recuperar el
    acceso."""
    settings = get_settings()
    for key, value in values.items():
        if key not in _ALL_FIELDS:
            continue
        if key in _VACIOS_QUE_VUELVEN_AL_ENV:
            _VALORES_BASE.setdefault(key, getattr(settings, key, ""))
            if value == "":
                setattr(settings, key, _VALORES_BASE[key])
                continue
        setattr(settings, key, value)


async def load_overrides_at_startup(db: AsyncSession) -> None:
    """Llamado una vez desde el lifespan de main.py: sin esto, un
    override guardado en una ejecución anterior no se vería hasta el
    primer guardado posterior desde /ui/ajustes en la ejecución nueva."""
    overrides = await RuntimeSettingsService(db).get_overrides()
    apply_overrides(overrides)

"""
Configuración centralizada de ZascArr.
Todas las variables se leen del entorno (o .env). Validación estricta al arranque.
"""
from functools import lru_cache
from pathlib import Path
from typing import Literal

import structlog
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # extra="ignore": el .env real también lleva variables de infraestructura
    # que solo consume docker-compose.yml (HOST_LIBRARY_DIR, ZASCARR_DATA_DIR,
    # APP_LOCALE, TZ...), no la app Python. El comportamiento por defecto de
    # BaseSettings es rechazar cualquier variable del .env que no sea un
    # campo declarado aquí — sin este "ignore", cualquier ejecución que vea
    # el .env real (p. ej. "alembic upgrade head" en el host durante el
    # bootstrap) revienta con "Extra inputs are not permitted".
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=False,
        extra="ignore",
    )

    # ── Base de datos ──────────────────────────────────────────────
    # Fallback deliberadamente inválido: Compose pasa la contraseña por separado.
    # DATABASE_URL permite configurar una conexión explícita. Con este fallback, la
    # conexión falla de forma obvia en vez de usar una credencial "de ejemplo".
    database_url: str = Field(
        default="postgresql+asyncpg://INVALID:INVALID@127.0.0.1:5432/INVALID"
    )
    db_pool_size: int = 5
    db_max_overflow: int = 2
    # V6a: asignaciones de archivos simultáneas (ADR 0006). Cada una retiene una conexión del pool
    # durante toda la copia y usa otra para el trabajo corto: db_pool_size + db_max_overflow debe
    # ser al menos el doble.
    asignacion_simultaneas: int = Field(default=1, ge=1)
    db_pool_recycle: int = 1800

    # ── Comic Vine API ─────────────────────────────────────────────
    comicvine_api_key: str = Field(default="")
    comicvine_base_url: str = "https://comicvine.gamespot.com/api"
    comicvine_rate_limit: float = 1.0

    # ── Red: tope real de transferencia (RES-3, #812) ─────────────
    # Toda petición de `utils/peticiones.py` (y por tanto `cache_http`) lee el cuerpo en
    # streaming y corta al superar este tope de bytes YA DECODIFICADOS. 4 MiB por defecto,
    # acotado a 1–16 MiB; el `.env` puede subirlo/bajarlo. No se expone en Ajustes.
    # NFR-03 (#363): tope del cuerpo de una petición de escritura (formularios y API),
    # comprobado en `middleware_cuerpo.py` antes de que FastAPI lo parsee. El cuerpo
    # válido máximo de #115 mide ~77 KiB (token de hasta 76.965 caracteres más
    # campos); 256 KiB deja margen >3×. Es un contrato distinto del límite del campo
    # `token` de #115. Solo por `.env`; no se expone en Ajustes.
    max_cuerpo_peticion_bytes: int = Field(
        default=262_144, ge=131_072, le=8_388_608)
    max_cuerpo_transfer_bytes: int = Field(
        default=4_194_304, ge=1_048_576, le=16_777_216)
    #: Tope al `Crawl-delay` que declare un `robots.txt` (M-4, #813). Un sitio puede pedir
    #: 86400 s y dejar la fuente inutilizable; se recorta a 60 s por defecto (5–300), solo
    #: por `.env` (no Ajustes). El valor se aplica en cada evaluación, sin recargar robots.
    crawl_delay_max_s: int = Field(default=60, ge=5, le=300)

    # ── Fuentes de enriquecimiento (on/off en caliente, B8) ─────────
    # APAGADAS por defecto (decisión del PO, 2026-10-19, #239 · ADR 0013): ninguna fuente de
    # metadatos consulta Internet hasta que el coleccionista la enciende en /ui/ajustes. Las
    # instalaciones que ya funcionaban conservan sus fuentes activas (migración 0020). Los flags
    # NO se gobiernan desde el `.env`:
    # docker-compose solo transmite FORUM_ENABLED; la vía efectiva es Ajustes (override en
    # `runtime_settings`). Apagar una desde /ui/ajustes no borra metadatos ya catalogados: solo deja
    # de consultar esa API en el siguiente ciclo, y el intento omitido no se marca como búsqueda
    # fallida (no consume el plazo de reintento de 30 días). Reutiliza el override runtime de D11.
    comicvine_enabled: bool = Field(default=False)
    anilist_enabled: bool = Field(default=False)
    tebeosfera_enabled: bool = Field(default=False)
    # GCD: hoy SOLO se usa en Descubrir (búsqueda y alta de serie). El
    # enricher todavía no lo consulta — ampliarlo es otra historia (ver
    # BACKLOG E7). Apagado = ninguna consulta a GCD en Descubrir.
    gcd_enabled: bool = Field(default=False)
    # Metron y Open Library: fuentes de Descubrir (no enricher todavía).
    # Metron exige token propio de cada instalación; sin él no se consulta. Sus datos
    # son CC BY-SA 4.0 y sus portadas NO están cubiertas por esa licencia: no se usan.
    metron_enabled: bool = Field(default=False)
    metron_token: str = Field(default="")
    metron_rate_limit: float = 3.0
    # Open Library: sin clave; User-Agent identificado y 1 req/s conservador.
    open_library_enabled: bool = Field(default=False)
    open_library_rate_limit: float = 1.0
    open_library_base_url: str = "https://openlibrary.org"
    # Estado «heredado» (ADR 0013): la migración 0020 lo pone a True en las instalaciones que se
    # actualizaron con uso previo y NUNCA guardaron las fuentes en Ajustes, y les conservó las
    # fuentes activas. Guardar «Fuentes de metadatos» en Ajustes lo pone a False (y el aviso
    # desaparece). Vive en `runtime_settings`, no se deduce en cada arranque. No es un ajuste
    # editable: no está en ningún grupo de OVERRIDABLE_FIELDS.
    fuentes_heredadas: bool = Field(default=False)

    # ── AniList API (manga/manhwa/manhua) ────────────────────────────
    # Sin API key: es pública. 1.5s es conservador a propósito — AniList
    # ha tenido temporadas en modo degradado (30 req/min en vez de 90).
    anilist_rate_limit: float = 1.5

    # ── Tebeosfera (scraping — tebeo/BD en español) ──────────────────
    # Sin API ni contrato de rate limit: es scraping de un sitio ajeno,
    # no una API pública. Más conservador que Comic Vine/AniList a
    # propósito, y encima cada búsqueda de serie hace 2 peticiones
    # (colecciones + sagas), el doble que las otras fuentes.
    # 2,5 s es el MÍNIMO del proyecto (services/tebeosfera.py): un valor menor
    # se eleva a él; solo se puede subir. Se aplica entre TODAS las peticiones
    # del proceso, no por instancia del cliente (utils/cortesia.py).
    tebeosfera_rate_limit: float = 2.5

    # ── Fandom: DC Database y Marvel Database ────────────────────────
    # Dos wikis MediaWiki con API oficial en /api.php (verificado en vivo 2026-11-13:
    # MediaWiki 1.43.10, errores lógicos en HTTP 200). Se consumen por el wikitext de sus
    # plantillas, nunca por el HTML público. Texto CC-BY-SA 3.0 (la UI enlaza artículo y
    # licencia); portadas *fair use* cacheadas en local. Apagadas por defecto (ADR 0013);
    # 1,5 s entre peticiones por proceso y por wiki.
    fandom_dc_enabled: bool = Field(default=False)
    fandom_dc_rate_limit: float = 1.5
    fandom_marvel_enabled: bool = Field(default=False)
    fandom_marvel_rate_limit: float = 1.5

    # ── Guías y órdenes de lectura (SCR3) ───────────────────────────
    # Comic Book Reading Orders y Continuity Guide: HTML público con `sitemap.xml`, leído
    # solo para referencias fácticas (serie, número, orden), nunca su prosa. Apagadas por
    # defecto (ADR 0013); ritmo conservador propio (2,5 s y 3,5 s) porque son sitios
    # editoriales pequeños. Lo que se cachea es la guía/sitemap en `http_cache` (SCR1).
    reading_orders_enabled: bool = Field(default=False)
    reading_orders_rate_limit: float = 2.5
    continuity_guide_enabled: bool = Field(default=False)
    continuity_guide_rate_limit: float = 3.5

    # Comic Book Herald (SCR5): SOLO el feed RSS público de WordPress (título, enlace, fecha y
    # categorías; nunca el HTML del artículo ni imágenes). Apagada por defecto (ADR 0013); el
    # feed de categoría de guías de lectura es el default y se puede cambiar por otro del mismo
    # host. Ritmo 3,5 s; caché de 6 h en `http_cache` (SCR1).
    comic_book_herald_enabled: bool = Field(default=False)
    comic_book_herald_rate_limit: float = 3.5
    comic_book_herald_feed_url: str = Field(
        default="https://www.comicbookherald.com/category/reading-orders/feed/")

    # ── GCD / Grand Comics Database (descubrimiento, C0) ─────────────
    # API pública real en /api/ (verificado en vivo 2026-09-25, ver
    # docs/adr/0002-enricher-scope.md), sin clave, anónima. Su propia
    # documentación solo avisa de "límites por hora" sin cifra — mismo
    # criterio conservador que Tebeosfera: asociación/proyecto cultural
    # sin ánimo de lucro, no una API comercial con SLA.
    gcd_rate_limit: float = 2.0

    # ── Prowlarr (baremetal) ───────────────────────────────────────
    # Blindaje legal: deshabilitado por defecto a propósito (igual que
    # forum_enabled) — el usuario tiene que activar cada integración de
    # descarga explícitamente, no viene "encendida" de fábrica.
    prowlarr_url: str = Field(default="http://127.0.0.1:9696")
    prowlarr_api_key: str = Field(default="")
    prowlarr_enabled: bool = Field(default=False)
    #: IDs de indexers de Prowlarr que usa ZascArr, separados por comas. Vacío = todos.
    prowlarr_indexer_ids: str = Field(default="")

    # ── Transmission (baremetal) ───────────────────────────────────
    transmission_url: str = Field(default="http://127.0.0.1:9091")
    transmission_username: str = Field(default="")
    transmission_password: str = Field(default="")
    transmission_download_dir: str = Field(default="/media/downloads/comics")
    transmission_enabled: bool = Field(default=False)

    # ── aMule (baremetal) ──────────────────────────────────────────
    amule_url: str = Field(default="http://127.0.0.1:4711")
    amule_password: str = Field(default="")
    amule_incoming_dir: str = Field(default="/media/incoming")
    amule_enabled: bool = Field(default=False)

    # ── Forum scraper ──────────────────────────────────────────────
    # Blindaje legal: sin URL por defecto — antes apuntaba a un foro
    # real concreto de fábrica, lo más cercano a "facilitación
    # organizada" que tenía el proyecto. Es un plugin IPB genérico: la
    # URL la aporta el usuario, el proyecto no incluye ni recomienda
    # ningún foro concreto. Se configura en Ajustes › Descargas › Foro
    # (tarjeta completa, D-1 de SCR4); el `.env` solo aporta los valores
    # iniciales. `http://` sigue siendo válido con aviso: el foro puede
    # no ofrecer TLS y decide el operador (D-2).
    forum_url: str = Field(default="")
    forum_username: str = Field(default="")
    forum_password: str = Field(default="")
    #: Login y lectura de temas (2 s). La búsqueda tiene su propio ritmo, más lento,
    #: porque IPB bloquea por saturación (Search Flood Control).
    forum_rate_limit: float = Field(default=2.0)
    forum_search_rate_limit: float = Field(default=25.0)
    forum_enabled: bool = Field(default=False)

    # ── Blog o RSS genérico (BLOG1) ────────────────────────────────
    # El usuario aporta la URL; no hay ninguna por defecto. Solo se aceptan
    # enlaces de descarga directa que vengan en el feed (sin scrapear posts).
    blog_feed_url: str = Field(default="")
    blog_feed_name: str = Field(default="Blog o RSS")
    blog_feed_enabled: bool = Field(default=False)
    blog_feed_rate_limit: float = Field(default=2.0)

    # ── Filesystem (rutas DENTRO del contenedor — genéricas y estables) ──
    # El contenedor monta los discos reales del usuario en estas rutas
    # (ver docker-compose.yml); los discos en sí se configuran en .env con
    # HOST_LIBRARY_DIR / HOST_DOWNLOADS_DIR / HOST_AMULE_INCOMING_DIR.
    library_path: Path = Field(default=Path("/media/library"))
    #: Allowlist de montajes donde se pueden declarar raíces de biblioteca (#156).
    #: Lista separada por comas de rutas del CONTENEDOR; vacío = solo `library_path`.
    #: No es la configuración de las raíces: la BD guarda nombre/ruta/estado/tradiciones.
    library_roots: str = Field(default="")
    #: Rutas del host correspondientes a `library_roots`, en el mismo orden (solo para mostrar).
    host_library_roots: str = Field(default="")
    # B20: raíz de exportación a Kavita. Siempre la ruta del contenedor; la
    # ruta del host se monta ahí con HOST_EXPORT_DIR (docker-compose/.env).
    export_path: Path = Field(default=Path("/media/export"))
    host_export_dir: str = Field(default="")
    # Ruta REAL de la biblioteca en el host (HOST_LIBRARY_DIR del .env). No se usa para
    # acceder a nada (eso es `library_path`): solo para MOSTRARLE a la persona dónde está
    # su archivo (utils/ruta_visible.py).
    host_library_dir: str = Field(default="")
    # Rutas REALES del host para traducir las que devuelven los clientes de descargas
    # (HOST_DOWNLOADS_DIR/HOST_AMULE_INCOMING_DIR del .env). No se usan para acceder a
    # nada: solo para reconocer un archivo compartido (#488) y para decirle a Transmission su
    # carpeta con el nombre que tiene en la Pi (BL-CICLO2).
    host_downloads_dir: str = Field(default="")
    host_amule_incoming_dir: str = Field(default="")
    downloads_path: Path = Field(default=Path("/media/downloads"))
    # #488/BL-CNV6: carpetas que la persona declara compartidas por sus programas de
    # descargas. Lista de rutas absolutas DENTRO del contenedor; se editan en Ajustes
    # (checkboxes de las raíces conocidas) y se guardan en runtime_settings (JSONB,
    # sin migración). El guardián nunca escribe un archivo bajo una de ellas.
    carpetas_compartidas: list[str] = Field(default_factory=list)
    # C1: caché unificada de portadas (extraídas de CBZ o descargadas de
    # fuentes externas una sola vez) — ver utils/cover.py.
    covers_cache_path: Path = Field(default=Path("/config/covers"))
    # BL-LEC4 (#827): caché de extracción de CBR/RAR. Va al volumen de datos (nunca a la SD ni
    # dentro de la biblioteca); 1 GiB por D-L3/BL-LEC0.
    lector_cache_path: Path = Field(default=Path("/config/lector"))
    lector_cache_bytes: int = Field(default=1024 * 1024 * 1024)
    # Topes de la extracción ENTERA acordados en BL-LEC0 (no son los de una entrada).
    lector_extraccion_timeout_s: float = Field(default=120.0)
    lector_extraccion_max_bytes: int = Field(default=2 * 1024 * 1024 * 1024)
    lector_extraccion_max_ficheros: int = Field(default=2000)
    # #418 (ADR 0015): interruptor del lector de .cbr que son RAR (`unar`/`lsar`). `true` por
    # defecto (el lector está adoptado); `false` lo apaga sin reconstruir la imagen: ningún RAR se
    # envía a `unar`, el recorrido de portada lo trata como no candidato SIN gastar intento ni dejar
    # marca, y la cascada sigue.
    lector_rar_enabled: bool = Field(default=True)
    # BL-LEC6 (ADR 0028): segundo lector de RAR (`bsdtar`, libarchive) cuando `unar` no puede
    # extraer un archivo (`ilegible`), como los RAR 5 de AIDP 18–21. ENCENDIDO por defecto desde
    # BL-LEC7 (decisión del PO, 2026-12-03, ADR 0029): la imagen trae libarchive de forky, con
    # CVE-2026-14164 corregida. `false` lo apaga y todo es como en el ADR 0015.
    # Con `lector_rar_enabled=false` no se usa ninguno de los dos.
    lector_rar_libarchive_enabled: bool = Field(default=True)
    # UXA-08b: «b» pone Biblioteca en la barra y Estado en «Más», con un punto de aviso.
    # «a» conserva la distribución anterior para comparaciones.
    nav_movil_variante: Literal["a", "b"] = Field(default="b")
    # #123b: rutas LOCALES (dentro del contenedor) para el aviso de disco.
    # Lista separada por comas; no se mira la biblioteca de red. `/config/covers`
    # cuelga del volumen de datos y es local; de cada ruta se usa su primer ancestro existente;
    # «disabled» solo si `disk_paths` está vacío (o ninguno existe); si no se miden, «warning».
    disk_paths: str = Field(default="/config/covers")
    # Cota superior: 10 TiB (en MB), más que cualquier disco de una Raspberry Pi;
    # evita desbordes y valores absurdos. Si `error > warn`, la app arranca igual
    # y sube `warn` hasta `error` (el aviso nunca se retrasa).
    disk_warn_free_mb: int = Field(default=2048, ge=0, le=10_485_760)
    disk_error_free_mb: int = Field(default=512, ge=0, le=10_485_760)

    # ── VPN state (fichero escrito por un script del host) ────────
    # Fichero JSON escrito por scripts/vpn-state.sh (baremetal, fuera del
    # contenedor) y montado read-only. Ver fix C2 del peer review.
    vpn_state_file: str = Field(default="/run/vpn-state/wg0.json")

    # Fichero JSON escrito por scripts/backup.sh (host) y montado read-only.
    # /api/health lo lee para avisar de copias atrasadas o fallidas (#334).
    backup_status_file: str = Field(default="/run/backup-status/status.json")

    # Fichero JSON escrito por scripts/probar_restauracion.sh (host) y montado
    # read-only. /api/health avisa de restauraciones atrasadas o fallidas (#334 B2).
    restore_status_file: str = Field(default="/run/backup-status/restore-status.json")

    # BL-OPS1 (FR-18): «Hacer una copia ahora». El socket y la clave los crea
    # `scripts/instalar_ops.sh` y el compose monta la carpeta `ops` de solo lectura; el
    # estado del auxiliar (`ops-status.json`) y el listado de `backup.sh` (`copias.json`)
    # van junto a `status.json`.
    ops_socket_file: str = Field(default="/run/zascarr-ops/ops.sock")
    ops_key_file: str = Field(default="/run/zascarr-ops/ops.key")
    ops_status_file: str = Field(default="/run/backup-status/ops-status.json")
    copias_file: str = Field(default="/run/backup-status/copias.json")
    omitida_file: str = Field(default="/run/backup-status/omitida.json")
    # BL-OPS2 (FR-24/FR-30): estado por fases de la restauración, escrito por `restaurar_datos.sh`.
    ops_restaurar_status_file: str = Field(default="/run/backup-status/ops-restaurar.json")
    # OPS4 (#443 B): actualización manual. Apagada por defecto; la clave y el
    # socket son dedicados y no se reutilizan los de copia/restauración.
    ops4_actualizacion_habilitada: bool = Field(default=False)
    ops4_autorizacion_key_file: str = Field(default="/run/zascarr-ops/actualizar.key")
    ops4_socket_file: str = Field(default="/run/zascarr-ops/actualizar.sock")
    ops4_estado_file: str = Field(default="/run/zascarr-ops/actualizar-status.json")

    # ── Orquestador ────────────────────────────────────────────────
    scan_interval_minutes: int = 60
    import_interval_minutes: int = 15
    # BL-R9: cadencia del rescan de la biblioteca (nuevos, sustituidos, movidos y
    # desaparecidos). 1440 = una vez al día (decisión del PO, ficha
    # benchmark-BL-R9-rescan-biblioteca.md); 0 lo desactiva. Como los demás
    # intervalos, se fija en el `.env` (no se edita desde Ajustes).
    rescan_interval_minutes: int = Field(default=1440, ge=0)
    # #993: seguimiento de números nuevos. Configuración SOLO por .env (sin UI
    # en v1); defaults confirmados por el PO. 45 min, 10 temas/series/deseos y
    # 5 avisos por pasada; los vistos se purgan a los 90 días.
    seguimiento_interval_minutes: int = Field(default=45, ge=15, le=180)
    seguimiento_foro_id: int = Field(default=5, ge=1)
    seguimiento_max_temas: int = Field(default=10, ge=0, le=100)
    seguimiento_max_series_prowlarr: int = Field(default=10, ge=0, le=100)
    # BL-RSS1: feeds de Prowlarr por indexador. La medición del 2026-12-29
    # (24 soportan RSS, 10 respondieron 429 de golpe) obliga a rotar.
    seguimiento_max_indexers_rss: int = Field(default=6, ge=0, le=100)
    seguimiento_rss_ventana_dias: int = Field(default=2, ge=0, le=30)
    seguimiento_max_deseos: int = Field(default=10, ge=0, le=100)
    seguimiento_max_avisos: int = Field(default=5, ge=0, le=50)
    seguimiento_retencion_dias: int = Field(default=90, ge=1, le=3650)
    max_concurrent_downloads: int = 2
    # D1/BL-CAD1: primer tramo de la cadencia (6 h los dos primeros días; después
    # diario hasta dos semanas y semanal). El backoff de un fallo de envío sigue
    # aparte (`BACKOFF_ENVIOS`).
    orchestrator_retry_cooldown_hours: int = 6
    # D8: cuántos items puede MATERIALIZAR la política en un ciclo. La
    # generación es declarativa (todo lo que la política quiere y no existe),
    # así que sin tope una serie de 200 números crearía 200 filas de golpe. Se
    # reparte en rondas entre series para que ninguna acapare el lote — ver
    # Orchestrator._generar_lo_que_falta.
    orchestrator_politica_lote: int = 25
    # C6: techo de seguridad de búsquedas de la POLÍTICA («completar»): como mucho este número de
    # ítems por hora, en ventana deslizante y contando todas las series con política activa. Es un
    # techo, no una cadencia: no obliga a buscar.
    # CUENTA ÍTEMS, NO PETICIONES: cada ítem buscado puede consumir hasta dos peticiones externas
    # (Prowlarr y foro), así que no es una cota de peticiones. Si más adelante hace falta un
    # presupuesto separado de peticiones, será una decisión nueva, no una reinterpretación de esta.
    # `last_searched_at` no distingue quién disparó la búsqueda (ciclo o «Buscar ahora») y el
    # reintento manual la pone a None, así que el techo es APROXIMADO. 0 desactiva estas búsquedas
    # automáticas. Es un ajuste propio: `max_concurrent_downloads` no cambia (sigue acotando lo
    # manual del ciclo; el cierre de lo que ya llegó no lleva límite, BL-CICLO1).
    politica_busquedas_por_hora: int = Field(default=2, ge=0, le=10)
    # BL-D2/D3: perfil de calidad y escaneo de mejoras. "mejor" solo propone
    # calidad alta; "equilibrado", media o alta; "cualquiera" no propone.
    quality_profile: str = Field(
        default="equilibrado", pattern="^(mejor|equilibrado|cualquiera)$")
    #: 0 desactiva el escaneo de mejoras. El primer pase espera un intervalo.
    upgrade_scan_interval_minutes: int = Field(default=360, ge=0)
    upgrade_scan_batch: int = Field(default=3, ge=0, le=20)
    # BL-B9 (#158): nombres de archivo de los destinos NUEVOS. Apagado por
    # defecto para conservar exactamente el formato histórico; solo cambia
    # cómo se llama un archivo al importarlo/asignarlo, nunca renombra la
    # biblioteca existente.
    naming_enabled: bool = Field(default=False)
    naming_preset: str = Field(default="clasico")
    #: 0 = usar el padding del preset; > 0 lo sobrescribe.
    naming_padding: int = Field(default=0, ge=0, le=12)
    # B23: al importar, crear el número si la serie está vacía y el nombre lo
    # identifica. Desactivado por defecto: no cambia bibliotecas existentes.
    import_create_missing_issue: bool = Field(default=False)
    # B23: convertir CBR→CBZ al importar. Desactivado por defecto; la conversión
    # manual de la ficha sigue disponible sin encender esto.
    import_convert_cbr: bool = Field(default=False)

    # ── Enricher (Comic Vine) ────────────────────────────────────────
    # Intervalo largo a propósito: Comic Vine limita a ~1 req/s y el
    # enricher procesa por lotes pequeños en cada ciclo (ver enricher.py).
    enrich_interval_minutes: int = 120
    enrich_batch_size: int = 20

    # ── Autenticación (A6) ─────────────────────────────────────────
    # Deshabilitada por defecto a propósito (SECURITY.md): la Pi solo
    # publica 127.0.0.1, así que "sin contraseña" es el punto de partida
    # seguro. "password" pide solo contraseña (sin usuario); "user_password"
    # pide ambos. auth_password_hash nunca es la contraseña en claro —
    # PBKDF2-SHA256 (services/auth.py), nunca se devuelve tal cual a la UI
    # (mismo patrón que comicvine_api_key etc. en SECRET_FIELDS).
    auth_mode: str = Field(default="none")
    auth_username: str = Field(default="")
    auth_password_hash: str = Field(default="")
    # secret_key firma la cookie de sesión (HMAC, services/auth.py) — se
    # autogenera y persiste en runtime_settings en el primer arranque
    # (ensure_secret_key()) si llega vacía; nunca hardcodeada ni en .env.
    secret_key: str = Field(default="")
    # Reservado para enlaces absolutos futuros (webhooks de E4, informes
    # exportables) cuando ZascArr vive tras un dominio propio. Además, el
    # middleware de seguridad lo usa para validar el `Origin`/`Host` de los
    # formularios (proxy inverso que no conserve `Host`). Se puede fijar aquí
    # (`BASE_URL` en el `.env`) para recuperar el acceso si Ajustes ya da 403.
    base_url: str = Field(default="")
    # Seguridad: nombres de host extra que el middleware acepta en su
    # comprobación de `Host` (anclaje anti-DNS-rebinding), además de
    # `localhost`, las IP literales y el host de `base_url`. Lista separada por
    # comas en el `.env` — por ejemplo `ALLOWED_HOSTS=raspberrypi.local,pi` para
    # quien entra por el nombre de la Pi sin usar proxy.
    allowed_hosts: str = Field(default="")
    # A11: dirección en la que el HOST publica el puerto de la interfaz (la fija el
    # instalador en el `.env` y la usa docker-compose). La app NO puede cambiarla;
    # solo la lee para saber si está expuesta y avisar si no hay contraseña.
    zascarr_bind_address: str = Field(default="127.0.0.1")
    # Contador interno (misma fila JSONB que `secret_key`, fuera de la lista de
    # ajustes editables) que sube al CAMBIAR la contraseña, el usuario o el modo
    # de autenticación. Va firmado dentro de la cookie de sesión: las cookies
    # emitidas antes del cambio dejan de valer, así cambiar la contraseña cierra
    # de verdad las sesiones abiertas. El rehasheo por subida de iteraciones NO
    # lo toca (no debe cerrar sesiones).
    auth_session_version: int = Field(default=0)

    # ── Avisos (E4) ───────────────────────────────────────────────
    # Webhook de importación, apagado por defecto. Entrega de MEJOR
    # ESFUERZO: un fallo (URL caída/lenta) no bloquea ni revierte la
    # importación — se registra y no se reintenta (sin cola persistente).
    webhook_enabled: bool = Field(default=False)
    # generic | gotify | ntfy | telegram
    webhook_type: str = Field(default="generic")
    webhook_url: str = Field(default="")
    # gotify: token; ntfy: bearer; telegram: token del bot.
    webhook_token: str = Field(default="")
    # Solo telegram.
    webhook_chat_id: str = Field(default="")
    webhook_timeout: float = Field(default=5.0)
    # ¿Incluir los NOMBRES de fichero en el cuerpo del aviso? Apagado por
    # defecto: en un tema público de ntfy.sh los lee cualquiera y revelan qué se
    # está descargando. Incluirlos es una decisión explícita.
    webhook_incluir_nombres: bool = Field(default=False)

    # ── Investigar con IA (BL-IA03, ADR 0031 y 0032) ──────────────────
    # APAGADA por defecto y NO se gobierna desde el `.env` (como las fuentes, ADR 0013): el
    # validador `_ia_solo_desde_ajustes` devuelve todos los `ia_*` a su valor por defecto al
    # construir; solo Ajustes (override de `runtime_settings`) los cambia, con el aviso del punto 4
    # del 0031, la contraseña actual (R3) y la clave ligada al origen. Contrato: especificación
    # BL-IA03 §3 y §3.1. Ningún proveedor viene preconfigurado.
    ia_enabled: bool = Field(default=False)
    ia_base_url: str = Field(default="")
    #: `publica` o `privada`, fijada al guardar la dirección (C2); interna, no editable.
    ia_base_url_clase: str = Field(default="")
    ia_api_key: str = Field(default="")
    ia_modelo: str = Field(default="")
    #: `por_uso` o `cuota_fija`.
    ia_modo_coste: str = Field(default="por_uso")
    #: Tarifas en € por millón, como texto decimal («0.27»); vacías = la función no se ofrece (A1).
    ia_tarifa_entrada_eur_mtok: str = Field(default="")
    ia_tarifa_salida_eur_mtok: str = Field(default="")
    #: Fecha ISO del último cambio de tarifas.
    ia_tarifas_fecha: str = Field(default="")
    ia_presupuesto_mensual_eur: str = Field(default="5")
    #: Tope de peticiones al mes en `cuota_fija`; 0 = sin fijar.
    ia_peticiones_mes: int = Field(default=0)
    #: BL-REDESC1: marca del aviso aceptado para «Redescubrir»; vacía = sin permiso.
    ia_redescubrir_permiso: str = Field(default="")
    #: BL-ITIN1: lo mismo para «Itinerarios», que además envía texto escrito.
    ia_itinerario_permiso: str = Field(default="")

    # ── Consultar desde otra aplicación (MCP, BL-IA11) ─────────────
    # Como los `ia_*`, el `.env` no los gobierna: solo la tarjeta de Ajustes.
    mcp_enabled: bool = Field(default=False)
    #: El coleccionista declara que su proxy solo se alcanza desde casa; no se puede comprobar.
    mcp_proxy_en_mi_red: bool = Field(default=False)

    # ── App ────────────────────────────────────────────────────────
    app_name: str = "ZascArr"
    app_version: str = "1.15.1"
    # Identidad inmutable incluida en la imagen al construirla; vacío = sin comprobar.
    build_sha: str = ""
    log_level: str = "INFO"
    log_json: bool = True
    # Persistencia/rotación propia para consultar logs anteriores desde la UI.
    # En Docker se monta `${ZASCARR_DATA_DIR}/logs`; si no existe/es escribible,
    # la app sigue usando solo stdout y el búfer en memoria.
    log_dir: Path = Field(default=Path("/config/logs"))
    log_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    log_backups: int = Field(default=3, ge=0, le=50)
    log_max_total_bytes: int = Field(default=200 * 1024 * 1024, ge=1024)
    log_retention_days: int = Field(default=30, ge=1, le=3650)
    debug: bool = False

    @model_validator(mode="after")
    def _ia_solo_desde_ajustes(self) -> "Settings":
        """El `.env` no gobierna la IA (BL-IA03 §3.1) ni el MCP (BL-IA11): vuelven a su defecto."""
        for nombre, campo in type(self).model_fields.items():
            if nombre.startswith(("ia_", "mcp_")):
                setattr(self, nombre, campo.default)
        return self

    @model_validator(mode="after")
    def _umbrales_de_disco_coherentes(self) -> "Settings":
        """El aviso salta con MÁS espacio libre que el error. Un par invertido NO impide arrancar
        (lo observacional no bloquea, CLAUDE.md §3.2): se sube `warn = max(warn, error)` y se
        deja un aviso en el registro. Así el aviso nunca se retrasa ni se apaga la alarma de
        error por un valor mal puesto (p. ej. solo `DISK_WARN_FREE_MB=0`)."""
        if self.disk_error_free_mb > self.disk_warn_free_mb:
            structlog.get_logger().warning(
                "config.umbrales_de_disco_invertidos",
                DISK_WARN_FREE_MB=self.disk_warn_free_mb,
                DISK_ERROR_FREE_MB=self.disk_error_free_mb,
                ajustado_a=self.disk_error_free_mb,
            )
            self.disk_warn_free_mb = self.disk_error_free_mb
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

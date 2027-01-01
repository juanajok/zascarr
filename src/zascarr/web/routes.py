"""
Punto de encuentro de la UI web (/ui/*) — ver docs/adr/0001-ui-stack.md.

Ya no sirve la portada de /ui/ (antes un placeholder): esa la sirve
`web/dashboard.py`. Aquí quedan solo las piezas compartidas:

  - `TEMPLATES_DIR`: ruta absoluta a las plantillas, importada por todos los
    routers web (library, pendientes, wishlist, series, dashboard...).
  - `router`: el router raíz `/ui`, hoy sin endpoints propios.
"""
from pathlib import Path

from fastapi import APIRouter
from fastapi.templating import Jinja2Templates

from zascarr.config import get_settings
from zascarr.core.generos import etiquetas_de_generos
from zascarr.services.idiomas import etiqueta_idioma
from zascarr.services.primeros_pasos import fecha_llana
from zascarr.utils.ruta_visible import ruta_visible
from zascarr.web.componentes import registrar as registrar_componentes
from zascarr.web.contexto_carpetas import ContextoCarpetas
from zascarr.web.descubrir_texto import etiqueta_procedencia, pista_de_tradicion
from zascarr.web.iconos import icono

TEMPLATES_DIR = Path(__file__).parent / "templates"

router = APIRouter(prefix="/ui", tags=["ui"])


def crear_templates() -> Jinja2Templates:
    """Cada router web crea su propia instancia de Jinja2Templates (11 y
    contando) — cada una es un Environment independiente, así que un
    global registrado en una no se ve en las demás. Esta fábrica evita
    tener que repetir el registro a mano en cada fichero.

    `auth_activo` (A6): `base.html` lo usa para mostrar u ocultar
    "Cerrar sesión" en el nav sin que cada router tenga que acordarse de
    meter `auth_mode` en su propio contexto de plantilla."""
    def _contexto_de_carpetas(request) -> dict:
        """BL-FILT1 (#397): el contexto de «Pendientes por carpeta» viaja con las
        plantillas del asistente sin que cada router tenga que acordarse de meterlo.
        Se lee de la query de la petición (en un POST, de la query del `action`), que
        es donde vive por decisión del PO: sin sesión, sin cookie y sin parámetro de
        retorno."""
        if getattr(request.state, "sin_contexto_carpetas", False):
            # «Resultado guardado» (excepción del PO, §6.4): no propaga el contexto de la lista.
            contexto = ContextoCarpetas()
        else:
            contexto = ContextoCarpetas.desde(request)

        def _con_contexto(url: str) -> str:
            return contexto.url(str(url))

        return {
            "contexto_query": contexto.query,
            "contexto_campos": contexto.campos,
            "con_contexto": _con_contexto,
            "lista_de_origen": contexto,
        }

    templates = Jinja2Templates(
        directory=str(TEMPLATES_DIR), context_processors=[_contexto_de_carpetas]
    )
    templates.env.globals["auth_activo"] = lambda: get_settings().auth_mode != "none"
    # #276: la pista de tradición se atribuye según su procedencia y se usa en Descubrir y en el
    # asistente. Se registran como filtros (no como globales) para no ampliar el contexto de todas
    # las plantillas.
    templates.env.filters["pista_de_tradicion"] = pista_de_tradicion
    templates.env.filters["etiqueta_procedencia"] = etiqueta_procedencia
    # Fechas legibles sin depender del locale del sistema (la Pi puede no tener es_ES).
    templates.env.filters["fecha_llana"] = fecha_llana
    templates.env.filters["etiqueta_idioma"] = etiqueta_idioma
    # #294: una sola forma de enseñar una ruta —la del disco de la persona, no la del contenedor—
    # en todas las pantallas. Va en la fábrica, no en un router, para que la siguiente pantalla
    # que enseñe una ruta la tenga sin acordarse (y para que no vuelvan a convivir las dos formas).
    templates.env.filters["ruta_visible"] = ruta_visible
    # V2: macros de componentes (chip, aviso, grupo…) disponibles en TODAS las plantillas.
    templates.env.filters["icono"] = icono
    templates.env.filters["generos"] = etiquetas_de_generos
    registrar_componentes(templates.env)
    return templates

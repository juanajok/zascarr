"""CBL sintéticos para las pruebas de BL-BIB6 (ningún fichero de terceros)."""
from __future__ import annotations

from xml.sax.saxutils import quoteattr


def libro(serie="Aquaman", numero="1", volumen=None, anio=None, cv_serie=None, cv_numero=None,
          base="cv") -> str:
    atributos = "".join(
        f" {nombre}={quoteattr(str(valor))}"
        for nombre, valor in (("Series", serie), ("Number", numero), ("Volume", volumen),
                              ("Year", anio))
        if valor is not None)
    ids = ""
    if cv_serie is not None or cv_numero is not None:
        s = f" Series={quoteattr(str(cv_serie))}" if cv_serie is not None else ""
        i = f" Issue={quoteattr(str(cv_numero))}" if cv_numero is not None else ""
        ids = f'<Database Name="{base}"{s}{i} />'
    return f"<Book{atributos}>{ids}</Book>"


def cbl(*libros: str, nombre="Evento de prueba") -> bytes:
    return ('<?xml version="1.0" encoding="utf-8"?>\n<ReadingList>'
            f"<Name>{nombre}</Name><NumIssues>{len(libros)}</NumIssues>"
            f"<Books>{''.join(libros)}</Books><Matchers /></ReadingList>").encode()

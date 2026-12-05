"""BL-LEC7 (ADR 0029, D1–D2): libarchive de forky, y SOLO libarchive, con versión mínima.

CA5: prueba estática del Dockerfile y de los ficheros de APT; la imagen construida la comprueba
`scripts/comprobar_imagen_rar.py` en el job de Docker de la CI (CA6)."""
from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DE_FORKY = ("libarchive13t64", "libarchive-tools", "libxml2-16")


def _estrofas(texto: str) -> list[dict[str, str]]:
    """Estrofas deb822 (separadas por línea en blanco) como diccionarios."""
    estrofas = []
    for bloque in texto.strip().split("\n\n"):
        campos = {}
        for linea in bloque.splitlines():
            if linea.strip() and not linea.startswith("#"):
                clave, valor = linea.split(":", 1)
                campos[clave.strip()] = valor.strip()
        estrofas.append(campos)
    return estrofas


def _runtime() -> str:
    texto = (RAIZ / "Dockerfile").read_text()
    return texto[texto.index("AS runtime"):]


def test_dockerfile_trae_libarchive_de_forky_y_solo_esos_paquetes():
    fuentes = _estrofas((RAIZ / "docker/apt/forky.sources").read_text())
    assert fuentes == [{"Types": "deb", "URIs": "http://deb.debian.org/debian", "Suites": "forky",
                        "Components": "main",
                        "Signed-By": "/usr/share/keyrings/debian-archive-keyring.gpg"}]

    pref = _estrofas((RAIZ / "docker/apt/forky-libarchive.pref").read_text())
    assert {"Package": "*", "Pin": "release n=forky", "Pin-Priority": "1"} in pref
    concretos = [e for e in pref if e.get("Package") != "*"]
    assert len(concretos) == 1
    assert sorted(concretos[0]["Package"].split()) == sorted(DE_FORKY)
    assert concretos[0]["Pin"] == "release n=forky" and concretos[0]["Pin-Priority"] == "990"

    runtime = _runtime()
    assert "COPY docker/apt/forky.sources /etc/apt/sources.list.d/forky.sources" in runtime
    assert ("COPY docker/apt/forky-libarchive.pref /etc/apt/preferences.d/forky-libarchive.pref"
            in runtime)
    # R3: versión mínima de los dos paquetes de libarchive; R2: nada más de forky.
    for paquete in ("libarchive13t64", "libarchive-tools"):
        assert f"dpkg-query -W -f '${{Version}}' {paquete})\" ge 3.8.11-1" in runtime, paquete
    assert 'DE_FORKY_ESPERADO="libarchive-tools libarchive13t64 libxml2-16"' in runtime

    permitidos = (RAIZ / ".dockerignore").read_text().splitlines()
    for patron in ("!docker/", "!docker/apt/", "!docker/apt/forky.sources",
                   "!docker/apt/forky-libarchive.pref"):
        assert patron in permitidos, patron

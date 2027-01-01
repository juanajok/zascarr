"""
tests/test_naming_core.py

Suite de tests para los dos módulos más críticos del Comic Intelligence Engine.
Cubre el 80% del valor con el 20% del esfuerzo: casos reales de filenames
caóticos de la escena que el sistema debe resolver correctamente.

Ejecutar:
    make test
    # o directamente:
    pytest tests/test_naming_core.py -v
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest

from zascarr.core.importer_triage import (
    ComicInfo,
    TriageResult,
    guess_source_tag,
    parse_comic_info,
    triage,
)
from zascarr.core.matcher import (
    FORMATO_GRAPA,
    MatchStatus,
    SeriesHit,
    SeriesMatcher,
    normalize_title,
)


# ═══════════════════════════════════════════════════════════════════════════════
# 1. normalize_title — la función más usada de todo el sistema
# ═══════════════════════════════════════════════════════════════════════════════

class TestNormalizeTitle:
    """Cada caso aquí representa un bug real que hemos visto o anticipamos."""

    def test_articulo_inicial_the(self):
        assert normalize_title("The Sandman") == normalize_title("Sandman, The")

    def test_articulo_inicial_el(self):
        assert normalize_title("El Eternauta") == normalize_title("Eternauta")

    def test_articulo_inicial_la(self):
        assert normalize_title("La Mansión de Arkanham") == "mansion de arkanham"

    def test_acentos_eliminados(self):
        assert normalize_title("Mortadelo y Filemón") == "mortadelo y filemon"

    def test_tilde_en_n(self):
        # ñ → n (NFKD: n + combining tilde)
        assert normalize_title("Mortadelo y Filemón") == \
               normalize_title("Mortadelo y Filemon")

    def test_abreviaciones_shield(self):
        # Bug original: "S.H.I.E.L.D." → "s h i e l d" (con espacios)
        # Corrección:  "S.H.I.E.L.D." → "shield"
        result = normalize_title("S.H.I.E.L.D.")
        assert result == "shield"
        # Y debe coincidir con la DB donde está sin puntos
        assert result == normalize_title("SHIELD")

    def test_abreviaciones_bprd(self):
        assert normalize_title("B.P.R.D.") == normalize_title("BPRD")

    def test_puntuacion_eliminada(self):
        assert normalize_title("Batman: Year One") == "batman year one"

    def test_guion_eliminado(self):
        assert normalize_title("Spider-Man") == "spider man"

    def test_collapse_espacios(self):
        assert normalize_title("  Batman   (2011) ") == "batman 2011"

    def test_numeros_conservados(self):
        # Los números en el título (no en el número de issue) se conservan
        assert normalize_title("2000 AD") == "2000 ad"

    def test_titulo_vacio(self):
        assert normalize_title("") == ""

    def test_titulo_solo_articulo(self):
        # Caso patológico: título = solo artículo
        assert normalize_title("The") == ""


# ═══════════════════════════════════════════════════════════════════════════════
# 2. guess_source_tag — heurística de origen del release
# ═══════════════════════════════════════════════════════════════════════════════

class TestGuessSourceTag:
    """El tag debe extraerse del sufijo de release, no del título de la obra."""

    def test_digital_en_sufijo(self):
        assert guess_source_tag("Batman #012 (2013) (Digital).cbz") == "digital"

    def test_digital_en_titulo_no_debe_matchear(self):
        # "Digital Conan" NO es una release digital, es el título de la obra
        # Bug original: el código buscaba en el stem completo
        assert guess_source_tag("Digital Conan Vol.01.cbz") is None

    def test_scan_detectado(self):
        assert guess_source_tag("Mortadelo #001 (Scan).cbz") == "scan"

    def test_c2c_detectado(self):
        assert guess_source_tag("Batman 001 (c2c).cbz") == "scan"

    def test_hd_detectado(self):
        assert guess_source_tag("Saga 001 (HD).cbz") == "scan_hq"

    def test_sin_parentesis_no_hay_fallback_al_stem(self):
        # Sin bloque de paréntesis no hay tag, ni aunque "Digital" aparezca
        # en el título: sería el mismo falso positivo que Digital Conan.
        assert guess_source_tag("Digital Edition Batman.cbz") is None

    def test_sin_tag(self):
        assert guess_source_tag("Batman #001.cbz") is None

    def test_case_insensitive(self):
        assert guess_source_tag("Batman (DIGITAL).cbz") == "digital"

    def test_zone_empire_grupo_no_tag(self):
        # Los grupos de release (Zone-Empire) no deben detectarse como tag
        assert guess_source_tag("Batman 012 (Zone-Empire).cbz") is None

    def test_webrip(self):
        assert guess_source_tag("Sandman 001 (Webrip).cbz") == "digital"


# ═══════════════════════════════════════════════════════════════════════════════
# 3. parse_comic_info — parseo del XML interno
# ═══════════════════════════════════════════════════════════════════════════════

MINIMAL_COMIC_INFO = (
    '<?xml version="1.0" encoding="utf-8"?>'
    "<ComicInfo>"
    "<Series>Batman</Series>"
    "<Number>12</Number>"
    "<Volume>2</Volume>"
    "<Year>2013</Year>"
    "<Publisher>ECC Ediciones</Publisher>"
    "<Writer>Scott Snyder</Writer>"
    "<Penciller>Greg Capullo</Penciller>"
    "<Inker>Jonathan Glapion</Inker>"
    "<Summary>La Corte de los Buhos concluye.</Summary>"
    "<PageCount>32</PageCount>"
    "<LanguageISO>es</LanguageISO>"
    "</ComicInfo>"
).encode("utf-8")

MULTI_WRITER_COMIC_INFO = b"""<?xml version="1.0" encoding="utf-8"?>
<ComicInfo>
  <Series>Saga</Series>
  <Number>1</Number>
  <Writer>Brian K. Vaughan, Fiona Staples</Writer>
  <Penciller>Fiona Staples</Penciller>
</ComicInfo>"""

MALFORMED_COMIC_INFO = b"<ComicInfo><Series>Batman</ComicInfo>"

class TestParseComicInfo:

    def test_campos_basicos(self):
        info = parse_comic_info(MINIMAL_COMIC_INFO)
        assert info.series == "Batman"
        assert info.number == "12"
        assert info.volume == 2
        assert info.year == 2013
        assert info.publisher == "ECC Ediciones"
        assert info.page_count == 32
        assert info.language_iso == "es"

    def test_creditos_simples(self):
        info = parse_comic_info(MINIMAL_COMIC_INFO)
        assert info.credits["writer"] == ["Scott Snyder"]
        assert info.credits["penciler"] == ["Greg Capullo"]  # 'penciller' → 'penciler'
        assert info.credits["inker"] == ["Jonathan Glapion"]

    def test_creditos_multi_autor(self):
        info = parse_comic_info(MULTI_WRITER_COMIC_INFO)
        assert info.credits["writer"] == ["Brian K. Vaughan", "Fiona Staples"]

    def test_penciller_doble_l_mapeado_correctamente(self):
        # ComicInfo usa "Penciller" (doble L); nuestro enum usa "penciler" (una L)
        info = parse_comic_info(MINIMAL_COMIC_INFO)
        assert "penciler" in info.credits
        assert "penciller" not in info.credits

    def test_xml_malformado_lanza_parse_error(self):
        from xml.etree.ElementTree import ParseError
        with pytest.raises(ParseError):
            parse_comic_info(MALFORMED_COMIC_INFO)

    def test_campos_faltantes_son_none(self):
        xml = b"<ComicInfo><Series>Akira</Series></ComicInfo>"
        info = parse_comic_info(xml)
        assert info.series == "Akira"
        assert info.number is None
        assert info.year is None
        assert info.credits == {}


# ═══════════════════════════════════════════════════════════════════════════════
# 4. TriageResult.strong_candidate
# ═══════════════════════════════════════════════════════════════════════════════

class TestStrongCandidate:

    def _result_with(self, series=None, number=None) -> TriageResult:
        ci = ComicInfo(series=series, number=number)
        return TriageResult(path=Path("test.cbz"), comic_info=ci)

    def test_candidato_fuerte_con_serie_y_numero(self):
        r = self._result_with("Batman", "12")
        assert r.strong_candidate is True

    def test_sin_comic_info_no_es_fuerte(self):
        r = TriageResult(path=Path("test.cbz"))
        assert r.strong_candidate is False

    def test_sin_numero_no_es_fuerte(self):
        r = self._result_with("Batman", None)
        assert r.strong_candidate is False

    def test_sin_serie_no_es_fuerte(self):
        r = self._result_with(None, "12")
        assert r.strong_candidate is False


# ═══════════════════════════════════════════════════════════════════════════════
# 5. triage() — integración con un ZIP real en memoria
# ═══════════════════════════════════════════════════════════════════════════════

def make_cbz(comic_info_xml: bytes | None = None,
             pages: list[str] | None = None) -> Path:
    """Crea un CBZ en /tmp con contenido mínimo para tests."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        if comic_info_xml:
            zf.writestr("ComicInfo.xml", comic_info_xml)
        for page_name in (pages or ["001.jpg"]):
            # Imagen PNG 1x1 mínima
            zf.writestr(page_name, _minimal_png())
    path = Path(f"/tmp/test_{uuid4().hex[:8]}.cbz")
    path.write_bytes(buf.getvalue())
    return path


def _minimal_png() -> bytes:
    """PNG 1x1 píxel válido (para que Pillow pueda leerlo)."""
    import struct, zlib
    def chunk(name, data):
        c = struct.pack(">I", len(data)) + name + data
        return c + struct.pack(">I", zlib.crc32(name + data) & 0xFFFFFFFF)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(b"\x00\xFF\xFF\xFF"))
    png += chunk(b"IEND", b"")
    return png


class TestTriage:

    def test_cbz_con_comic_info(self, tmp_path):
        path = make_cbz(comic_info_xml=MINIMAL_COMIC_INFO)
        result = triage(path)
        assert result.sha256 is not None
        assert len(result.sha256) == 64
        assert result.strong_candidate is True
        assert result.comic_info.series == "Batman"
        assert result.comic_info.number == "12"
        assert result.width_px == 1  # PNG 1x1
        assert result.warnings == []
        path.unlink()

    def test_cbz_sin_comic_info(self, tmp_path):
        path = make_cbz(comic_info_xml=None)
        result = triage(path)
        assert result.sha256 is not None
        assert result.strong_candidate is False
        assert result.comic_info is None
        path.unlink()

    def test_cbz_con_comic_info_malformado(self):
        path = make_cbz(comic_info_xml=b"<malformed>")
        result = triage(path)
        assert result.comic_info is None
        assert any("malformado" in w for w in result.warnings)
        path.unlink()

    def test_cbr_pasa_a_capa_1_pero_si_se_hashea(self, tmp_path):
        """Este test afirmaba `sha256 is None` con el comentario "no se
        intenta abrir el RAR", confundiendo dos cosas distintas: no
        abrirlo (correcto, haría falta unrar) y no hashearlo (un bug,
        dejaba sin dedupe a toda una biblioteca de CBR). El hash son los
        bytes del fichero, no su contenido descomprimido."""
        path = tmp_path / "test.cbr"
        path.write_bytes(b"Rar!")  # header mínimo RAR
        result = triage(path)
        assert result.comic_info is None  # el RAR no se abre: eso sigue igual
        assert result.sha256 is not None  # pero el dedupe necesita el hash
        assert any("triaje solo por filename" in w for w in result.warnings)

    def test_source_tag_detectado(self):
        path = make_cbz(comic_info_xml=MINIMAL_COMIC_INFO)
        # Renombramos a un nombre con tag
        tagged = path.parent / "Batman 012 (2013) (Digital).cbz"
        path.rename(tagged)
        result = triage(tagged)
        assert result.source_tag == "digital"
        tagged.unlink()

    def test_orden_natural_paginas(self):
        """página10 no debe ir antes que página2."""
        path = make_cbz(pages=["pagina10.jpg", "pagina2.jpg", "pagina1.jpg"])
        result = triage(path)
        # Si el orden natural funciona, width_px viene de pagina1.jpg (1px)
        assert result.width_px == 1
        path.unlink()

    def test_zip_corrupto_no_lanza_excepcion(self, tmp_path):
        path = tmp_path / "corrupto.cbz"
        path.write_bytes(b"esto no es un zip")
        result = triage(path)
        assert result.sha256 is None
        assert any("ilegible" in w for w in result.warnings)


# ═══════════════════════════════════════════════════════════════════════════════
# 6. SeriesMatcher.decide() — lógica de decisión del matcher
#    Tests sin DB real: mockean el session de SQLAlchemy.
# ═══════════════════════════════════════════════════════════════════════════════

def make_triage_result(series="Batman", number="12", year=None,
                       volume=None) -> TriageResult:
    ci = ComicInfo(series=series, number=number, year=year, volume=volume)
    return TriageResult(path=Path("batman.cbz"), comic_info=ci)


def make_session_mock(series_hits: list[SeriesHit],
                      issue_id: UUID | None = uuid4(),
                      alias_hit: SeriesHit | None = None,
                      issue_formats: list[str] | None = None) -> AsyncMock:
    """Mock de AsyncSession que devuelve series_hits en find_series,
    issue_id en find_issue, y alias_hit en find_alias (B13 — None por
    defecto: sin alias local aprendido, el camino normal de estos tests).

    B15: `issue_formats` simula VARIAS filas de `issues` para el mismo número
    (una por formato), y quedan accesibles en `session.issue_rows` para poder
    afirmar cuál se enlazó. Por defecto, una sola fila con `issue_id`."""
    session = AsyncMock()
    issue_rows: list[MagicMock] = []

    async def execute_side_effect(query, params=None):
        result_mock = MagicMock()
        norm = (params or {}).get("norm", "")
        sid = (params or {}).get("sid", "")

        # OJO: no dispatchar mirando si "series" está en el SQL — la query
        # de find_issue hace "FROM issues WHERE series_id = ...", así que
        # "series" (de "series_id") también aparecería ahí y esta rama
        # nunca se alcanzaría. Hay que mirar la tabla real (FROM issues).
        if "SELECT DISTINCT series_id FROM issues" in str(query):
            # BL-PARSE2 `series_con_numero`: estos tests no modelan qué serie tiene el número;
            # ninguna lo tiene, así que el empate sigue siendo ambiguo como antes.
            result_mock.fetchall = MagicMock(return_value=[])
            return result_mock
        if "FROM issues" in str(query):
            issue_rows.clear()
            if issue_formats is None:
                if issue_id:
                    issue_rows.append(MagicMock(id=str(issue_id), format="single_issue"))
            else:
                issue_rows.extend(MagicMock(id=str(uuid4()), format=f) for f in issue_formats)
            result_mock.fetchall = MagicMock(return_value=list(issue_rows))
            return result_mock
        elif "local_aliases" in str(query):  # find_alias (B13/BL-ALIAS1)
            filas = []
            if alias_hit is not None:
                filas.append(MagicMock(id=str(alias_hit.series_id), title=alias_hit.title,
                                       start_year=alias_hit.start_year,
                                       volume=alias_hit.volume))
            result_mock.first = MagicMock(return_value=filas[0] if filas else None)
            result_mock.fetchall = MagicMock(return_value=filas)
            return result_mock
        else:  # find_series query
            rows = [
                MagicMock(id=str(h.series_id), title=h.title,
                          start_year=h.start_year, volume=h.volume, score=h.score)
                for h in series_hits
            ]
            result_mock.__iter__ = MagicMock(return_value=iter(rows))
            result_mock.scalars = MagicMock(return_value=rows)
            return result_mock

    session.execute = execute_side_effect
    session.issue_rows = issue_rows  # B15: filas de `issues` generadas, para afirmar cuál se enlazó
    return session


class TestSeriesMatcherDecide:

    @pytest.mark.asyncio
    async def test_match_directo_con_strong_candidate(self):
        sid = uuid4()
        iid = uuid4()
        hits = [SeriesHit(sid, "Batman", 2011, 1.0)]
        session = make_session_mock(hits, iid)

        matcher = SeriesMatcher(session)
        result = await matcher.decide(make_triage_result("Batman", "12"))

        assert result.status == MatchStatus.DIRECT
        assert result.series_id == sid
        assert result.issue_id == iid
        assert result.score == 1.0

    @pytest.mark.asyncio
    async def test_match_fuzzy(self):
        sid = uuid4()
        iid = uuid4()
        hits = [SeriesHit(sid, "Batman: The Dark Knight", 2011, 0.75)]
        session = make_session_mock(hits, iid)

        matcher = SeriesMatcher(session)
        result = await matcher.decide(make_triage_result("Batman Dark Knight", "5"))

        assert result.status == MatchStatus.FUZZY
        assert result.score == 0.75

    @pytest.mark.asyncio
    async def test_sin_hits_va_a_unsorted(self):
        session = make_session_mock([])
        matcher = SeriesMatcher(session)
        result = await matcher.decide(make_triage_result("Desconocida", "1"))

        assert result.status == MatchStatus.UNSORTED

    @pytest.mark.asyncio
    async def test_empate_ambiguo_va_a_unsorted(self):
        """Dos series con el mismo score: ninguna gana, va a _Unsorted/."""
        sid1, sid2 = uuid4(), uuid4()
        hits = [
            SeriesHit(sid1, "Batman", 1940, 1.0),
            SeriesHit(sid2, "Batman", 2011, 1.0),
        ]
        session = make_session_mock(hits)
        matcher = SeriesMatcher(session)
        result = await matcher.decide(make_triage_result("Batman", "12"))

        assert result.status == MatchStatus.UNSORTED
        assert "empate ambiguo" in result.notes[0]
        assert len(result.candidates) == 2

    @pytest.mark.asyncio
    async def test_carpeta_desempata_volumen_sin_convertirla_en_identidad(self):
        """Dos Batman Vol 1/Vol 2 empatados; la carpeta «Batman Vol 1» decide.

        La carpeta solo se usa aquí porque el matcher YA tiene dos candidatos
        por encima del umbral. No puede convertir una carpeta cualquiera en
        una serie nueva."""
        sid1, sid2 = uuid4(), uuid4()
        iid = uuid4()
        hits = [
            SeriesHit(sid1, "Batman Vol 1", 1940, 1.0),
            SeriesHit(sid2, "Batman Vol 2", 2011, 1.0),
        ]
        session = make_session_mock(hits, iid)
        matcher = SeriesMatcher(session)
        tr = TriageResult(
            path=Path("/biblioteca/Batman Vol 1/Batman #12.cbz"),
            comic_info=ComicInfo(series="Batman", number="12"),
        )
        result = await matcher.decide(tr)
        assert result.status == MatchStatus.DIRECT
        assert result.series_id == sid1
        assert any("carpeta" in n for n in result.notes)

    @pytest.mark.asyncio
    async def test_carpeta_sin_coincidencia_no_desempata(self):
        sid1, sid2 = uuid4(), uuid4()
        hits = [
            SeriesHit(sid1, "Batman Vol 1", 1940, 1.0),
            SeriesHit(sid2, "Batman Vol 2", 2011, 1.0),
        ]
        session = make_session_mock(hits)
        matcher = SeriesMatcher(session)
        tr = TriageResult(
            path=Path("/biblioteca/Comics/Batman #12.cbz"),
            comic_info=ComicInfo(series="Batman", number="12"),
        )
        result = await matcher.decide(tr)
        assert result.status == MatchStatus.UNSORTED
        assert result.issue_id is None

    @pytest.mark.asyncio
    async def test_carpeta_desempata_por_anio(self):
        sid1, sid2 = uuid4(), uuid4()
        hits = [
            SeriesHit(sid1, "Batman", 1940, 1.0),
            SeriesHit(sid2, "Batman", 2011, 1.0),
        ]
        session = make_session_mock(hits)
        matcher = SeriesMatcher(session)
        tr = TriageResult(
            path=Path("/biblioteca/Batman (2011)/Batman #12.cbz"),
            comic_info=ComicInfo(series="Batman", number="12"),
        )
        result = await matcher.decide(tr)
        assert result.status == MatchStatus.DIRECT
        assert result.series_id == sid2

    @pytest.mark.asyncio
    async def test_carpeta_que_contradice_el_volumen_no_desempata(self):
        """«Batman Vol 3/» no puede elegir «Batman Vol 1»: la carpeta afirma
        un volumen que no coincide con ningún candidato; mejor Pendientes."""
        sid1, sid2 = uuid4(), uuid4()
        hits = [
            SeriesHit(sid1, "Batman Vol 1", 1940, 1.0),
            SeriesHit(sid2, "Batman Vol 2", 2011, 1.0),
        ]
        session = make_session_mock(hits)
        matcher = SeriesMatcher(session)
        tr = TriageResult(
            path=Path("/biblioteca/Batman Vol 3/Batman #12.cbz"),
            comic_info=ComicInfo(series="Batman", number="12"),
        )
        result = await matcher.decide(tr)
        assert result.status == MatchStatus.UNSORTED
        assert result.issue_id is None

    @pytest.mark.asyncio
    async def test_desambiguacion_por_año_resuelve_empate(self):
        """Dos Batman, el año en ComicInfo apunta al correcto."""
        sid1, sid2 = uuid4(), uuid4()
        iid = uuid4()
        hits = [
            SeriesHit(sid1, "Batman", 1940, 1.0),
            SeriesHit(sid2, "Batman", 2011, 1.0),
        ]
        session = make_session_mock(hits, iid)
        matcher = SeriesMatcher(session)

        # ComicInfo dice Year=2012 (dentro de la tolerancia ±1 del matcher)
        # → debe matchear Batman (2011), no (1940)
        result = await matcher.decide(
            make_triage_result("Batman", "12", year=2012)
        )
        assert result.status == MatchStatus.DIRECT
        assert result.series_id == sid2

    @pytest.mark.asyncio
    async def test_serie_alternativa_solo_si_la_primera_no_matchea(self):
        """Green Lantern - Origenes Secretos: la serie corta no matchea; la
        completa sí, y además de forma exacta."""
        sid = uuid4()
        iid = uuid4()
        session = make_session_mock([], iid)
        matcher = SeriesMatcher(session)
        matcher.find_alias = AsyncMock(return_value=None)

        async def fake_find(title, year=None, volume=None, volumen_ajeno=False):
            if title == "Green Lantern":
                return []
            return [SeriesHit(sid, "Green Lantern - Origenes Secretos", 2011, 1.0)]

        matcher.find_series = fake_find
        tr = TriageResult(
            path=Path("Green Lantern - Origenes Secretos #01.cbr"),
            comic_info=ComicInfo(series="Green Lantern", number="1"),
        )
        result = await matcher.decide(
            tr, series_alternativa="Green Lantern - Origenes Secretos")
        assert result.status == MatchStatus.DIRECT
        assert result.series_id == sid
        assert any("serie alternativa" in n for n in result.notes)

    @pytest.mark.asyncio
    async def test_sin_titulo_va_a_unsorted(self):
        session = make_session_mock([])
        matcher = SeriesMatcher(session)
        triage_res = TriageResult(path=Path("unknown.cbz"))
        result = await matcher.decide(triage_res)

        assert result.status == MatchStatus.UNSORTED

    @pytest.mark.asyncio
    async def test_issue_no_encontrado_anota_nota(self):
        """El matcher sigue reportando la serie aunque el issue no exista."""
        sid = uuid4()
        hits = [SeriesHit(sid, "Saga", 2012, 1.0)]
        session = make_session_mock(hits, issue_id=None)
        matcher = SeriesMatcher(session)

        result = await matcher.decide(make_triage_result("Saga", "99"))

        assert result.series_id == sid
        assert result.issue_id is None
        assert any("enricher" in n for n in result.notes)

    @pytest.mark.asyncio
    async def test_extractor_capa_1_se_usa_sin_comic_info(self):
        """Sin strong_candidate, el extractor (naming.py) se invoca."""
        sid = uuid4()
        iid = uuid4()
        hits = [SeriesHit(sid, "Sandman", 1989, 1.0)]
        session = make_session_mock(hits, iid)

        extractor = lambda filename: ("Sandman", "1", 1989)
        triage_res = TriageResult(path=Path("Sandman_001_(1989).cbz"))

        matcher = SeriesMatcher(session)
        result = await matcher.decide(triage_res, extractor=extractor)

        assert result.status == MatchStatus.DIRECT
        assert result.series_id == sid


class TestSeriesMatcherAnual:
    """Un anual no comparte espacio de numeración con la grapa.

    Mientras no exista `Series.kind` (fase 1), el matcher se apoya en el
    título de la serie: solo acepta candidatas cuyo título contenga
    «Annual»/«Anual». Es una heurística, pero falla cerrado: si no hay serie
    anual, el archivo va a Pendientes y nunca se enlaza al nº N de la madre.
    """

    @pytest.mark.asyncio
    async def test_anual_solo_enlaza_la_serie_anual(self):
        sid_padre, sid_anual, iid = uuid4(), uuid4(), uuid4()
        hits = [
            SeriesHit(sid_padre, "Batman", 2011, 1.0),
            SeriesHit(sid_anual, "Batman Annual", 2012, 1.0),
        ]
        session = make_session_mock(hits, iid)
        matcher = SeriesMatcher(session)

        result = await matcher.decide(
            make_triage_result("Batman Annual", "1"), annual=True)

        assert result.status == MatchStatus.DIRECT
        assert result.series_id == sid_anual
        assert result.issue_id == iid

    @pytest.mark.asyncio
    async def test_anual_sin_serie_anual_no_enlaza_la_madre(self):
        """Caso que motivó el cambio: solo existe «Batman». El archivo de
        «Batman Annual 01» NO puede convertirse en Batman #1; queda en
        Pendientes."""
        sid_padre, iid = uuid4(), uuid4()
        session = make_session_mock([SeriesHit(sid_padre, "Batman", 2011, 1.0)], iid)
        matcher = SeriesMatcher(session)

        result = await matcher.decide(
            make_triage_result("Batman Annual", "1"), annual=True)

        assert result.status == MatchStatus.UNSORTED
        assert result.series_id is None
        assert result.issue_id is None
        assert result.candidates == []
        assert any("anual" in n for n in result.notes)

    @pytest.mark.asyncio
    async def test_anual_sin_candidatas_va_a_pendientes(self):
        session = make_session_mock([])
        matcher = SeriesMatcher(session)

        result = await matcher.decide(
            make_triage_result("Titans 2025 Annual", "1"), annual=True)

        assert result.status == MatchStatus.UNSORTED
        assert result.series_id is None
        assert any("anual" in n for n in result.notes)

    @pytest.mark.asyncio
    async def test_alias_a_la_madre_no_vale_para_un_anual(self):
        """Un alias aprendido antes de esta regla pudo apuntar a Batman.
        Para un anual se ignora: no puede saltarse la invariante."""
        sid_padre = uuid4()
        alias = SeriesHit(sid_padre, "Batman", 2011, 1.0)
        session = make_session_mock([], alias_hit=alias)
        matcher = SeriesMatcher(session)

        result = await matcher.decide(
            make_triage_result("Batman Annual", "1"), annual=True)

        assert result.status == MatchStatus.UNSORTED
        assert result.series_id is None

    @pytest.mark.asyncio
    async def test_alias_a_la_serie_anual_si_vale(self):
        sid_anual, iid = uuid4(), uuid4()
        alias = SeriesHit(sid_anual, "Batman Annual", 2012, 1.0)
        session = make_session_mock([], iid, alias_hit=alias)
        matcher = SeriesMatcher(session)

        result = await matcher.decide(
            make_triage_result("Batman Annual", "1"), annual=True)

        assert result.status == MatchStatus.DIRECT
        assert result.series_id == sid_anual

    @pytest.mark.asyncio
    async def test_sin_marca_anual_la_madre_sigue_siendo_valida(self):
        """La regla no puede romper el caso normal: Batman #1 sigue siendo
        Batman #1."""
        sid_padre, iid = uuid4(), uuid4()
        session = make_session_mock([SeriesHit(sid_padre, "Batman", 2011, 1.0)], iid)
        matcher = SeriesMatcher(session)

        result = await matcher.decide(make_triage_result("Batman", "1"))

        assert result.status == MatchStatus.DIRECT
        assert result.series_id == sid_padre


class TestSeriesMatcherFormatoEdicion:
    """B15: el camino AUTOMÁTICO no enlaza a ciegas por número.

    La regla depende de si el nombre trae marcador de edición explícito:

    | Nombre         | Candidatas del número | Decisión            |
    |----------------|-----------------------|---------------------|
    | `Omnigold 12`  | grapa y ómnibus       | enlaza el ómnibus   |
    | `Omnigold 12`  | dos ómnibus           | Pendientes          |
    | `Batman 12`    | solo una grapa        | enlaza la grapa     |
    | `Batman 12`    | solo un ómnibus       | Pendientes          |
    | `Batman 12`    | grapa y ómnibus       | Pendientes          |
    | cualquiera     | ninguna               | hueco del enricher  |

    Con marcador el formato esperado elige. Sin marcador
    (`formato_esperado=None`) no hay evidencia: solo se enlaza si hay UNA
    única candidata Y es una grapa estándar — «solo hay una fila» no
    demuestra que un nombre sin marcador sea ese tomo, y el camino manual
    rechazaría ese mismo emparejamiento.
    """

    def test_formato_grapa_coincide_con_el_enum(self):
        """core/ repite el literal de SINGLE_ISSUE a propósito (no importa
        models/); esta guarda evita que los dos valores se separen en silencio."""
        from zascarr.models import IssueFormat

        assert FORMATO_GRAPA == IssueFormat.SINGLE_ISSUE.value

    @pytest.mark.asyncio
    async def test_issue_con_formato_distinto_va_a_unsorted(self):
        """La grapa #12 existe y llega un Omnigold 12: no se enlaza."""
        sid = uuid4()
        session = make_session_mock([SeriesHit(sid, "La Patrulla-X", 1985, 1.0)],
                                    issue_formats=["single_issue"])
        matcher = SeriesMatcher(session)

        result = await matcher.decide(make_triage_result("La Patrulla-X", "12"),
                                      formato_esperado="omnibus")

        assert result.status == MatchStatus.UNSORTED
        assert result.issue_id is None
        assert any("compartido entre ediciones" in n for n in result.notes)

    @pytest.mark.asyncio
    async def test_issue_con_formato_coincidente_se_enlaza(self):
        """Si el formato SÍ coincide, el enlace es el de siempre."""
        sid = uuid4()
        session = make_session_mock([SeriesHit(sid, "La Patrulla-X", 1985, 1.0)],
                                    issue_formats=["omnibus"])
        matcher = SeriesMatcher(session)

        result = await matcher.decide(make_triage_result("La Patrulla-X", "12"),
                                      formato_esperado="omnibus")

        assert result.status == MatchStatus.DIRECT
        assert result.issue_id == UUID(session.issue_rows[0].id)

    @pytest.mark.asyncio
    async def test_numero_compartido_desambigua_por_formato(self):
        """Con grapa Y omnibús en el mismo número, el formato esperado elige
        la fila correcta en vez de la primera que aparezca."""
        sid = uuid4()
        session = make_session_mock([SeriesHit(sid, "La Patrulla-X", 1985, 1.0)],
                                    issue_formats=["single_issue", "omnibus"])
        matcher = SeriesMatcher(session)

        result = await matcher.decide(make_triage_result("La Patrulla-X", "12"),
                                      formato_esperado="omnibus")

        esperado = next(r.id for r in session.issue_rows if r.format == "omnibus")
        assert result.status == MatchStatus.DIRECT
        assert result.issue_id == UUID(esperado)

    @pytest.mark.asyncio
    async def test_sin_formato_conocido_no_elige_a_ciegas(self):
        """Sin formato esperado y con dos filas para el mismo número, no se
        coge la primera: a revisión."""
        sid = uuid4()
        session = make_session_mock([SeriesHit(sid, "La Patrulla-X", 1985, 1.0)],
                                    issue_formats=["single_issue", "omnibus"])
        matcher = SeriesMatcher(session)

        result = await matcher.decide(make_triage_result("La Patrulla-X", "12"))

        assert result.status == MatchStatus.UNSORTED
        assert result.issue_id is None

    @pytest.mark.asyncio
    async def test_sin_marcador_con_una_sola_candidata_enlaza(self):
        """`Batman 12` (sin marcador) con una única grapa: no hay nada que
        desambiguar, así que se enlaza."""
        sid = uuid4()
        session = make_session_mock([SeriesHit(sid, "Batman", 2011, 1.0)],
                                    issue_formats=["single_issue"])
        matcher = SeriesMatcher(session)

        result = await matcher.decide(make_triage_result("Batman", "12"))

        assert result.status == MatchStatus.DIRECT
        assert result.issue_id == UUID(session.issue_rows[0].id)

    @pytest.mark.asyncio
    async def test_sin_marcador_con_un_solo_omnibus_va_a_unsorted(self):
        """`Batman 12` (sin marcador) donde lo único catalogado es un ómnibus
        #12: NO se enlaza. Que solo haya una fila no demuestra que este
        archivo sea ese tomo — podría ser la grapa #12, aún sin catalogar — y
        el camino manual rechazaría ese mismo emparejamiento por formato."""
        sid = uuid4()
        session = make_session_mock([SeriesHit(sid, "Batman", 2011, 1.0)],
                                    issue_formats=["omnibus"])
        matcher = SeriesMatcher(session)

        result = await matcher.decide(make_triage_result("Batman", "12"))

        assert result.status == MatchStatus.UNSORTED
        assert result.issue_id is None
        assert any("compartido entre ediciones" in n for n in result.notes)

    @pytest.mark.asyncio
    async def test_marcador_con_dos_omnibus_va_a_unsorted(self):
        """`Omnigold 12` con DOS ómnibus sigue siendo ambiguo (volúmenes
        distintos): el formato ya no desambigua, así que a revisión."""
        sid = uuid4()
        session = make_session_mock([SeriesHit(sid, "La Patrulla-X", 1985, 1.0)],
                                    issue_formats=["omnibus", "omnibus"])
        matcher = SeriesMatcher(session)

        result = await matcher.decide(make_triage_result("La Patrulla-X", "12"),
                                      formato_esperado="omnibus")

        assert result.status == MatchStatus.UNSORTED
        assert result.issue_id is None

    @pytest.mark.asyncio
    async def test_sin_issue_registrado_sigue_siendo_hueco_no_revision(self):
        """B15: que el número NO exista en la serie no es un conflicto — es el
        hueco del enricher de siempre, y no debe mandar el archivo a Pendientes."""
        sid = uuid4()
        session = make_session_mock([SeriesHit(sid, "La Patrulla-X", 1985, 1.0)],
                                    issue_id=None)
        matcher = SeriesMatcher(session)

        result = await matcher.decide(make_triage_result("La Patrulla-X", "12"),
                                      formato_esperado=None)

        assert result.status == MatchStatus.DIRECT
        assert result.issue_id is None
        assert any("hueco del enricher" in n for n in result.notes)


class TestSeriesMatcherAlias:
    """B13: un alias local aprendido (ReviewService._learn_alias tras una
    asignación manual en Pendientes) manda sobre el fuzzy — se consulta
    ANTES de find_series, y ni siquiera se llega a ejecutar esa query."""

    @pytest.mark.asyncio
    async def test_alias_encontrado_gana_al_fuzzy(self):
        """Aunque find_series() devolvería candidatos distintos/ambiguos,
        el alias resuelve directo sin tocar esa rama."""
        sid_alias = uuid4()
        iid = uuid4()
        alias_hit = SeriesHit(sid_alias, "La Patrulla-X", 1985, 1.0)
        # Candidatos de fuzzy que NO deberían usarse si el alias gana:
        hits_fuzzy_que_no_deben_usarse = [
            SeriesHit(uuid4(), "Otra Cosa", 1990, 0.9),
            SeriesHit(uuid4(), "Otra Cosa Más", 1991, 0.9),
        ]
        session = make_session_mock(hits_fuzzy_que_no_deben_usarse, iid, alias_hit=alias_hit)
        matcher = SeriesMatcher(session)

        result = await matcher.decide(make_triage_result("La Patrulla X Omnigold", "12"))

        assert result.status == MatchStatus.DIRECT
        assert result.series_id == sid_alias
        assert result.issue_id == iid
        assert "alias local aprendido" in result.notes

    @pytest.mark.asyncio
    async def test_sin_alias_sigue_el_camino_normal(self):
        """Sin fila en local_aliases, decide() se comporta exactamente
        como antes de B13 — find_alias no interfiere."""
        sid = uuid4()
        iid = uuid4()
        hits = [SeriesHit(sid, "Batman", 2011, 1.0)]
        session = make_session_mock(hits, iid, alias_hit=None)
        matcher = SeriesMatcher(session)

        result = await matcher.decide(make_triage_result("Batman", "12"))

        assert result.status == MatchStatus.DIRECT
        assert result.series_id == sid

    @pytest.mark.asyncio
    async def test_alias_con_issue_no_registrado_anota_nota(self):
        sid_alias = uuid4()
        alias_hit = SeriesHit(sid_alias, "La Patrulla-X", 1985, 1.0)
        session = make_session_mock([], issue_id=None, alias_hit=alias_hit)
        matcher = SeriesMatcher(session)

        result = await matcher.decide(make_triage_result("La Patrulla X Omnigold", "99"))

        assert result.series_id == sid_alias
        assert result.issue_id is None
        assert any("alias local aprendido" in n for n in result.notes)
        assert any("enricher" in n for n in result.notes)


# ═══════════════════════════════════════════════════════════════════════════════
# 7. Casos de filenames reales de la escena (end-to-end naming)
# ═══════════════════════════════════════════════════════════════════════════════

class TestRealWorldFilenames:
    """Casos que deben pasar por naming.py (Capa 1).

    Estos tests importan naming.py directamente para validar
    que los patrones de naming.py producen el output correcto.
    Son los tests más valiosos del proyecto y deben crecer con
    cada bug de naming que encuentres en producción.
    """

    @pytest.mark.parametrize("filename,expected_series,expected_num", [
        ("Batman_v2_012.cbz",                   "Batman",    "12"),
        ("Saga 001 (2013).cbz",                 "Saga",      "1"),
        ("One Piece c1054.cbz",                 "One Piece", "1054"),
        ("Batman (New 52) 012 (2013).cbz",      "Batman",    "12"),
        ("Sandman.001.(1989).(Digital).cbz",    "Sandman",   "1"),
        # "Berserk Vol.01" ya NO es "sin número" — ver B15 en
        # TestEdicionesComoIdentificador más abajo: el propio tomo/volumen
        # es el identificador cuando no hay otro número en el nombre.
        ("MF #001 - Safari Callejero.cbz",      "MF",        "1"),
        ("Asterix T01 - Asterix el Galo.cbz",   "Asterix",   "1"),
    ])
    def test_parse_filename(self, filename, expected_series, expected_num):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert (result.issue_number or None) == expected_num

    def test_guion_pegado_no_se_confunde_con_subtitulo(self):
        """'Spider-Man' no tiene espacios alrededor del guion: a diferencia
        de ' - Subtítulo', no debe cortarse el título por ahí."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("Spider-Man 001.cbz")
        assert result.issue_number == "1"
        # El guion sigue colapsando a espacio en la limpieza final (mismo
        # criterio que matcher.normalize_title), pero el título no se trunca.
        assert result.series == "Spider Man"

    @pytest.mark.parametrize("filename,expected_series,expected_num", [
        # Casos reales reportados en producción (colección CRG en español).
        # "Marvel Gold - La Patrulla-X Original 1": el "1" es un número
        # suelto sin marcador de edición delante — issue_number real.
        ("Marvel Gold - La Patrulla-X Original 1 .cbr",
         "La Patrulla X Original", "1"),
    ])
    def test_parse_filename_real_world_crg(self, filename, expected_series, expected_num):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert result.issue_number == expected_num

    @pytest.mark.parametrize("filename,expected_series,expected_num,expected_kind", [
        # RF-07 (2026-09-25) decidió que el número de Omnigold/Integral
        # NUNCA debía capturarse como issue_number, para no confundirlo
        # con la grapa original — así que estos dos casos se quedaban
        # sin número, con la serie más precisa pero sin poder clasificar
        # solos. Medido al día siguiente (B15, 2026-09-26): eso mandaba a
        # Pendientes TODOS los Omnigold/Integral de la biblioteca sin
        # necesidad, porque el modelo ya tenía `Issue.format` (omnibus/
        # trade_paperback/...) para distinguir "recopilación" de "grapa
        # suelta" sin tocar `issue_number`. Se revierte: el número SÍ se
        # captura, marcado con `edition_kind` para que quien cree el
        # Issue (ReviewService) le ponga el `format` correcto.
        ("La Patrulla X Omnigold 5 (Decisiones) [CRG].cbr", "La Patrulla X Omnigold", "5", "omnigold"),
        ("The Boys - Edición Integral 01 [por The RockJR][CRG].cbr", "The Boys", "1", "integral"),
    ])
    def test_omnigold_integral_capturan_el_numero_con_edition_kind(
        self, filename, expected_series, expected_num, expected_kind
    ):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert result.issue_number == expected_num
        assert result.edition_kind == expected_kind


    def test_sin_numero_real_no_inventa_uno(self):
        """'[ML] La Patrulla-X - Los Años Perdidos [MQ][DI] by The Murdock
        [CRG].cbr': una recopilación sin número de grapa. El parser debe
        limpiar los corchetes de release y quedarse con la serie, sin
        inventar un número que no existe en el nombre."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(
            "[ML] La Patrulla-X - Los Años Perdidos [MQ][DI] by The Murdock [CRG].cbr"
        )
        assert result.series == "La Patrulla X"
        assert result.issue_number == ""

    @pytest.mark.parametrize("filename,expected_series,expected_num,expected_year", [
        # Fecha de publicación de los scans digitales (DCP/Novus): el
        # "(2004-08)" se registraba como el NÚMERO DE GRAPA 2004.
        ("JSA (2004-08) 62 (digital) (OkC.O.M.P.U.T.O.-Novus-HD).cbz", "JSA", "62", 2004),
        ("JSA (1999-08) 01 (digital) (DreamGirl-Novus-HD).cbz", "JSA", "1", 1999),
        ("JSA 81 (2006) (Lightray-DCP).cbr", "JSA", "81", 2006),
    ])
    def test_fecha_de_publicacion_no_es_el_numero_de_grapa(
        self, filename, expected_series, expected_num, expected_year
    ):
        """Bug real (biblioteca del coleccionista, 2026-09-25): un JSA
        #2004 inventado a partir de la fecha. Peor que no clasificar,
        porque la sugerencia de un clic (B12) lo daba por bueno y el
        alias local (B13) lo aprendía.

        La primera corrección solo lograba que NO hubiera número; ahora
        además se saca el correcto, porque el ruido entre paréntesis se
        limpia antes de buscarlo y el 62 deja de estar a media cadena."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.issue_number == expected_num
        assert result.issue_number != str(expected_year)  # la garantía de fondo
        assert result.series == expected_series
        assert result.year == expected_year

    def test_prefijo_de_orden_de_lectura_no_es_el_numero_de_grapa(self):
        """'247.- Wonder Woman v2 214': el 247 numera la colección del
        coleccionista, la grapa es la 214. Antes ganaba el 247 por ser
        el primer número de 3 cifras del nombre."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("247.- Wonder Woman v2 214 Por Mr Miracle & Feddzor.cbr")
        assert result.series == "Wonder Woman"
        assert result.issue_number == "214"
        assert result.volume == 2

    @pytest.mark.parametrize("filename", [
        "La Imposible Patrulla X (144-158) Contra Magneto (Actualizado) [CRG].cbr",
        "Superman Vol2 049-051a [SC][HMERL].cbr",
    ])
    def test_un_rango_no_se_queda_con_el_primer_numero(self, filename):
        """Un pack que cubre 144-158 no es el número 144: afirmar eso es
        inventar una pertenencia que el archivo no dice. Sin número va a
        Pendientes, que es la respuesta honesta."""
        from zascarr.utils.naming import parse_comic_filename

        assert parse_comic_filename(filename).issue_number == ""

    def test_rango_no_deja_huerfano_el_parentesis_de_cierre(self):
        """Encontrado arreglando el caso de arriba: quitar "(122-143" sin
        poder quitar el ")" dejaba "La Patrulla X usa) Omnigold..." como
        título, que envenena matching y alias."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(
            "La Patrulla X (122-143 usa) Omnigold nº 2 Días del futuro pasado [Actualizado] (crg).cbr"
        )
        assert ")" not in result.series
        # El "nº 2" ya se reconoce como número (numeración española), así
        # que el título queda limpio en vez de arrastrar el subtítulo.
        assert result.series == "La Patrulla X Omnigold"
        assert result.issue_number == "2"

    @pytest.mark.parametrize("filename,expected_series,expected_num", [
        # El idiom más común de la escena en español: el número va antes
        # del subtítulo, no al final. Se quedaba pegado al título
        # ("Astérix 01"), así que ninguna serie igualaba jamás.
        ("Astérix (DI) 01 - Astérix el galo [Raven Co.][CRG].cbr", "Astérix", "1"),
        ("AIDP 05 - La Llama Negra [SC][por R.I.P.][CRG].cbr", "AIDP", "5"),
        ("Gideon Falls 01 - El Granero Negro [SC][por usuario3][CRG].cbr", "Gideon Falls", "1"),
        ("Fatale 04 - Reza Para que Llueva [por Aluci][CRG].cbr", "Fatale", "4"),
        ("Parker 04 - Matadero [SC][por usuario3][CRG].cbr", "Parker", "4"),
    ])
    def test_numero_antes_del_subtitulo_no_se_queda_pegado_al_titulo(
        self, filename, expected_series, expected_num
    ):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert result.issue_number == expected_num

    @pytest.mark.parametrize("filename,expected_series,expected_num", [
        # Numeración española: no estaba cubierta en absoluto.
        ("Patrulla-X, nº 03 (122) [enriquechiper CRG].cbr", "Patrulla X", "3"),
        # Mojibake CP437 de "º" — medio catálogo de scans viene así.
        ("WildCATS vol1 n║05 por Cnavalon.cbr", "WildCATS", "5"),
    ])
    def test_numero_con_notacion_espanola(self, filename, expected_series, expected_num):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert result.issue_number == expected_num

    @pytest.mark.parametrize("filename,expected_series,expected_num", [
        # El «no» final del título NO es un marcador «nº»: truncaba la serie en «Infer» y «La Cosa del Panta».
        ("Inferno 01 [SC][por Auror y Rotuladores][CRG].cbr", "Inferno", "1"),
        ("La Cosa del Pantano 06 [por The RockJR][CRG].cbr", "La Cosa del Pantano", "6"),
        ("Vino 12.cbz", "Vino", "12"),
        # …y los marcadores de verdad, tras un espacio, un signo o el principio, siguen funcionando.
        ("Patrulla-X nº 03.cbr", "Patrulla X", "3"),
        ("Patrulla-X, nº 03 (122).cbr", "Patrulla X", "3"),
        ("Superman No. 7.cbz", "Superman", "7"),
        ("Batman Issue 12.cbz", "Batman", "12"),
        ("WildCATS vol1 n║05.cbr", "WildCATS", "5"),
    ])
    def test_el_marcador_de_numero_no_se_pega_a_una_letra_del_titulo(
        self, filename, expected_series, expected_num
    ):
        """Regresión del mecanismo: el patrón `No|nº|n║…` sin límite por la izquierda partía el título por la
        «no» de «Inferno», «Pantano»… (14 de 1.542 nombres de la biblioteca real)."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert result.issue_number == expected_num

    def test_numero_con_sufijo_de_letra(self):
        """Las entregas partidas de Zinco ("123a", "123b") perdían el
        número entero porque los patrones solo aceptaban cifras."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("Superman Vol2 123a [SC][CRG].cbr")
        assert result.series == "Superman"
        assert result.issue_number == "123a"

    def test_annual_forma_parte_del_nombre_de_la_serie(self):
        """«Batman Annual 01» es el nº 1 de la serie «Batman Annual», no el
        nº 1 de «Batman». El flag lo marca y la palabra se conserva para que
        el matcher encuentre la serie anual."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("Batman Annual 01 (2012) (Digital).cbz")
        assert result.series == "Batman Annual"
        assert result.issue_number == "1"
        assert result.is_annual
        assert not result.is_special

    @pytest.mark.parametrize("filename,expected_series,expected_num", [
        # El año suelto del final ganaba al número del anual porque el
        # buscador genérico prefiere 4 cifras: «...Annual_01..._1993» daba
        # número 1993. Ahora se prueba primero el número pegado a «Annual».
        ("Shadow_Of_The_Bat_Annual_01__Bloodlines_1993_-.cbz",
         "Shadow Of The Bat Annual", "1"),
        ("Shadow_Of_The_Bat_Annual_02_1994 por Froiking.cbr",
         "Shadow Of The Bat Annual", "2"),
        ("Batman Anual #28.cbz", "Batman Anual", "28"),
        ("The Flash Annual #01.cbr", "The Flash Annual", "1"),
        ("Action Comics Annual #01.cbr", "Action Comics Annual", "1"),
    ])
    def test_numero_del_anual_gana_al_año_suelto(
            self, filename, expected_series, expected_num):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert result.issue_number == expected_num
        assert result.is_annual

    def test_anual_y_especial_no_son_la_misma_clasificacion(self):
        """«Especial» sigue colgando de la serie madre (comportamiento
        histórico); «Annual» no. Mezclarlos era el bug de C2 por la puerta
        de atrás: un Especial marcado como anual acababa buscando una serie
        anual que no existe."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("Superman Vol2 Especial 2 [SC][CRG].cbz")
        assert result.series == "Superman"
        assert result.issue_number == "2"
        assert result.is_special
        assert not result.is_annual

    def test_clave_de_coleccion_distingue_anual_especial_y_grapa(self):
        """La clave de colección separa los tres espacios: un anual no es una
        grapa, y un especial no es ninguna de las dos cosas."""
        from zascarr.utils.naming import clave_de_coleccion

        grapa = clave_de_coleccion("Batman 001 (2012).cbz")
        anual = clave_de_coleccion("Batman Annual 01 (2012).cbz")
        especial = clave_de_coleccion("Superman Vol2 Especial 2.cbz")

        assert grapa == "batman"
        assert anual == "batman anual"
        assert especial == "superman especial"
        assert len({grapa, anual}) == 2
        assert len({grapa, especial}) == 2

    @pytest.mark.parametrize("filename,expected_series,expected_num", [
        ("Promethea Vol1 11 por TheRockJR [CRG].cbr", "Promethea", "11"),
        ("069.- Flash v2 62 By Spiderman2099.cbr", "Flash", "62"),
    ])
    def test_creditos_del_uploader_no_son_parte_del_titulo(
        self, filename, expected_series, expected_num
    ):
        """Además de ensuciar el título, tapaban el número: lo dejaban a
        media cadena, donde ningún patrón lo buscaba."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert result.issue_number == expected_num

    def test_puntos_como_separador_no_esconden_el_numero(self):
        """Con los puntos sin convertir, ni el "3" ni el corte de subtítulo
        se reconocían y el título arrastraba a los autores."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(
            "El.departamento.de.la.verdad.3.-.James.Tynion.IV.&.Martin.Simmonds."
            "[usuario3][CRG].cbr"
        )
        assert result.series == "El departamento de la verdad"
        assert result.issue_number == "3"

    def test_puntos_como_separador_no_esconden_el_numero_de_edicion(self):
        """Mismo caso que arriba, pero con "Integral N": el "6" es el
        tomo de la recopilación (edition_kind="integral", no una grapa
        estándar), y los puntos no deben esconderlo — igual que antes
        tapaban un número real de grapa."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(
            "La.Mazmorra..Integral.6.-.Sfar.&.Trondheim.&.Larcenet.[usuario3][CRG].cbr"
        )
        assert result.series == "La Mazmorra Integral"
        assert result.issue_number == "6"
        assert result.edition_kind == "integral"

    def test_punto_entre_cifras_sigue_siendo_un_decimal(self):
        """El paso anterior no debe romper los números decimales, que el
        modelo sí soporta (issue_number es VARCHAR por esto)."""
        from zascarr.utils.naming import parse_comic_filename

        assert parse_comic_filename("Batman #1.5 - Interludio.cbz").issue_number == "1.5"

    @pytest.mark.parametrize("filename,expected_series,expected_num", [
        ("XIII 01 El Dia del Sol Negro.cbz", "XIII", "1"),
        ("XIII 19 Ultimo asalto [por mikar][CRG].cbr", "XIII", "19"),
    ])
    def test_numero_seguido_de_subtitulo_sin_separador(
        self, filename, expected_series, expected_num
    ):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert result.issue_number == expected_num

    def test_el_numero_del_titulo_no_se_confunde_con_el_de_la_grapa(self):
        """La contrapartida del test anterior: en "Top 10 07" el 10 es
        parte del nombre. La señal es que detrás del 10 hay otra cifra y
        no una palabra."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("Top 10 07.cbr")
        assert result.series == "Top 10"
        assert result.issue_number == "7"

    def test_serie_numero_numero_conserva_el_numero_del_titulo(self):
        """"Delta 99 - 04" es el número 4 de la serie "Delta 99". Sin
        esta regla el patrón de subtítulo se quedaba con el 99 y dejaba
        la serie en "Delta"."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("Delta 99 - 04 [por JGM y Luzroja][CRG].cbr")
        assert result.series == "Delta 99"
        assert result.issue_number == "4"

    @pytest.mark.parametrize("filename,expected_series,expected_num", [
        ("100 Balas - Integral (Ed.Planeta) 02 [por usuario1 y ntellez][CRG].cbz", "100 Balas", "2"),
        ("52 (Integral) 01 [SC][por Elessarsquall y Funkspider][CRGfunding-CRG].cbr", "52", "1"),
    ])
    def test_serie_que_empieza_por_cifra(self, filename, expected_series, expected_num):
        """Peor de los casos posibles: "100 Balas ... 02" daba serie
        "Balas" Y número 100 — las dos cosas mal a la vez."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert result.issue_number == expected_num

    def test_etiqueta_de_linea_editorial_no_es_el_titulo(self):
        """"EVENTOS - La Era de Zarpa": igual que "Marvel Gold - X", lo
        de delante del guion es la colección, no la obra."""
        from zascarr.utils.naming import parse_comic_filename

        assert parse_comic_filename("EVENTOS - La Era de Zarpa(1).cbr").series == "La Era de Zarpa"

    def test_credito_entre_parentesis_tambien_es_credito(self):
        """"Mediodia (por Aruso) CRG 8º Aniversario": el crédito iba
        entre paréntesis, así que no se reconocía y el título arrastraba
        la firma del grupo entera."""
        from zascarr.utils.naming import parse_comic_filename

        assert parse_comic_filename(
            "Mediodia (por Aruso) CRG 8º Aniversario.cbr"
        ).series == "Mediodia"

    def test_guardar_serie_completa_antes_del_subtitulo(self):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(
            "Green Lantern - Origenes Secretos #01 (GL vol. 4 #29).cbr")
        assert result.series == "Green Lantern"
        assert result.series_alternativa == "Green Lantern Origenes Secretos"

    @pytest.mark.parametrize("filename,expected_series,expected_num,expected_kind", [
        ("Batman Omnibus Vol 1.cbz", "Batman", "1", "omnibus"),
        ("Batman Omnibus 2.cbz", "Batman", "2", "omnibus"),
        ("Saga TPB 2.cbz", "Saga", "2", "trade_paperback"),
        ("Batman HC 1.cbz", "Batman", "1", "hardcover"),
        ("Locke & Key Graphic Novel 1.cbz", "Locke & Key", "1", "graphic_novel"),
    ])
    def test_formato_de_edicion_no_es_grapa(
        self, filename, expected_series, expected_num, expected_kind
    ):
        """Omnibus/TPB/HC/GN son formatos de Issue, no números de grapa."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert result.issue_number == expected_num
        assert result.edition_kind == expected_kind

    def test_marcadores_de_formato_mapean_al_enum_de_issue(self):
        from zascarr.models import EDITION_KIND_A_FORMAT, IssueFormat

        assert EDITION_KIND_A_FORMAT["omnibus"] == IssueFormat.OMNIBUS
        assert EDITION_KIND_A_FORMAT["trade_paperback"] == IssueFormat.TRADE_PAPERBACK
        assert EDITION_KIND_A_FORMAT["hardcover"] == IssueFormat.HARDCOVER
        assert EDITION_KIND_A_FORMAT["graphic_novel"] == IssueFormat.GRAPHIC_NOVEL

    def test_cuenta_de_miniserie_es_contexto_no_identidad(self):
        from zascarr.utils.naming import parse_comic_filename

        con_numero = parse_comic_filename("Batman #1 of 4.cbz")
        assert con_numero.issue_number == "1"
        assert con_numero.issue_count == 4
        sin_numero = parse_comic_filename("Batman 1 de 4.cbz")
        assert sin_numero.issue_number == ""
        assert sin_numero.issue_count == 4

    @pytest.mark.parametrize("filename,serie,numero", [
        ("13. Nightwing #73.cbr", "Nightwing", "73"),
        ("14  JLD #11.cbr", "JLD", "11"),
        ("73 Brumalia (First Comics) 61 USA.cbz", "Brumalia", "61"),
        ("22.1 Catwoman Vol 02 Year One (1995).cbr", "Catwoman Year One", "22.1"),
    ])
    def test_prefijo_numerico_de_orden_no_es_la_serie_ni_el_numero(
        self, filename, serie, numero
    ):
        """`13. Nightwing #73` y `73 Brumalia ... 61`: el prefijo numérico
        es orden de lectura, no parte de la serie."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == serie
        assert result.issue_number == numero

    def test_crossover_no_es_la_serie(self):
        """«Crossover 07 - Dinastía de X 04»: el 07 es orden de lectura."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(
            "Crossover 07 - Dinastia de X 04 [por Aluci][CRG].cbr")
        assert result.series == "Dinastia de X"
        assert result.issue_number == "4"

    @pytest.mark.parametrize("filename", [
        "Injustice - Gods Among Us - Año 2 #25 - Anual.cbr",
        "Injustice - Gods Among Us - Año 3 #25 - Anual.cbr",
        "Injustice - Gods Among Us - Año 5 #41 - Anual.cbr",
    ])
    def test_pack_issue_mas_anual_no_es_el_numero_del_anual(self, filename):
        """«#25 - Anual» es un pack; el 25 no es un número único de grapa."""
        from zascarr.utils.naming import parse_comic_filename

        assert parse_comic_filename(filename).issue_number == ""

    def test_pack_con_rango_y_anual_no_inventa_numero(self):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("Batman #647-650 y anual 25.cbr")
        assert result.issue_number == ""

    def test_carpeta_resuelve_issue_delante_de_la_serie(self):
        from zascarr.utils.naming import parse_comic_filename

        for nombre, numero in [
            ("16 Catwoman The New 52! (Black Diamond, A.R.G.U.S.!).cbr", "16"),
            ("29 Catwoman The New 52!.cbr", "29"),
            ("51 Catwoman.cbr", "51"),
        ]:
            result = parse_comic_filename(
                nombre, carpeta="2011 - 2014 Catwoman The New 52!")
            assert result.series == "Catwoman"
            assert result.issue_number == numero

    def test_carpeta_quita_credito_delante(self):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(
            "Hiroaki Samura - La Espada del Inmortal 06 (Spanish, CRG).cbr",
            carpeta="La Espada del Inmortal")
        assert result.series == "La Espada del Inmortal"
        assert result.issue_number == "6"

        result = parse_comic_filename(
            "C  Gimenez &amp; C  Godard - Una infancia eterna.cbr",
            carpeta="Carlos Giménez")
        assert result.series == "Una infancia eterna"

    def test_anio_dentro_del_titulo_no_es_el_numero(self):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(
            "American Vampire 1976 10 [TM][por Shinji].cbr",
            carpeta="American Vampire 1976")
        assert result.series == "American Vampire 1976"
        assert result.issue_number == "10"

    def test_carpeta_confirma_la_serie_completa(self):
        from zascarr.utils.naming import parse_comic_filename

        gl = parse_comic_filename(
            "Green Lantern - Origenes Secretos #01.cbr",
            carpeta="Green Lantern - Origenes Secretos")
        assert gl.series == "Green Lantern Origenes Secretos"
        assert gl.issue_number == "1"

        sm = parse_comic_filename(
            "Superman - Year One #03.cbr", carpeta="Superman_ Year One")
        assert sm.series == "Superman Year One"

        jk = parse_comic_filename(
            "Joe Kubert #05.cbr", carpeta="Joe Kubert Presents Vol. 1")
        assert jk.series == "Joe Kubert Presents"

        batman = parse_comic_filename("Batman #243.cbr", carpeta="Batman Vol. 1")
        assert batman.series == "Batman"

    def test_integral_sin_numero_pegado_marca_edicion(self):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(
            "100 Balas - Integral (Ed.Planeta) 01 [por x].cbz")
        assert result.series == "100 Balas"
        assert result.issue_number == "1"
        assert result.edition_kind == "integral"

    def test_annual_con_prefijo_decimal_usa_el_numero_del_annual(self):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("11.1 Annual 01 Catwoman.cbr")
        assert result.series == "Catwoman Annual"
        assert result.issue_number == "1"
        assert result.is_annual is True

    def test_pack_con_rango_y_anual_no_contamina_la_serie(self):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("Batman #647-650 y anual 25.cbr")
        assert result.series == "Batman"
        assert result.issue_number == ""
        assert result.is_annual is True

    def test_contexto_de_carpetas_expande_acronimos_y_sufijos(self):
        from zascarr.utils.naming import parse_comic_filename

        jld = parse_comic_filename(
            "14  JLD #11.cbr", carpeta="Justice League Dark",
            contexto="Comics / Justice League Dark")
        assert jld.series == "Justice League Dark"
        assert jld.issue_number == "11"

        op = parse_comic_filename(
            "OP 966.cbr", carpeta="Volumen 96",
            contexto="One Piece / Volumen 96")
        assert op.series == "One Piece"
        assert op.issue_number == "966"

        op883 = parse_comic_filename(
            "OP883.cbr", carpeta="Volumen 88",
            contexto="One Piece / Volumen 88")
        assert op883.series == "One Piece"
        assert op883.issue_number == "883"

        vacio = parse_comic_filename(
            "927.cbr", carpeta="Volumen 92",
            contexto="One Piece / Volumen 92")
        assert vacio.series == "One Piece"
        assert vacio.issue_number == "927"

        injusticia = parse_comic_filename(
            "Injustice - Gods Among Us - Año 3 #13.cbr",
            carpeta="Injustice Año 3",
            contexto="Injustice - Gods Among Us / Injustice Año 3")
        assert "Gods Among Us" in injusticia.series
        assert injusticia.issue_number == "13"

        corintio = parse_comic_filename(
            "The Corinthian - Death in Venice 03.cbr",
            carpeta="The corinthian-death in venice",
            contexto="The Sandman presenta a / The corinthian-death in venice")
        assert "corinthian" in corintio.series.lower()
        assert corintio.issue_number == "3"

        lobo = parse_comic_filename(
            "Lobo - Anual 1.cbr", carpeta="Lobo", contexto="Comics / Lobo")
        assert lobo.series == "Lobo Anual"
        assert lobo.issue_number == "1"
        assert lobo.is_annual is True

    def test_alternativa_de_pack_y_marca_corregido(self):
        from zascarr.utils.naming import parse_comic_filename

        inj = parse_comic_filename(
            "Injustice - Gods Among Us - Año 3 #25 - Anual.cbr",
            carpeta="Injustice Año 3",
            contexto="Injustice - Gods Among Us / Injustice Año 3")
        assert inj.series == "Injustice Gods Among Us Año 3"
        assert inj.issue_number == ""

        laz = parse_comic_filename(
            "Lazarus - X+66 (escaneo de Norma Aluci CRG)corregido.cbr",
            carpeta="Lazarus", contexto="Comics / Lazarus")
        # Sin catálogo, «Lazarus» + «X+66» es ambiguo con un subtítulo de
        # grapa; se deja la serie corta en vez de inventar.
        assert laz.series == "Lazarus"

    def test_carpeta_numerica_no_es_la_serie_y_especial_sin_numero(self):
        from zascarr.utils.naming import parse_comic_filename

        noches = parse_comic_filename(
            "Noches Eternas 6.cbr",
            carpeta="02 Endless night-noches eternas",
            contexto="The Sandman Especiales / 02 Endless night-noches eternas")
        assert noches.series == "Noches Eternas"
        assert noches.issue_number == "6"

        lobo = parse_comic_filename(
            "Lobo - El asunto Qigly.cbr", carpeta="Lobo",
            contexto="Comics / Lobo")
        assert lobo.series == "Lobo"
        assert lobo.issue_number == ""

        corintio = parse_comic_filename(
            "The Corinthian - Death in Venice 03.cbr",
            carpeta="The corinthian-death in venice",
            contexto="The Sandman presenta a / The corinthian-death in venice")
        assert "corinthian" in corintio.series.lower()

    def test_pack_y_especial_se_marcan_para_el_asistente(self):
        from zascarr.utils.naming import parse_comic_filename

        pack = parse_comic_filename("001.- Flash v2 001-002 Por Alphaflacen.cbr")
        assert pack.is_pack is True
        assert pack.issue_number == ""
        especial = parse_comic_filename("047.- Flash Especial 50 Aniversario.cbr")
        assert especial.is_special is True
        assert especial.is_pack is False
        assert especial.issue_number == ""

    def test_numero_explicito_antes_de_aniversario_no_se_pierde(self):
        """«Batman #400 Aniversario»: el número va con #, así que es la
        grapa #400 y no la efeméride del 400 aniversario. El patrón viejo
        borraba «400 Aniversario» entero antes de buscar el número."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("Batman #400 Aniversario.cbr")
        assert result.series == "Batman"
        assert result.issue_number == "400"
        # La efeméride sin marcador de grapa sigue sin ser número.
        sin_marcador = parse_comic_filename("Meseta Corp. - Integral 20 aniversario.cbr")
        assert sin_marcador.issue_number == ""

    def test_edicion_de_aniversario_no_es_el_numero(self):
        """"Integral 20 aniversario" es una efeméride de la editorial, no
        el número 20 de la serie. Con B15 (naming.py ya captura el número
        de Omnigold/Integral) el orden pasó a importar de verdad: si
        ANIVERSARIO_PATTERN no corriera ANTES de buscar el marcador de
        edición, "Integral 20 aniversario" capturaría el 20 como si fuera
        el tomo de la recopilación."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(
            "Meseta Corp. - Integral 20 aniversario (Dolmen) [por usuario1 & usuario2] [CRG].cbr"
        )
        assert result.series == "Meseta Corp"
        assert result.issue_number == ""
        assert result.edition_kind is None

    def test_guion_sin_espacio_detras_tambien_separa_el_subtitulo(self):
        """La escena escribe tanto "Serie - Sub" como "Serie -Sub". El
        espacio DELANTE sigue siendo obligatorio: es lo que distingue el
        separador de un guion interno ("Spider-Man")."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(
            "La liga de los hombres extraordinarios -La Tempestad 02 por GBWilliams-Mastergel"
            "[Infinity-Gisicom].cbr"
        )
        assert result.series == "La liga de los hombres extraordinarios"
        assert result.issue_number == "2"
        # El guion interno no se toca (ya cubierto arriba, se reafirma aquí
        # porque este cambio es el que más cerca estuvo de romperlo).
        assert parse_comic_filename("Spider-Man 001.cbz").series == "Spider Man"

    @pytest.mark.parametrize("filename", [
        # El sufijo "(1)" que deja el navegador al descargar dos veces —
        # en la biblioteca real hay ~20 pares así. No debe convertirse en
        # el número 1 del tebeo.
        "Estudio en Cobalto [traducido por Gb, Letho y Vander][Infinity Cómics](1).cb7",
        "Ferrowing (ECC) [Rotuladores, CRG](1).cbr",
    ])
    def test_sufijo_de_copia_duplicada_no_es_un_numero(self, filename):
        from zascarr.utils.naming import parse_comic_filename

        assert parse_comic_filename(filename).issue_number == ""

    @pytest.mark.parametrize("filename,expected_series,expected_num", [
        # El sufijo de letra en MAYÚSCULA no se reconocía en ningún
        # patrón (solo minúscula) — el peor caso real: "019B" ni se veía
        # como número, y el parser seguía buscando y encontraba OTRO
        # número más adelante en el nombre ("09" de "Bonus Book 09"),
        # dando el número de una sub-numeración distinta por error.
        ("025.- Flash v2 #22b - manhunter 09 - por polar (c.r.g.).cbr", "Flash", "22b"),
        ("018.- Flash v2 019B Dc Bonus Book 09 Por Frahumata & Kelo5000.cbr", "Flash", "19B"),
        ("010.- Flash v2 012B Dc Bonus Book 02 Por Maxrabl & Sebasbender.cbr", "Flash", "12B"),
    ])
    def test_sufijo_de_letra_en_mayuscula(self, filename, expected_series, expected_num):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert result.issue_number == expected_num

    @pytest.mark.parametrize("filename", [
        # Rango escrito con palabra en vez de guion: sin esto, "210 a 211"
        # afirmaba la grapa #210 suelta cuando en realidad es un pack de
        # dos números — justo el tipo de dato falso que el proyecto
        # prefiere evitar aunque cueste un Pendientes de más.
        "239.- Flash v2 210 a 211.cbr",
        "200.- Flash v2 170 al 173 - Que corra la sangre por KS.cbr",
    ])
    def test_rango_en_palabra_no_se_queda_con_el_primer_numero(self, filename):
        from zascarr.utils.naming import parse_comic_filename

        assert parse_comic_filename(filename).issue_number == ""

    def test_entidad_html_amp_se_decodifica(self):
        """El propio nombre de archivo en disco lleva "&amp;" literal
        (no es un artefacto del navegador) — sin decodificarlo, el título
        queda roto a medias en vez de con un "&" limpio."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(
            "WildC.A.T.S 01 (Planeta) [Cnavalon, Jrgandalf &amp; Rotuladores, CRG].cbr"
        )
        assert "&amp;" not in result.series
        assert result.issue_number == "1"

    @pytest.mark.parametrize("filename,expected_series,expected_num", [
        # Orden de lectura SIN el punto ("01 - X", no "01.- X"): antes
        # solo se reconocía la forma con punto, así que el guion se
        # confundía con un separador de subtítulo y la serie se quedaba
        # en el propio número de orden ("01").
        ("01 - Irredeemable #1.cbz", "Irredeemable", "1"),
        ("19 - Irredeemable Special #1.cbz", "Irredeemable Special", "1"),
        # Con sufijo de letra Y punto a la vez ("049b.-"): el patrón
        # exigía \d{1,3} puros antes del punto, así que ni el punto se
        # reconocía y "049b" entero acababa siendo la serie.
        ("049b.- Hawkworld v2 Annual 01 Por Kelo5000.cbr", "Hawkworld Annual", "1"),
    ])
    def test_orden_de_lectura_sin_punto_o_con_sufijo_de_letra(
        self, filename, expected_series, expected_num
    ):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert result.issue_number == expected_num

    @pytest.mark.parametrize("filename,expected_num,expected_vol", [
        # "[P1N1]", "[P2N9]": notación parte+número de un grupo concreto
        # (GunSmith Cats/Mukankakuna). Sin reconocerla, la serie entera
        # quedaba sin número — invisible para el matcher pese a tener un
        # esquema de numeración perfectamente regular.
        ("GunSmith Cats[P1N1][4k][Mukankakuna][CRG].cbr", "1", 1),
        ("GunSmith Cats[P2N9][4k][Mukankakuna][CRG].cbr", "9", 2),
        ("GunSmith Cats[P3N1][4k][Mukankakuna][CRG].cbr", "1", 3),
    ])
    def test_notacion_parte_numero_entre_corchetes(self, filename, expected_num, expected_vol):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == "GunSmith Cats"
        assert result.issue_number == expected_num
        assert result.volume == expected_vol

    def test_posicion_de_arco_no_reemplaza_al_numero_real(self):
        """"#01 - ... 1 de 4": el "1 de 4" es la posición dentro del arco
        publicado en fascículos, el número real de grapa es el que va
        tras el "#"."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(
            "Transmetropolitan - #01 - De Nuevo en la Calle 1 de 4."
            "ejemplo.blogspot.com.cbr"
        )
        assert result.series == "Transmetropolitan"
        assert result.issue_number == "1"

    def test_tomo_sin_otro_numero_es_el_identificador_del_archivo(self):
        """Este test se llamaba "test_tomo_sigue_siendo_volumen_no_issue"
        y afirmaba justo lo contrario, con un razonamiento que no se
        sostenía ni en su propio ejemplo ("manga/BD con tomo Y numeración
        de issue separada" — pero "Astro Boy Tomo 5" no tiene ningún otro
        número en el nombre). B15 (2026-09-26), medido sobre la biblioteca
        real: 8 de 81 archivos de la muestra oficial perdían así su único
        número ("Berta in Hell Tomo 1", "En una gota de mar Vol.1/2", "Los
        Inhumanos vol.3") — se guardaba en `volume` pero el matcher exige
        TAMBIÉN un `issue_number` para no mandar el archivo a Pendientes
        sin necesidad. Ahora el propio tomo/volumen hace de identificador
        cuando es el ÚNICO número del nombre, marcado con `edition_kind`
        para que no se confunda con una grapa estándar."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("Astro Boy Tomo 5.cbz")
        assert result.series == "Astro Boy"
        assert result.volume == 5
        assert result.issue_number == "5"
        assert result.edition_kind == "tomo"

    @pytest.mark.parametrize("filename,expected_series,expected_num,expected_kind", [
        # Casos reales de la biblioteca del coleccionista que motivaron
        # el cambio de postura de arriba.
        ("Berta in Hell Tomo 1.cbr", "Berta in Hell", "1", "tomo"),
        ("En una gota de mar Vol.1 - Ana Ruiz [xavib].cbr", "En una gota de mar", "1", "volumen"),
        ("En una gota de mar Vol.2 - Ana Ruiz [xavib].cbr", "En una gota de mar", "2", "volumen"),
        ("Los Inhumanos vol.3 por Jiman(CRG).cbr", "Los Inhumanos", "3", "volumen"),
        ("Berserk Vol.01.cbz", "Berserk", "1", "volumen"),
    ])
    def test_tomo_o_volumen_solo_da_series_e_issue_number(
        self, filename, expected_series, expected_num, expected_kind
    ):
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename(filename)
        assert result.series == expected_series
        assert result.issue_number == expected_num
        assert result.edition_kind == expected_kind

    def test_volumen_con_otro_numero_real_no_se_toca(self):
        """El caso que YA funcionaba y no debe romperse: cuando SÍ hay un
        número de grapa además del volumen ("Vol2 05"), quedan separados
        — volume=2, issue_number=5, sin edition_kind (es una grapa
        estándar dentro de un volumen, no una edición de recopilación)."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("Sleeper Vol2  05 [TM][por Kingpin y Wild][CRG].cbr")
        assert result.series == "Sleeper"
        assert result.volume == 2
        assert result.issue_number == "5"
        assert result.edition_kind is None

    def test_volumen_de_la_serie_en_un_pack_no_sustituye_al_numero_que_falta(self):
        """"Superman Vol2 049-051a": "Vol2" es el volumen DE LA SERIE
        (Zinco, años 90), no el identificador de este archivo — es un
        pack de grapas 49-51 sin número único real. Usar el "2" del
        volumen aquí sería fabricar una identidad falsa para tapar el
        hueco de un pack: exactamente lo que este proyecto evita. Bug
        real encontrado implementando el test de arriba, antes de
        comitear el cambio."""
        from zascarr.utils.naming import parse_comic_filename

        result = parse_comic_filename("Superman Vol2 049-051a [SC][HMERL].cbr")
        assert result.series == "Superman"
        assert result.volume == 2
        assert result.issue_number == ""
        assert result.edition_kind is None


def test_parser_limpia_marcas_de_release_en_la_serie_alternativa():
    from zascarr.utils.naming import parse_comic_filename

    p = parse_comic_filename(
        "Lazarus - X+66 (escaneo de Norma Aluci CRG)corregido.cbr")
    assert p.series == "Lazarus"
    assert p.series_alternativa == "Lazarus X+66"
    assert "corregido" not in p.series_alternativa.lower()


def test_parser_conserva_el_subtitulo_completo_como_alternativa():
    from zascarr.utils.naming import parse_comic_filename

    p = parse_comic_filename("Supergirl - Woman of Tomorrow 05.cbr")
    assert p.series == "Supergirl"
    assert p.subtitulo == "Woman of Tomorrow"
    assert p.series_alternativa == "Supergirl Woman of Tomorrow"


def test_el_volumen_de_la_carpeta_desempata_sin_inventar():
    from pathlib import Path

    from zascarr.core.matcher import SeriesHit, _volumen_en_carpeta, _volume_matches

    ruta = Path("/lib/Comics/Catwoman Vol 04/Catwoman #16.cbr")
    assert _volumen_en_carpeta(ruta) == 4
    assert _volumen_en_carpeta(Path("/lib/Comics/Catwoman/Catwoman #16.cbr")) is None
    assert _volume_matches(SeriesHit(uuid4(), "Catwoman Vol. 4", None, 1.0, 4), 4)
    assert not _volume_matches(SeriesHit(uuid4(), "Catwoman Vol. 5", None, 1.0, 5), 4)
    # Si no hay dato persistido, el título sigue siendo el fallback.
    assert _volume_matches(SeriesHit(uuid4(), "Batman Vol. 2", None, 1.0), 2)


# ── BL-PARSE1: números que el parser pierde o inventa (F3 + F4) ──────────────
# Especificación: docs/design/especificacion-BL-PARSE1.md. Casos sacados del
# embudo sobre la biblioteca real (2026-11-26).

from zascarr.utils.naming import parse_comic_filename  # noqa: E402


def test_otros_numeros_ignora_volumen_anio_corchetes_creditos_y_carpeta():
    """C1: la definición única de «otro número candidato» (§3)."""
    from zascarr.utils.naming import otros_numeros_candidatos

    assert otros_numeros_candidatos("Catwoman Vol 02.cbr") == []
    assert otros_numeros_candidatos("Flash v2 Tomo 3 Volume 4 Volumen 5 Vol. 6 7.cbr") == ["7"]
    assert otros_numeros_candidatos("Serie (1987) [CRG 2] por Fulano 3.cbr") == []
    assert otros_numeros_candidatos("Brumalia (First Comics) 30 USA.cbr") == ["30"]
    # El «52» de «The New 52» es parte del título: lo dice la carpeta.
    assert otros_numeros_candidatos("Catwoman The New 52!.cbr") == ["52"]
    assert otros_numeros_candidatos(
        "Catwoman The New 52!.cbr", carpeta="2011 - 2014 Catwoman The New 52! Vol 04") == []
    # Sin ceros a la izquierda al comparar con la carpeta.
    assert otros_numeros_candidatos("Serie 007.cbr", carpeta="Serie 7") == []


def test_prefijo_con_volumen_detras_es_el_numero():
    """C5 (R2): en «NN Serie Vol MM» el volumen no es «otro número»."""
    p = parse_comic_filename("05 Catwoman Vol 02.cbr")
    assert (p.series, p.issue_number, p.volume, p.edition_kind) == ("Catwoman", "5", 2, None)

    p = parse_comic_filename("72 Catwoman Vol 02 No Man_s Land.cbr")
    assert (p.issue_number, p.volume) == ("72", 2)


def test_volumen_no_se_convierte_en_numero_si_habia_prefijo():
    """C6 (F4): perder el prefijo convertía el volumen en el número (#2)."""
    p = parse_comic_filename("33 Catwoman Vol 02 Legacy.cbr")
    assert p.issue_number == "33"
    assert p.edition_kind is None


@pytest.mark.parametrize("nombre, serie, numero", [
    ("13. Nightwing #73.cbr", "Nightwing", "73"),      # prefijo con punto: orden de lectura
    ("22.1 Catwoman.cbr", "Catwoman", "22.1"),         # decimal: número del tebeo
    ("12 Monkeys.cbr", "12 Monkeys", ""),              # sin evidencia: no se inventa
    ("14 JLD #11.cbr", "JLD", "11"),                   # otro número explícito
    ("Berta in Hell Tomo 1.cbr", "Berta in Hell", "1"),  # el tomo es el identificador
])
def test_prefijos_que_no_cambian_con_bl_parse1(nombre, serie, numero):
    """C7: lo que R1–R3 no deben tocar."""
    p = parse_comic_filename(nombre)
    assert (p.series, p.issue_number) == (serie, numero)


def test_parentesis_huerfano_no_esconde_el_numero():
    """C8 (R3): «206)» con el «(» perdido no es un año entre paréntesis."""
    p = parse_comic_filename("235.- Flash v2 206) por DrMediaNoche(CRG).cbr")
    assert (p.series, p.issue_number, p.volume, p.edition_kind) == ("Flash", "206", 2, None)


@pytest.mark.parametrize("nombre, carpeta, numero", [
    ("05 Catwoman Vol 02.cbr", "1993 - 2001 Catwoman Vol 02 (Incompleto)", "5"),
    ("72 Catwoman Vol 02 No Man_s Land.cbr", "1993 - 2001 Catwoman Vol 02 (Incompleto)", "72"),
    ("14 Catwoman Vol 02 Hora Cero.cbr", "1993 - 2001 Catwoman Vol 02 (Incompleto)", "14"),
    ("01 Catwoman The New 52!.cbr", "2011 - 2014 Catwoman The New 52! Vol 04", "1"),
    ("235.- Flash v2 206) por DrMediaNoche(CRG).cbr", "Flash (1987)", "206"),
])
def test_bl_parse1_nombres_reales(nombre, carpeta, numero):
    """C14: nombres reales de la biblioteca, con su carpeta."""
    p = parse_comic_filename(nombre, carpeta=carpeta, contexto=f"Tebeos / {carpeta}")
    assert p.issue_number == numero


# ═══════════════════════════════════════════════════════════════════════════════
# BL-PARSE2 — desempatar dos ediciones por el número que existe (F1)
# ═══════════════════════════════════════════════════════════════════════════════

from zascarr.core.matcher import IssueConArchivos  # noqa: E402


def _matcher_empate(hits: list[SeriesHit], con_numero: set, issue_id=None):
    """Matcher con `hits` empatados y `series_con_numero` fijado a `con_numero`."""
    matcher = SeriesMatcher(AsyncMock())
    matcher.find_series = AsyncMock(return_value=hits)
    matcher.find_alias = AsyncMock(return_value=None)
    matcher.series_con_numero = AsyncMock(return_value=set(con_numero))
    matcher.find_issue_con_archivos = AsyncMock(return_value=(
        IssueConArchivos(issue_id or uuid4(), "single_issue", ()), False))
    return matcher


def _triage_en(carpeta: str, nombre: str = "Animal Man 05.cbz") -> TriageResult:
    return TriageResult(path=Path("Tebeos") / carpeta / nombre)


_ZINCO = SeriesHit(uuid4(), "ANIMAL MAN", 1989, 1.0)
_DC = SeriesHit(uuid4(), "Animal Man", 2011, 1.0)


class TestDesempatePorNumero:

    @pytest.mark.asyncio
    async def test_empate_lo_desempata_la_unica_serie_con_el_numero(self):
        """C1: solo una de las empatadas tiene el número: se elige, con la nota de R3."""
        iid = uuid4()
        matcher = _matcher_empate([_ZINCO, _DC], {_ZINCO.series_id}, iid)
        r = await matcher.decide(_triage_en("Animal Man - Saga de Grant Morrison (1988)"),
                                 extractor=lambda _n: ("Animal Man", "05", None))
        assert r.status is MatchStatus.DIRECT
        assert r.series_id == _ZINCO.series_id
        assert r.issue_id == iid
        assert r.notes == [
            "desempatado por el número: «ANIMAL MAN» es la única con el número «05»"]

    @pytest.mark.asyncio
    async def test_empate_con_el_numero_en_las_dos_sigue_ambiguo(self):
        """C2: las dos tienen el número: como hoy."""
        matcher = _matcher_empate([_ZINCO, _DC], {_ZINCO.series_id, _DC.series_id})
        r = await matcher.decide(_triage_en("Animal Man"),
                                 extractor=lambda _n: ("Animal Man", "2", None))
        assert r.status is MatchStatus.UNSORTED
        assert r.notes == ["empate ambiguo: ['ANIMAL MAN', 'Animal Man']"]
        assert len(r.candidates) == 2

    @pytest.mark.asyncio
    async def test_empate_sin_el_numero_en_ninguna_sigue_ambiguo(self):
        """C3: ninguna tiene el número: como hoy."""
        matcher = _matcher_empate([_ZINCO, _DC], set())
        r = await matcher.decide(_triage_en("Animal Man"),
                                 extractor=lambda _n: ("Animal Man", "99", None))
        assert r.status is MatchStatus.UNSORTED
        assert r.notes == ["empate ambiguo: ['ANIMAL MAN', 'Animal Man']"]

    @pytest.mark.asyncio
    async def test_empate_por_numero_lo_frena_el_anio_de_la_carpeta(self):
        """C4 (caso de Lemire): la carpeta dice 2012 y la única con el número es de 1989."""
        matcher = _matcher_empate([_ZINCO, _DC], {_ZINCO.series_id})
        r = await matcher.decide(_triage_en("Animal Man - Saga de Jeff Lemire (2012)"),
                                 extractor=lambda _n: ("Animal Man", "5", None))
        assert r.status is MatchStatus.UNSORTED
        assert r.series_id is None
        assert r.notes == [
            "empate ambiguo: ['ANIMAL MAN', 'Animal Man']; solo «ANIMAL MAN» tiene el número "
            "«5», pero la carpeta dice 2012 y la serie empieza en 1989"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("carpeta, inicio", [
        ("Superman Vol2 (Ed.Zinco)(1987-96)", 1987),   # rango: cuenta el primer año
        ("Superman (1986-1996)", 1987),                 # rango largo, a ±1
        ("Coleccion DC", 1987),                         # la carpeta no dice año
        ("Superman (2012)", None),                      # la serie no tiene año
    ])
    async def test_empate_por_numero_rango_de_anios_y_anio_desconocido(self, carpeta, inicio):
        """C5: un rango vale por su primer año; un año desconocido no es contradicción."""
        zinco = SeriesHit(uuid4(), "SUPERMAN EL HOMBRE DE ACERO", inicio, 1.0)
        novela = SeriesHit(uuid4(), "SUPERMAN", None, 1.0)
        matcher = _matcher_empate([zinco, novela], {zinco.series_id})
        r = await matcher.decide(_triage_en(carpeta, "Superman 12.cbr"),
                                 extractor=lambda _n: ("Superman", "12", None))
        assert r.status is MatchStatus.DIRECT
        assert r.series_id == zinco.series_id

    @pytest.mark.asyncio
    async def test_empate_la_carpeta_decide_antes_que_el_numero(self):
        """C6: si `_desempatar_por_carpeta` ya decide, no se consulta el número."""
        v1 = SeriesHit(uuid4(), "Batman Vol 1", 1940, 1.0)
        v2 = SeriesHit(uuid4(), "Batman Vol 2", 2011, 1.0)
        matcher = _matcher_empate([v1, v2], {v2.series_id})
        r = await matcher.decide(_triage_en("Batman Vol 1", "Batman 12.cbz"),
                                 extractor=lambda _n: ("Batman", "12", None))
        assert r.series_id == v1.series_id
        matcher.series_con_numero.assert_not_awaited()


class TestTituloTrasElTomo:
    """BL-PARSE4 (F5): el título o la autoría tras un tomo no se pega a la serie.

    Ver `docs/design/especificacion-BL-PARSE4.md`. Con el número sacado de un marcador de tomo o
    recopilación y un ` - ` detrás de ese marcador, lo que sigue no entra en la serie ni en la
    alternativa, y no cambia ninguna señal de identidad."""

    @staticmethod
    def _parse(nombre: str, carpeta: str):
        return parse_comic_filename(nombre, carpeta=carpeta, contexto=f"Comics / {carpeta}")

    @pytest.mark.parametrize("nombre, carpeta, serie, numero, volumen, subtitulo", [
        # C1: separador de puntos y autoría con «&».
        ("Serie..Tomo.2.-.Autora.&.Autor.[grupo].cbr", "Serie (2015)", "Serie", "2", 2,
         "Autora & Autor"),
        # C2: título del tomo detrás de TOMO NN.
        ("Serie TOMO 08 - Título del tomo (x) [Digital].cbr", "Serie (2004)", "Serie", "8", 8,
         "Título del tomo"),
        # C3: Vol.N como número; el volumen se conserva.
        ("Serie Vol.1 - Autora Nombre [x].cbr", "Serie", "Serie", "1", 1, "Autora Nombre"),
        # C4: «Integral» se queda en el título, como hoy.
        ("Serie. Integral 01 - Autor & Autor [x].cbr", "Serie", "Serie Integral", "1", None,
         "Autor & Autor"),
    ])
    def test_titulo_tras_el_tomo_no_entra_en_la_serie(
            self, nombre, carpeta, serie, numero, volumen, subtitulo):
        r = self._parse(nombre, carpeta)
        assert r.series == serie
        assert r.issue_number == numero
        assert r.volume == volumen
        assert subtitulo not in (r.series_alternativa or "")
        assert r.subtitulo == subtitulo

    @pytest.mark.parametrize("nombre, carpeta, serie", [
        # C5: el número va detrás del guion y sin marcador: la línea es parte de la serie.
        ("Forever Evil - Rogues Rebellion 01.cbr", "Forever Evil Vol. 1",
         "Forever Evil Rogues Rebellion"),
        # C6
        ("Batman - Odyssey 03.cbr", "Batman - Odyssey", "Batman Odyssey"),
    ])
    def test_numero_sin_marcador_de_tomo_conserva_la_linea(self, nombre, carpeta, serie):
        assert self._parse(nombre, carpeta).series == serie

    def test_prefijo_de_orden_no_activa_la_regla(self):
        """C7: un prefijo de orden al principio no es un marcador de tomo: todo como hoy."""
        r = self._parse("00 - Evento - Prólogo #0.cbz", "Evento")
        assert (r.series, r.issue_number, r.series_alternativa) == (
            "Evento Prólogo", "0", "Evento Prólogo")

    def test_guion_de_la_serie_delante_del_tomo_se_conserva(self):
        """C8: el primer guion es del nombre de la serie; el que sigue al tomo, no."""
        r = self._parse("Serie - Subserie TOMO 08 - Título del tomo.cbr", "Serie")
        assert r.series == "Serie Subserie"
        assert r.issue_number == "8"
        assert "Título del tomo" not in (r.series_alternativa or "")

    @pytest.mark.parametrize("nombre, carpeta, esperado", [
        ("Batman Vol. 2 #01 - Título del número.cbr", "Batman Vol. 2", ("Batman", "1", 2)),
        ("Batman Vol. 2 #01 - Título del número.cbr", "Batman", ("Batman", "1", 2)),
        # Volumen detrás del número: el número sigue siendo el de delante.
        ("Serie 01 Vol3 [x].cbr", "Serie", ("Serie", "1", 3)),
    ])
    def test_volumen_de_la_serie_se_conserva(self, nombre, carpeta, esperado):
        """C9: el número no sale del marcador: R1 no se activa y el volumen sigue ahí."""
        r = self._parse(nombre, carpeta)
        assert (r.series, r.issue_number, r.volume) == esperado

"""
tests/test_importer.py

Suite del ImportReport (B1/B3): informe legible de cada ciclo de
Importer.scan_and_import() — quién se importó, quién se descartó por
duplicado y de qué, quién quedó sin clasificar y por qué.
"""
from __future__ import annotations

import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from zascarr.core import importer_triage
from zascarr.core.matcher import MatchResult, MatchStatus, SeriesHit
from zascarr.models import ComicTradition, File, ImportRun, Series
from zascarr.services.importer import (
    Importer,
    ImportReport,
    _triage_and_match,
    build_library_path,
    serialize_candidates,
)


def make_cbz(path: Path) -> None:
    """CBZ mínimo pero válido (zip vacío): suficiente para que triage()
    lo hashee y lo abra sin marcarlo como ilegible."""
    with zipfile.ZipFile(path, "w"):
        pass


class TestSerializeCandidates:
    """B12: candidatos de MatchResult a JSON plano para metadata_, la
    bandeja de Pendientes los lee para sugerir "¿es esta serie?"."""

    def test_ordena_por_score_descendente(self):
        peor = SeriesHit(series_id=uuid4(), title="Thorgal", start_year=None, score=0.42)
        mejor = SeriesHit(series_id=uuid4(), title="La Patrulla-X", start_year=1985, score=0.62)

        resultado = serialize_candidates([peor, mejor])

        assert [c["title"] for c in resultado] == ["La Patrulla-X", "Thorgal"]

    def test_serializa_campos_esperados(self):
        sid = uuid4()
        hit = SeriesHit(series_id=sid, title="Batman", start_year=2011, score=0.62)

        resultado = serialize_candidates([hit])

        assert resultado == [{
            "series_id": str(sid), "title": "Batman", "start_year": 2011, "score": 0.62,
        }]

    def test_lista_vacia(self):
        assert serialize_candidates([]) == []


class TestImportReport:

    def test_contadores_derivados_de_las_listas(self):
        report = ImportReport(started_at=datetime.now(timezone.utc))
        report.imported.append("a")
        report.duplicates.extend(["b", "c"])
        report.unsorted.append("d")
        report.errors.extend(["e", "f", "g"])
        report.disappeared.extend(["h", "i"])

        assert report.imported_count == 1
        assert report.duplicate_count == 2
        assert report.unsorted_count == 1
        assert report.error_count == 3
        assert report.disappeared_count == 2


class FakeDedupeSession:
    """La primera consulta (SELECT File...) devuelve el archivo existente
    que dispara el duplicado. No debe llegar a consultarse nada más: el
    método retorna antes de tocar el matcher."""

    def __init__(self, existing_file):
        self._existing = existing_file
        self.queries = 0

    async def execute(self, _statement):
        self.queries += 1
        result = MagicMock()
        # La consulta de dedupe ahora devuelve una LISTA de coincidencias
        # (`scalars().all()`), no un único `scalar_one_or_none()`.
        result.scalars.return_value.all.return_value = (
            [] if self._existing is None else [self._existing])
        return result


class TestFormatoEsperadoAlMatcher:
    """B15: el importer deriva el formato esperado del marcador de edición del
    nombre y se lo pasa al matcher — sin eso, el camino automático no podría
    distinguir una grapa #12 de un Omnigold 12 con el mismo número."""

    @pytest.mark.asyncio
    async def test_omnigold_se_traduce_a_omnibus(self, tmp_path, monkeypatch):
        capturado: dict = {}

        async def decide_falso(self, triage, extractor=None, formato_esperado=None,
                               annual=False):
            capturado["formato"] = formato_esperado
            capturado["annual"] = annual
            capturado["extraido"] = extractor(triage.path.name) if extractor else None
            return MatchResult(MatchStatus.UNSORTED, notes=[])

        monkeypatch.setattr("zascarr.core.matcher.SeriesMatcher.decide", decide_falso)

        src = tmp_path / "la patrulla x omnigold 12.cbz"
        make_cbz(src)
        resultado = await _triage_and_match(FakeDedupeSession(None), src)

        assert capturado["formato"] == "omnibus"          # OMNIBUS.value
        assert capturado["annual"] is False
        assert capturado["extraido"][1] == "12"           # el número sigue saliendo
        assert resultado.edition_kind == "omnigold"

    @pytest.mark.asyncio
    async def test_sin_marcador_no_hay_evidencia_de_formato(self, tmp_path, monkeypatch):
        """Sin marcador el importer pasa `None`, NO `single_issue`: no es que el
        archivo sea una grapa demostrada, es que no hay evidencia del formato —
        y el matcher entonces solo enlaza si no hay nada que desambiguar."""
        capturado: dict = {}

        async def decide_falso(self, triage, extractor=None, formato_esperado=None,
                               annual=False):
            capturado["formato"] = formato_esperado
            capturado["annual"] = annual
            return MatchResult(MatchStatus.UNSORTED, notes=[])

        monkeypatch.setattr("zascarr.core.matcher.SeriesMatcher.decide", decide_falso)

        src = tmp_path / "Batman 001.cbz"
        make_cbz(src)
        resultado = await _triage_and_match(FakeDedupeSession(None), src)

        assert capturado["formato"] is None
        assert capturado["annual"] is False
        assert resultado.edition_kind is None

    @pytest.mark.asyncio
    async def test_anual_llega_al_matcher_con_la_marca_y_con_annual_en_el_titulo(
            self, tmp_path, monkeypatch):
        """El importer no puede perder la marca: si el matcher no sabe que es
        anual, vuelve a enlazarlo con el nº 1 de la madre."""
        capturado: dict = {}

        async def decide_falso(self, triage, extractor=None, formato_esperado=None,
                               annual=False):
            capturado["annual"] = annual
            capturado["extraido"] = extractor(triage.path.name) if extractor else None
            return MatchResult(MatchStatus.UNSORTED, notes=[])

        monkeypatch.setattr("zascarr.core.matcher.SeriesMatcher.decide", decide_falso)

        src = tmp_path / "Batman Annual 01 (2012).cbz"
        make_cbz(src)
        await _triage_and_match(FakeDedupeSession(None), src)

        assert capturado["annual"] is True
        assert capturado["extraido"][0] == "Batman Annual"
        assert capturado["extraido"][1] == "1"


class TestImportFileDuplicado:

    @pytest.mark.asyncio
    async def test_duplicado_no_se_mueve_y_queda_en_el_informe(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "zascarr.services.importer.get_settings",
            lambda: MagicMock(
                library_path=tmp_path / "library",
                transmission_download_dir=str(tmp_path / "downloads"),
                amule_incoming_dir=str(tmp_path / "amule"),
                downloads_path=tmp_path / "downloads",
            ),
        )
        src = tmp_path / "Batman 001.cbz"
        make_cbz(src)

        # La copia ya registrada EXISTE en la biblioteca: un duplicado real. (Antes bastaba una ruta ficticia porque
        # «presente» era «no marcada como desaparecida»; ahora una ruta que no existe es una referencia obsoleta.)
        copia = tmp_path / "library" / "Batman #001.cbz"
        copia.parent.mkdir()
        make_cbz(copia)
        existing = File(id=uuid4(), file_name="Batman #001.cbz", file_path=str(copia))
        session = FakeDedupeSession(existing)
        importer = Importer(session)
        report = ImportReport(started_at=datetime.now(timezone.utc))

        await importer._import_file(src, report)

        assert report.duplicates == [
            "Batman 001.cbz — duplicado de Batman #001.cbz, descartado"
        ]
        assert report.imported == []
        assert src.exists()          # nunca se movió
        assert session.queries == 1  # nunca llegó a consultar el matcher


class TestImportFileIlegible:
    """#332 (residual 1 de #329): si se puede `stat` pero no leer, no se mueve ni se crea fila."""

    @pytest.mark.asyncio
    async def test_archivo_ilegible_no_se_mueve_y_se_informa_con_causa(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "zascarr.services.importer.get_settings",
            lambda: MagicMock(
                library_path=tmp_path / "library",
                transmission_download_dir=str(tmp_path / "downloads"),
                amule_incoming_dir=str(tmp_path / "amule"),
                downloads_path=tmp_path / "downloads",
            ),
        )
        src = tmp_path / "Batman 001.cbz"
        make_cbz(src)
        real = importer_triage.sha256_streaming

        def se_cae(ruta):
            if Path(ruta) == src:
                raise OSError(5, "Input/output error")
            return real(ruta)

        monkeypatch.setattr(importer_triage, "sha256_streaming", se_cae)
        importer = Importer(FakeDedupeSession(None))
        report = ImportReport(started_at=datetime.now(timezone.utc))

        await importer._import_file(src, report)

        assert report.errors == ["Batman 001.cbz: no se pudo leer (OSError: Input/output error)"]
        assert report.imported == [] and report.unsorted == []
        assert src.exists()                  # no se movió
        assert importer._db.queries == 0     # no llegó a consultar dedupe ni matcher


class TestScanDedupePorInodo:
    """Bug real: HOST_DOWNLOADS_DIR y HOST_AMULE_INCOMING_DIR pueden apuntar
    al mismo disco (caso normal cuando el usuario da una sola carpeta de
    descargas — ver bootstrap.sh), y entonces el contenedor monta ese mismo
    disco dos veces, en /media/downloads Y /media/incoming. El mismo archivo
    aparece con dos rutas DISTINTAS (sin symlink de por medio, como en un
    bind-mount de verdad) — deduplicar por ruta resuelta no lo detecta;
    hace falta el inodo."""

    @pytest.mark.asyncio
    async def test_mismo_inodo_en_dos_rutas_se_escanea_una_sola_vez(self, tmp_path, monkeypatch):
        descargas = tmp_path / "downloads"
        incoming = tmp_path / "amule"
        descargas.mkdir()
        incoming.mkdir()

        original = descargas / "Batman 001.cbz"
        make_cbz(original)
        # Hard link, no symlink: mismo inodo bajo dos rutas independientes,
        # igual que dos bind-mounts del mismo disco host.
        os.link(original, incoming / "Batman 001.cbz")

        monkeypatch.setattr(
            "zascarr.services.importer.get_settings",
            lambda: MagicMock(
                library_path=tmp_path / "library",
                transmission_download_dir=str(descargas),
                amule_incoming_dir=str(incoming),
                downloads_path=descargas,
            ),
        )

        importer = Importer(AsyncMock())

        vistos = []
        async def fake_import_file(path, rep, pista=None):
            vistos.append(path)
        importer._import_file = fake_import_file

        report = await importer.scan_and_import()

        assert len(vistos) == 1
        assert report.files_scanned == 1


class TestScanPasaLaPistaDeCohorte:
    """Integración con core/cohort.py: scan_and_import calcula las
    pistas UNA VEZ sobre la foto fija del ciclo y se las pasa a
    _import_file — ver test_cohort.py para la lógica de detección en
    sí, aislada del filesystem."""

    @pytest.mark.asyncio
    async def test_pista_calculada_y_pasada_al_archivo_correcto(self, tmp_path, monkeypatch):
        descargas = tmp_path / "downloads"
        descargas.mkdir()
        for n in (42, 65, 74):
            make_cbz(descargas / f"{n} Brumalia (First Comics) USA.cbr")
        make_cbz(descargas / "100 Balas - Integral 02.cbz")  # prefijo constante: sin pista

        monkeypatch.setattr(
            "zascarr.services.importer.get_settings",
            lambda: MagicMock(
                library_path=tmp_path / "library",
                transmission_download_dir=str(descargas),
                amule_incoming_dir=str(tmp_path / "no-existe"),
                downloads_path=tmp_path / "no-existe-tampoco",
            ),
        )

        importer = Importer(AsyncMock())
        recibidas: dict[str, object] = {}

        async def fake_import_file(path, rep, pista=None):
            recibidas[path.name] = pista
        importer._import_file = fake_import_file

        await importer.scan_and_import()

        assert recibidas["42 Brumalia (First Comics) USA.cbr"] is not None
        assert recibidas["65 Brumalia (First Comics) USA.cbr"].prefijo == "65"
        assert recibidas["100 Balas - Integral 02.cbz"] is None


class TestPersistRun:

    @pytest.mark.asyncio
    async def test_mapea_reporte_a_import_run(self):
        report = ImportReport(
            started_at=datetime(2026, 9, 21, 3, 0, tzinfo=timezone.utc),
            finished_at=datetime(2026, 9, 21, 3, 5, tzinfo=timezone.utc),
            files_scanned=3,
        )
        report.imported.append("Batman 001.cbz → Comics/Batman (2011)/Batman #001.cbz")
        report.duplicates.append("Batman 001 copy.cbz — duplicado de Batman #001.cbz, descartado")

        added = []
        session = MagicMock()
        session.add = lambda obj: added.append(obj)
        session.flush = AsyncMock()

        importer = Importer.__new__(Importer)  # evita __init__ (get_settings)
        importer._db = session

        await importer._persist_run(report)

        assert len(added) == 1
        run = added[0]
        assert isinstance(run, ImportRun)
        assert run.files_scanned == 3
        assert run.imported_count == 1
        assert run.duplicate_count == 1
        assert run.unsorted_count == 0
        assert run.error_count == 0
        assert run.disappeared_count == 0
        assert run.details["imported"] == report.imported
        assert run.details["duplicates"] == report.duplicates
        assert run.details["disappeared"] == []
        assert run.details["reappeared"] == []
        session.flush.assert_awaited_once()


class FakeSessionArchivos:
    """Devuelve la lista de File ya construida a mano — mismo patrón que FakeDedupeSession. Atiende
    el `SELECT File` de la comprobación y, desde #231, el `COUNT(*)` con el que se guarda cuántos
    archivos había cuando la raíz no era accesible (`scalar_one`)."""

    def __init__(self, files):
        self._files = files
        self.flush = AsyncMock()
        self.commit = AsyncMock()
        self.rollback = AsyncMock()
        self.consultada = False
        self.consultas = 0

    async def execute(self, _statement):
        self.consultada = True
        self.consultas += 1
        result = MagicMock()
        result.scalars.return_value.all.return_value = self._files
        result.scalar_one.return_value = len(self._files)
        return result


class TestDetectarDesaparecidos:
    """B7: un tebeo borrado a mano del disco deja de contar como "lo
    tienes" — Importer._detectar_desaparecidos(), aislado del resto del
    ciclo de scan (ver TestScanPasaLaPistaDeCohorte para la integración
    con scan_and_import)."""

    @pytest.mark.asyncio
    async def test_marca_desaparecido_un_fichero_borrado_del_disco(self, tmp_path):
        library = tmp_path / "library"
        library.mkdir()
        existe = library / "Batman 001.cbz"
        make_cbz(existe)
        borrado = library / "Batman 002.cbz"  # nunca se crea: simula un borrado a mano

        f_existe = File(id=uuid4(), file_path=str(existe), file_name=existe.name, file_format="cbz", is_missing=False)
        f_borrado = File(id=uuid4(), file_path=str(borrado), file_name=borrado.name, file_format="cbz")

        importer = Importer.__new__(Importer)
        importer._db = FakeSessionArchivos([f_existe, f_borrado])
        importer._library = library

        desaparecidos, reaparecidos = await importer._detectar_desaparecidos()

        assert desaparecidos == [borrado.name]
        assert reaparecidos == []
        assert f_borrado.is_missing is True
        assert f_borrado.missing_since is not None
        assert f_existe.is_missing is False

    @pytest.mark.asyncio
    async def test_revierte_si_el_fichero_reaparece(self, tmp_path):
        """Disco de red que estuvo desmontado, restaurado desde una
        papelera, etc. — el File nunca se borró, solo se había marcado."""
        library = tmp_path / "library"
        library.mkdir()
        ruta = library / "Batman 001.cbz"
        make_cbz(ruta)

        f = File(id=uuid4(), file_path=str(ruta), file_name=ruta.name, file_format="cbz",
                is_missing=True, missing_since=datetime.now(timezone.utc))

        importer = Importer.__new__(Importer)
        importer._db = FakeSessionArchivos([f])
        importer._library = library

        desaparecidos, reaparecidos = await importer._detectar_desaparecidos()

        assert desaparecidos == []
        assert reaparecidos == [ruta.name]
        assert f.is_missing is False
        assert f.missing_since is None

    @pytest.mark.asyncio
    async def test_ya_marcado_no_se_repite_en_el_informe(self, tmp_path):
        """Un fichero que sigue ausente en el segundo ciclo no debe
        volver a aparecer en `disappeared` — ya se avisó la primera vez."""
        library = tmp_path / "library"
        library.mkdir()
        # Otro tebeo SÍ presente — la biblioteca no está vacía, solo falta
        # el borrado; sin esto el guardarraíl de "punto de montaje vacío"
        # (más abajo) taparía la lógica real que este test quiere probar.
        make_cbz(library / "Otro 001.cbz")
        borrado = library / "Batman 001.cbz"

        f_otro = File(id=uuid4(), file_path=str(library / "Otro 001.cbz"), file_name="Otro 001.cbz",
                     file_format="cbz", is_missing=False)
        f = File(id=uuid4(), file_path=str(borrado), file_name=borrado.name, file_format="cbz",
                is_missing=True, missing_since=datetime.now(timezone.utc))

        importer = Importer.__new__(Importer)
        importer._db = FakeSessionArchivos([f_otro, f])
        importer._library = library

        desaparecidos, reaparecidos = await importer._detectar_desaparecidos()

        assert desaparecidos == []
        assert reaparecidos == []
        assert f.is_missing is True  # sigue marcado, pero no se repite el aviso

    @pytest.mark.asyncio
    async def test_biblioteca_inaccesible_no_marca_nada(self, tmp_path):
        """Guardarraíl: un disco de red desmontado no debe confundirse
        con "he perdido toda la colección" — se omite la detección
        entera ese ciclo en vez de marcar cientos de falsos positivos."""
        library = tmp_path / "no-existe"  # nunca se crea
        f = File(id=uuid4(), file_path=str(library / "Batman.cbz"), file_name="Batman.cbz", file_format="cbz", is_missing=False)

        importer = Importer.__new__(Importer)
        session = FakeSessionArchivos([f])
        importer._db = session
        importer._library = library

        desaparecidos, reaparecidos = await importer._detectar_desaparecidos()

        assert desaparecidos == []
        assert reaparecidos == []
        assert f.is_missing is False
        # #231: ya no se lee ningún File (solo se cuenta cuántos hay para dejarlo en el informe)
        assert session.consultas == 1

    @pytest.mark.asyncio
    async def test_punto_de_montaje_vacio_no_marca_nada(self, tmp_path):
        """Guardarraíl (revisión de PR, 2026-09-26): un disco desmontado a
        menudo deja atrás el propio directorio de montaje — existe, es un
        directorio, pero está vacío. exists()/is_dir() no lo distingue de
        una biblioteca real; comprobar contenido, sí."""
        library = tmp_path / "library"
        library.mkdir()  # existe y es un directorio... pero vacío de verdad
        f = File(id=uuid4(), file_path=str(library / "Batman.cbz"), file_name="Batman.cbz",
                file_format="cbz", is_missing=False)

        importer = Importer.__new__(Importer)
        importer._db = FakeSessionArchivos([f])
        importer._library = library

        desaparecidos, reaparecidos = await importer._detectar_desaparecidos()

        assert desaparecidos == []
        assert reaparecidos == []
        assert f.is_missing is False  # sin tocar, no se dio por perdido

    @pytest.mark.asyncio
    async def test_desaparicion_masiva_anomala_no_marca_nada(self, tmp_path):
        """Guardarraíl (revisión de PR, 2026-09-26): con la carpeta
        accesible y no vacía, que la MAYORÍA de rutas desaparezcan de
        golpe en un solo ciclo es más probable un fallo de montaje
        parcial que un vaciado real a mano — se aborta sin marcar nada."""
        library = tmp_path / "library"
        library.mkdir()
        # Un único fichero real y accesible, para que la biblioteca no
        # cuente como "vacía" (guardarraíl anterior) — el resto son
        # rutas que nunca se crearon, simulando el fallo de montaje.
        make_cbz(library / "Superviviente 001.cbz")
        files = [
            File(id=uuid4(), file_path=str(library / "Superviviente 001.cbz"),
                 file_name="Superviviente 001.cbz", file_format="cbz", is_missing=False),
        ] + [
            File(id=uuid4(), file_path=str(library / f"Batman {n:03d}.cbz"),
                 file_name=f"Batman {n:03d}.cbz", file_format="cbz", is_missing=False)
            for n in range(12)
        ]

        importer = Importer.__new__(Importer)
        importer._db = FakeSessionArchivos(files)
        importer._library = library

        desaparecidos, reaparecidos = await importer._detectar_desaparecidos()

        assert desaparecidos == []
        assert reaparecidos == []
        assert all(f.is_missing is False for f in files)  # nada tocado

    @pytest.mark.asyncio
    async def test_desaparicion_por_debajo_del_umbral_si_se_marca(self, tmp_path):
        """El guardarraíl de desaparición masiva no debe tapar el caso
        normal: unos pocos tebeos borrados a mano en una biblioteca
        grande siguen marcándose como siempre."""
        library = tmp_path / "library"
        library.mkdir()
        presentes = []
        for n in range(18):
            ruta = library / f"Presente {n:03d}.cbz"
            make_cbz(ruta)
            presentes.append(File(id=uuid4(), file_path=str(ruta), file_name=ruta.name,
                                   file_format="cbz", is_missing=False))
        borrado = File(id=uuid4(), file_path=str(library / "Borrado.cbz"), file_name="Borrado.cbz",
                       file_format="cbz", is_missing=False)

        importer = Importer.__new__(Importer)
        importer._db = FakeSessionArchivos([*presentes, borrado])
        importer._library = library

        desaparecidos, reaparecidos = await importer._detectar_desaparecidos()

        assert desaparecidos == ["Borrado.cbz"]
        assert borrado.is_missing is True


class TestBuildLibraryPathSanitizado:
    """A3: un título con "/" o ".." no puede escapar de la biblioteca."""

    def test_titulo_con_barra_queda_dentro_de_la_biblioteca(self, tmp_path):
        library = tmp_path / "library"
        series = Series(
            id=uuid4(), title="Batman/Superman",
            tradition=ComicTradition.AMERICAN, start_year=2011,
        )

        dest = build_library_path(library, series, "1", ".cbz")

        assert dest.is_relative_to(library)
        assert dest.name == "Batman Superman #001.cbz"
        assert "Batman Superman (2011)" in str(dest)

    def test_titulo_punto_punto_no_escapa(self, tmp_path):
        library = tmp_path / "library"
        series = Series(id=uuid4(), title="..", tradition=ComicTradition.OTHER)

        dest = build_library_path(library, series, None, ".cbz")

        assert dest.is_relative_to(library)

    def test_numero_con_barra_no_crea_subcarpeta(self, tmp_path):
        library = tmp_path / "library"
        series = Series(id=uuid4(), title="Batman", tradition=ComicTradition.AMERICAN)

        dest = build_library_path(library, series, "1/2", ".cbz")

        assert dest.is_relative_to(library)
        assert "/" not in dest.name  # "1/2" ya no es un separador de ruta


class TestBLParse1EnElImporter:
    """BL-PARSE1: el importer pasa la carpeta a la cohorte (R1) y marca los
    especiales para el matcher (R4)."""

    @pytest.mark.asyncio
    async def test_triage_and_match_pasa_la_carpeta_a_la_cohorte(self, tmp_path, monkeypatch):
        """C10: el «52» de la carpeta es título; sin la carpeta, la cohorte
        quitaría el «01», que es el único número de la grapa."""
        from zascarr.core.cohort import PistaDeCohorte

        capturado: dict = {}

        async def decide_falso(self, triage, extractor=None, formato_esperado=None,
                               annual=False, **_kwargs):
            capturado["extraido"] = extractor(triage.path.name) if extractor else None
            return MatchResult(MatchStatus.UNSORTED, notes=[])

        monkeypatch.setattr("zascarr.core.matcher.SeriesMatcher.decide", decide_falso)

        carpeta = tmp_path / "2011 - 2014 Catwoman The New 52! Vol 04"
        carpeta.mkdir()
        src = carpeta / "01 Catwoman The New 52!.cbz"
        make_cbz(src)
        pista = PistaDeCohorte(prefijo="01", cohorte="x", evidencia=3, explicacion="x")
        await _triage_and_match(FakeDedupeSession(None), src, pista)

        assert capturado["extraido"] is not None
        assert capturado["extraido"][1] == "1"

    @pytest.mark.asyncio
    async def test_triage_and_match_marca_los_especiales(self, tmp_path, monkeypatch):
        """C13: sin la marca, el matcher buscaría la grapa #2."""
        capturado: dict = {}

        async def decide_falso(self, triage, extractor=None, formato_esperado=None,
                               annual=False, **kwargs):
            capturado.update(kwargs)
            return MatchResult(MatchStatus.UNSORTED, notes=[])

        monkeypatch.setattr("zascarr.core.matcher.SeriesMatcher.decide", decide_falso)

        src = tmp_path / "Superman Vol2 Especial 2 [SC][CRG].cbz"
        make_cbz(src)
        await _triage_and_match(FakeDedupeSession(None), src)
        assert capturado.get("especial") is True

        capturado.clear()
        grapa = tmp_path / "Superman Vol2 002.cbz"
        make_cbz(grapa)
        await _triage_and_match(FakeDedupeSession(None), grapa)
        assert not capturado.get("especial", False)

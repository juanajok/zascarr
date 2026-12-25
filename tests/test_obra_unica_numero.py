"""BL-ASIG1 §1: lo que se ve al organizar un número en un tomo único (sin base de datos)."""
from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from tests.test_pendientes import FakeExecResult, FakeSession, use_fake_session
from zascarr.models import ComicTradition, File, FileFormat, Series, SeriesKind
from zascarr.services.asignacion import Resultado

TEXTO_409 = ("Esta serie está marcada como tomo único y no lleva números. No se ha tocado nada: "
             "pulsa «Ver antes de organizar» para decidir.")


def _archivo(tmp_path) -> File:
    ruta = tmp_path / "x 12.cbz"
    ruta.write_bytes(b"contenido")
    return File(id=uuid4(), file_path=str(ruta), file_name="x 12.cbz", file_format=FileFormat.CBZ,
                metadata_={"match_status": "unsorted"})


def test_la_previa_normal_no_cambia(tmp_path, monkeypatch):
    file = _archivo(tmp_path)
    serie = Series(id=uuid4(), title="Batman", tradition=ComicTradition.AMERICAN, start_year=2011,
                   kind=SeriesKind.REGULAR)
    sesion = FakeSession(get_map={(File, file.id): file, (Series, serie.id): serie},
                         exec_queue=[FakeExecResult([]), FakeExecResult([])])
    monkeypatch.setattr("zascarr.web.pendientes.get_settings",
                        lambda: SimpleNamespace(library_path=tmp_path / "library"))
    with use_fake_session(sesion) as client:
        r = client.get(f"/ui/pendientes/{file.id}/asignar/previa",
                       params={"series_id": str(serie.id), "issue_number": "12"})
    assert "Confirmar y organizar" in r.text
    assert "tomo único" not in r.text and "serie_normal" not in r.text


def test_el_409_de_tomo_unico_conserva_la_tarjeta_y_dice_que_hacer(tmp_path, monkeypatch):
    file = _archivo(tmp_path)
    recibido = {}

    class Servicio:
        async def asignar(self, *args, **kwargs):
            recibido.update(kwargs)
            return Resultado("obra_unica")

    monkeypatch.setattr("zascarr.web.pendientes.servicio_por_defecto", Servicio)

    async def tarjeta(_db, archivo, _abrir):
        return SimpleNamespace(file=archivo, detected="x", formato="CBZ", numero_recuperado=False,
                               motivo="", propuesta="buscar", suggestion=None, clave_carpeta="",
                               puede_vincular=False, abrir=True)
    monkeypatch.setattr("zascarr.web.pendientes._card_sola", tarjeta)
    with use_fake_session(FakeSession(get_map={(File, file.id): file})) as client:
        r = client.post(f"/ui/pendientes/{file.id}/asignar", headers={"HX-Request": "true"},
                        data={"series_id": str(uuid4()), "issue_number": "12"})
    assert r.status_code == 409
    assert f'id="card-{file.id}"' in r.text and TEXTO_409 in r.text
    assert recibido == {"serie_normal": False}

"""B6: update.sh anota fases best-effort con el intento de la invocación."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FASE = RAIZ / "scripts" / "_fase.sh"
UPDATE = RAIZ / "scripts" / "update.sh"


def test_update_anota_las_fases_en_orden() -> None:
    texto = UPDATE.read_text(encoding="utf-8")
    assert "source \"$(cd \"$(dirname \"${BASH_SOURCE[0]}\")\" && pwd)/_fase.sh\"" in texto
    posiciones = [texto.index(f"anotar_fase {fase}") for fase in (
        "preparacion", "copia", "git", "build", "migracion", "arranque",
    )]
    assert posiciones == sorted(posiciones)


def test_fase_usa_la_marca_y_no_aborta_si_falta_programa(tmp_path) -> None:
    programa = tmp_path / "estado"
    programa.write_text("#!/bin/bash\nprintf '%s\\n' \"$*\" > \"$SALIDA\"\n", encoding="utf-8")
    programa.chmod(0o755)
    salida = tmp_path / "salida"
    entorno = os.environ.copy()
    entorno.update({
        "ZASCARR_ACTUALIZAR_UNIDAD": "1",
        "ZASCARR_ACTUALIZAR_INTENTO": str(tmp_path / "inv-abc"),
        "ZASCARR_OPS_DIR": str(tmp_path / "ops"),
        "ZASCARR_ESTADO_PROGRAMA": str(programa),
        "SALIDA": str(salida),
    })
    subprocess.run(
        ["bash", "-c", "source \"$1\"; anotar_fase git", "_", str(FASE)],
        env=entorno, check=True, timeout=10,
    )
    assert salida.read_text(encoding="utf-8").strip().endswith(
        f"--fase git --intento {tmp_path / 'inv-abc'}"
    )


def test_fase_pasa_los_sha_cuando_se_indican(tmp_path) -> None:
    programa = tmp_path / "estado"
    programa.write_text("#!/bin/bash\nprintf '%s\n' \"$*\" > \"$SALIDA\"\n", encoding="utf-8")
    programa.chmod(0o755)
    salida = tmp_path / "salida"
    entorno = os.environ.copy()
    entorno.update({
        "ZASCARR_ACTUALIZAR_UNIDAD": "1",
        "ZASCARR_ACTUALIZAR_INTENTO": str(tmp_path / "inv-abc"),
        "ZASCARR_OPS_DIR": str(tmp_path / "ops"),
        "ZASCARR_ESTADO_PROGRAMA": str(programa),
        "SALIDA": str(salida),
    })
    subprocess.run(
        ["bash", "-c", "source \"$1\"; anotar_fase git aaaa bbbb", "_", str(FASE)],
        env=entorno, check=True, timeout=10,
    )
    texto = salida.read_text(encoding="utf-8")
    assert "--sha-destino aaaa" in texto and "--sha-actual bbbb" in texto


def test_fase_fuera_de_la_unidad_no_ejecuta(tmp_path) -> None:
    programa = tmp_path / "estado"
    programa.write_text("#!/bin/bash\nexit 99\n", encoding="utf-8")
    programa.chmod(0o755)
    entorno = os.environ.copy()
    entorno.update({
        "ZASCARR_ACTUALIZAR_UNIDAD": "0",
        "ZASCARR_ACTUALIZAR_INTENTO": str(tmp_path / "inv-abc"),
        "ZASCARR_ESTADO_PROGRAMA": str(programa),
    })
    subprocess.run(
        ["bash", "-c", "source \"$1\"; anotar_fase git", "_", str(FASE)],
        env=entorno, check=True, timeout=10,
    )

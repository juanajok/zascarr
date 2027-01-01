# ruff: noqa: E501
"""`scripts/ci_postgres.py`: el job de Postgres de la CI no puede quedar verde sin haber probado nada."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "ci_postgres", Path(__file__).resolve().parents[1] / "scripts" / "ci_postgres.py")
ci = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ci)


def informe(tmp_path, **cuentas) -> str:
    c = {"tests": 159, "failures": 0, "errors": 0, "skipped": 0, **cuentas}
    ruta = tmp_path / "pg.xml"
    ruta.write_text(
        '<?xml version="1.0"?><testsuites><testsuite name="pytest" '
        + " ".join(f'{k}="{v}"' for k, v in c.items()) + "/></testsuites>")
    return str(ruta)


class TestInforme:

    def test_una_ejecucion_real_se_acredita(self, tmp_path):
        assert ci.comprobar_informe(informe(tmp_path)) == []

    def test_todo_saltado_no_se_acredita(self, tmp_path):
        """El caso que motiva el script: sin TEST_DATABASE_URL, pytest «pasa» saltándolo todo."""
        motivos = ci.comprobar_informe(informe(tmp_path, tests=159, skipped=159))
        assert any("saltadas" in m for m in motivos)

    def test_una_sola_saltada_basta_para_no_acreditar(self, tmp_path):
        assert ci.comprobar_informe(informe(tmp_path, skipped=1))

    def test_pocas_pruebas_no_se_acreditan(self, tmp_path):
        assert any("mínimo" in m for m in ci.comprobar_informe(informe(tmp_path, tests=3)))

    @pytest.mark.parametrize("clave", ["failures", "errors"])
    def test_fallos_y_errores_no_se_acreditan(self, tmp_path, clave):
        assert ci.comprobar_informe(informe(tmp_path, **{clave: 1}))

    def test_informe_sin_pruebas(self, tmp_path):
        assert ci.comprobar_informe(informe(tmp_path, tests=0))

    def test_suma_varias_suites(self, tmp_path):
        ruta = tmp_path / "x.xml"
        ruta.write_text('<testsuites><testsuite tests="100" skipped="0" failures="0" errors="0"/>'
                        '<testsuite tests="60" skipped="2" failures="0" errors="0"/></testsuites>')
        assert ci.contar(str(ruta)) == {"tests": 160, "failures": 0, "errors": 0, "skipped": 2}


class TestEsperar:

    def test_sin_la_variable_falla_con_un_motivo(self, monkeypatch, capsys):
        monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
        assert ci.main(["esperar"]) == 2
        assert "sin ella las pruebas de Postgres se saltan" in capsys.readouterr().err

    def test_un_servidor_que_no_contesta_falla(self, monkeypatch, capsys):
        monkeypatch.setenv("TEST_DATABASE_URL", "postgresql://u:p@127.0.0.1:1/x_test")
        assert ci.main(["esperar", "--intentos", "1", "--pausa", "0"]) == 3
        assert "no contesta" in capsys.readouterr().err


def test_main_junit_devuelve_distinto_de_cero_si_no_acredita(tmp_path):
    assert ci.main(["junit", informe(tmp_path, skipped=159)]) == 1
    assert ci.main(["junit", informe(tmp_path)]) == 0


RAIZ = Path(__file__).resolve().parents[1]


def informe_de(ruta: Path, pruebas: dict[str, int]) -> str:
    """Informe JUnit mínimo con `n` casos por fichero (`tests/x.py` → classname `tests.x.TestY`)."""
    casos = "".join(
        f'<testcase classname="{f.removesuffix(".py").replace("/", ".")}.TestY" name="t{i}" time="0"/>'
        for f, n in pruebas.items() for i in range(n))
    total = sum(pruebas.values())
    ruta.write_text(f'<testsuites><testsuite tests="{total}" skipped="0" failures="0" errors="0">'
                    f"{casos}</testsuite></testsuites>")
    return str(ruta)


class TestReparto:

    def test_la_seleccion_es_la_de_los_ficheros_que_usan_postgres(self):
        ficheros = ci.ficheros_postgres(RAIZ)
        assert "tests/test_ci_postgres.py" in ficheros
        assert "tests/conftest.py" not in ficheros and "tests/_pg.py" not in ficheros
        assert ficheros == sorted(ficheros)

    def test_la_union_de_las_partes_cubre_todos_los_ficheros_sin_repetir(self):
        ficheros = ci.ficheros_postgres(RAIZ)
        partes = ci.repartir(ficheros, 3, ci.cargar_pesos(RAIZ), RAIZ)
        assert len(partes) == 3 and all(partes)
        assert sorted(f for p in partes for f in p) == ficheros

    def test_el_reparto_equilibra_por_peso_y_es_determinista(self):
        pesos = {"tests/a.py": 100.0, "tests/b.py": 60.0, "tests/c.py": 50.0, "tests/d.py": 10.0}
        partes = ci.repartir(list(pesos), 2, pesos, RAIZ)
        assert sorted(sum(pesos[f] for f in p) for p in partes) == [110.0, 110.0]
        assert ci.repartir(list(reversed(pesos)), 2, pesos, RAIZ) == partes

    def test_un_fichero_sin_peso_medido_entra_en_el_reparto(self, tmp_path):
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "test_nuevo.py").write_text(
            "TEST_DATABASE_URL\ndef test_a(): pass\n    async def test_b(self): pass\n")
        ficheros = ci.ficheros_postgres(tmp_path)
        assert ficheros == ["tests/test_nuevo.py"]
        assert ci.peso(ficheros[0], {}, tmp_path) == pytest.approx(2 * ci.SEGUNDOS_POR_PRUEBA)
        assert ci.repartir(ficheros, 2, {}, tmp_path) == [ficheros, []]

    def test_la_orden_parte_lista_solo_su_parte(self, capsys):
        salidas = []
        for n in (1, 2, 3):
            assert ci.main(["parte", str(n), "3"]) == 0
            salidas += capsys.readouterr().out.split()
        assert sorted(salidas) == ci.ficheros_postgres(RAIZ)

    @pytest.mark.parametrize("numero", ["0", "4"])
    def test_una_parte_fuera_de_rango_falla(self, numero):
        assert ci.main(["parte", numero, "3"]) == 2


class TestCobertura:

    FICHEROS = ["tests/test_a.py", "tests/test_b.py"]

    @pytest.fixture(autouse=True)
    def _ficheros(self, monkeypatch):
        monkeypatch.setattr(ci, "ficheros_postgres", lambda raiz=None: list(self.FICHEROS))

    def test_la_union_completa_se_acredita(self, tmp_path):
        informe_de(tmp_path / "pg-1.xml", {"tests/test_a.py": 100})
        informe_de(tmp_path / "pg-2.xml", {"tests/test_b.py": 100})
        assert ci.comprobar_cobertura(str(tmp_path), 2) == []
        assert ci.main(["cobertura", str(tmp_path), "--de", "2"]) == 0

    def test_un_fichero_que_no_ejecuto_nadie_no_se_acredita(self, tmp_path):
        informe_de(tmp_path / "pg-1.xml", {"tests/test_a.py": 100})
        informe_de(tmp_path / "pg-2.xml", {"tests/test_a.py": 100})
        motivos = ci.comprobar_cobertura(str(tmp_path), 2)
        assert any("sin ejecutar" in m and "test_b" in m for m in motivos)
        assert any("más de una parte" in m and "test_a" in m for m in motivos)
        assert ci.main(["cobertura", str(tmp_path), "--de", "2"]) == 1

    def test_falta_el_informe_de_una_parte(self, tmp_path):
        informe_de(tmp_path / "pg-1.xml", {"tests/test_a.py": 100, "tests/test_b.py": 100})
        assert any("informes" in m for m in ci.comprobar_cobertura(str(tmp_path), 2))

    def test_una_saltada_en_una_parte_no_se_acredita(self, tmp_path):
        informe_de(tmp_path / "pg-1.xml", {"tests/test_a.py": 200})
        informe(tmp_path, skipped=1)
        (tmp_path / "pg.xml").rename(tmp_path / "pg-2.xml")
        assert any("saltadas" in m for m in ci.comprobar_cobertura(str(tmp_path), 2))

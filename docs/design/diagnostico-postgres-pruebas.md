# Diagnóstico: tres fallos de las pruebas de Postgres real

> Origen: al cerrar V4 quedaron anotados tres fallos de `pytest` con `TEST_DATABASE_URL`, «ya presentes en
> `main`», sin causa. Antes de V6a (que trabaja sobre transacciones, movimientos de archivos e integridad)
> se diagnosticaron. **Conclusión: ninguno es un defecto de producción; no se toca `src/`.**

## Entorno de la investigación

Postgres **15.19** (`postgres:15-alpine`, el de `docker-compose.yml`), contenedor **propio y vacío**
(`zascarr_diag_pg`, `127.0.0.1:15440`), no el Postgres de pruebas compartido. Python 3.14.4, SQLAlchemy 2.1.1,
alembic 1.20.0, asyncpg 0.31.0, FastAPI 0.142.2, Starlette 1.7.0, pytest 9.1.1, pytest-asyncio 1.4.0 (la CI
usa Python 3.11 y las versiones que resuelva `pip install -e ".[dev]"`: **no se ha reproducido con ellas**).
Código: `main` en `aba2d5c`. Comando: `pytest -q -p no:randomly` con `TEST_DATABASE_URL`.

## Los tres casos

| Prueba | Síntoma | Causa comprobada |
|---|---|---|
| `test_health_db_pg.py::TestArranqueDegradadoPg::test_bd_sin_esquema_arranca_y_sirve_solo_diagnostico` | sobre una BD **migrada**: `AssertionError: assert 'ok' == 'migration_required'`; sobre una **vacía**: pasa | La prueba lee la BD **compartida** (`public`) y exige que esté **sin migrar** (arranque degradado, E6). Las demás pruebas de Postgres exigen **esa misma BD migrada**. Son incompatibles: en una base virgen pasa ésta y fallan ~100 de las demás. **El código de arranque degradado es correcto**: la prueba ejercita el camino previsto, pero sobre el estado equivocado. |
| `test_migracion_d8_pg.py::test_los_items_que_ya_existian_quedan_manual_y_sin_numero` | sobre BD vacía: `Destination 0014 is not a valid downgrade target from current head(s)`; con la raíz del repo en `PYTHONPATH`: `No module named alembic.__main__; 'alembic' is a package and cannot be directly executed` | Dos causas, ninguna de la migración. (1) Hace `downgrade 0014` **desde `head`** y nadie migraba antes la BD (precondición no escrita). (2) `PYTHONSAFEPATH=1` evita que el directorio `alembic/` de la raíz sombree el paquete instalado **solo si la raíz no llega por otro camino**; al lanzar `pytest` con `PYTHONPATH=src:.` (para que `import tests` funcione) el subproceso heredaba la raíz. |
| `test_migracion_integridad_pg.py::test_las_filas_que_ya_existian_quedan_con_original_sha256_null` | ídem | Ídem. **La garantía (`original_sha256` NULL en filas antiguas) se cumple**: con las dos causas corregidas, la prueba pasa sin tocar la aserción. |

## Una corrección a lo que se dijo antes

En la PR #70 se informó de que «las mismas tres fallan en `main` y en la rama». **Para las dos pruebas de
migración, ese resultado estaba contaminado por mi propia invocación**: lancé `PYTHONPATH=$PWD/src:$PWD`, con
la raíz del repo, que provoca la causa (2). Con `PYTHONPATH=src` y la BD migrada, **solo falla la de arranque
degradado**. La comparación `main` ↔ rama seguía siendo válida (no las introducía #70), pero «tres fallos
preexistentes» sobrestimaba lo que había en `main`: eran uno real de **diseño de la prueba**, y dos que
dependían de cómo se lanzaba.

## Matriz medida (suite completa, 1.795 pruebas con Postgres)

| BD de partida / `PYTHONPATH` | Antes | Después |
|---|---|---|
| migrada · `src` | 1 fallo (arranque degradado) | **0** |
| migrada · `src:raíz` | 3 fallos | **0** |
| vacía · `src:raíz` | 103 fallos | **0** |
| sin `TEST_DATABASE_URL` (como la CI actual) | 1.654 passed, 141 skipped | igual |

«Después» se repitió dos veces seguidas sobre la misma BD: no deja basura (0 bases `…efimera…`) ni la deja a
medias.

## Qué cambia (solo `tests/`)

- `tests/_pg.py`: el contrato escrito. La BD de `TEST_DATABASE_URL` se **migra a `head` una vez por sesión**
  (`conftest.py`); una prueba que necesita otro estado crea la suya con `bd_efimera()` (se borra al salir,
  también si la prueba falla); todo se niega a tocar una BD cuyo nombre no lleve «test».
- `test_health_db_pg`: el arranque degradado corre sobre su **propia BD vacía**.
- `test_migracion_*_pg`: usan `_pg.alembic`, cuyo entorno quita la raíz del repo de `PYTHONPATH`.
- `tests/test_pg_ciclo_de_vida.py` (14): entorno saneado (con una comprobación que documenta el
  mecanismo original: sin sanear, el subproceso falla con `alembic.__main__`), guardas de nombre, BD
  compartida en `head`, efímera vacía/migrable/borrada incluso si la prueba falla.

## La CI

El job `Pruebas con Postgres real` (`.github/workflows/ci.yml`) levanta `postgres:15-alpine` como servicio
(healthcheck `pg_isready`), con una base nueva y dedicada, y ejecuta los ficheros que usan
`TEST_DATABASE_URL`. `scripts/ci_postgres.py` impide que quede verde sin haber probado nada: falla si la
variable no está definida, si el servidor no contesta o si el informe junit tiene menos de 150 pruebas o
alguna saltada, con fallo o con error. Se simularon tres averías (sin variable → salida 2; servidor
inalcanzable → 3; pytest sin variable, 141 saltadas → 1) y el camino bueno (170 ejecutadas, 0 saltadas).

### Reparto en partes (2026-12-23)

Con 2.874 pruebas el job único agotaba sus 30 minutos. Ahora una matriz de tres partes
(`postgres-parte`), cada una con su propio servidor y su base `zascarr_test`, reparte los ficheros con
`ci_postgres.py parte N 3` (equilibrado por `ci_postgres_pesos.json`, segundos medidos por fichero; uno
sin medida entra con un peso estimado). El job `Pruebas con Postgres real` espera a las tres, y
`ci_postgres.py cobertura` falla si falta un informe, si algún fichero con `TEST_DATABASE_URL` no ejecutó
ninguna prueba o se ejecutó en dos partes, o si hay saltadas, fallos o errores.

Medida local de la suite entera (1.910 s): 351 llamadas a Alembic suman 747 s (39 %), de ellas 262
`upgrade head` (612 s). Una base plantilla ya migrada (`CREATE DATABASE … TEMPLATE`, 0,08 s frente a
2,4 s de migrar) ahorraría en torno al 23 % de la suite; **no está hecho**.

## Lo que sigue sin hacerse

El primer resultado del job en GitHub (Python 3.11, SQLAlchemy 2.1.3, alembic 1.20.0, Postgres 15.19) fue verde con **170 pruebas ejecutadas y 0 saltadas**; antes de eso solo se había comprobado con Python 3.14.

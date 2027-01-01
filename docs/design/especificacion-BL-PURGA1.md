# Especificación BL-PURGA1: la limpieza de comprobantes respeta su tope

**Estado:** aprobada por el PO el 2026-12-27. Referencia: `main` en `c668d6d6`.
Nivel de benchmark: no aplica (defecto de una consulta propia, sin comportamiento nuevo).

## Historia

Como quien mantiene ZascArr, quiero que cada limpieza de comprobantes borre como mucho lo que declara, para que la
operación del usuario que la arrastra dure lo previsto y sus pruebas no fallen al azar.

## Problema

Hay **seis** limpiezas de comprobantes viejos con la misma forma:

```sql
DELETE FROM t WHERE operacion_id IN (SELECT operacion_id FROM t WHERE … ORDER BY creada LIMIT :n FOR UPDATE SKIP LOCKED)
```

Están en `alta_serie`, `vinculacion`, `discrepancias`, `asociacion_fuente`, `retirada_serie` y `retirar_asociacion`
(todas en `services/`).

Postgres puede volver a ejecutar esa subconsulta para cada fila de la tabla. Cada repetición salta las filas ya
borradas y toma las `n` siguientes, así que el `LIMIT` deja de limitar.

Medido el 2026-12-26 y el 2026-12-27 en un Postgres 15 desechable, con 50 candidatos más que el tope:

| Plan de Postgres | Qué borra la forma actual |
|---|---|
| Ajustes por defecto | el tope (100, o 200 en `discrepancias`), en las seis |
| Sin *hash join*, *merge join*, materialización, *hash aggregate* ni ordenación | **todos**, en las seis (150 de 100; 250 de 200) |
| Las 512 combinaciones de nueve ajustes, con y sin filtro de tipo | pasa del tope en 826 de 1.024 casos |

Basta con apagar **uno** de estos cuatro para provocarlo: *hash join*, *merge join*, materialización o *hash
aggregate*. El plan resultante es un *Nested Loop Semi Join* sin *Materialize*.

Se vio una vez sin forzar nada: `test_la_purga_esta_acotada` falló el 2026-12-26 en una pasada larga (quedó 1
comprobante en lugar de 51). Sola, pasa.

**Alcance del daño.** No se pierde nada que hiciera falta: solo se borran comprobantes de más de 24 horas y con el
token ya caducado. La limpieza corre **dentro** de la transacción de la operación del usuario (un alta, una
vinculación…), que puede alargarse más de lo previsto. En la Pi, el 2026-12-27, había 2 comprobantes en cada tabla:
hoy no se llega al tope.

## Contrato

### R1. El tope se cumple siempre

En las seis, cada pasada borra **como mucho** `LOTE_DE_PURGA` filas (100; 200 en `discrepancias`), sea cual sea el
plan que elija Postgres.

### R2. Lo demás no cambia

- Se borran solo las filas que cumplen **las dos** condiciones (creadas hace más de 24 h y token caducado) y, donde
  ya se filtraba, solo las de su tipo.
- Primero las más antiguas.
- No se espera a filas retenidas por otra sesión.
- Mismos momentos de ejecución y misma transacción. Sin migración, sin dependencia nueva y sin texto visible.

### R3. Forma de la consulta

`IN (SELECT …)` pasa a `= ANY(ARRAY(SELECT …))`. La subconsulta se calcula **una sola vez**, antes de borrar
(*InitPlan*). La sentencia sigue empezando por `DELETE FROM <tabla>`.

Se descarta una CTE `MATERIALIZED`: también respeta el tope, pero la sentencia empieza por `WITH` y las pruebas que
detectan escrituras por su comienzo (`^\s*(INSERT|UPDATE|DELETE)`) dejarían de ver estos borrados.

Probado con la forma nueva sobre `vinculacion_operaciones`: 100 borradas en las 1.024 combinaciones; son las más
antiguas; y con 10 candidatas retenidas por otra
sesión borra 100 sin esperar.

El arreglo se hace en cada uno de los seis sitios, sin unificarlos en una función.

## Pruebas (en rojo antes del código)

Dos ficheros nuevos: `tests/test_purga_comprobantes_pg.py`, con Postgres real, y `tests/test_purga_comprobantes.py`
para la que solo lee el código. El «plan malo» se fuerza en la misma transacción apagando *hash join*, *merge join*,
materialización, *hash aggregate* y ordenación.

| Criterio | Prueba | Hoy |
|---|---|---|
| R1 | `test_la_purga_no_pasa_del_tope_con_el_plan_malo` (una vez por cada una de las seis) | roja en las seis |
| R2, qué se borra | `test_se_borran_las_mas_antiguas_y_solo_las_que_tocan` | roja: borra todas las candidatas |
| R2, sin esperar | `test_no_espera_a_las_filas_retenidas` | roja: pasa del tope |
| R3, que no vuelva | `test_ningun_borrado_con_skip_locked_usa_in_select` (lee el código de `src/`, sin base de datos) | roja: 6 casos |

Las pruebas actuales de purga (`test_alta_serie_pg`, `test_cierre_129_pg`, `test_vinculacion_recuperacion_pg`) no
se tocan y deben seguir verdes.

## Fuera de alcance

- Las limpiezas sin tope (`borradores_revision.purgar_caducados`, `seguimiento.purgar_vistos`): no declaran ninguno.
- Los `SELECT … FOR UPDATE SKIP LOCKED` con límite que no van dentro de un borrado: no tienen este problema.
- Cambiar la retención o los topes.

## Entrega

Una PR con especificación, pruebas, arreglo y la línea en `docs/BACKLOG.md`. Al desplegar no hay nada que hacer
aparte de actualizar.

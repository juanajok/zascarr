# Especificación BL-UX15: Inicio no miente sobre el disco (lote 12 de la revisión del 2026-12-17)

**Estado:** propuesta, pendiente de aprobación del PO (2026-12-17). Origen: hallazgo H1 de la
[revisión UX del 2026-12-17](revision-ux-coleccionista-2026-12-17.md).

**Benchmark (§13 de CLAUDE.md):** no aplica. Corrige qué informe se enseña y cuándo se guarda; sin modelo de
datos, sin migración, sin ficheros del usuario ni seguridad.

## Problema (diagnosticado en la Pi, solo lectura, 2026-12-17)

Inicio dice «En tu disco había **0** tebeos el 16 de diciembre (ayer)» mientras Estado dice «Se miraron las 6185
rutas registradas» hoy. Causa, comprobada en `import_runs`:

| `started_at` | `kind` | `files_scanned` |
|---|---|---|
| 2026-12-16 10:11:17 | `audit` | **0** (duración 10 ms, `files_hashed` 0) |
| 2026-12-16 10:10:29 y 10:11:23 | `rescan` | **0** |
| 2026-12-17 10:11:39 | `rescan` | 6187 |
| 2026-11-20 09:54 | `audit` (el último informe real) | 5092 |

El 16 de diciembre la carpeta de la biblioteca existía pero estaba **vacía** (lo normal de un disco sin montar
tras un reinicio). `LibraryAudit.run` solo comprueba que la carpeta exista (`is_dir`), así que analizó 0 archivos
y **guardó** ese informe vacío (`_persistir`), que desde entonces es «el último informe»: Inicio
(`services/inicio.py::ultimo_informe`) y Duplicados (`web/auditoria.py::_ultimo_informe`) lo leen como si fuera
la verdad. El informe real anterior (5 092 archivos, 20 de noviembre) queda oculto.

## Alcance

El servicio de la revisión de duplicados y sus dos lectores. **Sin cambios** de modelo, migración, rutas, textos de
Inicio ni de plantillas salvo el aviso de R3. Ningún archivo del disco se toca (la revisión es de solo lectura).

## R1. Una revisión que no ve ningún archivo no se guarda

`LibraryAudit.run` no persiste el informe cuando `files_scanned == 0` (carpeta ausente, vacía o sin tebeos). Sigue
devolviendo el `AuditReport` (con `files_scanned = 0`); no escribe ninguna fila `kind = "audit"`.

## R2. Los lectores ignoran los informes con 0 archivos

`ultimo_informe` (Inicio) y `_ultimo_informe` (Duplicados) piden el último `audit` **con `files_scanned > 0`**.
Con eso la Pi se corrige sin migrar ni borrar nada: Inicio pasa a decir «En tu disco había 5092 tebeos el 20 de
noviembre de 2026 (hace …)» con el enlace «Volver a mirar el disco» que ya sale cuando el informe es antiguo. Si no
hay ningún informe con archivos, Inicio dice lo de siempre («Todavía no has mirado tu disco en busca de
repetidos.»).

## R3. Si se pide la revisión y no hay archivos, se dice

`POST /ui/auditoria/analizar` con un resultado de 0 archivos muestra, encima del informe anterior (si lo hay),
un `ui.aviso("warn", …)` con `rol="status"`:

> No he encontrado tebeos en la carpeta de la biblioteca. ¿Está el disco conectado? No se ha guardado ningún
> informe nuevo.

Sin tebeos en la carpeta y sin informe anterior, solo el aviso. Con tebeos, nada cambia.

## Pruebas (una por criterio, escritas antes que el código)

| Criterio | Prueba |
|---|---|
| R1: una revisión con 0 archivos no añade ninguna fila `audit` | `test_ux15_revision_vacia_no_se_guarda` |
| R1: una con archivos sigue guardándose | `test_ux15_revision_con_archivos_se_guarda` |
| R2: Inicio ignora un `audit` con 0 y enseña el anterior real | `test_ux15_inicio_salta_el_informe_vacio` |
| R2: sin informe con archivos, Inicio no enseña «había 0» | `test_ux15_inicio_sin_informe_real_no_dice_cero` |
| R2: Duplicados lee el último informe con archivos | `test_ux15_auditoria_salta_el_informe_vacio` |
| R3: `analizar` sin archivos muestra el aviso y no borra el informe anterior | `test_ux15_analizar_sin_archivos_avisa` |
| R3: con archivos no hay aviso | `test_ux15_analizar_con_archivos_no_avisa` |

Las de R2 con Postgres real cuando haga falta el filtro por `files_scanned` (patrón de `test_inicio_pg.py`); las
demás con `FakeSession`, como `test_library_audit.py` y `test_web_auditoria.py`.

## Lo que no se toca

El `ImportRun` ya guardado en la Pi (el vacío del 16 de diciembre se queda; solo se ignora), `_persistir` salvo la
guarda de R1, el rescan y el registro incremental (no escriben `audit`), y los textos de Inicio.

## Límites

- Una biblioteca **de verdad vacía** (instalación nueva) tampoco guarda informe: no hay nada que informar y el
  aviso de R3 es cierto en ese caso.
- No detecta un disco **a medias** (algunos archivos): eso es el trabajo de «Archivos no disponibles» (#231).
- Comprobación en la Pi tras el despliegue: Inicio debe enseñar los 5 092 tebeos del 20 de noviembre con su
  «hace …» y el enlace para volver a mirar el disco.

## Cómo se trabaja: SDD + TDD

(1) Esta especificación, aprobada antes de programar; (2) `test:` en rojo, rojo acreditado en la PR;
(3) implementación mínima; (4) `refactor:` en verde. Una PR con todo lo desplegable de la historia, BACKLOG a
«Hecho» con el mecanismo y comprobación en la Pi.

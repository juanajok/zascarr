# Estado de implementación — OPS4 / issue #443

> **Documento de estado, no una aprobación.** Fecha de corte: 2026-12-02. **La migración OPS4 NO está aprobada para operar: no instalar, habilitar ni desplegar.**
> OPS4 sigue **deshabilitado** (`OPS4_ACTUALIZACION_HABILITADA=false`), sin
> fusionar y sin desplegar. Nada de este documento autoriza ejecutar en la Pi.

## 1. Qué está implementado

| Bloque | Entregable | Estado |
|---|---|---|
| D1 | Unidad fija conservada como shim fail-closed; decisión en `ops4-migracion-decisiones.md` | Decidido, sin activar |
| D2 | Identidad de 14 artefactos, con renderizado de unidades (`identidad_ops4`, `render_ops4`) | Implementado y probado |
| D3 | Cierre durable `admision-cerrada.json`, lectura bajo `flock`, retirada con `id`/`dev:ino` | Implementado y probado |
| D3b | `zascarr-reabrir-admision-ops4`, diagnóstico `--seco` | `--si` bloqueado; falta recuperación aprobada |
| M4 | Guarda persistente systemd (`zz-ops4-guarda.conf`, `ConditionPathExists=!marcador`) instalada antes de D3; acreditada por la propiedad D-Bus `Unit.Conditions` ([spec](especificacion-ops4-barrera-efectiva.md)) | Condición efectiva probada en systemd 257 (matriz C0–C16, [evidencia](ops4-evidencia-vm-barrera-2026-12-03.md)); falta repetirla en la Pi y el dictamen para levantar el bloqueo de la CLI |
| M5 | Sustitución atómica, `fsync`, `rename`, hash y dueño | Implementado y probado |
| M6 | Verificación de unidad/socket/trabajos/unidades activas/hashes | Implementado y probado con dobles |
| D5 | Registro `migracion.json` con esquema cerrado y fases | Implementado y probado |
| M0–M8 | Ejecutor con cerrojos, cierre, neutralización, sustitución, verificación y publicación | Implementado; servicios reales cableados |
| Recuperación y retirada | Contrato E0…EX, `--recuperar`, publicación en tres pasos, `--quitar` con D3 y drenaje ([spec](especificacion-ops4-recuperacion-retirada.md)) | Propuesta sin código, pendiente de SecOps |
| B4 | Archivo del registro intermedio | Prototipo probado con dobles; `--archivar` desactivado en la CLI |
| CLI | `zascarr-migrar-ops4`: consulta de origen y bloqueo transitorio de los modos que consultan Git | `--seco`, `--si`, `--manifiesto` y `--recuperar` rechazan antes de Git; `--archivar` sigue bloqueado; no aprobado para operar |
| H3-bis | Root solo usa `rev-parse`, `ls-tree` y `cat-file blob`; sin `git archive` ni `git status` ([spec](especificacion-ops4-h3-lectura-sin-filtros.md)) | Implementado y probado con Git real |
| Firma del manifiesto | `ssh-keygen -Y verify` con la clave pública facilitada por el PO en `firma_ops4.py`, sin `ZASCARR_MANIFIESTO_SHA256` ([spec](especificacion-ops4-firma-manifiesto.md)) | Implementado y probado con `ssh-keygen` real; pendiente dictamen de SecOps sobre el SHA final |
| Orígenes | Commits auditados en `origenes_ops4.py` (vacía), sin `ZASCARR_ORIGEN_ADMITIDO` ([spec](especificacion-ops4-origenes-auditados.md)) | Implementado y probado; ninguna generación auditada todavía |
| Instalador | Bootstrap y retirada; `--solo-migrador` desactivado | Pendiente exclusión concurrente y entrega segura del migrador |

## 2. Evidencia ejecutada

- La última suite completa registrada para el árbol local pasó **969 pruebas y
  128 subpruebas** (`pytest -q tests/test_ops4_*.py tests/test_instalar_ops4.py`).
  Debe repetirse sobre el SHA candidato definitivo antes de solicitar dictamen.
- El bloqueo transitorio deja inaccesibles 25 escenarios antiguos de la CLI;
  se conservan suspendidos explícitamente hasta reabrirla con una lectura Git
  acreditada. Las pruebas directas de los componentes no quedan suspendidas.
- `ruff check` limpio en los módulos y pruebas tocados.
- `bash -n scripts/instalar_actualizacion_ops4.sh` correcto.
- `compileall deploy/ops` correcto.
- Revisión independiente de D3, D3b, M4/M5/M6 y ejecutor/CLI: hallazgos
  corregidos (doble cierre, mapeo 75, `mask` inviable, renderizado, B1 bajo
  cerrojos, excepción en M5, `dev:ino`, unidades instanciadas, SHA/HEAD,
  `id`/`identidad`).

## 3. Gates

| Gate | Estado | Qué falta |
|---|---|---|
| **G1 Especificación** | Borradores completos (contrato, D2, D3, M4–M6, ejecutor) | Aprobación formal de SecOps y del PO; pasar de borrador a aprobado |
| **G2 Pruebas** | Suite local verde; evidencia histórica en VM para A→B y guarda; P11 parcial; 238 del motor en Pi aarch64 en SHA anterior | Faltan P11 completo, recuperación de mezcla real, evidencias ligadas al candidato final y revisión de seguridad |
| **G3 Seguridad** | Revisiones independientes: persisten hallazgos y el diff local no tiene dictamen | **Dictamen formal de SecOps sobre el SHA final**, con bloqueantes abiertos resueltos |
| **G4 Aprobación humana** | Aprobaciones del pipeline para una ejecución de 40 KB | Aprobación de fusión/despliegue; no solicitada ni concedida |

## 4. Riesgos y límites abiertos

- **VM/Pi:** la VM desechable ya ejecutó P1–P10, P12 y la recuperación B4 (ver
  [evidencia](ops4-evidencia-vm-2026-12-01.md)); P11 solo cubre el socket. La Pi
  solo ejecutó 238 unitarias del motor en aarch64 (copia temporal), no la migración.
- **Instalador:** `--solo-migrador` y `--quitar` con efectos están desactivados;
  queda pendiente un protocolo de retirada que excluya migración y activaciones
  concurrentes. No ejecutarlo en producción.
- **Recuperación:** `--recuperar` está desactivado; D3b y `--archivar` no
  constituyen por sí solos un procedimiento aprobado para una instalación mixta.
- **Identidad:** el manifiesto incorpora el origen y perfil de render; la firma
  del PO autentica el manifiesto y está pendiente de revisión de SecOps.
- **Guarda:** la condición efectiva se ha probado en systemd 257; falta repetir
  la matriz en la Pi y obtener el dictamen de SecOps.
- **Base de datos/actualización real:** la migración no se ha probado con
  Docker/PostgreSQL ni con un `update.sh` real.
- **Suite completa del proyecto:** solo se ha ejecutado la superficie OPS4 e
  instalador; no la suite entera.

## 5. Siguiente paso

1. Resolver los bloqueantes de seguridad y de recuperación sin habilitar OPS4.
2. Completar [P11](ops4-pruebas-vm.md) y pruebas aisladas pendientes; fijar un
   candidato y pedir un dictamen de SecOps sobre ese SHA y su evidencia.
3. Solo tras las aprobaciones correspondientes, decidir por separado fusión,
   despliegue y activación; este documento no autoriza ninguno.

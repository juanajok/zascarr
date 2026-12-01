# Especificación propuesta — ejecutor de migración OPS4 (M0–M8)

> **Estado: borrador, pendiente de SecOps y aprobación humana. No implementa, no
> instala y no despliega.** Compone D2 (identidad), D3 (cierre durable), M4
> (neutralización), M5 (sustitución), M6 (verificación) y D3b (reapertura) según
> el [contrato de migración segura](ops4-migracion-segura.md). Fija las
> decisiones que faltaban para poder programarlo; no las da por aprobadas.

## 1. Invocación y límites

Comando fijo `zascarr-migrar-ops4`, solo root, sin rutas ni comandos elegidos
por una petición web. Modos `--seco` (valida y muestra, no escribe) y `--si`
(ejecuta). Se invoca desde una unidad propia **fuera** del prefijo
`zascarr-actualizar*` (si corriera bajo la unidad fija, se detendría a sí
misma).

Entradas: `ZASCARR_REPO` (árbol del checkout nuevo, absoluto), `ZASCARR_OPS4_DIR`
y `ZASCARR_OPS_DIR` (absolutos; por defecto `/var/lib/zascarr/ops4` y
`/var/lib/zascarr/ops`), y la ruta del cerrojo `/run/zascarr-ops.lock`
(inyectable solo con `ZASCARR_PRUEBAS=1`). Para renderizar las unidades como el
instalador: `ZASCARR_DATA_DIR` (por defecto el padre de `ops4`),
`ZASCARR_BACKUP_DIR` (por defecto `/var/backups/zascarr/postgres`) y
`ZASCARR_GRUPO` (por defecto `zascarr`; una instalación con otro grupo debe
exportarlo). Salida JSON cerrada con `version`,
`codigo`, `resultado`, `motivo`, `fase`, `id` e `identidad` (SHA-256 de la
tupla), sin rutas ni secretos. La CLI genera el `id` (32 hex) y lo comparte con
el marcador D3; `ZASCARR_SHA_ORIGEN` debe coincidir con `git rev-parse HEAD`
del checkout. Códigos `0/64/65/69/70/75/77`.

## 2. Registro durable (D5)

`ops4/migracion.json`, `root:root 0600`, esquema `{"version":1,"id":<32hex>,
"fase":"preparada|cerrando|neutralizando|sustituyendo|verificando|migrada|fallida|incierta",
"epoch":<int>,"sha_origen":<40hex>,"identidad":<sha256>,"motivo":<cerrado>}`.
Escritura atómica con `fsync` de fichero y directorio, bajo el cerrojo de
operaciones y el de admisión. Solo este proceso lo escribe; una reentrada lee,
valida y decide. `migrada` solo se publica tras M6 y M7; `incierta` nunca se
presenta como éxito. El registro es independiente de `actualizar-status.json`
(B1): antes de M7, cualquier intento B1 debe estar terminal o reconciliado.
El esquema y la escritura están implementados en `migracion_ops4.py`; el
ejecutor que los usa sigue pendiente.

## 3. Fases

- **M0 Preparación.** Validar root, rutas absolutas, que el checkout y los
  destinos existen, que `ops4` es un directorio `0700` del uid esperado y que
  la unidad de invocación no empieza por `zascarr-actualizar`. Calcular `identidad = identidad_ops4.calcular(repo)` y
  el hash del shim. Comprobar que la unidad fija no está activa y que no hay
  trabajos OPS4 (M6 sin la comprobación de hashes instalados, que aún son los
  antiguos). **Exigir que no haya un intento B1 activo** (`aceptada` o
  `en_curso`): si lo hay, abortar y pedir reconciliación antes de migrar; el
  ejecutor no cierra reservas B1. Un fallo termina sin efectos.
- **M1 Cerrojo de operaciones.** `flock` no bloqueante; si está ocupado, 75 y
  no se escribe. Se conserva hasta el final.
- **M2 Admisión y cierre durable.** Tomar `admision.lock` no bloqueante y
  escribir el marcador D3 (`id`, `epoch`) con `fsync`; el `id` del marcador y
  el del registro D5 son el mismo. Si falla, liberar y salir sin tocar
  unidades. A partir de aquí, la admisión queda cerrada.
- **M3 Revalidación.** Bajo ambos cerrojos, recalcular identidad, releer estado
  B1 (con el lector inyectado), unidades, trabajos y marcas; comparar `dev:ino`
  de ambos cerrojos con sus rutas y abortar si cambiaron. Si algo cambió desde M0, o el shim no
  coincide con el hash esperado, abortar con el cierre puesto (recuperable con
  D3b).
- **M4 Neutralización.** `neutralizar_ops4.neutralizar` con el hash del shim:
  detiene socket y unidad, verifica el hash y que no estén activos. No
  enmascara. Un fallo deja el cierre y el registro en `incierta`.
- **M5 Sustitución.** `plan_ops4.planificar(repo, render=...)` fija la identidad
  y el conjunto con el contenido **renderizado**: para cada artefacto de D2
  **excepto el shim** (ya verificado en M4), `sustitucion_ops4.sustituir_fichero` desde el checkout
  nuevo a su destino, con su modo. Se sustituyen unidades, auxiliar, entrada,
  finalizador, reconciliador, reapertura y módulos. Un `INCIERTO` detiene el
  resto y deja el registro `incierta`; no se publica éxito. La coherencia de
  conjunto depende de los activadores detenidos y los cerrojos, no de una
  transacción.
- **M6 Verificación.** `systemctl daemon-reload` (necesario tras cambiar
  unidades) y `verificacion_ops4.verificar` con la identidad nueva: unidad
  inactiva y `static`, socket inactivo, sin trabajos OPS4 y todos los hashes
  instalados. Un fallo deja `incierta`.
- **M7 Publicación.** Revalidar de nuevo los `dev:ino`; retirar primero el
  marcador D3 con el `id` y el `fsync` del directorio, y después escribir `migrada` en el registro. Así, una caída
  entre ambos deja la admisión abierta y el registro en `verificando`, no una
  admisión cerrada con un registro que dice terminado. Liberar los cerrojos en
  orden inverso. No cierra ni reconcilia B1: esa precondición se exige en M0.
- **M8 Reconciliación.** Ante cualquier ambigüedad, no se publica `migrada`:
  el registro queda `incierta`, la admisión cerrada y el operador usa D3b tras
  reconciliar B1. No se relanza automáticamente.

## 4. Idempotencia y reentrada

Una ejecución interrumpida deja el marcador y el registro. **No hay continuación
automática en esta entrega:** si la fase es `migrada`, no hace nada; cualquier
otra fase (`cerrando`, `neutralizando`, `sustituyendo`, `verificando`,
`incierta` o `fallida`) se rechaza con 70 y exige intervención. El motivo es que
una fase intermedia no permite saber qué artefactos se sustituyeron y el
marcador puede faltar; reintentar sin evidencia mezclaría intentos.

Procedimiento manual, solo tras reconciliar B1 y con los cerrojos libres:

1. `zascarr-reabrir-admision-ops4 --id <id> --seco` y `--si` retiran el marcador
   (D3b); si el marcador no existe, continuar.
2. Comprobar que no hay unidades `zascarr-actualizar*` activas ni trabajos.
3. Archivar la evidencia, **sin borrarla**:
   `mv "$OPS4/migracion.json" "$OPS4/migracion-$(date +%s).json"`.
4. Una nueva migración empieza desde M0 con un `id` nuevo; el plan y el shim se
   recalculan. No se reutiliza el registro archivado.

El archivo conserva la fase y la identidad para la revisión. Si no se puede
retirar el marcador o quedan unidades activas, no se archiva el registro: se
recoge evidencia y se escala.

## 5. Pruebas propuestas

Unitarias con dobles (sin systemd, Docker ni red):

| ID | Escenario | Resultado |
|---|---|---|
| E1 | `--seco` con todo correcto | JSON `seco`, sin marcador, sin registro y sin parar unidades |
| E2 | Ya hay un cerrojo ocupado | 75; sin marcador |
| E3 | Falla el cierre durable | 70; sin unidades tocadas |
| E4 | Identidad o shim distinto | 69/65; cierre puesto y recuperable |
| E5 | Falla M4 | registro `incierta`; admisión cerrada; sin M5 |
| E6 | Falla M5 a mitad | registro `incierta`; no se publica `migrada`; M6 no se ejecuta |
| E7 | Falla M6 | `incierta`; admisión cerrada |
| E8 | Éxito completo | `migrada`, marcador retirado, cerrojos liberados, admisión reabierta |
| E9 | Reentrada con registro `migrada` | No escribe; código 0 |
| E10 | Reentrada con `incierta` | 70; no reintenta solo |
| E11 | Intento B1 `aceptada`/`en_curso` en M0 | 75/65; no se cierra ni se migra; se pide reconciliar |

VM desechable con systemd real, Git, Docker/PostgreSQL y un `update.sh` fixture:
migración completa, reinicio en cada frontera, trabajo encolado, socket con
conexión pendiente y fallo de `fsync`. **NOT RUN** hasta que exista la VM; el
plan ejecutable P1–P12 está en [ops4-pruebas-vm.md](ops4-pruebas-vm.md).

## 6. Criterios de aceptación

- **AC-1.** Las once pruebas unitarias pasan con dobles; no se ejecuta systemd.
- **AC-2.** `--seco` no crea marcador ni registro y no para unidades.
- **AC-3.** Cualquier fallo deja `incierta` o `fallida`, nunca `migrada`, y la
  admisión cerrada si el marcador llegó a escribirse.
- **AC-4.** El éxito exige M6 completo, retirada durable del marcador y
  liberación de cerrojos.
- **AC-5.** La matriz de VM queda parcialmente ejecutada (P1, P2, P7, P12; ver
  `ops4-evidencia-vm-2026-12-01.md`); sin P3–P6 y P8–P11 no se usa en producción.
- **AC-6.** El comando se instala en `lib`/`sbin` **sin unidad ni activación**;
  no toca Compose, la app ni `actualizar-status.json`. La VM sigue siendo
  obligatoria antes de usarlo en la Pi.

## 7. Decisiones y límites

El shim se considera estable **con los mismos valores de renderizado**: si la
plantilla o los valores (`REPO`, `DATA_DIR`, `BACKUP_DIR`, `GRUPO`) cambian
entre versiones, M4 aborta y la migración requiere intervención; no se acepta
una lista de hashes antiguos sin revisión. La sustitución no es transaccional como
conjunto: una caída a mitad deja una mezcla detectable por M6/registro y exige
reconciliación manual. Un `fsync` correcto no demuestra durabilidad física. El
ejecutor no concede a la app root, Docker ni escritura del repositorio. Este
documento no autoriza ejecutar nada en la Pi.

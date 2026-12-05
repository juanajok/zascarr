# OPS4 — puertas finales antes de habilitar

## Estado a 2026-12-04 (sigue NO-GO hasta la autorización del PO)

Desde el 2026-11-26 cambió el rumbo: no hay migrador entre generaciones y OPS4
se refresca con `update.sh` ([ADR 0030](../adr/0030-ops4-se-refresca-con-update.md)).
En `main`: PR #1394 (OPS4 simplificado, N3/B6/B7 y refresco), #1402 (systemd
solo con cambios, `--quitar` con el socket activo) y #1404 (`bootstrap.sh`
instala `jq`). Pendiente de fusionar: #1410 (la retirada no deja el fichero de
socket).

| Puerta | Estado | Evidencia |
|---|---|---|
| B4 actualización real | **PASS en VM** | [VM 2026-12-04](ops4-evidencia-vm-dod-2026-12-04.md): trabajo desde la interfaz, `update.sh` completo, `hecha` |
| B5 Git aislado | **PASS en VM** | ganchos hostiles en `/etc/gitconfig` y `/root/.gitconfig` no se ejecutan dentro del trabajo |
| B6 fases | **Parcial** | fases medidas (61–84 s); un fallo antes de efectos sale `incierta` (H-1, decisión del PO) |
| B7 último intento | **PASS en VM** | textos de `hecha` e `incierta` en navegador, sin `id` ni rutas; H-2 (botón visible) |
| N3 identidad/recuperación | **PASS en VM** | corte de luz en `build`, reserva rechazada, reconciliador `--seco`/`--si`, recuperación `hecha`; H-3 (mensaje) |
| B10 runbook/rollback | **Rollback PASS en VM**; runbook revisado | `rollback.sh --yes` restaura código y base; H-4 (realinear auxiliares, paso manual en el runbook) |
| Refresco con `update.sh` | **PASS en VM y en la Pi** (systemd real) | [VM](ops4-evidencia-vm-refresco-2026-12-04.md), [Pi](ops4-evidencia-pi-refresco-2026-12-03.md) y comentario en #443 |
| Actualización desde la interfaz en la Pi | **NOT RUN** | primer paso del runbook en producción |
| SecOps del SHA final y del runbook | **Pendiente** | dictámenes por PR (#1394, #1402, #1410) |
| Autorización del PO | **No concedida** | — |

---

# Histórico: estado a 2026-11-26

> **NO-GO para habilitar.** Este documento resume evidencia y bloqueos; no
> autoriza activar el socket ni poner `OPS4_ACTUALIZACION_HABILITADA=true`.
> La función sigue apagada y no se ha instalado ni desplegado.

## Integrado en `main`

| Incremento | SHA / PR | Evidencia |
|---|---|---|
| Estado durable B1 | `c4a34203` (#1296) | contrato v2, transiciones, lector |
| Permisos del auxiliar | `f9409155` (#1310) | VM de permisos |
| Primitivas B2a | `220d8b40` (#1311) | reserva/intentos/consumo |
| Entrada B2b | `a3a7c7c9` (#1316) | 447 pruebas, VM |
| B3a entorno | `b1365c2b` (#1317) | 447 pruebas, VM |
| N2 cierre ligado | `48c15f22` (#1323) | 449 pruebas, VM |
| Marcas separadas | `d6117d1d` (#1324) | CI, VM aislada |
| Respuesta incierta | `4c07fd55` (#1326) | CI |
| Mitigación N3 | `781a70c9` (#1327) | CI |
| F8 ruta legado cerrada | `bff31c81` (#1329) | CI 5/5 |

`main` en `bff31c81` tiene CI 5/5 verde. Esto acredita que la función sigue
apagada y que esos incrementos no abren una ruta por defecto; **no** acredita
que la actualización real sea segura.

## Prototipo local (sin publicar)

Rama local `feat-ops4-identidad-trabajo`, HEAD actual del prototipo, no fusionada:

- trabajo ligado al ID de la petición;
- reserva inicial CAS y fases ligadas a la marca;
- reconcilia manual de reservas huérfanas;
- instalador con plantilla de trabajo y drenaje;
- `/estado` con el último intento (B7);
- fases de `update.sh` (B6);
- `GIT_CONFIG_GLOBAL` aislado (B5 parcial);
- cerrojo de publicación acotado.

**604 pruebas** OPS4/instalador/UI propias y `ruff` limpio; QA midió **607** en su filtro y **9406** en la suite completa (0 fallos). No está rebasado
sobre `main`, no tiene PR, no ha pasado CI y no debe instalarse.

## Puertas y estado

| Puerta | Estado | Evidencia / bloqueo |
|---|---|---|
| B1 estado durable | Parcial en `main` | v2 y lector; reconciliación completa no |
| B2 auxiliar/socket | Parcial en `main` | flujo B2b, VM con fixture; sin actualización real |
| B3 sandbox/rutas | Parcial en `main` | entorno y `ReadWritePaths`; sin VM del SHA final |
| N2 cierre ligado | En `main` | marca de invocación y CAS terminal |
| N3 identidad/quiescencia | **Abierto** | prototipo local; VM con systemd real solo para reconciliador; sin quiescencia ni actualización real |
| B4 actualización real | **No ejecutada** | sin Git/Docker/PostgreSQL/migraciones/salud reales |
| B5 aislamiento Git | Prototipo local | `GIT_CONFIG_GLOBAL`/`NOSYSTEM`; sin VM |
| B6 fases | Prototipo local | dobles; sin `update.sh` real |
| B7 último intento | Prototipo local | pruebas HTML; sin navegador |
| B8/B9 provisión/rotación | **Abierto** | clave y runbook parciales |
| B10 runbook/rollback | Borrador | [runbook](ops4-runbook-activacion.md) sin ensayar |
| SecOps SHA final | **Pendiente** | los dictámenes son de SHAs anteriores |
| Autorización del PO | **No concedida** | no activar |

## Bloqueos concretos

1. **Trabajo encolado y quiescencia:** una foto de `systemctl` no demuestra que
   un trabajo antiguo no vaya a empezar; el prototipo no se ha probado con
   systemd real ni en la Pi.
2. **Efectos fuera del cgroup:** Docker/migraciones pueden seguir vivos aunque
   la unidad ya no exista; el reconciliador solo cierra la reserva, no prueba
   ausencia de efectos.
3. **Actualización real:** no hay evidencia de B4 con Git, Docker, PostgreSQL,
   migraciones y healthcheck en una VM desechable.
4. **Publicación y cerrojos:** el cerrojo de publicación ya está acotado en el
   prototipo, pero no se ha revisado en el SHA que se habilite; el reconciliador
   no es un cierre de B1.5.
5. **Rollback:** no se ha ensayado retirar OPS4 con trabajos vivos, ni restaurar
   binarios/estado tras un fallo.
6. **Gobierno:** falta revisión SecOps del SHA final, runbook aprobado y
   autorización expresa.

## Decisión

**No habilitar.** No se instala el prototipo, no se arranca el socket y no se
cambia la bandera. La siguiente acción es revisar el prototipo, rebasarlo sobre
`main`, ejecutar CI y B4/B5/B6/B10 en una VM real, y solo entonces pedir la
revisión final y la autorización.

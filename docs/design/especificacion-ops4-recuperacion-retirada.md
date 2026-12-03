# Especificación — recuperación y retirada seguras de OPS4 (#443)

> **Estado: propuesta para revisión de SecOps y aprobación del PO. Sin código.**
> Decisión del PO del 2026-12-03: se redacta el contrato antes de programar
> (CLAUDE.md §9, SDD). Cubre los abiertos B-2 (recuperación de una instalación
> mixta), B-3 (retirada y rollback), la publicación durable tras D3 y las
> carreras del instalador con la migración. Mientras no se apruebe,
> `--recuperar`, `--archivar`, `--quitar` con efectos y `--solo-migrador`
> siguen bloqueados como en `3e838008`.

> **Bloqueantes de revisión:** esta propuesta contiene contradicciones que
> impiden aprobarla o implementarla como está. §3.1 exige E2/E3 y D3 presente,
> pero §4 y PUB-2 exigen recuperar E4 sin D3. §5.1 solo permite retirar desde
> E0/E1, pero §5.2 y RET-3 exigen reanudar una retirada parcialmente ejecutada,
> que puede tener D3 y artefactos ausentes. Falta definir evidencia durable que
> distinga esa retirada de EX, su identidad, las fases y la reentrada bajo
> cerrojos; no se debe inferir de D3 a solas. La secuencia de borrado y la
> barrera efectiva también deben revisarse ante activaciones concurrentes. Hasta
> resolverlo no hay contrato aprobado de recuperación ni de retirada.

## 1. Piezas que ya existen (y no cambian)

| Pieza | Qué es | Dónde |
|---|---|---|
| Cerrojo de operaciones | `flock` exclusivo en `/run/zascarr-ops.lock`; lo comparten copias, restauración, actualización y migración | `cerrojo_ops4.py`, `scripts/_cerrojo.sh` |
| Cerrojo de admisión | `flock` en `ops4/admision.lock`; el auxiliar lo toma antes de aceptar una petición | `admision_ops4.py` |
| D3 | Marcador durable `ops4/admision-cerrada.json` con `id` y época; mientras existe, el auxiliar no admite | `admision_ops4.py` |
| Guarda M4 | Drop-in `zz-ops4-guarda.conf` con `ConditionPathExists=!<D3>` en las cuatro unidades | `guarda_ops4.py` |
| D5 | Registro `ops4/migracion.json` (v1/v2) con `id`, `fase`, `identidad`, `sha_origen`, `sha256_manifiesto` | `migracion_ops4.py` |
| Identidad de generación | Hash del catálogo exacto de 14 artefactos instalados | `catalogo_ops4.py` |
| Orígenes auditados | Commits admitidos como origen, en código | `origenes_ops4.py` |
| Manifiesto firmado | Destino aprobado por el PO con firma SSH | `firma_ops4.py` |

**Orden de cerrojos (invariante):** operaciones → admisión. Se toman los dos,
se revalida su inodo (`dev:ino`) tras cada paso con efecto y se conservan hasta
terminar. Ninguna operación de este documento toma uno sin el otro.

## 2. Estados del host

Se clasifican **leyendo**, bajo ambos cerrojos, D5, D3, la identidad instalada
(catálogo) y el estado de systemd (`verificar_estado` + guardas cargadas):

| ID | D5 | D3 | Instalado | Nombre |
|---|---|---|---|---|
| E0 | ausente | ausente | identidad de un origen auditado | Generación limpia, sin migrar |
| E1 | `migrada` (v2) | ausente | = `identidad` de D5 | Migrada y coherente |
| E2 | fase intermedia (`cerrando`…`verificando`) o `incierta`/`fallida` | presente, mismo `id` | identidad A, identidad B o **ninguna** | Interrumpida (posible mezcla) |
| E3 | `verificada_pendiente_reapertura` (nueva, §4) | presente, mismo `id` | = B | Verificada, sin reabrir |
| E4 | `verificada_pendiente_reapertura` | ausente | = B | Reabierta sin publicar |
| EX | cualquier otra combinación (ids distintos, `migrada` con D3, D5 ilegible, D3 sin D5…) | — | — | Contradictorio |

«Ninguna» = el catálogo no coincide con ningún origen auditado ni con B: es la
**instalación mixta** de B-2.

## 3. Recuperación — `zascarr-migrar-ops4 --recuperar <id>`

Objetivo: llevar un host en **E2** o **E3** a **E1** con la generación B del
manifiesto firmado, sin reabrir la admisión hasta verificar B.

### 3.1 Precondiciones (antes de cualquier efecto)

1. Root, rutas, SHA anclado y snapshot del commit (H3-bis), como `--si`.
2. Manifiesto firmado válido (`firma_ops4`), con `sha` = SHA anclado y
   `render` = perfil del host. **No** se exige que el origen instalado esté
   admitido: el estado a reparar es precisamente una mezcla. Sí se exige que el
   `origen` del manifiesto sea un origen auditado.
3. Bajo ambos cerrojos: estado E2 o E3 con `id` = argumento. Cualquier otro
   estado → `65 estado_no_recuperable`, sin efectos. EX → `70 contradictorio`.
4. Guardas M4 instaladas, cargadas y con D3 presente (la barrera sigue
   activa). Si no se puede acreditar → `70 barrera_no_acreditada`.
5. B1 sin intento `aceptada`/`en_curso`; sin trabajos ni unidades
   `zascarr-actualizar*` activas.

### 3.2 Pasos

1. Publicar D5 `fase = recuperando`, mismo `id`, `motivo = recuperacion`.
2. Repetir M5 (sustitución atómica de los 14 artefactos de B) y `daemon-reload`.
3. Repetir M6: identidad instalada = B, guardas cargadas, unidades inactivas.
4. Seguir con la publicación de §4.

Un fallo en 1–3 → D5 `incierta`, D3 y guardas se conservan, `70 incierta`.
La recuperación se puede repetir (es idempotente sobre E2/E3).

## 4. Publicación durable tras D3 (migración y recuperación)

Cierra el hueco «D5 y D3 son ficheros distintos». Bajo ambos cerrojos:

1. D5 `fase = verificada_pendiente_reapertura` con `id`, `identidad` B y
   `sha256_manifiesto`. `fsync` del fichero y del directorio.
2. Retirar D3 (`retirar_cierre_durable`, comprobando `id` y `dev:ino`).
   `fsync` del directorio.
3. D5 `fase = migrada`. `fsync`.

| Interrupción tras… | Estado resultante | Qué hace la siguiente invocación |
|---|---|---|
| 1 | E3 | `--recuperar <id>`: repite M6 y sigue en 2. `--si` y `--seco`: `70 pendiente_reapertura`. |
| 2 | E4 | `--recuperar <id>`: revalida B (M6) **sin** volver a cerrar; si coincide, publica 3; si no, `70 incierta` y exige intervención (la admisión pudo abrirse). |
| 3 | E1 | Reentrada normal: `0 sin_cambios`. |

Nunca se interpreta `verificada_pendiente_reapertura` como éxito de una
invocación anterior.

## 5. Retirada — `instalar_actualizacion_ops4.sh --quitar`

Objetivo: dejar el host sin OPS4 (unidades, auxiliar, módulos, guardas) sin
carreras con la migración, el auxiliar ni trabajos ya aceptados.

### 5.1 Precondiciones

1. Root. Estado **E0 o E1** bajo ambos cerrojos. E2, E3, E4 → rechazo
   (`65 estado_no_retirable`): primero se recupera. EX → `70 contradictorio`.
2. B1 sin intento activo.

### 5.2 Pasos (bajo ambos cerrojos, todo el rato)

1. Cerrar la admisión: escribir D3 con un `id` nuevo de retirada y comprobar
   que las guardas están cargadas (si no hay guardas, instalarlas primero).
2. `systemctl stop` del socket, la unidad fija y cualquier instancia
   `zascarr-actualizar*`; drenar: `list-jobs` sin trabajos OPS4 y
   `list-units` sin instancias activas, **dos lecturas consecutivas iguales**
   separadas ≥ 1 s (una sola foto no prueba quiescencia).
3. `disable` y borrar unidades, drop-ins y guardas; `daemon-reload`; comprobar
   que systemd ya no carga ninguna `zascarr-actualizar*`.
4. Borrar auxiliar, entrada, CLI y módulos de `/usr/local/lib/zascarr` y sus
   enlaces de `sbin`.
5. Archivar D5 como `ops4/migracion-<id>.json` (no se borra evidencia) y
   retirar D3 el último.
6. **No** se toca `zascarr-ops.tmpfiles.conf` si lo usa OPS1 (copias): se
   comprueba con `instalar_ops.sh` antes de borrar (convivencia con el
   tmpfiles compartido).

Cualquier fallo en 2–4 → se conserva D3 (la admisión sigue cerrada), salida
`70 incierta` con el paso. Repetir `--quitar` es seguro.

### 5.3 Rollback

«Volver a A» no es una operación propia: es una **migración B→A** con un
manifiesto firmado cuyo destino es A y con B en la lista de orígenes auditados.
No hay atajo que restaure ficheros desde una copia local.

## 6. Instalador frente a la migración (carreras del bootstrap)

- El bootstrap toma **ambos cerrojos** antes de comprobar D5/D3 y los conserva
  hasta terminar (hoy comprueba sin cerrojos: carrera con una migración que
  empieza entre la comprobación y la escritura).
- Con D5 o D3 presentes → rechazo (ya era así), ahora bajo cerrojo.
- `--solo-migrador` se retira: la CLI y sus módulos son artefactos del
  catálogo de la migración, no una vía aparte.

## 7. Códigos nuevos

| Código | Motivo | Cuándo |
|---|---|---|
| 65 | `estado_no_recuperable` | `--recuperar` fuera de E2/E3, o con otro `id` |
| 65 | `estado_no_retirable` | `--quitar` en E2/E3/E4 |
| 70 | `contradictorio` | EX en cualquier operación |
| 70 | `pendiente_reapertura` | `--si`/`--seco` en E3 o E4 |

## 8. Pruebas exigidas (VM con systemd real salvo indicación)

| ID | Escenario | Resultado |
|---|---|---|
| REC-1 | Mezcla real: matar M5 tras sustituir 7 de 14 artefactos; `--recuperar` | E1 con identidad B; D3 retirado solo al final |
| REC-2 | `--recuperar` con otro `id` | `65 estado_no_recuperable`, sin efectos |
| REC-3 | `--recuperar` sin firma o con manifiesto de otro SHA | `64`/`65 manifiesto`, sin efectos |
| REC-4 | Arranque de la unidad fija durante la recuperación | No arranca (guarda); recuperación completa |
| PUB-1 | Interrupción tras el paso 1 de §4 | E3; `--si` da `70 pendiente_reapertura`; `--recuperar` llega a E1 |
| PUB-2 | Interrupción tras el paso 2 de §4 | E4; `--recuperar` revalida y publica sin cerrar de nuevo |
| PUB-3 | Interrupción tras el paso 3 | E1; reentrada `0 sin_cambios` |
| RET-1 | `--quitar` en E1 con un trabajo OPS4 encolado | Espera al drenaje o `70 incierta` con D3 presente; nunca borra con trabajo vivo |
| RET-2 | `--quitar` en E2 | `65 estado_no_retirable` |
| RET-3 | Caída en el paso 3 de §5.2 y repetición | Segunda ejecución termina; D3 presente hasta el final |
| RET-4 | OPS1 instalado | `zascarr-ops.tmpfiles.conf` se conserva |
| BOO-1 | Bootstrap y migración lanzados a la vez (intercalado determinista) | Uno termina, el otro rechaza por cerrojo; nunca ambos escriben |
| EX-1 | `migrada` con D3, o ids distintos | `70 contradictorio` en las tres operaciones |
| UNI-* | Pruebas unitarias de la clasificación E0…EX con dobles | Una por fila de §2 |

## 9. Lo que este contrato no resuelve

- La **barrera efectiva** de systemd (guardas frente a otros drop-ins y
  temporizadores ajenos) es requisito previo (§3.1.4) y tiene su propia matriz.
- Un administrador que edite unidades a mano con OPS4 en marcha queda fuera del
  modelo, como en el contrato de migración.

# Especificación — BL-LEC7: libarchive de forky y segundo lector de RAR encendido por defecto

> **Estado: PROPUESTA** (2026-12-03), pendiente de la aprobación del PO (D1–D3 del
> [ADR 0029](../adr/0029-libarchive-de-forky-y-segundo-lector-encendido.md)). Siguiente paso SDD + TDD
> (CLAUDE.md §9): commit `test:` con las pruebas de §6.1 en rojo. **La fusión espera el dictamen de SecOps** sobre
> el SHA final (CLAUDE.md §5).
> **Base contrastada:** `origin/main` = `d9a0d030` (2026-12-03), que es lo que corre la Pi (tanda 1 del 2026-12-03).
> **Origen:** BL-LEC6 (#1367) se fusionó con el segundo lector apagado por CVE-2026-14164, y AIDP 18 sigue sin
> abrirse en la Pi. El objetivo de BL-LEC6 no se ha cumplido para el coleccionista.

---

## 0. Resumen

| Caso | Hoy (BL-LEC6, interruptor apagado) | Con BL-LEC7 |
|---|---|---|
| RAR 5 de AIDP 18–21 | «El archivo está dañado o no se puede leer.» | **se lee** con `bsdtar` 3.8.11, sin tocar el `.env` |
| RAR 4 que `unar` lee | `unar` | **igual** (no se llama a `bsdtar`; M4 de BL-LEC6, PASS en la Pi) |
| `.env` con `LECTOR_RAR_LIBARCHIVE_ENABLED=false` explícito | apagado | **igual**, apagado |
| libarchive de la imagen | `3.7.4-4+deb13u1` (trixie, CVE-2026-14164 abierta) | `≥ 3.8.11-1` (forky, corregida) |

El código del lector (`utils/lector_rar.py`, `services/cache_lectura.py`, `utils/portada_rar.py`) **no cambia**.

## 1. Alcance

### 1.1 Entra
- `Dockerfile` (etapa `runtime`): origen forky para `libarchive13t64`, `libarchive-tools` y `libxml2-16`, con
  preferencias de APT y comprobaciones que hacen fallar la construcción.
- Valor por defecto del interruptor: `config.py`, `docker-compose.yml`, `.env.example`.
- `scripts/comprobar_imagen_rar.py`: versión mínima en vez de exacta; por defecto, encendido.
- Pruebas que hoy fijan el apagado por defecto o la revisión exacta (§6).
- Documentación: ADR 0029, nota de estado en el ADR 0028, fila BL-LEC7 de `docs/BACKLOG.md`, CLAUDE.md §4.

### 1.2 No entra
- Cambios en el lector, el encierro, la verificación contra `lsar`, el punto 7 (solo RAR) o el 8 (permisos).
- `unrar` u otros lectores (alternativas B–E del ADR 0029).
- Las pruebas de la suite en el *runner* de la CI siguen con la libarchive de Ubuntu: la versión de forky se
  comprueba **en la imagen** (job de Docker, `comprobar_imagen_rar.py`), como hoy.
- Una pantalla en Ajustes para el interruptor.

## 2. Hechos verificados

| Hecho | Evidencia |
|---|---|
| Trixie no corrige CVE-2026-14164 | *tracker* de Debian, 2026-12-03: `vulnerable (no DSA)`, «Minor issue» |
| forky `3.8.11-1` la corrige, y también 15028, 16517, 17591, 25724, 60753 y 5745 | mismo *tracker*, columna forky: `fixed` |
| En trixie, instalar `libarchive-tools` de forky solo añade `libxml2-16` | `apt-get install -s -t forky libarchive-tools` en `python:3.11-slim-trixie` |
| `bsdtar` 3.8.11 extrae AIDP 18–21 enteros, igual que `unrar` | 158/178/155/126 páginas, mismo SHA-256 del conjunto; 2,3–5,3 s; pico ≈ 9,6 MB (amd64) |
| `-vvv` sigue imprimiendo la línea de formato del punto 7 | `Archive Format: RAR5,  Compression: none` |
| Los directorios extraídos no quedan con escritura para todos (CVE-2023-30571) | `drwxr-xr-x` con `--no-same-permissions` |
| Un fallo de construcción en `update.sh` deja el contenedor anterior en marcha | `scripts/update.sh:165` (`die` antes de migrar y de `up -d`) |

## 3. Decisiones (ADR 0029, pendientes del PO)

- **D1.** Solo esos tres paquetes vienen de forky; si forky pidiera otra dependencia suya, la construcción falla.
- **D2.** Versión mínima `3.8.11-1`, no exacta.
- **D3.** Interruptor encendido por defecto; `false` explícito lo apaga.

## 4. Requisitos EARS

- **R1 (D1).** La imagen DEBE instalar `libarchive13t64`, `libarchive-tools` y `libxml2-16` desde forky, con
  preferencias de APT: `Pin-Priority: 1` para todo forky y `990` solo para esos tres.
- **R2 (D1).** SI tras la instalación hay en la imagen un paquete de forky distinto de esos tres, ENTONCES la
  construcción DEBE fallar con un mensaje que lo nombre.
- **R3 (D2).** SI `libarchive13t64` o `libarchive-tools` instalados son menores que `3.8.11-1` (comparación de
  `dpkg --compare-versions`), ENTONCES la construcción DEBE fallar.
- **R4 (D2).** `scripts/comprobar_imagen_rar.py` DEBE dar rojo si algún paquete de `PAQUETES_LIBARCHIVE` falta o es
  menor que `VERSION_MINIMA_LIBARCHIVE = "3.8.11-1"`, y si `bsdtar --version` no es `≥ 3.8.11`. Una versión mayor
  pasa.
- **R5 (D3).** `Settings().lector_rar_libarchive_enabled` DEBE valer `True` sin variable de entorno.
- **R6 (D3).** `docker-compose.yml` DEBE pasar `LECTOR_RAR_LIBARCHIVE_ENABLED=${LECTOR_RAR_LIBARCHIVE_ENABLED:-true}`,
  y `.env.example` DEBE documentar `# LECTOR_RAR_LIBARCHIVE_ENABLED=true` con cómo apagarlo.
- **R7 (D3).** MIENTRAS el interruptor valga `false`, el lector DEBE comportarse como antes de BL-LEC6 (sin cambios
  respecto a hoy: `test_interruptor_apagado_no_llama_a_bsdtar` sigue).
- **R8.** CUANDO `comprobar_imagen_rar.py` corre en la imagen **sin tocar el interruptor**, el RAR 5 sólido
  (`solido_rar5.cbr`) DEBE leerse por el segundo lector, y DEBE dar rojo si viene apagado.
- **R9.** El tamaño de la imagen DEBE seguir dentro del presupuesto de 750 MiB de la CI.

## 5. Criterios de aceptación (Given/When/Then)

- **CA1 (R5, R7).** Dado un `Settings()` sin variable, cuando `unar` falla por `ilegible` y `bsdtar` lee el
  archivo, entonces el tebeo se extrae y queda el evento `lector_rar.segundo_intento` con `resultado=ok`.
- **CA2 (R7).** Dado `LECTOR_RAR_LIBARCHIVE_ENABLED=false`, cuando `unar` falla, entonces sale `ilegible` y
  `bsdtar` no se ejecuta.
- **CA3 (R6).** Dado el `docker-compose.yml` y el `.env.example` del repo, cuando se leen, entonces el valor por
  defecto es `true`.
- **CA4 (R4).** Dadas las versiones `3.8.11-1`, `3.8.11-2` y `3.9.0-1`, cuando se evalúan, entonces pasan;
  dadas `3.7.4-4+deb13u1`, `3.8.10-1` o un paquete ausente, entonces son rojo.
- **CA5 (R1–R3).** Dado el `Dockerfile`, cuando se lee, entonces contiene las preferencias de R1 y las
  comprobaciones de R2 y R3 en la etapa `runtime`.
- **CA6 (R1–R4, R8, R9).** Dada la imagen construida en la CI (amd64 y arm64), cuando corre
  `comprobar_imagen_rar.py`, entonces sale 0.
- **CA7.** Dada la Pi con la imagen nueva y sin la variable en el `.env`, cuando se abren AIDP 18–21, entonces se
  leen enteros (M1 de BL-LEC6).

## 6. Lista de pruebas

### 6.1 Automáticas (en rojo antes de implementar, por la razón esperada)

| Prueba | Fichero | CA | Rojo esperado |
|---|---|---|---|
| `test_interruptor_encendido_por_defecto` (sustituye a `..._apagado_por_defecto`) | `tests/test_lector_rar_segundo.py` | CA1 | el valor por defecto es `False` |
| `test_interruptor_encendido_por_defecto_llama_a_bsdtar` (sustituye a `..._apagado_por_defecto_no_llama_a_bsdtar`) | ídem | CA1 | sale `ilegible` |
| `test_interruptor_apagado_explicito_no_llama_a_bsdtar` | ídem | CA2 | — (ya pasa: protege R7) |
| `test_compose_enciende_libarchive_por_defecto` (sustituye a `test_compose_apaga_...`) | ídem | CA3 | el compose dice `:-false` |
| `test_libarchive_en_la_version_minima_o_mayor_pasa` (parametrizada) | `tests/test_comprobar_imagen_rar.py` | CA4 | `3.8.11-1` no es la revisión exacta de hoy |
| `test_libarchive_menor_que_la_minima_es_rojo` (parametrizada, incluye ausente) | ídem | CA4 | `3.8.10-1` no se distingue de la exacta |
| `test_dockerfile_trae_libarchive_de_forky_y_solo_esos_paquetes` | `tests/test_dockerfile_libarchive.py` (nuevo) | CA5 | no hay preferencias de forky |
| `test_rar_real_con_interruptor_apagado_el_rar5_solido_no_se_lee` (renombra `..._sin_interruptor_...`, con `false` explícito) | `tests/test_lector_rar_real.py` | CA2 | — (protege R7 con RAR real) |

### 6.2 En la imagen (CI, job de Docker)
- `comprobar_imagen_rar.py`: versión mínima, solo `bsdtar`, encendido por defecto y RAR 5 sólido leído (CA6).
- Job «Build de la imagen Docker ARM64»: la construcción con forky en arm64 (CA6) y el tamaño (R9).

### 6.3 Manuales (evidencia PASS/FAIL/NOT RUN en la PR)
- **L1.** AIDP 18–21 con la imagen construida en local (amd64): páginas y SHA-256 del conjunto igual que `unrar`.
- **M1–M5 de BL-LEC6**, en la Pi tras desplegar, **sin tocar el `.env`**. M5 solo con la autorización del PO y una
  copia de seguridad vigente.

## 7. Lo que NO se hace
- No se cambia el lector ni su encierro.
- No se fija la versión exacta de forky (D2).
- No se instala nada más de forky (D1).

## 8. Riesgos y puertas
- **SecOps** dictamina el SHA final: la superficie de libarchive pasa a estar expuesta por defecto y su origen es
  la versión de pruebas de Debian (ADR 0029, «Riesgo aceptado»).
- **Construcción en la Pi:** depende de que `deb.debian.org` sirva forky; si forky cambia de forma incompatible,
  la construcción falla y `update.sh` deja el contenedor anterior (§2).
- **Volver a trixie** cuando la estable corrija CVE-2026-14164: PR propia con dictamen.

## 9. Referencias
- ADR 0015, ADR 0028, ADR 0029; `docs/design/especificacion-BL-LEC6.md`.
- *Tracker* de Debian: CVE-2026-14164 y el paquete fuente `libarchive` (consultados el 2026-12-03).

# Especificación — BL-LEC6: segundo lector de RAR con libarchive (`bsdtar`)

> **Estado: APROBADA por el PO el 2026-12-02** (D1–D4 del [ADR 0028](../adr/0028-segundo-lector-de-rar-con-libarchive.md),
> tal como se recomendaban). Siguiente paso SDD + TDD (CLAUDE.md §9): commit `test:` con las pruebas de §7.1 en
> rojo. **La fusión espera el dictamen de SecOps** (puerta P1) sobre el SHA final.
> **Revisión 2 (2026-12-02)** tras el dictamen **NO APTO** de SecOps sobre `338b7d21` (H1–H3): **C2** la decide el PO
> (interruptor **apagado** por defecto hasta que Debian corrija CVE-2026-14164, nueva D4); **C1** y **C3** son
> condiciones de SecOps y entran como R15 y R14. Cambios marcados «rev. 2». Vuelve a SecOps con el SHA nuevo.
> **Base contrastada:** `origin/main` = `7f7ac481` (2026-12-02); la Pi corre `6f6f82d7`, sin diferencias en
> `utils/lector_rar.py`, `services/cache_lectura.py` ni `services/lector.py`.
> **Origen:** AIDP 18–21 no se abren en el lector y sí en Perfect Viewer (diagnóstico del 2026-12-02 en el ADR 0028).
> **Notación:** requisitos EARS en español (CUANDO, MIENTRAS, SI/ENTONCES, DONDE); criterios Given/When/Then;
> pruebas con nombre en español.

---

## 0. Resumen

Hoy, si `unar` no puede extraer un RAR, el tebeo es «dañado» para el lector, la portada y la conversión. Con
BL-LEC6, **cuando `unar` falla por `ilegible`**, se repite la extracción con `bsdtar` (libarchive) bajo el mismo
encierro y se acepta **solo** si cada imagen cuadra con el listado de `lsar`. Lo que ya funciona no cambia.

| Caso | Hoy | Con BL-LEC6 |
|---|---|---|
| RAR 4 (normal o sólido) que `unar` lee | se lee con `unar` | **igual** (no se llama a `bsdtar`) |
| RAR 5 `-m5` de AIDP 18 | «El archivo está dañado o no se puede leer.» | se lee con `bsdtar` |
| RAR 5 sólido (`solido_rar5.cbr`) | `ilegible` (limitación AC-07) | se lee con `bsdtar` (D3) |
| Cifrado, multivolumen, demasiado grande, tiempo, ocupado | su motivo | **igual**, sin segundo intento |
| Enlace o nombre inseguro en el listado | `ilegible` antes de extraer | **igual**, sin segundo intento |
| `bsdtar` ausente o interruptor apagado (**por defecto**, rev. 2) | — | igual que hoy |
| `bsdtar` lo identifica como algo que no es RAR (p. ej. RAR con un ZIP pegado; rev. 2) | — | `ilegible` |
| Un directorio del archivo trae modo 000 (rev. 2) | — | el temporal se borra entero |
| Falla también `bsdtar` | — | `ilegible`, mismo texto de hoy |

---

## 1. Alcance

### 1.1 Entra

- `src/zascarr/utils/lector_rar.py`: segundo intento en `extraer_completo`, `leer_entrada` y `extraer_entrada_a`;
  `libarchive_disponible()`; verificación por entrada.
- `src/zascarr/config.py`: `lector_rar_libarchive_enabled: bool = False` (D4, rev. 2); `docker-compose.yml` con
  `:-false`; `.env.example` comentada con `false`.
- Rev. 2: `utils/lector_rar.py::borrar_arbol` y su uso en `carpeta_temporal`, `services/cache_lectura.py` (cuota,
  publicación, trabajo y `barrer_temporales`) y `utils/portada_rar.py::barrer_temporales` (R15).
- `src/zascarr/utils/portada_rar.py`: `CONTRATO_PORTADA_RAR = 2`.
- `Dockerfile` (etapa `runtime`): `libarchive-tools`. `scripts/comprobar_imagen_rar.py`: versión y lectura con
  `bsdtar`. `.env.example`: la variable nueva, comentada.
- Pruebas: `tests/test_lector_rar.py` (lógica con herramientas falsas), `tests/test_lector_rar_real.py`
  (herramientas reales), `tests/_rar_falso.py` (un `bsdtar` falso), `tests/test_cache_lectura.py`.
- Docs: ADR 0015 (nota «revisado por 0028»), `tests/fixtures/rar/LEEME.md`, `docs/BACKLOG.md`.

### 1.2 No entra

| Fuera | Por qué |
|---|---|
| El listado (`listar`) | sigue con `lsar`: es lo que da índice, tamaño y CRC; `bsdtar -t` no los da |
| Textos visibles | no hay ninguno nuevo: los motivos y sus frases (`cache_lectura._MOTIVO`) no cambian |
| `/api/health` y `disponible()` | `bsdtar` es opcional en ejecución; su ausencia no es un fallo del sistema |
| Topes (`RAR_MAX_*`, tiempos, RSS, turno) | se reutilizan tal cual; ninguno sube |
| Errores ya guardados en memoria del lector | se vacían al reiniciar el contenedor en el despliegue; no hace falta código |
| Comprobación de CRC en el camino de `unar` de `extraer_completo` | hoy solo mira tamaños (hecho H4); mejorarlo es otra historia |

---

## 2. Hechos verificados en el código vigente (`7f7ac481`)

- **H1.** `extraer_completo` (`lector_rar.py:534`) lista con `lsar`, valida enlaces y nombres y lanza
  `unar -D -f -q -o destino ruta` bajo `turno()`. Cualquier código ≠ 0 da `_motivo_por_mensaje(...)`, que sin
  «password»/«volume» devuelve `ILEGIBLE` (`:263`).
- **H2.** `leer_entrada` (`:405`) y `extraer_entrada_a` (`:454`) extraen **por índice** con `unar -i` y verifican
  tamaño y CRC32 contra el listado.
- **H3.** `cache_lectura._extraer` guarda en memoria `_MOTIVO[ILEGIBLE]` = «El archivo está dañado o no se puede
  leer.» y no lo reintenta en todo el proceso.
- **H4.** El camino de `unar` en `extraer_completo` verifica tamaño total, enlaces, `nlink` y contención, **no**
  el CRC por entrada.
- **H5.** `portada_rar.marca_vigente` mantiene una marca `ilegible` mientras `v`, tamaño y `mtime_ns` coincidan;
  `CONTRATO_PORTADA_RAR = 1` está pensado para subirse «si cambian los topes o la herramienta».
- **H6.** `tests/test_lector_rar_real.py:72` fija con `xfail(strict=True)` que `solido_rar5.cbr` **no** se lee
  («Attempted to read more data than was available», el mismo error de AIDP).

---

## 3. Glosario operativo

- **Primer lector:** `unar` (con `lsar` para listar). **Segundo lector:** `bsdtar` de `libarchive-tools`.
- **Fallo recuperable:** `ErrorRar(ILEGIBLE)` producido **por la ejecución o la verificación de `unar`**: código
  ≠ 0 sin otra causa reconocida, nada escrito, tamaño o CRC que no cuadran. **No** lo es un `ILEGIBLE` de las
  comprobaciones previas (enlace, nombre inseguro, ruta no absoluta, índice negativo, listado inválido).
- **Encierro:** las reglas de `_ejecutar` (ADR 0015 §1) más las opciones fijas de `bsdtar` de R5.

---

## 4. Decisiones (ADR 0028, aprobadas por el PO el 2026-12-02)

- **D1** segundo intento (opción A). **D2** en los tres caminos. **D3** se retira la limitación AC-07.
  **D4 (rev. 2, PO 2026-12-02)** interruptor propio `LECTOR_RAR_LIBARCHIVE_ENABLED`, **`false` por defecto** mientras
  la libarchive de trixie tenga CVE-2026-14164 sin corregir (ADR 0028). Encenderlo es aceptar ese riesgo (y el de
  todos los formatos que libarchive analiza antes de que R14 rechace el resultado); lo hace el operador a sabiendas.
- Si el código diverge de esta especificación, se cambia primero la especificación, con revisión.

---

## 5. Requisitos EARS

### 5.1 Cuándo entra el segundo lector

- **R1.** CUANDO `unar` produce un fallo recuperable en `extraer_completo`, `leer_entrada` o `extraer_entrada_a`,
  Y `libarchive_disponible()` es verdadero, Y `lector_rar_libarchive_enabled` es verdadero, el sistema DEBE
  repetir la misma operación con `bsdtar`.
- **R2.** SI el fallo de `unar` es `CIFRADO`, `MULTIVOLUMEN`, `TIEMPO`, `OCUPADO`, `DEMASIADO_GRANDE`,
  `SIN_IMAGENES`, `PAQUETE`, `HERRAMIENTA_AUSENTE` o `INESPERADO`, o es un `ILEGIBLE` de las comprobaciones previas,
  ENTONCES el sistema NO DEBE llamar a `bsdtar` y DEBE propagar ese motivo como hoy.
- **R3.** CUANDO `unar` tiene éxito, el sistema NO DEBE llamar a `bsdtar`.
- **R1b.** `lector_rar` DEBE leer el interruptor con `zascarr.config.get_settings()` **en cada** segundo intento
  (sin caché propia): apagarlo surte efecto sin reiniciar el lector. Es la única importación nueva del módulo;
  la prueba que fija sus importaciones (`test_el_modulo_no_conoce_portadas_ni_la_web`) se amplía con ella.
- **R4.** SI `bsdtar` no está o el interruptor está apagado, ENTONCES el resultado DEBE ser idéntico al de hoy;
  la primera vez por proceso que se habría usado y no está, se registra `lector_rar.libarchive_no_disponible`
  (sin rutas ni nombres).

### 5.2 Encierro y verificación

- **R5.** El segundo lector DEBE ejecutarse con `_ejecutar` (o `_ejecutar_con_turno` dentro de `turno()`): sin
  shell, ruta absoluta de `bsdtar`, entorno mínimo, grupo propio, los **mismos** tiempo, RSS, salida y bytes
  escritos que el intento de `unar` al que sustituye, y argumentos fijos
  `-x -vvv -f <ruta> -C <carpeta> --no-same-owner --no-same-permissions --no-xattrs --no-acls --no-fflags` (`-vvv`
  por R14, rev. 2). NO DEBE usar `-P`, `--insecure` ni `-s`.
- **R6.** El segundo intento DEBE escribir en una carpeta **nueva y vacía** (0700) dentro del temporal del
  llamador, nunca en la que dejó `unar`, y lo de `unar` DEBE borrarse antes de devolver.
- **R7.** Para **una entrada** (`leer_entrada`, `extraer_entrada_a`), el argumento final DEBE ser `--` seguido
  del nombre del listado con `\`, `*`, `?`, `[` y `]` escapados con `\`, más `-q` (primera coincidencia). Estas
  funciones reciben **una** entrada, no el listado: un nombre duplicado en el archivo no se detecta antes; si
  `bsdtar` saca el homónimo equivocado, la verificación de R8 (tamaño y CRC de **esa** entrada) da `ILEGIBLE`.
  En una entrada, «el fichero» es el **único** fichero regular bajo la carpeta (`bsdtar` quita una `/` inicial).
- **R8.** Lo que extraiga `bsdtar` DEBE verificarse **por entrada** contra el listado de `lsar`: existe un fichero
  regular (no enlace, `nlink == 1`, dentro de la carpeta) con el nombre de la entrada, con su **tamaño** y, si el
  listado trae CRC32, su **CRC32**. Cualquier diferencia, sobrante de imagen o enlace DEBE dar `ILEGIBLE`.
- **R9.** En `extraer_completo`, el resultado del segundo lector DEBE cumplir además todo lo que hoy exige el de
  `unar` (topes de ficheros y bytes, orden natural, `SIN_IMAGENES`) y devolver el mismo tipo
  `tuple[ImagenExtraida, ...]`.
- **R10.** SI `bsdtar` falla (código ≠ 0, tiempo, RSS, bytes, verificación), ENTONCES el motivo DEBE ser el de
  `_ejecutar` (`TIEMPO`, `DEMASIADO_GRANDE`) o `ILEGIBLE`; nunca una excepción distinta de `ErrorRar`.

### 5.3 Observabilidad y efectos

- **R11.** Cada segundo intento DEBE registrar `lector_rar.segundo_intento` con `operacion`
  (`completo`/`entrada`), `resultado` (`ok`/motivo) y duración en ms; **sin** ruta, nombre de archivo ni de entrada.
- **R12.** `CONTRATO_PORTADA_RAR` DEBE valer 2: las marcas escritas con el contrato 1 dejan de valer y esas
  portadas se reintentan una vez.
- **R13.** NO DEBE cambiar ningún texto visible, endpoint, tabla ni migración.

### 5.4 Revisión 2 (dictamen de SecOps sobre `338b7d21`)

- **R14 (C3, H3).** `bsdtar` 3.7.4 no permite fijar el formato de lectura: decide por su cuenta (un RAR con un ZIP
  pegado lo lee como ZIP; una firma RAR con cabecera tar, como tar). El sistema DEBE exigir que la salida estándar de
  `bsdtar` sea **exactamente** una línea `Archive Format: RAR,  Compression: none` o
  `Archive Format: RAR5,  Compression: none` (la que imprime con `-vvv`); cualquier otra salida, o ninguna, DEBE dar
  `ILEGIBLE` aunque el código sea 0, **antes** de verificar contra el listado. La salida de error no se interpreta
  (lleva los nombres de las entradas, ya escapados por `bsdtar`; un nombre no puede fingir la línea porque va por
  otro flujo). Es una defensa de lógica: el analizador del otro formato ya ha corrido, por eso el riesgo aceptado al
  encender el interruptor cubre todos los formatos de libarchive.
  *Nota para SecOps:* `-vvv` hace que `bsdtar` liste cada entrada con `list_item_verbose` (la función de
  CVE-2025-25724, vulnerable en trixie). Esa CVE necesita una configuración regional con fechas largas; el entorno del
  subproceso es fijo (`LANG=C.UTF-8`, sin `LC_*`), donde la fecha cabe de sobra. Se pide su dictamen expreso.
- **R15 (C1, H1).** Tras **cada** ejecución de `bsdtar` (bien, mal, tiempo o tope), el sistema DEBE devolver al
  usuario `u+rwx` en todos los directorios y `u+rw` en todos los ficheros regulares de su carpeta, sin seguir enlaces
  (`lstat`), antes de verificar o borrar. Además, todo borrado de temporales del lector DEBE hacerse con
  `borrar_arbol(ruta)` (mismos permisos y luego borrar; nunca lanza): `carpeta_temporal`, los borrados internos de
  `lector_rar`, `cache_lectura` (cuota, publicación, trabajo y `barrer_temporales`) y
  `portada_rar.barrer_temporales`. Así un residuo antiguo también se limpia al arrancar.
- **R16 (C2, H2).** `lector_rar_libarchive_enabled` DEBE valer `False` por defecto (`config.py`,
  `docker-compose.yml` con `:-false`, `.env.example` comentado con `false`).
- **R17 (I3).** `scripts/comprobar_imagen_rar.py` DEBE exigir la revisión exacta de Debian de `libarchive-tools` y
  `libarchive13t64` (`3.7.4-4+deb13u1`), comprobar que **con el valor por defecto** `solido_rar5.cbr` no se lee
  (`ilegible`, sin `bsdtar`) y que **con el interruptor encendido** sí, y pasar los siete hostiles y un RAR con un ZIP
  pegado por el segundo lector.

---

## 6. Criterios de aceptación (Given/When/Then)

- **CA1** (R1, R8, R9). Dado un RAR que `unar` no extrae y `bsdtar` sí, cuando el lector lo prepara, entonces
  todas sus páginas se sirven y coinciden byte a byte con las originales.
- **CA2** (R3). Dado un RAR 4 que `unar` lee, cuando se prepara, entonces `bsdtar` no se ejecuta.
- **CA3** (R2). Dado un fallo de `unar` por cifrado, tiempo, ocupado o demasiado grande, cuando se prepara,
  entonces se da ese motivo y `bsdtar` no se ejecuta.
- **CA4** (R2). Dado un listado con un enlace o un nombre inseguro, cuando se prepara, entonces `ILEGIBLE` y
  `bsdtar` no se ejecuta.
- **CA5** (R4). Dado `bsdtar` ausente o el interruptor apagado, cuando `unar` falla, entonces el resultado es el de
  hoy y el aviso sale una sola vez por proceso.
- **CA6** (R8, R10). Dado que `bsdtar` sale con 0 pero un tamaño o CRC no cuadra con el listado, cuando se
  verifica, entonces `ILEGIBLE`.
- **CA7** (R7). Dada una entrada llamada `[a]*?.jpg`, cuando se lee sola por el segundo lector, entonces se
  extrae exactamente esa entrada.
- **CA8** (R5, R6). Dados los siete RAR hostiles de SecOps forzados por el segundo lector, cuando se extraen,
  entonces nada se escribe fuera del temporal, el temporal se borra y solo salen motivos de dominio.
- **CA9** (R12). Dada una marca de portada del contrato 1, cuando se pide la portada, entonces se reintenta.
- **CA10** (R11). Dado un segundo intento, cuando termina, entonces el registro lleva operación, resultado y
  duración, y ninguna ruta ni nombre.
- **CA11** (D3). Dado `solido_rar5.cbr`, cuando se pide su portada, entonces sale (rojo) por el segundo lector.
- **CA12** (D2, R1, R3). Dado un RAR en el que `unar` solo falla en algunas páginas, cuando se convierte a CBZ
  (`conversion_cbr.construir_cbz`, página a página con `leer_entrada`), entonces solo esas páginas pasan por
  `bsdtar`, el CBZ tiene todas las páginas, y su manifiesto (tamaño, CRC32 y SHA-256) coincide con el listado.
  Si `bsdtar` tampoco puede, la conversión se bloquea con `ILEGIBLE` como hoy, sin tocar el original.
- **CA13** (R14). Dado un RAR que `lsar` lista y `unar` no extrae, con un ZIP pegado cuyas páginas **cuadran** con el
  listado, cuando lo intenta el segundo lector, entonces `ILEGIBLE` (sin R14 saldría la portada, sacada del ZIP).
- **CA14** (R15). Dado un RAR 4 con un directorio en modo 000, cuando se prepara para leer, se pide su portada o se
  barren los temporales, entonces no queda nada en el temporal y la cuota cuadra con lo que hay en disco.
- **CA15** (R16). Dada una instalación sin la variable, cuando `unar` falla por `ilegible`, entonces no se llama a
  `bsdtar`.

---

## 7. Lista de pruebas

### 7.1 Automáticas (deben estar en rojo antes de implementar, por la razón esperada)

| Prueba | CA | Tipo |
|---|---|---|
| `test_segundo_lector_extrae_completo_si_unar_falla_ilegible` | CA1 | falso |
| `test_segundo_lector_no_se_llama_si_unar_tiene_exito` | CA2 | falso |
| `test_segundo_lector_no_entra_con_motivos_no_recuperables` (parametrizada: cifrado, multivolumen, tiempo, ocupado, demasiado_grande, sin_imagenes) | CA3 | falso |
| `test_segundo_lector_no_entra_si_el_listado_trae_enlace_o_nombre_inseguro` | CA4 | falso |
| `test_sin_bsdtar_el_resultado_es_el_de_hoy_y_avisa_una_vez` | CA5 | falso |
| `test_interruptor_apagado_no_llama_a_bsdtar` | CA5 | falso |
| `test_segundo_lector_rechaza_tamano_o_crc_que_no_cuadran` | CA6 | falso |
| `test_segundo_lector_rechaza_enlace_o_sobrante_en_la_salida` | CA6 | falso |
| `test_segundo_lector_usa_carpeta_nueva_y_borra_lo_de_unar` | R6 | falso |
| `test_segundo_lector_argumentos_fijos_sin_p_ni_insecure` | R5 | falso |
| `test_segundo_lector_escapa_comodines_en_el_nombre` | CA7 | falso |
| `test_segundo_lector_homonimo_equivocado_es_ilegible` | R7, R8 | falso |
| `test_segundo_lector_registra_sin_rutas_ni_nombres` | CA10 | falso |
| `test_marca_de_contrato_1_ya_no_vale` | CA9 | unidad |
| `test_cache_lectura_prepara_un_rar_que_solo_lee_bsdtar` | CA1 | falso, servicio |
| `test_conversion_a_cbz_usa_bsdtar_solo_en_las_paginas_que_falla_unar` | CA12 | falso, servicio |
| `test_conversion_a_cbz_se_bloquea_si_fallan_los_dos_lectores` | CA12 | falso, servicio |
| `test_rar_real_conversion_a_cbz_de_rar5_solido` | CA12 | real |
| `test_rar_real_rar5_solido_se_lee_por_el_segundo_lector` (sustituye al `xfail` de H6) | CA11 | real |
| `test_rar_real_rar4_solido_sigue_leyendose_sin_bsdtar` | CA2 | real |
| `test_rar_real_entrada_con_comodines_por_el_segundo_lector` | CA7 | real |
| `test_rar_real_hostiles_por_el_segundo_lector_no_escriben_fuera` (los siete) | CA8 | real |
| `scripts/comprobar_imagen_rar.py`: `bsdtar` 3.7.4 presente; `solido_rar5` legible; hostiles por el segundo lector | CA8, CA11 | imagen |
| *Rev. 2:* | | |
| `test_segundo_lector_rechaza_un_formato_que_no_es_rar` (parametrizada: ZIP, tar, sin línea, dos líneas) | CA13 | falso |
| `test_segundo_lector_acepta_rar_y_rar5` | R14 | falso |
| `test_segundo_lector_pide_el_formato_con_vvv` | R5, R14 | falso |
| `test_segundo_lector_devuelve_permisos_antes_de_borrar` (`bsdtar` falso que deja un directorio en 000) | CA14 | falso |
| `test_borrar_arbol_borra_directorios_sin_permisos_y_no_sigue_enlaces` | R15 | unidad |
| `test_barrer_temporales_de_cache_borra_un_residuo_en_000` / `test_barrer_temporales_de_portada_borra_un_residuo_en_000` | R15 | unidad |
| `test_interruptor_apagado_por_defecto` (sustituye a la que exigía `True`) y `test_compose_apaga_libarchive_por_defecto` | CA15 | unidad |
| `test_rar_real_rar_con_zip_pegado_es_ilegible` | CA13 | real |
| `test_rar_real_directorio_000_no_deja_residuos` (lector, portada y conversión) | CA14 | real |
| `test_rar_real_hostiles_por_el_segundo_lector_en_extraer_completo` (los siete) | CA8 | real |
| `test_rar_real_sin_interruptor_el_rar5_solido_no_se_lee` | CA15 | real |
| `scripts/comprobar_imagen_rar.py`: revisión exacta, interruptor por defecto y encendido, políglota ZIP | R17 | imagen |

Las pruebas «real» del segundo lector encienden el interruptor con una *fixture* (`libarchive_encendido`).

Las pruebas «real» se saltan solas sin `unar`/`bsdtar`, y `scripts/ci_rar_real.py` falla si alguna se salta en
la CI (como hoy).

### 7.2 Manuales (evidencia PASS/FAIL/NOT RUN en la PR)

- **M1.** En la Pi, tras desplegar: AIDP 18, 19, 20 y 21 se abren en el lector, con todas las páginas.
- **M2.** En la Pi: portada de AIDP 18 en la ficha de la serie.
- **M3.** En la Pi: pico de RSS y tiempo de `bsdtar` con AIDP 21 (el mayor, 289 MB).
- **M4.** Un RAR 4 cualquiera sigue abriendo igual (sin `lector_rar.segundo_intento` en el registro).
- **M5.** En la Pi, conversión a CBZ de AIDP 18. **Riesgo: escribe en la biblioteca.** Solo con la autorización
  expresa del usuario para esa acción, y comprobando antes que la copia de seguridad está al día; se puede deshacer.

### 7.3 Fixture pendiente

Un RAR 5 **no sólido** sintético que reproduzca el fallo de `unar` sería la prueba más fiel de AIDP. No se ha
conseguido todavía (los de AIDP no se pueden subir al repositorio). Si no se consigue, `solido_rar5.cbr` cubre el
mismo mecanismo (mismo error de `unar`) y se deja dicho en `LEEME.md`.

---

## 8. Lo que NO se hace

- No se usa `unrar` ni el códec RAR de 7-Zip (no son libres). No se enlaza libarchive en Python.
- No se sustituye `unar`; no se cambia el listado; no se suben topes.
- No se toca el texto de ningún error ni se añade aviso en `/api/health`.

## 9. Riesgos y puertas

- **P1 (SecOps):** vulnerabilidades de libarchive 3.7.4 en trixie revisadas en el *tracker* de Debian (hecho el
  2026-12-02: tabla en el ADR 0028), y dictamen sobre el **SHA final** de la PR.
- **Rev. 2:** M1–M3 exigen **encender** el interruptor en la Pi, lo que es aceptar el riesgo de la tabla de CVE del
  ADR 0028; es decisión del PO/operador y no forma parte del despliegue por defecto.
- **P2:** arm64 en la CI de imagen (la medición de este documento es amd64).
- **P3:** M1–M4 en la Pi antes de dar la historia por hecha.
- **Riesgo:** un archivo hostil puede forzar el segundo lector a propósito (ADR 0028, «Qué NO cubre»).

## 10. Referencias

ADR 0015, ADR 0028, `especificacion-BL-PORT3.md`, `tests/fixtures/rar/LEEME.md`, `tests/_rar_hostiles.py`,
CLAUDE.md §4, §5, §8 y §9.
